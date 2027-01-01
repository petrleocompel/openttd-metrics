"""Read-only OpenTTD savegame reader.

The admin port only reports company totals. Everything finer than that -
which vehicle or line loses money, where cargo piles up, what a company
spends its money on - lives only inside the game state. OpenTTD writes
that state to disk on every autosave, in a self-describing table format,
so this module reads the newest savegame and turns it into metrics.
What a town accepts is not stored at all; it is added up from the house
tiles of the map, the way the game does it for a station. What a company
has built is not stored either, and is counted from the map as well.

Nothing is ever written to the savegame or its directory.

Tested with OpenTTD 16.0 (savegame version 368). Any version with table
chunk headers (OpenTTD 12.0 and later) is parsed; fields a version does
not have are reported as zero.

JGR's Patch Pack writes the same tables with a few differences, which are
read as well (tested with 0.74.0): Zstandard compression, a list of its
features in front, and the whole map in one chunk.
"""

from __future__ import annotations

import datetime
import logging
import lzma
import os
import re
import struct
import tarfile
import threading
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

try:  # Python 3.14
    from compression import zstd as _zstd
except ImportError:
    try:
        from backports import zstd as _zstd
    except ImportError:
        _zstd = None

import engines
import infrastructure
import routing
import worldmap

log = logging.getLogger("metrics-bridge.savegame")

# ---------------------------------------------------------------------------
# Container and table chunks (saveload.cpp)
# ---------------------------------------------------------------------------

#: First savegame version with self-describing table chunks.
MIN_SAVE_VERSION = 295
#: Set in the version of a savegame of JGR's Patch Pack: its own numbering
#: stopped, and the chunk "SLXI" lists what the savegame holds instead.
JGRPP_VERSION = 0x8000

_CH_RIFF, _CH_ARRAY, _CH_SPARSE_ARRAY, _CH_TABLE, _CH_SPARSE_TABLE = range(5)
#: JGRPP: flags follow, and then the chunk's real type.
_CH_EXTENDED = 15
#: The only flag there is: the length of the chunk has 32 more bits.
_CH_BIG_RIFF = 1

# VarFileType, low nibble of a field's type byte.
_INT_FORMATS = {1: "b", 2: "B", 3: "h", 4: "H", 5: "i", 6: "I", 7: "q", 8: "Q", 9: "H"}
_FT_STRING, _FT_STRUCT = 10, 11
_FT_HAS_LENGTH = 0x10

_INT_STRUCTS = {k: struct.Struct(">" + f) for k, f in _INT_FORMATS.items()}


class SaveError(Exception):
    """The file is not a savegame this reader understands."""


class _Reader:
    __slots__ = ("data", "pos")

    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def u8(self) -> int:
        value = self.data[self.pos]
        self.pos += 1
        return value

    def gamma(self) -> int:
        """Variable-length integer, 1 to 5 bytes."""
        i = self.u8()
        if i & 0x80:
            i &= ~0x80
            if i & 0x40:
                i &= ~0x40
                if i & 0x20:
                    i &= ~0x20
                    if i & 0x10:
                        i = self.u8()
                    i = (i << 8) | self.u8()
                i = (i << 8) | self.u8()
            i = (i << 8) | self.u8()
        return i

    def take(self, n: int) -> bytes:
        value = self.data[self.pos:self.pos + n]
        if len(value) != n:
            raise IndexError("savegame ends early")
        self.pos += n
        return value

    def string(self) -> str:
        return self.take(self.gamma()).decode("utf-8", "replace")


def read_savegame(path: str | os.PathLike) -> tuple[int, bytes]:
    """Return ``(savegame version, uncompressed chunk data)``. The version
    of a savegame of JGR's Patch Pack has ``JGRPP_VERSION`` set."""
    raw = Path(path).read_bytes()
    if len(raw) < 8:
        raise SaveError("file is too short to be a savegame")
    tag = raw[:4]
    version = struct.unpack(">H", raw[4:6])[0]
    body = raw[8:]
    try:
        if tag == b"OTTX":
            data = lzma.decompress(body)
        elif tag == b"OTTZ":
            data = zlib.decompress(body)
        elif tag == b"OTTN":
            data = body
        elif tag == b"OTTS":
            if _zstd is None:
                raise SaveError(
                    "Zstandard-compressed savegames need Python 3.14 or the package "
                    "backports.zstd; or set savegame_format to lzma or zlib")
            try:
                data = _zstd.decompress(body)
            except _zstd.ZstdError as exc:
                raise SaveError(f"cannot decompress: {exc}") from exc
        elif tag == b"OTTD":
            raise SaveError(
                "LZO-compressed savegames are not supported; "
                "set savegame_format to lzma (the default) or zlib")
        else:
            raise SaveError("not an OpenTTD savegame")
    except (lzma.LZMAError, zlib.error, EOFError) as exc:
        # Usually a save that is still being written.
        raise SaveError(f"cannot decompress: {exc}") from exc
    if version & JGRPP_VERSION:
        return version, data  # what it holds is said by its list of features
    if version < MIN_SAVE_VERSION:
        raise SaveError(
            f"savegame version {version} is too old "
            f"(need {MIN_SAVE_VERSION}, OpenTTD 12.0 or later)")
    return version, data


def _read_header(r: _Reader) -> list[tuple[int, str, Optional[list]]]:
    fields: list[list] = []
    while True:
        ftype = r.u8()
        if ftype == 0:
            break
        fields.append([ftype, r.string(), None])
    for f in fields:
        if f[0] & 0xF == _FT_STRUCT:
            f[2] = _read_header(r)
    return [tuple(f) for f in fields]


def _read_object(r: _Reader, fields: list) -> dict:
    obj = {}
    for ftype, name, sub in fields:
        base = ftype & 0xF
        if base == _FT_STRUCT:
            obj[name] = [_read_object(r, sub) for _ in range(r.gamma())]
        elif base == _FT_STRING:
            obj[name] = r.string()
        elif base not in _INT_STRUCTS:
            raise SaveError(f"unknown field type {ftype:#x} for '{name}'")
        elif ftype & _FT_HAS_LENGTH:
            n = r.gamma()
            fmt = _INT_FORMATS[base]
            obj[name] = list(struct.unpack_from(f">{n}{fmt}", r.data, r.pos))
            r.pos += n * _INT_STRUCTS[base].size
        else:
            s = _INT_STRUCTS[base]
            obj[name] = s.unpack_from(r.data, r.pos)[0]
            r.pos += s.size
    return obj


def read_chunks(data: bytes, wanted: Iterable[str],
                raw: Iterable[str] = ()) -> dict[str, dict[int, dict]]:
    """Parse the ``wanted`` table chunks into ``{chunk: {index: record}}``.

    The map is stored as plain byte arrays, one chunk per tile field. Those
    named in ``raw`` are returned as ``bytes`` (empty if absent); every other
    chunk is skipped without being decoded.
    """
    wanted = set(wanted)
    raw = set(raw)
    out: dict = {name: {} for name in wanted}
    out.update({name: b"" for name in raw})
    r = _Reader(data)
    try:
        while True:
            raw_id = r.take(4)
            if raw_id == b"\0\0\0\0":
                break
            chunk_id = raw_id.decode("latin-1")
            mode = r.u8()
            flags = 0
            if mode & 0xF == _CH_EXTENDED:
                flags = struct.unpack(">I", r.take(4))[0]
                mode = r.u8()
                if flags & ~_CH_BIG_RIFF or (flags and mode & 0xF != _CH_RIFF):
                    raise SaveError(f"chunk {chunk_id}: unknown chunk flags {flags:#x}")
            ctype = mode & 0xF
            if ctype == _CH_RIFF:
                length = ((mode >> 4) << 24) | (r.u8() << 16)
                length |= struct.unpack(">H", r.take(2))[0]
                if flags & _CH_BIG_RIFF:
                    length |= struct.unpack(">I", r.take(4))[0] << 28
                if chunk_id in raw:
                    out[chunk_id] = r.take(length)
                else:
                    r.pos += length
                continue
            if ctype not in (_CH_ARRAY, _CH_SPARSE_ARRAY, _CH_TABLE, _CH_SPARSE_TABLE):
                raise SaveError(f"chunk {chunk_id}: unknown chunk type {ctype}")
            header = None
            if ctype in (_CH_TABLE, _CH_SPARSE_TABLE):
                end = r.gamma() - 1
                end += r.pos
                if chunk_id in wanted:
                    header = _read_header(r)
                r.pos = end
            sparse = ctype in (_CH_SPARSE_ARRAY, _CH_SPARSE_TABLE)
            rows = out.get(chunk_id)
            index = 0
            while True:
                length = r.gamma()
                if length == 0:
                    break
                end = r.pos + length - 1
                if sparse:
                    index = r.gamma()
                if header is not None and length > 1:
                    rows[index] = _read_object(r, header)
                    if r.pos > end:
                        raise SaveError(f"chunk {chunk_id}: record {index} overruns")
                if not sparse:
                    index += 1
                r.pos = end
    except (IndexError, struct.error) as exc:
        raise SaveError(f"savegame is truncated or corrupt: {exc}") from exc
    return out


# ---------------------------------------------------------------------------
# JGR's Patch Pack (sl/extended_ver_sl.cpp, sl/map_sl.cpp)
# ---------------------------------------------------------------------------

#: Flags of a feature in "SLXI": data of its own follows, a list of chunks follows.
_XSCF_EXTRA_DATA, _XSCF_CHUNK_LIST = 4, 8
#: Features a JGRPP savegame must have for its chunks to be the tables that
#: are read here; before them they were arrays of a fixed layout.
_JGRPP_TABLES = ("table_vehicle_sl", "table_station_sl", "table_industry_sl",
                 "table_linkgraph_sl", "table_plyr", "table_misc_sl")


def jgrpp_features(slxi: bytes) -> dict[str, int]:
    """What a savegame of JGR's Patch Pack holds: the version of every
    feature its chunk "SLXI" lists. ``upstream_version`` is the savegame
    version of OpenTTD it is built on."""
    r = _Reader(slxi)
    features: dict[str, int] = {}
    try:
        _, flags, count = struct.unpack(">III", r.take(12))
        if flags:
            raise SaveError(f"chunk SLXI: unknown flags {flags:#x}")
        for _ in range(count):
            flags, version = struct.unpack(">IH", r.take(6))
            name = r.string()
            features[name] = version
            if flags & _XSCF_EXTRA_DATA:
                extra = r.take(struct.unpack(">I", r.take(4))[0])
                if name == "upstream_version" and len(extra) >= 2:
                    features[name] = struct.unpack(">H", extra[:2])[0]
            if flags & _XSCF_CHUNK_LIST:
                r.take(4 * struct.unpack(">I", r.take(4))[0])
    except (IndexError, struct.error) as exc:
        raise SaveError(f"chunk SLXI is truncated or corrupt: {exc}") from exc
    return features


def _split_whole_map(wmap: bytes, tiles: int, version: int) -> dict[str, bytes]:
    """The map of a JGRPP savegame as the ten chunks OpenTTD writes. "WMAP"
    is the game's memory as it is: eight bytes for every tile (type, height,
    m2, m1, m3, m4, m5), then m6, m7 and from version 2 also m8 for every
    tile, the two-byte fields with the low byte first."""
    extended = 4 if version >= 2 else 2
    if not tiles or len(wmap) != tiles * (8 + extended):
        return {}
    main, rest = memoryview(wmap)[:tiles * 8], memoryview(wmap)[tiles * 8:]
    m2, m8 = bytearray(2 * tiles), bytearray(2 * tiles)
    m2[0::2], m2[1::2] = main[3::8], main[2::8]
    if extended == 4:
        m8[0::2], m8[1::2] = rest[3::4], rest[2::4]
    return {"MAPT": bytes(main[0::8]), "MAPH": bytes(main[1::8]), "MAP2": bytes(m2),
            "MAPO": bytes(main[4::8]), "M3LO": bytes(main[5::8]), "M3HI": bytes(main[6::8]),
            "MAP5": bytes(main[7::8]), "MAPE": bytes(rest[0::extended]),
            "MAP7": bytes(rest[1::extended]), "MAP8": bytes(m8)}


def _jgrpp_chunks(chunks: dict) -> int:
    """Make the chunks of a JGRPP savegame those of OpenTTD, in place, and
    return the savegame version of OpenTTD it is built on."""
    features = jgrpp_features(chunks["SLXI"])
    missing = [name for name in _JGRPP_TABLES if name not in features]
    if missing:
        raise SaveError("this savegame of JGR's Patch Pack is too old: it has no "
                        + ", ".join(missing))
    tiles = 0
    for row in chunks["MAPS"].values():
        tiles = row.get("dim_x", 0) * row.get("dim_y", 0)
    chunks.update(_split_whole_map(chunks["WMAP"], tiles, features.get("whole_map_chunk", 0)))
    chunks["WMAP"] = b""

    # The orders of a list have another name.
    for row in chunks["ORDL"].values():
        row.setdefault("orders", row.get("order_vector", ()))
    # A station's flows are grouped by where the cargo comes from.
    for row in chunks["STNN"].values():
        for normal in row.get("normal", ()):
            for goods in normal.get("goods", ()):
                goods["flow"] = [{**share, "source": flow.get("source")}
                                 for flow in goods.get("flow", ()) for share in flow.get("flow", ())]
    # A link graph counts its age in ticks, of which a day has more where
    # days are made longer; an edge names its other end "to".
    day = _DAY_TICKS * _jgrpp_day_length(chunks)
    now = today = 0
    for row in chunks["DATE"].values():
        now, today = row.get("scaled_tick_counter", 0), _economy_date(chunks)
    for graph in chunks["LGRP"].values():
        age = max((now - graph.get("last_compression", now)) // day, 1)
        graph["last_compression"] = today + 1 - age
        for node in graph.get("nodes", ()):
            for edge in node.get("edges", ()):
                edge.setdefault("dest_node", edge.get("to", -1))
                edge["travel_time_sum"] = edge.get("travel_time_sum", 0) * _DAY_TICKS // day
    return features.get("upstream_version", 0)


def _jgrpp_day_length(chunks: dict) -> int:
    """How many times longer than in OpenTTD a day of the economy is
    (GameSettings::EffectiveDayLengthFactor)."""
    for row in chunks["PATS"].values():
        return max(row.get("economy.day_length_factor", 1), 1)
    return 1


# ---------------------------------------------------------------------------
# NewGRF town names (newgrf_townname.cpp, Action 0F)
# ---------------------------------------------------------------------------

@dataclass
class GrfTownNames:
    grfid: int
    #: Definition ids of the selectable styles, in file order.
    styles: list[int] = field(default_factory=list)
    #: definition id -> list of (bitstart, bitcount, maxprob, parts);
    #: a part is (probability byte, text or referenced definition id).
    partlists: dict[int, list] = field(default_factory=dict)

    def generate(self, style: int, seed: int) -> str:
        if not 0 <= style < len(self.styles):
            return ""
        return self._part(self.styles[style], seed, 0)

    def _part(self, def_id: int, seed: int, depth: int) -> str:
        if depth > 32:
            return ""
        text = ""
        for bitstart, bitcount, maxprob, parts in self.partlists.get(def_id, ()):
            bits = (seed >> bitstart) & ((1 << bitcount) - 1)
            r = (bits * maxprob) >> bitcount
            for prob, value in parts:
                maxprob -= prob & 0x7F
                if maxprob > r:
                    continue
                if prob & 0x80:
                    text += self._part(value, seed, depth + 1)
                else:
                    text += value
                break
        return text


def _grf_text(raw: bytes) -> str:
    """Decode a NewGRF string, dropping control codes."""
    if raw.startswith(b"\xc3\x9e"):  # U+00DE marks a UTF-8 string
        text = raw[2:].decode("utf-8", "replace")
    else:
        text = raw.decode("latin-1")
    return "".join(c for c in text if c >= " " and not 0x7B <= ord(c) <= 0x9F
                   and not 0xE000 <= ord(c) <= 0xF8FF)


def _grf_pseudo_sprites(data: bytes, past_graphics: bool = False) -> Iterable[bytes]:
    """Yield the pseudo sprites (the "code") of a GRF file. A version 1
    container has its pictures between them; ``past_graphics`` reads on
    behind those, which town names never need. Houses and vehicle names do:
    an old set defines each house next to its pictures."""
    v2_magic = b"\x00\x00GRF\x82\x0d\x0a\x1a\x0a"
    pos, size_len = 0, 2
    if data.startswith(v2_magic):
        pos, size_len = len(v2_magic) + 5, 4  # sprite offset u32, compression u8
    while pos + size_len + 1 <= len(data):
        size = int.from_bytes(data[pos:pos + size_len], "little")
        pos += size_len
        if size == 0:
            return
        kind = data[pos]
        pos += 1
        if kind == 0xFF:
            yield data[pos:pos + size]
            pos += size
        elif kind == 0xFD and size_len == 4:
            pos += size  # reference into the sprite section
        elif past_graphics and size_len == 2:
            pos = _skip_picture(data, pos + 7, kind, size - 8)   # 7 more bytes of size and offsets
            if pos < 0:
                return
        else:
            return  # a real sprite in a version 1 container: no town names past it


def _skip_picture(data: bytes, pos: int, kind: int, size: int) -> int:
    """Where the picture of a version 1 container ends that starts at ``pos``,
    or -1 if it does not. ``size`` is what it unpacks to, so the packed data
    has to be followed chunk by chunk (SkipSpriteData in spriteloader/grf.cpp)."""
    if kind & 2:
        return pos + size      # stored as it is
    try:
        while size > 0:
            code = data[pos]
            if code < 0x80:    # so many bytes follow literally
                count = code or 0x80
                pos += 1 + count
            else:              # a repetition of earlier bytes, in two bytes
                count = 32 - (code >> 3)
                pos += 2
            size -= count
    except IndexError:
        return -1
    return pos if size == 0 else -1


def parse_grf_town_names(data: bytes) -> Optional[GrfTownNames]:
    """Extract the town name generator of a GRF file, if it has one."""
    names: Optional[GrfTownNames] = None
    grfid = None

    def cstring(buf: bytes, pos: int) -> tuple[bytes, int]:
        end = buf.index(b"\0", pos)
        return buf[pos:end], end + 1

    for sprite in _grf_pseudo_sprites(data):
        if not sprite:
            continue
        action = sprite[0]
        if action == 0x08 and len(sprite) >= 6:
            grfid = int.from_bytes(sprite[2:6], "little")
            continue
        if action != 0x0F or grfid is None:
            continue
        try:
            if names is None:
                names = GrfTownNames(grfid)
            pos = 1
            def_id = sprite[pos]
            pos += 1
            if def_id & 0x80:
                def_id &= 0x7F
                lang = sprite[pos]
                pos += 1
                while True:
                    _, pos = cstring(sprite, pos)
                    lang = sprite[pos]
                    pos += 1
                    if lang == 0:
                        break
                names.styles.append(def_id)
            partlists = names.partlists.setdefault(def_id, [])
            count = sprite[pos]
            pos += 1
            for _ in range(count):
                texts, bitstart, bitcount = sprite[pos], sprite[pos + 1], sprite[pos + 2]
                pos += 3
                parts, maxprob = [], 0
                for _ in range(texts):
                    prob = sprite[pos]
                    pos += 1
                    if prob & 0x80:
                        parts.append((prob, sprite[pos]))
                        pos += 1
                    else:
                        raw, pos = cstring(sprite, pos)
                        parts.append((prob, _grf_text(raw)))
                    maxprob += prob & 0x7F
                partlists.append((bitstart, bitcount, maxprob, parts))
        except (IndexError, ValueError):
            log.debug("Malformed town name definition in GRF %08x", grfid)
            return None
    return names if names and names.styles else None


def _grf_id(data: bytes) -> Optional[int]:
    """The GRF id a file declares in its Action 08."""
    for sprite in _grf_pseudo_sprites(data):
        if len(sprite) >= 6 and sprite[0] == 0x08:
            return int.from_bytes(sprite[2:6], "little")
    return None


# ---------------------------------------------------------------------------
# NewGRF houses (newgrf/newgrf_act0_houses.cpp, Action 00 feature 07)
# ---------------------------------------------------------------------------

#: Ids below this are the houses built into OpenTTD (house.h).
NEW_HOUSE_OFFSET = 110

# The built-in houses (table/town_land.h), by id:
# population:passengers:mail:third cargo, acceptance in eighths of a tile.
# The third cargo is Goods, Food, Candy (sweets) or fiZzy drinks.
_ORIGINAL_HOUSE_TABLE = (
    "187:8:3:4G 85:8:3:4G 40:8:3:1G 5:2:0:0G 220:10:4:6G 220:10:4:6G 30:4:1:0G 140:6:1:2G 0:6:1:2G 0:2:0:0G "
    "0:2:0:0G 0:2:0:0G 0:2:0:0G 150:8:2:4G 95:6:2:3G 95:6:2:3G 95:6:2:3G 130:10:3:6G 6:6:3:8G 110:6:2:6G "
    "65:4:0:0G 0:4:0:0G 0:4:0:0G 0:4:0:0G 15:3:1:0G 12:3:1:0G 13:3:1:0G 100:7:2:2G 170:8:3:3G 100:6:2:3G "
    "180:8:3:3G 35:8:2:2G 65:4:0:0G 0:4:0:0G 0:4:0:0G 0:4:0:0G 140:8:3:2G 15:3:1:1F 15:3:1:1F 35:8:2:2G "
    "180:8:2:3G 0:8:2:3G 0:8:2:3G 0:8:2:3G 80:5:2:2F 80:5:2:2F 16:3:1:2F 16:3:1:2F 14:3:1:2F 14:3:1:2F "
    "135:8:3:4G 135:8:3:4G 170:9:3:4G 170:9:3:4G 210:10:3:5G 210:10:3:5G 10:2:1:1F 10:2:1:1F 25:3:1:1F 25:3:1:1F "
    "6:2:0:0G 6:2:0:0G 17:3:1:1F 17:3:1:1F 90:6:2:3G 90:6:2:3G 140:6:1:3F 0:6:1:2G 140:6:1:3F 0:6:1:2G "
    "105:7:2:3G 105:7:2:3G 190:9:3:4G 190:9:3:4G 250:7:2:2G 0:7:2:2G 250:7:2:2G 0:7:2:2G 16:3:1:2F 16:3:1:2F "
    "16:3:1:2F 7:3:1:1F 45:6:2:1G 8:2:0:0G 18:3:1:2F 90:6:2:1G 120:6:2:1G 250:8:3:4G 0:8:3:4G 80:6:2:1G "
    "180:8:3:4G 8:2:0:0C 18:6:2:2C 7:3:1:1C 15:3:1:2C 17:3:1:2C 19:3:1:2C 21:3:1:2C 75:8:4:2C 35:4:1:2C "
    "0:4:1:2C 85:8:4:2C 11:3:1:1C 10:3:1:1C 67:8:4:4Z 86:8:4:4Z 95:8:4:2C 30:4:1:2C 25:3:1:2C 18:3:2:4Z"
)
_THIRD_CARGO = {"G": "GOOD", "F": "FOOD", "C": "SWET", "Z": "FZDR"}

# Property 0F says "goods" or "food" and leaves the climate to decide what that is.
_GOODS_OR_SWEETS, _FOOD_OR_FIZZY = "*goods", "*food"

# Bytes each house property takes; 20, 23 and 24 are lists and handled apart.
_HOUSE_PROP_SIZE = {
    0x08: 1, 0x09: 1, 0x0A: 2, 0x0B: 1, 0x0C: 1, 0x0D: 1, 0x0E: 1, 0x0F: 1, 0x10: 2, 0x11: 1,
    0x12: 2, 0x13: 2, 0x14: 1, 0x15: 1, 0x16: 1, 0x17: 4, 0x18: 1, 0x19: 1, 0x1A: 1, 0x1B: 1,
    0x1C: 1, 0x1D: 1, 0x1E: 4, 0x1F: 1, 0x21: 2, 0x22: 2,
}
_HOUSE_ACCEPTS_MAX = 16


@dataclass
class HouseSpec:
    """What one tile of a house means to a town."""
    population: int
    #: [cargo, eighths] per slot. A cargo is a four-letter label, ``("bit", n)``
    #: or ``("slot", n)`` for a GRF without a cargo table, or one of the two
    #: property 0F placeholders. See :func:`_house_cargo_names`.
    accepts: list

    def copy(self) -> "HouseSpec":
        return HouseSpec(self.population, [list(a) for a in self.accepts])

    def slot(self, index: int) -> list:
        while len(self.accepts) <= index:
            self.accepts.append([None, 0])
        return self.accepts[index]


def _original_houses() -> list[HouseSpec]:
    out = []
    for entry in _ORIGINAL_HOUSE_TABLE.split():
        population, passengers, mail, third = entry[:-1].split(":")
        out.append(HouseSpec(int(population), [["PASS", int(passengers)], ["MAIL", int(mail)],
                                               [_THIRD_CARGO[entry[-1]], int(third)]]))
    return out


ORIGINAL_HOUSES = _original_houses()


@dataclass
class GrfHouses:
    grfid: int
    #: The GRF's own house id -> spec.
    houses: dict[int, HouseSpec] = field(default_factory=dict)
    #: Built-in house id -> the GRF house that replaces it.
    overrides: dict[int, int] = field(default_factory=dict)


def parse_grf_houses(data: bytes) -> Optional[GrfHouses]:
    """Extract population and cargo acceptance of the houses a GRF defines.

    Only the properties are read. A set that decides acceptance in a callback,
    or defines houses differently depending on its parameters, is reported by
    the last value its properties give.
    """
    out: Optional[GrfHouses] = None
    version = 8
    cargo_table: dict[int, str] = {}

    def translate(index: int):
        if cargo_table:
            return cargo_table.get(index)
        return ("slot", index) if version < 7 else ("bit", index)

    for sprite in _grf_pseudo_sprites(data, past_graphics=True):
        if len(sprite) >= 6 and sprite[0] == 0x08:
            version = sprite[1]
            out = GrfHouses(int.from_bytes(sprite[2:6], "little"))
            continue
        if len(sprite) < 6 or sprite[0] != 0x00 or sprite[1] not in (0x07, 0x08) or out is None:
            continue
        feature, props, count = sprite[1], sprite[2], sprite[3]
        pos = 5
        first = sprite[4]
        if first == 0xFF:
            first = int.from_bytes(sprite[5:7], "little")
            pos = 7
        try:
            for _ in range(props):
                prop = sprite[pos]
                pos += 1
                if feature == 0x08:
                    if prop != 0x09:
                        break  # some other global property, of unknown size
                    for i in range(count):
                        cargo_table[first + i] = sprite[pos:pos + 4].decode("latin-1")
                        pos += 4
                    continue
                for house_id in range(first, first + count):
                    spec = out.houses.get(house_id)
                    if prop == 0x20:    # watched cargoes
                        pos += 1 + sprite[pos]
                    elif prop == 0x24:  # badges
                        pos += 2 + 2 * int.from_bytes(sprite[pos:pos + 2], "little")
                    elif prop == 0x23:  # the complete list of accepted cargoes
                        n = sprite[pos]
                        pairs = [[translate(sprite[pos + 1 + 2 * i]), sprite[pos + 2 + 2 * i]]
                                 for i in range(n)]
                        pos += 1 + 2 * n
                        if spec is not None and n <= _HOUSE_ACCEPTS_MAX:
                            spec.accepts = pairs
                    else:
                        size = _HOUSE_PROP_SIZE[prop]
                        if len(sprite) < pos + size:
                            raise IndexError(prop)
                        value = int.from_bytes(sprite[pos:pos + size], "little")
                        pos += size
                        if prop == 0x08:
                            # Only the first definition copies the house it stands in for.
                            if spec is None and value < NEW_HOUSE_OFFSET:
                                out.houses[house_id] = ORIGINAL_HOUSES[value].copy()
                        elif spec is None:
                            pass
                        elif prop == 0x0B:
                            spec.population = value
                        elif prop in (0x0D, 0x0E):
                            spec.slot(prop - 0x0D)[1] = value
                        elif prop == 0x0F:
                            signed = value - 256 if value > 127 else value
                            spec.slot(2)[:] = [_GOODS_OR_SWEETS if signed >= 0 else _FOOD_OR_FIZZY,
                                               abs(signed)]
                        elif prop == 0x15:
                            if value < NEW_HOUSE_OFFSET:
                                out.overrides[value] = house_id
                        elif prop == 0x1E and value != 0xFFFFFFFF:
                            for slot in range(3):
                                cargo = translate(value >> (8 * slot) & 0xFF)
                                if cargo is None:
                                    spec.slot(slot)[1] = 0
                                else:
                                    spec.slot(slot)[0] = cargo
        except (IndexError, KeyError):
            # A property this reader does not know; the rest of the sprite is unreadable.
            log.debug("GRF %08x: unreadable house definition", _swap32(out.grfid))
    return out if out is not None and out.houses else None


# ---------------------------------------------------------------------------
# NewGRF vehicle names (newgrf/newgrf_act4.cpp and newgrf_text.cpp, Action 04)
# ---------------------------------------------------------------------------

#: Features 00 to 03 of a GRF are the vehicle types, in the game's order.
_GRF_VEHICLE_FEATURES = ("train", "road", "ship", "aircraft")
# Language ids of a GRF (GRFLanguage in newgrf_text_type.h); 7F is "any language".
GRF_AMERICAN, GRF_ENGLISH, GRF_CZECH, GRF_ANY_LANGUAGE = 0x00, 0x01, 0x15, 0x7F
# A GRF before version 7 has a bit per language instead: these, and the two English ones.
_GRF_OLD_LANGUAGES = (2, 3, 4)   # German, French, Spanish


def parse_grf_vehicle_names(data: bytes, language: int = GRF_ENGLISH) -> dict[str, dict[int, str]]:
    """The names a GRF gives its vehicles: vehicle type -> the GRF's own id of
    the model -> name. ``language`` is the GRF language id wanted.

    A name comes in as many languages as the GRF cares to give. The game shows
    the one of its own language, else the one for any language, else the first
    English one, and so does this; a name that exists only in other languages
    is taken as it is, which is still the model's name. Texts a GRF defines
    only under some condition (Action 07 and 09) are all read, the last one
    wins. Only the texts are read: a set that names a model in a callback, or
    by its parameters, is reported by what its texts say.
    """
    version = 8
    #: (vehicle type, id) -> language id -> text, in the order the languages came.
    texts: dict[tuple[str, int], dict[int, str]] = {}
    for sprite in _grf_pseudo_sprites(data, past_graphics=True):
        if len(sprite) >= 6 and sprite[0] == 0x08:
            version = sprite[1]
            continue
        if len(sprite) < 5 or sprite[0] != 0x04 or sprite[1] >= len(_GRF_VEHICLE_FEATURES):
            continue
        vtype, lang, count = _GRF_VEHICLE_FEATURES[sprite[1]], sprite[2], sprite[3]
        if lang & 0x80:
            continue   # texts for the GRF's own use, numbered apart from its vehicles
        if version >= 7:
            languages = [lang]
        elif lang & (1 << GRF_AMERICAN | 1 << GRF_ENGLISH):
            languages = [GRF_ENGLISH]   # the game takes either for English
        else:
            languages = [bit for bit in _GRF_OLD_LANGUAGES if lang >> bit & 1]
        first, pos = sprite[4], 5
        if first == 0xFF:               # an "extended byte": FF and the id in two bytes
            first, pos = int.from_bytes(sprite[5:7], "little"), 7
        for number in range(first, first + count):
            if pos >= len(sprite):
                break
            end = sprite.find(b"\0", pos)
            end = len(sprite) if end < 0 else end
            name = _grf_text(sprite[pos:end]).strip()
            pos = end + 1
            for found in languages:
                texts.setdefault((vtype, number), {})[found] = name

    names: dict[str, dict[int, str]] = {}
    for (vtype, number), by_language in texts.items():
        choice = by_language.get(language)
        if choice is None:
            choice = by_language.get(GRF_ANY_LANGUAGE)
        if choice is None:
            choice = next((text for found, text in by_language.items()
                           if found in (GRF_ENGLISH, GRF_AMERICAN)), None)
        if choice is None:
            choice = next(iter(by_language.values()))
        if choice:
            names.setdefault(vtype, {})[number] = choice
    return names


# ---------------------------------------------------------------------------
# Finding the NewGRF files a game uses
# ---------------------------------------------------------------------------

def _iter_grf_files(newgrf_dir: Path) -> Iterable[tuple[str, int, Callable[[], bytes]]]:
    """Yield ``(lower-case name, size, reader)`` for GRFs in a directory and its tars."""

    def member_reader(path: Path, member: str) -> Callable[[], bytes]:
        def read() -> bytes:
            try:
                with tarfile.open(path) as tar:
                    handle = tar.extractfile(member)
                    return handle.read() if handle is not None else b""
            except tarfile.TarError as exc:
                raise OSError(str(exc)) from exc
        return read

    for path in sorted(newgrf_dir.rglob("*")):
        if not path.is_file():
            continue
        lower = path.name.lower()
        try:
            if lower.endswith(".grf"):
                yield str(path.relative_to(newgrf_dir)).lower(), path.stat().st_size, path.read_bytes
            elif lower.endswith(".tar"):
                with tarfile.open(path) as tar:
                    members = [(m.name, m.size) for m in tar
                               if m.isfile() and m.name.lower().endswith(".grf")]
                for member, size in members:
                    yield f"{path.name}/{member}".lower(), size, member_reader(path, member)
        except (OSError, tarfile.TarError) as exc:
            log.debug("Cannot read %s: %s", path, exc)


#: How many bytes the properties of a road vehicle take (Action 00 feature 01:
#: RoadVehicleChangeInfo and CommonVehicleChangeInfo in newgrf/newgrf_act0*.cpp).
_ROAD_VEHICLE_PROP_SIZE = {
    0x00: 2, 0x02: 1, 0x03: 1, 0x04: 1, 0x05: 1, 0x06: 1, 0x07: 1, 0x08: 1, 0x09: 1, 0x0A: 4,
    0x0E: 1, 0x0F: 1, 0x10: 1, 0x11: 1, 0x12: 1, 0x13: 1, 0x14: 1, 0x15: 1, 0x16: 4, 0x17: 1,
    0x18: 1, 0x19: 1, 0x1A: 1, 0x1B: 1, 0x1C: 1, 0x1D: 2, 0x1E: 2, 0x1F: 4, 0x21: 1, 0x22: 2,
    0x23: 1, 0x26: 2, 0x27: 4, 0x28: 1, 0x29: 2,
}
_ROAD_VEHICLE_MISC_FLAGS = 0x1C
_ROAD_IS_TRAM = 1 << 0      # EngineMiscFlag::RoadIsTram


def parse_grf_trams(data: bytes) -> set[int]:
    """The road vehicles of a GRF that are trams, by the GRF's own id of the
    model. A savegame keeps a tram as a road vehicle and nothing else: that it
    runs on tram track is a flag of its model, which only the GRF has.

    As with the names, what a GRF sets only under some condition is read all
    the same, and the last value wins.
    """
    flags: dict[int, int] = {}
    for sprite in _grf_pseudo_sprites(data, past_graphics=True):
        if len(sprite) < 6 or sprite[0] != 0x00 or sprite[1] != 0x01:
            continue
        props, count, first, pos = sprite[2], sprite[3], sprite[4], 5
        if first == 0xFF:               # an "extended byte": FF and the id in two bytes
            first, pos = int.from_bytes(sprite[5:7], "little"), 7
        try:
            for _ in range(props):
                prop = sprite[pos]
                pos += 1
                for number in range(first, first + count):
                    if prop == 0x20:                # place in the purchase list: an extended byte
                        pos += 3 if sprite[pos] == 0xFF else 1
                    elif prop in (0x24, 0x25):      # lists of cargoes it can or cannot be refitted to
                        pos += 1 + sprite[pos]
                    elif prop == 0x2A:              # badges
                        pos += 2 + 2 * int.from_bytes(sprite[pos:pos + 2], "little")
                    else:
                        size = _ROAD_VEHICLE_PROP_SIZE[prop]
                        if len(sprite) < pos + size:
                            raise IndexError(prop)
                        if prop == _ROAD_VEHICLE_MISC_FLAGS:
                            flags[number] = sprite[pos]
                        pos += size
        except (IndexError, KeyError):
            continue   # a property from the future, of unknown size: the rest of this sprite is lost
    return {number for number, value in flags.items() if value & _ROAD_IS_TRAM}


class NewGrfCache:
    """Finds the NewGRF files a game uses and caches what was read from them."""

    #: GRFs larger than this are graphics sets, not town names.
    MAX_TOWN_NAME_GRF_SIZE = 4 * 1024 * 1024

    def __init__(self, newgrf_dir: Optional[str | os.PathLike]):
        self.newgrf_dir = Path(newgrf_dir) if newgrf_dir else None
        self._town_names: dict[int, Optional[GrfTownNames]] = {}
        self._houses: dict[int, Optional[GrfHouses]] = {}
        self._vehicle_names: dict[tuple[int, int], Optional[dict[str, dict[int, str]]]] = {}
        self._trams: dict[int, set[int]] = {}

    def town_names(self, grfid: int, filename: str = "") -> Optional[GrfTownNames]:
        if grfid not in self._town_names:
            found = self._find(grfid, filename, self.MAX_TOWN_NAME_GRF_SIZE)
            names = parse_grf_town_names(found[1]) if found else None
            if names is not None:
                log.info("Town names loaded from %s", found[0])
            else:
                log.warning(
                    "Town names come from NewGRF %08x, which was not found%s; "
                    "towns and stations are reported by number",
                    _swap32(grfid), self._where())
            self._town_names[grfid] = names
        return self._town_names[grfid]

    def houses(self, grfid: int, filename: str = "") -> Optional[GrfHouses]:
        if grfid not in self._houses:
            found = self._find(grfid, filename)
            houses = parse_grf_houses(found[1]) if found else None
            if houses is not None:
                log.info("%d house definitions loaded from %s", len(houses.houses), found[0])
            else:
                log.warning(
                    "Houses come from NewGRF %08x, which was not found%s; town population "
                    "and what town houses accept are not reported",
                    _swap32(grfid), self._where())
            self._houses[grfid] = houses
        return self._houses[grfid]

    def vehicle_names(self, grfid: int, filename: str = "",
                      language: int = GRF_ENGLISH) -> Optional[dict[str, dict[int, str]]]:
        """The names of a GRF's vehicle models in a language (see
        :func:`parse_grf_vehicle_names`), or ``None`` without the GRF. A
        vehicle set is tens of megabytes; only its names are kept."""
        key = (grfid, language)
        if key not in self._vehicle_names:
            found = self._find(grfid, filename)
            names = parse_grf_vehicle_names(found[1], language) if found else None
            if found and grfid not in self._trams:
                self._remember_trams(grfid, found)     # while the file is at hand
            if names is not None:
                log.info("%d vehicle model names loaded from %s",
                         sum(len(of_type) for of_type in names.values()), found[0])
            else:
                log.warning(
                    "Vehicle models come from NewGRF %08x, which was not found%s; "
                    "they are reported by number",
                    _swap32(grfid), self._where())
            self._vehicle_names[key] = names
        return self._vehicle_names[key]

    def trams(self, grfid: int, filename: str = "") -> set[int]:
        """The road vehicle models of a GRF that are trams (see
        :func:`parse_grf_trams`); none without the GRF, which
        :meth:`vehicle_names` has complained about by then."""
        if grfid not in self._trams:
            self._remember_trams(grfid, self._find(grfid, filename))
        return self._trams[grfid]

    def _remember_trams(self, grfid: int, found: Optional[tuple[str, bytes]]) -> None:
        self._trams[grfid] = parse_grf_trams(found[1]) if found else set()
        if self._trams[grfid]:
            log.info("%d tram models found in %s", len(self._trams[grfid]), found[0])

    def _where(self) -> str:
        return f" in {self.newgrf_dir}" if self.newgrf_dir else " (OTTD_NEWGRF_DIR is not set)"

    def _find(self, grfid: int, filename: str,
              max_size: Optional[int] = None) -> Optional[tuple[str, bytes]]:
        """The name and content of the GRF file with this id."""
        if self.newgrf_dir is None or not self.newgrf_dir.is_dir():
            return None
        wanted = filename.replace("\\", "/").lower()
        candidates = list(_iter_grf_files(self.newgrf_dir))
        # The file the savegame names first, everything else as a fallback.
        candidates.sort(key=lambda item: item[0] != wanted)
        for name, size, read in candidates:
            if max_size is not None and size > max_size:
                continue
            try:
                data = read()
            except OSError:
                continue
            if _grf_id(data) == grfid:
                return name, data
        return None


def _swap32(value: int) -> int:
    return int.from_bytes(value.to_bytes(4, "little"), "big")


# ---------------------------------------------------------------------------
# Game data model
# ---------------------------------------------------------------------------

VEHICLE_TYPES = {0: "train", 1: "road", 2: "ship", 3: "aircraft"}
#: What a road vehicle is reported as when its model runs on tram track. The
#: game itself has no such type: to it a tram is a road vehicle.
TRAM = "tram"
_VEHICLE_STRUCTS = {0: "train", 1: "roadveh", 2: "ship", 3: "aircraft"}
#: A vehicle's x_pos and y_pos count sixteenths of a tile (TILE_SIZE).
_TILE_SIZE = 16
_UNGROUPED = "Ungrouped"
#: The cargoes that make a road vehicle a bus in the game's statistics.
_PASSENGER_CARGO = ("Passengers", "Tourists")

_VS_STOPPED = 1 << 1
_VS_CRASHED = 1 << 7

_OT_GOTO_STATION = 1
_OT_GOTO_WAYPOINT = 6
_OT_IMPLICIT = 8

_DEFAULT_GROUP_MIN = 0xFFFD  # ALL_GROUP, DEFAULT_GROUP, INVALID_GROUP

_FACIL_AIRPORT = 1 << 3
_FACIL_WAYPOINT = 1 << 7
#: What a station consists of (StationFacility in station_type.h): bit -> tag word.
STATION_FACILITIES = ((1 << 0, "train"), (1 << 1, "lorry"), (1 << 2, "bus"),
                      (1 << 3, "airport"), (1 << 4, "dock"))
#: The order the words of a station's facilities are written in.
_FACILITY_ORDER = ("train", "lorry", "bus", TRAM, "airport", "dock")
_TILE_STATION = re.compile(b"[\x50-\x5f]")
#: StationType, in bits 3..6 of m6, of a road stop, and the facility it gives its station.
_ROAD_STOPS = {2: "lorry", 3: "bus"}
_NO_ROAD_TYPE = 63


def _road_stops(chunks) -> dict[int, dict[str, set[bool]]]:
    """Station -> "bus" or "lorry" -> whether its stops of that kind have road
    (``False``) and tram track (``True``), from the map. A tile of road has a
    type of road and a type of tram track, either of which can be missing."""
    types, m2, m4, m6, m8 = (chunks[name] for name in ("MAPT", "MAP2", "M3HI", "MAPE", "MAP8"))
    size = len(types)
    if not size or len(m2) != 2 * size or len(m8) != 2 * size or len(m4) != size or len(m6) != size:
        return {}
    out: dict[int, dict[str, set[bool]]] = {}
    for match in _TILE_STATION.finditer(types):
        tile = match.start()
        facility = _ROAD_STOPS.get(m6[tile] >> 3 & 0xF)
        if facility is None:
            continue
        has = out.setdefault(m2[2 * tile] << 8 | m2[2 * tile + 1], {}).setdefault(facility, set())
        if m4[tile] & 0x3F != _NO_ROAD_TYPE:
            has.add(False)
        if (m8[2 * tile] << 8 | m8[2 * tile + 1]) >> 6 & 0x3F != _NO_ROAD_TYPE:
            has.add(True)
    return out
_GES_RATING = 1 << 1  # cargo has been picked up here, so it has a rating

_MAX_COMPANIES = 15

#: The station number that stands for "any station": where cargo goes that the
#: game has not planned a way for (StationID::Invalid()).
_ANY_STATION = 0xFFFF
#: Game ticks in a day (Ticks::DAY_TICKS); a link's travel time is kept in ticks.
_DAY_TICKS = 74
#: How the game hands cargo out among destinations (DistributionType), by the
#: setting that says so for a class of cargo: 0 manual, 1 asymmetric, 2 symmetric.
DISTRIBUTION_SETTINGS = ("pax", "mail", "armoured", "default")

#: Days a vehicle must exist before OpenTTD itself judges its profit.
VEHICLE_PROFIT_MIN_AGE = 730

# Default station names: string id -> format (lang/english.txt, ids 0x6006+).
_STATION_NAMES = {
    0x6006: "{town}", 0x6007: "{town} North", 0x6008: "{town} South",
    0x6009: "{town} East", 0x600A: "{town} West", 0x600B: "{town} Central",
    0x600C: "{town} Transfer", 0x600D: "{town} Halt", 0x600E: "{town} Valley",
    0x600F: "{town} Heights", 0x6010: "{town} Woods", 0x6011: "{town} Lakeside",
    0x6012: "{town} Exchange", 0x6013: "{town} Airport", 0x6014: "{town} Oilfield",
    0x6015: "{town} Mines", 0x6016: "{town} Docks",
    0x6020: "{town} Annexe", 0x6021: "{town} Sidings", 0x6022: "{town} Branch",
    0x6023: "Upper {town}", 0x6024: "Lower {town}", 0x6025: "{town} Heliport",
    0x6026: "{town} Forest", 0x6027: "{town} Station #{index}",
}
# The same in Czech (lang/czech.txt).
_STATION_NAMES_CS = {
    0x6006: "{town}", 0x6007: "{town} sever", 0x6008: "{town} jih",
    0x6009: "{town} východ", 0x600A: "{town} západ", 0x600B: "{town} střed",
    0x600C: "{town} přestupní", 0x600D: "{town} zastávka", 0x600E: "{town} údolí",
    0x600F: "{town} výšina", 0x6010: "{town} polesí", 0x6011: "{town} jezero",
    0x6012: "{town} centrála", 0x6013: "Letiště {town}", 0x6014: "Ropná plošina {town}",
    0x6015: "{town} doly", 0x6016: "Přístav {town}",
    0x6020: "{town} přípojné", 0x6021: "{town} odstavné", 0x6022: "{town} odbočka",
    0x6023: "Horní {town}", 0x6024: "Dolní {town}", 0x6025: "Heliport {town}",
    0x6026: "{town} les", 0x6027: "{town} Stanice č. {index}",
}


@dataclass(frozen=True)
class Language:
    """How the names the game makes up itself are written: a station nobody
    renamed, "Train #5", an industry. Names a player typed, and the words that
    queries filter on (cargo, industry type, vehicle type), are not affected."""
    station_names: dict[int, str]
    station: str                 # a station without a town or a known name
    waypoint: str
    waypoint_no_town: str
    town: str                    # a town whose name generator is not available
    vehicles: dict[int, str]     # vehicle type -> name of an unnamed vehicle
    group: str
    no_orders: str
    industry: str
    #: English industry type -> the type as it is written in an industry's name.
    industry_types: dict[str, str] = field(default_factory=dict)
    #: Vehicle type -> the names of the models built into the game, by their number.
    models: dict[str, tuple[str, ...]] = field(default_factory=dict)
    model: str = "Model #{index}"   # a model of a vehicle NewGRF that could not be read
    #: The language a NewGRF's own names are asked for in.
    grf_language: int = GRF_ENGLISH

    def industry_name(self, town: str, type_name: str) -> str:
        return self.industry.format(town=town, type=self.industry_types.get(type_name, type_name)).strip()


LANGUAGES = {
    "en": Language(
        station_names=_STATION_NAMES, station="Station #{index}",
        waypoint="{town} Waypoint #{index}", waypoint_no_town="Waypoint #{index}", town="Town #{index}",
        vehicles={0: "Train #{unit}", 1: "Road Vehicle #{unit}", 2: "Ship #{unit}", 3: "Aircraft #{unit}"},
        group="Group {number}", no_orders="No orders", industry="{town} {type}",
        models=engines.NAMES["en"]),
    "cs": Language(
        station_names=_STATION_NAMES_CS, station="Stanice č. {index}",
        waypoint="Směrování {town} č. {index}", waypoint_no_town="Směrování č. {index}", town="Město č. {index}",
        vehicles={0: "Vlak #{unit}", 1: "Silniční vozidlo #{unit}", 2: "Loď #{unit}", 3: "Letadlo #{unit}"},
        group="Skupina {number}", no_orders="Bez příkazů", industry="{type} {town}",
        models=engines.NAMES["cs"], grf_language=GRF_CZECH,
        industry_types={
            "Coal Mine": "Uhelný důl", "Power Station": "Elektrárna", "Sawmill": "Pila", "Forest": "Les",
            "Oil Refinery": "Rafinerie", "Oil Rig": "Ropná plošina", "Factory": "Továrna",
            "Printing Works": "Tiskárna", "Steel Mill": "Ocelárna", "Farm": "Farma",
            "Copper Ore Mine": "Důl na měděnou rudu", "Oil Wells": "Ropný vrt", "Bank": "Banka",
            "Food Processing Plant": "Potravinářský závod", "Paper Mill": "Papírna",
            "Gold Mine": "Zlatý důl", "Diamond Mine": "Diamantový důl",
            "Iron Ore Mine": "Důl na železnou rudu", "Fruit Plantation": "Ovocný sad",
            "Rubber Plantation": "Kaučuková plantáž", "Water Supply": "Zdroj vody",
            "Water Tower": "Vodojem", "Lumber Mill": "Pila", "Candyfloss Forest": "Les cukrové vaty",
            "Sweet Factory": "Továrna na sladkosti", "Battery Farm": "Farma na baterie",
            "Cola Wells": "Kolové studny", "Toy Shop": "Hračkářství", "Toy Factory": "Továrna na hračky",
            "Plastic Fountains": "Plastové fontány", "Fizzy Drink Factory": "Sodovkárna",
            "Bubble Generator": "Generátor bublin", "Toffee Quarry": "Karamelolom",
            "Sugar Mine": "Cukerný důl",
        }),
}

# Default cargo ids per climate (table/cargo_const.h).
_CARGO_NAMES = {
    0: ["Passengers", "Coal", "Mail", "Oil", "Livestock", "Goods", "Grain",
        "Wood", "Iron Ore", "Steel", "Valuables"],
    1: ["Passengers", "Coal", "Mail", "Oil", "Livestock", "Goods", "Wheat",
        "Wood", "Paper", "Gold", "Food"],
    2: ["Passengers", "Rubber", "Mail", "Oil", "Fruit", "Goods", "Maize",
        "Wood", "Copper Ore", "Water", "Diamonds"],
    3: ["Passengers", "Sugar", "Mail", "Toys", "Batteries", "Sweets", "Toffee",
        "Cola", "Candyfloss", "Bubbles", "Plastic", "Fizzy Drinks"],
}

# The same cargoes by label, which is how NewGRF houses refer to them.
_CARGO_LABELS = {
    0: ["PASS", "COAL", "MAIL", "OIL_", "LVST", "GOOD", "GRAI", "WOOD", "IORE", "STEL", "VALU"],
    1: ["PASS", "COAL", "MAIL", "OIL_", "LVST", "GOOD", "WHEA", "WOOD", "PAPR", "GOLD", "FOOD"],
    2: ["PASS", "RUBR", "MAIL", "OIL_", "FRUT", "GOOD", "MAIZ", "WOOD", "CORE", "WATR", "DIAM"],
    3: ["PASS", "SUGR", "MAIL", "TOYS", "BATT", "SWET", "TOFF", "COLA", "CTCD", "BUBL", "PLST", "FZDR"],
}
# "Bit numbers" of the default cargoes, the fallback for a GRF without a cargo table.
_CARGO_BITS = {
    "PASS": 0, "COAL": 1, "MAIL": 2, "OIL_": 3, "LVST": 4, "GOOD": 5, "GRAI": 6, "WHEA": 6,
    "MAIZ": 6, "WOOD": 7, "IORE": 8, "STEL": 9, "VALU": 10, "GOLD": 10, "DIAM": 10, "PAPR": 11,
    "FOOD": 12, "FRUT": 13, "CORE": 14, "WATR": 15, "RUBR": 16, "SUGR": 17, "TOYS": 18,
    "BATT": 19, "SWET": 20, "TOFF": 21, "COLA": 22, "CTCD": 23, "BUBL": 24, "PLST": 25, "FZDR": 26,
}
_LANDSCAPE_TOYLAND = 3
_INVALID_CARGO = 0xFF

_TILE_HOUSE = re.compile(rb"[\x30-\x3f]")   # tile type 3 in the high nibble (tile_type.h)
_HOUSE_COMPLETED = 0x80                      # m3 bit 7 (town_map.h)
#: First savegame version with the house id in m8 instead of m4 and m3.
_HOUSE_ID_IN_M8 = 348

#: Catchment radius of a bus or lorry stop, the smallest a station can have.
HOUSE_CATCHMENT_RADIUS = 3
#: A station accepts a cargo once the tiles it covers add up to this many eighths.
ACCEPTANCE_THRESHOLD = 8
HOUSES = "Houses"

# Default industry types (table/build_industry.h); the same ids in every climate.
_INDUSTRY_NAMES = [
    "Coal Mine", "Power Station", "Sawmill", "Forest", "Oil Refinery", "Oil Rig",
    "Factory", "Printing Works", "Steel Mill", "Farm", "Copper Ore Mine", "Oil Wells",
    "Bank", "Food Processing Plant", "Paper Mill", "Gold Mine", "Bank", "Diamond Mine",
    "Iron Ore Mine", "Fruit Plantation", "Rubber Plantation", "Water Supply",
    "Water Tower", "Factory", "Farm", "Lumber Mill", "Candyfloss Forest",
    "Sweet Factory", "Battery Farm", "Cola Wells", "Toy Shop", "Toy Factory",
    "Plastic Fountains", "Fizzy Drink Factory", "Bubble Generator", "Toffee Quarry",
    "Sugar Mine",
]

# Production history (misc/history_type.hpp): record 0 is the running month,
# record 1 the last finished month, records 1 to 12 the last twelve months.
_LAST_MONTH = 1
_LAST_YEAR = slice(1, 13)

#: ExpensesType order of Company::yearly_expenses (economy_type.h).
EXPENSE_CATEGORIES = [
    "construction", "new_vehicles", "train_running", "road_running",
    "aircraft_running", "ship_running", "property", "train_revenue",
    "road_revenue", "aircraft_revenue", "ship_revenue", "loan_interest", "other",
]


@dataclass
class Vehicle:
    company: int
    type: str            # train, road, tram, ship, aircraft
    cargo: str           # what most of its capacity carries
    name: str
    unit: int
    group: str
    line: str
    route: str
    profit_this_year: int
    profit_last_year: int
    value: int
    age_days: int
    max_age_days: int
    reliability: int     # percent
    breakdowns: int
    capacity: int
    load: int
    stopped: bool
    crashed: bool
    build_year: int
    order_list: int = 0
    broken_down: bool = False
    #: Where it is, in tiles from the top corner of the map.
    position: Optional[tuple[float, float]] = None
    #: Its model, for a train that of the engine in front: the number the game
    #: keeps it under and its name. Both are missing in a savegame without models.
    engine: Optional[int] = None
    model: str = ""
    #: How much of each cargo it can carry: a train with a mail van, an
    #: aircraft with passengers and mail. ``capacity`` is their sum.
    capacities: dict[str, int] = field(default_factory=dict)


@dataclass
class Engine:
    """A vehicle model, as the game keeps it for all companies alike."""
    index: int
    type: str            # train, road, tram, ship, aircraft
    name: str
    reliability: int     # percent, what a vehicle built now starts with
    reliability_max: int
    intro_year: int
    #: 0 while it is new and its reliability rises, 1 at its best, 2 once it
    #: falls again (CalcEngineReliability in engine.cpp).
    phase: int
    #: One bit per company that can buy it.
    companies: int = 0


@dataclass(frozen=True)
class Leg:
    """One straight piece of the way a line goes: from a stop to the next one."""
    origin: str
    destination: str
    #: Where both are, in tiles from the top corner of the map.
    start: tuple[float, float]
    end: tuple[float, float]
    #: The corners of the way between them: along the rails or the roads where
    #: one was found, otherwise only the two ends.
    path: tuple[tuple[float, float], ...] = ()


@dataclass
class Line:
    company: int
    type: str            # train, road, ship, aircraft
    name: str
    stations: int = 0
    vehicles: list[Vehicle] = field(default_factory=list)
    #: The way its vehicles go, each pair of stops once; empty without a map.
    legs: list[Leg] = field(default_factory=list)
    #: From which station to which its vehicles carry cargo: every stop with
    #: the one that follows it in the orders, each such pair once. Unlike a
    #: leg, a hop has a direction and skips the waypoints on the way.
    hops: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class StationCargo:
    cargo: str
    waiting: int
    rating: int               # percent
    days_since_pickup: int
    #: The part of ``waiting`` that goes to "any station": the game has planned
    #: no way for it, so the next vehicle of any line takes it. With manual
    #: distribution that is all of it.
    unrouted: int = 0
    #: The part of ``waiting`` that came here from another station and changes
    #: vehicles; ``None`` for a savegame that does not say where cargo came from.
    transfer: Optional[int] = None
    #: What arrives at the station to be carried away, in a month, as the game's
    #: link graph counts it; ``None`` while the station is in no link graph.
    supply: Optional[int] = None


@dataclass
class Station:
    company: int
    name: str
    #: The parts the station has, of "train", "lorry", "bus", "tram", "airport"
    #: and "dock". A road stop on tram track alone is "tram" and nothing else,
    #: whatever stops there: the game itself calls it a bus or a lorry stop.
    facilities: tuple[str, ...] = ()
    town: str = ""
    position: Optional[tuple[float, float]] = None
    cargo: list[StationCargo] = field(default_factory=list)


@dataclass
class Link:
    """A link of the game's cargo distribution: one cargo from a station to
    the next one its vehicles stop at. The numbers are the ones the game's
    link graph overlay shows, per month."""
    company: int
    cargo: str
    origin: str
    destination: str
    #: What the vehicles that travelled the link could have carried.
    capacity: int = 0
    #: What they did carry.
    usage: int = 0
    #: What the game plans to send over it.
    planned: int = 0
    #: What waits at the origin for exactly this link.
    waiting: int = 0
    #: How long the vehicles take, in days.
    travel_days: int = 0
    #: Whether the game has the link. Cargo can wait for one that is gone.
    linked: bool = True
    start: Optional[tuple[float, float]] = None
    end: Optional[tuple[float, float]] = None


@dataclass
class CompanyFinances:
    company: int
    name: str
    #: category -> (this year, last year); costs positive, revenue negative.
    expenses: dict[str, tuple[int, int]] = field(default_factory=dict)
    #: cargo -> units delivered in the last finished quarter.
    delivered: dict[str, int] = field(default_factory=dict)


@dataclass
class Production:
    """Cargo produced by a town or an industry, and how much of it was taken away."""
    cargo: str
    produced_last_month: int
    transported_last_month: int
    produced_year: int
    transported_year: int


@dataclass
class Acceptance:
    """Something in a town that takes a cargo: its houses, or its industries of one type."""
    cargo: str
    #: ``HOUSES`` or the industry type.
    acceptor: str
    #: Eighths of a tile. For houses, what a bus or lorry stop on the best
    #: spot of the town covers; ``ACCEPTANCE_THRESHOLD`` or more means it
    #: accepts the cargo. An industry always accepts and counts as that.
    acceptance: int
    #: House tiles, or industries, that accept the cargo.
    count: int
    delivered_last_month: int = 0
    delivered_year: int = 0


@dataclass
class Town:
    index: int
    name: str
    is_city: bool
    cargo: list[Production] = field(default_factory=list)
    #: company -> local authority rating, -1000 to 1000, where one exists.
    ratings: dict[int, int] = field(default_factory=dict)
    population: int = 0
    houses: int = 0
    accepts: list[Acceptance] = field(default_factory=list)
    position: Optional[tuple[float, float]] = None


@dataclass
class Industry:
    index: int
    name: str
    type: str
    cargo: list[Production] = field(default_factory=list)
    position: Optional[tuple[float, float]] = None
    #: The town it belongs to, the one in its name.
    town: str = ""


@dataclass
class Subsidy:
    """An offer to pay more for carrying a cargo from one place to another, or
    the award of it to the company that did so first."""
    cargo: str
    origin: str
    origin_kind: str          # town or industry
    destination: str
    destination_kind: str
    #: Until the offer lapses, or for an awarded one until it ends.
    months_left: int
    #: The company it was awarded to; ``None`` while it is only offered.
    company: Optional[int] = None
    #: The town at each end: the place itself, or the town an industry belongs to.
    origin_town: str = ""
    destination_town: str = ""
    #: How many times the usual payment a delivery under it earns.
    multiplier: Optional[float] = None
    #: Tiles from one place to the other, east-west plus north-south as the game measures it.
    distance: Optional[int] = None
    start: Optional[tuple[float, float]] = None
    end: Optional[tuple[float, float]] = None


@dataclass
class Infrastructure:
    """One line of a company's infrastructure window."""
    company: int
    kind: str                 # rail, road, tram, signals, canals, stations, airports
    #: The rail or road type; for the other kinds the kind again.
    type: str
    pieces: int
    #: Pounds a month; 0 while the game does not charge for infrastructure,
    #: ``None`` where the price of this type is not known.
    monthly_cost: Optional[int] = 0


@dataclass
class TramShare:
    """What of a company's road vehicles and road stops is for trams. The
    game's own statistics, which the admin port reports, know no trams: a tram
    with passengers is a bus there and any other a lorry, and their stops
    alike. This is what to take off those numbers."""
    buses: int = 0             # trams the game counts as buses
    lorries: int = 0           # trams the game counts as lorries
    bus_stops: int = 0         # stations whose bus stops are all on tram track alone
    lorry_stations: int = 0    # the same of lorry stops
    stations: int = 0          # stations with a stop on tram track


@dataclass
class Snapshot:
    #: Savegame version; for JGR's Patch Pack that of the OpenTTD it is built on.
    version: int
    #: Written by JGR's Patch Pack.
    jgrpp: bool = False
    game_days: int = 0
    paused: bool = False
    file_size: int = 0
    parse_ms: int = 0
    towns: list[Town] = field(default_factory=list)
    industries: list[Industry] = field(default_factory=list)
    vehicles: list[Vehicle] = field(default_factory=list)
    lines: list[Line] = field(default_factory=list)
    stations: list[Station] = field(default_factory=list)
    finances: list[CompanyFinances] = field(default_factory=list)
    #: The vehicle models of the game by their number; empty for a savegame without them.
    engines: dict[int, Engine] = field(default_factory=dict)
    subsidies: list[Subsidy] = field(default_factory=list)
    infrastructure: list[Infrastructure] = field(default_factory=list)
    #: Company -> what of its road vehicles and stops is for trams.
    trams: dict[int, TramShare] = field(default_factory=dict)
    #: The links of the cargo distribution, and the waiting cargo that has a
    #: next station; empty for a game that hands all cargo out manually.
    links: list[Link] = field(default_factory=list)
    #: How cargo is handed out, by ``DISTRIBUTION_SETTINGS``: 0 manual,
    #: 1 asymmetric, 2 symmetric. Empty for a savegame without the settings.
    distribution: dict[str, int] = field(default_factory=dict)
    towns_named: bool = True
    #: House tiles on the map, and whether all of them are of a known kind.
    houses: int = 0
    houses_known: bool = True
    #: Where a tile is on the dashboards' map, and what every tile shows
    #: (see :mod:`worldmap`); empty for a savegame without a usable map.
    projection: Optional[worldmap.Projection] = None
    terrain: bytes = b""


_WANTED_CHUNKS = ("DATE", "PATS", "NGRF", "IIDS", "HIDS", "MAPS", "CITY", "INDY", "STNN",
                  "CAPA", "VEHS", "ORDL", "GRPS", "PLYR", "SUBS", "ENGN", "EIDS", "ECMY",
                  "RAIL", "ROTT", "LGRP")
# Tile type, height and the eight bytes of a tile, m1 to m8 (MAPO is m1, M3LO
# m3, M3HI m4, MAPE m6). Houses, the picture of the map, the routes and the
# infrastructure each read some of them.
_MAP_CHUNKS = ("MAPT", "MAPH", "MAPO", "MAP2", "M3LO", "M3HI", "MAP5", "MAPE", "MAP7", "MAP8")
# JGR's Patch Pack: its list of features, and the map in one piece.
_JGRPP_CHUNKS = ("SLXI", "WMAP")


def parse_snapshot(path: str | os.PathLike,
                   newgrfs: Optional[NewGrfCache] = None,
                   language: str = "en") -> Snapshot:
    """Read a savegame and extract vehicles, lines, stations, towns, finances,
    subsidies and infrastructure. ``language`` is the language the game's own
    names are written in."""
    lang = LANGUAGES[language]
    version, data = read_savegame(path)
    jgrpp = bool(version & JGRPP_VERSION)
    chunks = read_chunks(data, _WANTED_CHUNKS, _MAP_CHUNKS + (_JGRPP_CHUNKS if jgrpp else ()))
    del data
    if jgrpp:
        version = _jgrpp_chunks(chunks)
    snap = Snapshot(version=version, jgrpp=jgrpp)
    newgrfs = newgrfs or NewGrfCache(None)

    for row in chunks["DATE"].values():
        snap.game_days = row.get("date", 0)
        snap.paused = bool(row.get("pause_mode", 0))

    size_x = size_y = 0
    for row in chunks["MAPS"].values():
        size_x, size_y = row.get("dim_x", 0), row.get("dim_y", 0)
    if size_x and size_y:
        snap.projection = worldmap.Projection(size_x, size_y)
        snap.terrain = worldmap.classify(size_x, size_y, chunks["MAPT"], chunks["MAPH"],
                                         chunks["MAP5"]) or b""

    cargo_names = _cargo_names(chunks)
    towns = _town_names(chunks, newgrfs, snap, lang)
    stations = _station_names(chunks, towns, lang)
    packets = {i: row.get("count", 0) for i, row in chunks["CAPA"].items()}
    # The station a packet of cargo was first loaded at, where the savegame says.
    first_stations = {i: row["source"] for i, row in chunks["CAPA"].items() if "source" in row}
    places = _station_places(chunks, size_x)

    _read_towns(chunks, towns, cargo_names, snap, size_x)
    _read_houses(chunks, newgrfs, snap)
    _read_industries(chunks, towns, cargo_names, snap, lang, size_x)
    _read_stations(chunks, stations, towns, packets, cargo_names, snap, size_x, first_stations)
    _read_links(chunks, stations, packets, cargo_names, snap, places)
    network = routing.Network(size_x, size_y, chunks["MAPT"], chunks["MAPH"], chunks["MAP2"],
                              chunks["M3LO"], chunks["MAP5"], chunks["MAPE"])
    _read_engines(chunks, snap, lang, newgrfs)
    _read_vehicles(chunks, stations, packets, cargo_names, snap, lang, places, network)
    _read_finances(chunks, cargo_names, snap)
    _read_subsidies(chunks, cargo_names, snap, size_x)
    _read_infrastructure(chunks, snap, size_x, size_y)
    return snap


def _tile_centre(tile: Optional[int], size_x: int, width: int = 1,
                 height: int = 1) -> Optional[tuple[float, float]]:
    """The middle of the ``width`` by ``height`` tiles that start at tile index ``tile``."""
    if tile is None or not size_x:
        return None
    y, x = divmod(tile, size_x)
    return x + width / 2, y + height / 2


def _landscape(chunks: dict) -> int:
    for row in chunks["PATS"].values():
        return row.get("game_creation.landscape", 0)
    return 0


def _history(slot: dict, key: str) -> tuple[int, int]:
    """``(last month, last twelve months)`` of one counter of a cargo slot."""
    history = slot.get("history", ())
    if len(history) <= _LAST_MONTH:
        return 0, 0
    return history[_LAST_MONTH].get(key, 0), sum(h.get(key, 0) for h in history[_LAST_YEAR])


def _cargo_names(chunks: dict) -> Callable[[int], str]:
    landscape = _landscape(chunks)
    # An industry set redefines the cargo table; default names would be wrong.
    names = [] if chunks["IIDS"] else _CARGO_NAMES.get(landscape, [])

    def lookup(cargo: int) -> str:
        return names[cargo] if cargo < len(names) else f"Cargo {cargo}"
    return lookup


def _town_names(chunks: dict, cache: NewGrfCache, snap: Snapshot,
                lang: Language = LANGUAGES["en"]) -> dict[int, str]:
    grf_files = {row.get("ident.grfid"): row.get("filename", "")
                 for row in chunks["NGRF"].values()}
    towns = {}
    for index, row in chunks["CITY"].items():
        name = row.get("name", "")
        grfid = row.get("townnamegrfid", 0)
        if not name and grfid:
            generator = cache.town_names(grfid, grf_files.get(grfid, ""))
            if generator is not None:
                name = generator.generate(row.get("townnametype", 0),
                                          row.get("townnameparts", 0))
        if not name:
            # Built-in generators are large tables inside OpenTTD itself.
            name = lang.town.format(index=index)
            snap.towns_named = False
        towns[index] = name
    return towns


def _production(slots, cargo_name) -> list[Production]:
    """Read the ``supplied`` / ``produced`` cargo slots of a town or industry."""
    out = []
    for slot in slots:
        history = slot.get("history", ())
        if len(history) <= _LAST_MONTH:
            continue
        year = history[_LAST_YEAR]
        produced_year = sum(h.get("production", 0) for h in year)
        if not produced_year:
            continue
        out.append(Production(
            cargo=cargo_name(slot.get("cargo", 0)),
            produced_last_month=history[_LAST_MONTH].get("production", 0),
            transported_last_month=history[_LAST_MONTH].get("transported", 0),
            produced_year=produced_year,
            transported_year=sum(h.get("transported", 0) for h in year),
        ))
    return out


def _read_towns(chunks, names, cargo_name, snap: Snapshot, size_x: int = 0) -> None:
    for index, row in chunks["CITY"].items():
        town = Town(index=index, name=names[index], is_city=bool(row.get("larger_town", 0)),
                    cargo=_production(row.get("supplied", ()), cargo_name),
                    position=_tile_centre(row.get("xy"), size_x))
        rated = row.get("have_ratings", 0)
        for company, rating in enumerate(row.get("ratings", ())[:_MAX_COMPANIES]):
            if rated >> company & 1:
                town.ratings[company] = rating
        snap.towns.append(town)


def _house_cargo_names(chunks: dict) -> Callable[[object], Optional[str]]:
    """Turn the cargo of a :class:`HouseSpec` slot into the name the game's
    cargo of that kind is reported under, or ``None`` if it has no such cargo."""
    landscape = _landscape(chunks)
    toyland = landscape == _LANDSCAPE_TOYLAND
    placeholders = {_GOODS_OR_SWEETS: "SWET" if toyland else "GOOD",
                    _FOOD_OR_FIZZY: "FZDR" if toyland else "FOOD"}
    labels = _CARGO_LABELS.get(landscape, [])
    names = _CARGO_NAMES.get(landscape, [])
    by_label = dict(zip(labels, names))
    by_bit = {_CARGO_BITS[label]: name for label, name in by_label.items()}
    custom = bool(chunks["IIDS"])   # an industry NewGRF brings its own cargo table

    def lookup(cargo) -> Optional[str]:
        if isinstance(cargo, tuple):
            kind, number = cargo
            if custom:
                return None
            if kind == "bit":
                return by_bit.get(number)
            return names[number] if number < len(names) else None
        label = placeholders.get(cargo, cargo)
        if label is None:
            return None
        # With a custom cargo table the label is all there is to go by.
        return label if custom else by_label.get(label)
    return lookup


def _house_specs(chunks: dict, cache: NewGrfCache,
                 snap: Snapshot) -> Callable[[int], Optional[HouseSpec]]:
    """Map the house id of a tile to its spec."""
    grf_files = {row.get("ident.grfid"): row.get("filename", "")
                 for row in chunks["NGRF"].values()}
    mapping = chunks["HIDS"]   # house id -> the GRF and its own id for that house
    overrides: dict[int, HouseSpec] = {}
    for grfid in sorted({row.get("grfid", 0) for row in mapping.values()} & set(grf_files)):
        grf = cache.houses(grfid, grf_files[grfid])
        if grf is not None:
            for original, local in grf.overrides.items():
                if local in grf.houses:
                    overrides[original] = grf.houses[local]

    def lookup(house_id: int) -> Optional[HouseSpec]:
        if house_id < NEW_HOUSE_OFFSET:
            return overrides.get(house_id, ORIGINAL_HOUSES[house_id])
        row = mapping.get(house_id)
        if row is None:
            return None
        grfid = row.get("grfid", 0)
        grf = cache.houses(grfid, grf_files[grfid]) if grfid in grf_files else None
        return grf.houses.get(row.get("entity_id", -1)) if grf is not None else None
    return lookup


def _best_spot(tiles: dict[int, int], size_x: int, radius: int) -> int:
    """The largest sum a square of ``2 * radius + 1`` tiles a side can cover."""
    reach = range(-radius, radius + 1)
    rows: dict[tuple[int, int], int] = {}
    for tile, amount in tiles.items():
        y, x = divmod(tile, size_x)
        for dx in reach:
            key = (y, x + dx)
            rows[key] = rows.get(key, 0) + amount
    squares: dict[tuple[int, int], int] = {}
    for (y, x), amount in rows.items():
        for dy in reach:
            key = (y + dy, x)
            squares[key] = squares.get(key, 0) + amount
    return max(squares.values(), default=0)


def _read_houses(chunks, cache: NewGrfCache, snap: Snapshot) -> None:
    """Walk the house tiles of the map: population and cargo acceptance per town."""
    size_x = size_y = 0
    for row in chunks["MAPS"].values():
        size_x, size_y = row.get("dim_x", 0), row.get("dim_y", 0)
    size = size_x * size_y
    types, m2, m3 = chunks["MAPT"], chunks["MAP2"], chunks["M3LO"]
    in_m8 = snap.version >= _HOUSE_ID_IN_M8
    ids = chunks["MAP8"] if in_m8 else chunks["M3HI"]
    if (not size or len(types) != size or len(m2) != 2 * size or len(m3) != size
            or len(ids) != (2 * size if in_m8 else size)):
        log.debug("No usable map in this savegame; town population and acceptance are skipped")
        return

    towns = {town.index: town for town in snap.towns}
    spec_of = _house_specs(chunks, cache, snap)
    cargo_name = _house_cargo_names(chunks)
    resolved: dict[int, Optional[tuple[int, list]]] = {}
    accepting: dict[int, dict[str, dict[int, int]]] = {}

    for match in _TILE_HOUSE.finditer(types):
        tile = match.start()
        town = towns.get(m2[2 * tile] << 8 | m2[2 * tile + 1])
        if town is None:
            continue
        if in_m8:
            house_id = (ids[2 * tile] << 8 | ids[2 * tile + 1]) & 0xFFF
        else:
            house_id = ids[tile] | (m3[tile] >> 6 & 1) << 8
        if house_id not in resolved:
            spec = spec_of(house_id)
            if spec is None:
                snap.houses_known = False
                resolved[house_id] = None
            else:
                named = [(cargo_name(cargo), amount) for cargo, amount in spec.accepts if amount]
                resolved[house_id] = (spec.population, [a for a in named if a[0] is not None])
        snap.houses += 1
        town.houses += 1
        entry = resolved[house_id]
        if entry is None:
            continue
        population, accepts = entry
        if m3[tile] & _HOUSE_COMPLETED:
            town.population += population
        for cargo, amount in accepts:
            tiles = accepting.setdefault(town.index, {}).setdefault(cargo, {})
            tiles[tile] = tiles.get(tile, 0) + amount

    if not snap.houses_known:
        # The house it stands in for would be a guess, and a wrong "accepts goods"
        # is worse than none. Industries are still reported.
        for town in snap.towns:
            town.population = 0
        return

    for index, row in chunks["CITY"].items():
        delivered = {}
        for slot in row.get("accepted", ()):
            delivered[cargo_name(("slot", slot.get("cargo", _INVALID_CARGO)))] = _history(slot, "accepted")
        town = towns[index]
        for cargo, tiles in sorted(accepting.get(index, {}).items()):
            last_month, year = delivered.get(cargo, (0, 0))
            town.accepts.append(Acceptance(
                cargo=cargo, acceptor=HOUSES,
                acceptance=_best_spot(tiles, size_x, HOUSE_CATCHMENT_RADIUS),
                count=len(tiles), delivered_last_month=last_month, delivered_year=year))


def _read_industries(chunks, towns, cargo_name, snap: Snapshot, lang: Language = LANGUAGES["en"],
                     size_x: int = 0) -> None:
    custom_types = bool(chunks["IIDS"])   # an industry NewGRF redefines the types
    by_index = {town.index: town for town in snap.towns}
    accepting: dict[tuple[int, str, str], Acceptance] = {}
    for index, row in chunks["INDY"].items():
        kind = row.get("type", 0xFF)
        if custom_types or kind >= len(_INDUSTRY_NAMES):
            type_name = f"Industry type {kind}"
        else:
            type_name = _INDUSTRY_NAMES[kind]
        town_index = row.get("town", 0) - 1
        town = towns.get(town_index, "")
        snap.industries.append(Industry(
            index=index,
            name=lang.industry_name(town, type_name),
            type=type_name,
            town=town,
            cargo=_production(row.get("produced", ()), cargo_name),
            position=_tile_centre(row.get("location.tile"), size_x,
                                  row.get("location.w", 1), row.get("location.h", 1)),
        ))
        for slot in row.get("accepted", ()):
            cargo = slot.get("cargo", _INVALID_CARGO)
            if cargo == _INVALID_CARGO:
                continue
            entry = accepting.setdefault((town_index, type_name, cargo_name(cargo)), Acceptance(
                cargo=cargo_name(cargo), acceptor=type_name,
                acceptance=ACCEPTANCE_THRESHOLD, count=0))
            last_month, year = _history(slot, "accepted")
            entry.count += 1
            entry.delivered_last_month += last_month
            entry.delivered_year += year
    for (town_index, _, _), entry in sorted(accepting.items()):
        if town_index in by_index:
            by_index[town_index].accepts.append(entry)


def _station_names(chunks: dict, towns: dict[int, str], lang: Language = LANGUAGES["en"]) -> dict[int, str]:
    names = {}
    for index, row in chunks["STNN"].items():
        base = _station_base(row)
        if base is None:
            continue
        name = base.get("name", "")
        if not name:
            town = towns.get(base.get("town", 0) - 1, "")
            fmt = lang.station_names.get(base.get("string_id", 0))
            if row.get("facilities", 0) & _FACIL_WAYPOINT:
                name = (lang.waypoint if town else lang.waypoint_no_town).format(town=town, index=index)
            elif fmt and town:
                name = fmt.format(town=town, index=index)
            else:
                name = lang.station.format(index=index)
        names[index] = name
    return names


def _station_base(row: dict) -> Optional[dict]:
    for kind in ("normal", "waypoint"):
        for entry in row.get(kind, ()):
            for base in entry.get("base", ()):
                return base
    return None


def _station_places(chunks: dict, size_x: int) -> dict[int, tuple[float, float]]:
    """Where every station and waypoint is, by its index."""
    places = {}
    for index, row in chunks["STNN"].items():
        base = _station_base(row)
        place = _tile_centre(base.get("xy"), size_x) if base else None
        if place is not None:
            places[index] = place
    return places


def _economy_date(chunks: dict) -> int:
    """The day the game's economy is at, which the link graphs count from."""
    for row in chunks["DATE"].values():
        return row.get("economy_date", row.get("date", 0))
    return 0


def _monthly(value: int, graph: dict, today: int) -> int:
    """What a link graph has added up since it was last compressed, as a
    month's worth (LinkGraph::Monthly)."""
    return value * 30 // max(today - graph.get("last_compression", today) + 1, 1)


def _read_stations(chunks, names, towns, packets, cargo_name, snap: Snapshot, size_x: int = 0,
                   first_stations: Optional[dict[int, int]] = None) -> None:
    graphs, today = chunks["LGRP"], _economy_date(chunks)
    road_stops = _road_stops(chunks)
    for index, row in chunks["STNN"].items():
        for normal in row.get("normal", ()):
            base = (normal.get("base") or [{}])[0]
            bits = row.get("facilities", 0)
            owner = base.get("owner", 0xFF)
            facilities = {word for bit, word in STATION_FACILITIES if bits & bit}
            share = snap.trams.setdefault(owner, TramShare()) if owner < _MAX_COMPANIES else TramShare()
            for facility, has in road_stops.get(index, {}).items():
                if True in has and facility in facilities:
                    if TRAM not in facilities:
                        facilities.add(TRAM)
                        share.stations += 1
                    if False not in has:        # nothing but tram track: no bus or lorry stops here
                        facilities.discard(facility)
                        if facility == "bus":
                            share.bus_stops += 1
                        else:
                            share.lorry_stations += 1
            station = Station(
                company=owner, name=names[index],
                facilities=tuple(word for word in _FACILITY_ORDER if word in facilities),
                town=towns.get(base.get("town", 0) - 1, ""),
                position=_tile_centre(base.get("xy"), size_x))
            for cargo_id, goods in enumerate(normal.get("goods", ())):
                waiting = goods.get("cargo.reserved_count", 0)
                unrouted = transfer = 0
                for bucket in goods.get("cargo", ()):
                    for ref in bucket.get("second", ()):
                        count = packets.get(ref - 1, 0)
                        waiting += count
                        if bucket.get("first", _ANY_STATION) == _ANY_STATION:
                            unrouted += count
                        if first_stations and first_stations.get(ref - 1, index) != index:
                            transfer += count
                if not goods.get("status", 0) & _GES_RATING and not waiting:
                    continue
                graph = graphs.get(goods.get("link_graph", -1))
                nodes = graph.get("nodes", ()) if graph else ()
                node = goods.get("node", -1)
                supply = None
                if 0 <= node < len(nodes) and nodes[node].get("station") == index:
                    supply = _monthly(nodes[node].get("supply", 0), graph, today)
                station.cargo.append(StationCargo(
                    cargo=cargo_name(cargo_id),
                    waiting=waiting,
                    rating=round(goods.get("rating", 0) * 100 / 255),
                    # Counted in station rating ticks of 2.5 days.
                    days_since_pickup=goods.get("time_since_pickup", 0) * 5 // 2,
                    unrouted=unrouted,
                    transfer=transfer if first_stations else None,
                    supply=supply,
                ))
            snap.stations.append(station)


def _read_links(chunks, names, packets, cargo_name, snap: Snapshot,
                places: Optional[dict[int, tuple[float, float]]] = None) -> None:
    """The links of the cargo distribution, as the game's link graph overlay
    shows them (LinkGraphOverlay::AddLinks), each with what waits for it."""
    for row in chunks["PATS"].values():
        snap.distribution = {kind: row[f"linkgraph.distribution_{kind}"] for kind in DISTRIBUTION_SETTINGS
                             if f"linkgraph.distribution_{kind}" in row}
    places = places or {}
    today = _economy_date(chunks)
    stations = {}
    for index, row in chunks["STNN"].items():
        for normal in row.get("normal", ()):
            stations[index] = normal

    def owner(index: int) -> int:
        return (stations[index].get("base") or [{}])[0].get("owner", 0xFF)

    links: dict[tuple[int, int, int], Link] = {}

    def link(cargo: int, origin: int, destination: int, linked: bool) -> Link:
        return links.setdefault((cargo, origin, destination), Link(
            company=owner(origin), cargo=cargo_name(cargo), origin=names[origin],
            destination=names[destination], linked=linked,
            start=places.get(origin), end=places.get(destination)))

    for graph_id, graph in chunks["LGRP"].items():
        cargo, nodes = graph.get("cargo", 0), graph.get("nodes", ())
        for number, node in enumerate(nodes):
            origin = node.get("station", _ANY_STATION)
            goods = stations.get(origin, {}).get("goods", ())
            # The station says which graph and node it is; anything else is left over.
            if cargo >= len(goods) or goods[cargo].get("link_graph") != graph_id \
                    or goods[cargo].get("node") != number:
                continue
            for edge in node.get("edges", ()):
                # Older savegames keep the edges as a matrix, which is not read.
                to = edge.get("dest_node", -1)
                capacity = edge.get("capacity", 0)
                if not 0 <= to < len(nodes) or to == number or not capacity:
                    continue
                destination = nodes[to].get("station", _ANY_STATION)
                if destination not in stations or destination not in names:
                    continue
                found = link(cargo, origin, destination, True)
                found.capacity = _monthly(capacity, graph, today)
                found.usage = _monthly(edge.get("usage", 0), graph, today)
                found.travel_days = edge.get("travel_time_sum", 0) // capacity // _DAY_TICKS

    for origin, normal in stations.items():
        if origin not in names:
            continue
        for cargo, goods in enumerate(normal.get("goods", ())):
            # What the game plans to send from here by way of each next station.
            for flow in goods.get("flow", ()):
                found = links.get((cargo, origin, flow.get("via", _ANY_STATION)))
                if found is not None:
                    found.planned += flow.get("share", 0)
            for bucket in goods.get("cargo", ()):
                destination = bucket.get("first", _ANY_STATION)
                count = sum(packets.get(ref - 1, 0) for ref in bucket.get("second", ()))
                if not count or destination == origin or destination not in stations \
                        or destination not in names:
                    continue
                link(cargo, origin, destination, False).waiting += count
    snap.links = list(links.values())


def _route_name(order_list: Optional[dict], stations: dict[int, str],
                lang: Language = LANGUAGES["en"]) -> tuple[str, int]:
    """Describe an order list by the stations it visits."""
    if not order_list:
        return lang.no_orders, 0
    orders = order_list.get("orders", ())
    stops = [o.get("dest", 0) for o in orders if o.get("type", 0) & 0xF == _OT_GOTO_STATION]
    if not stops:
        stops = [o.get("dest", 0) for o in orders if o.get("type", 0) & 0xF == _OT_IMPLICIT]
    unique = list(dict.fromkeys(stops))
    if not unique:
        return lang.no_orders, 0
    names = [stations.get(s, lang.station.format(index=s)) for s in unique]
    if len(names) > 3:
        names = [names[0], names[1], "…", names[-1]]
    return " → ".join(names), len(unique)


def _route_stops(order_list: Optional[dict]) -> list[int]:
    """The stations and waypoints an order list leads through, in its order.
    Waypoints and buoys are part of it, as they bend the way between two stations."""
    orders = (order_list or {}).get("orders", ())
    kinds = [(o.get("type", 0) & 0xF, o.get("dest", 0)) for o in orders]
    if not any(kind == _OT_GOTO_STATION for kind, _ in kinds):
        return [dest for kind, dest in kinds if kind == _OT_IMPLICIT]
    return [dest for kind, dest in kinds if kind in (_OT_GOTO_STATION, _OT_GOTO_WAYPOINT)]


def _add_hops(line: Line, order_list: Optional[dict], names: dict[int, str]) -> None:
    """Add to ``line`` from which station to which its vehicles carry cargo:
    each stop of the orders with the next one, the last with the first."""
    orders = (order_list or {}).get("orders", ())
    kinds = [(o.get("type", 0) & 0xF, o.get("dest", 0)) for o in orders]
    wanted = _OT_GOTO_STATION if any(kind == _OT_GOTO_STATION for kind, _ in kinds) else _OT_IMPLICIT
    stops = [dest for kind, dest in kinds if kind == wanted and dest in names]
    for origin, destination in zip(stops, stops[1:] + stops[:1]):
        hop = (names[origin], names[destination])
        if origin != destination and hop not in line.hops:
            line.hops.append(hop)


#: What the vehicles of a line travel on, where that can be followed on the
#: map. Ships and aircraft go straight from stop to stop.
_WAYS = {"train": routing.RAIL, "road": routing.ROAD, TRAM: routing.TRAM}
#: How far, in tiles, the line drawn for a leg may stray from its way to save corners.
_PATH_TOLERANCE = 0.2


def _add_legs(line: Line, seen: set, stops: list[int], names: dict[int, str],
              places: dict[int, tuple[float, float]],
              network: Optional[routing.Network] = None) -> None:
    """Add the legs between ``stops`` to ``line``. Orders repeat from the top,
    so the last stop leads back to the first; a pair of stops counts once,
    whichever way round and however many of the line's order lists have it."""
    stops = [s for s in stops if s in places]
    kind = _WAYS.get(line.type)
    for origin, destination in zip(stops, stops[1:] + stops[:1]):
        pair = frozenset((origin, destination))
        if origin == destination or pair in seen:
            continue
        seen.add(pair)
        way = network.path(kind, origin, destination) if network and kind else None
        path = routing.simplify(way, _PATH_TOLERANCE) if way else [places[origin], places[destination]]
        line.legs.append(Leg(names.get(origin, ""), names.get(destination, ""),
                             places[origin], places[destination], tuple(path)))


def _read_vehicles(chunks, stations, packets, cargo_name, snap: Snapshot,
                   lang: Language = LANGUAGES["en"],
                   places: Optional[dict[int, tuple[float, float]]] = None,
                   network: Optional[routing.Network] = None) -> None:
    rows = chunks["VEHS"]
    commons: dict[int, dict] = {}
    for index, row in rows.items():
        struct_name = _VEHICLE_STRUCTS.get(row.get("type"))
        if struct_name is None:
            continue
        for entry in row.get(struct_name, ()):
            for common in entry.get("common", ()):
                commons[index] = common

    groups = chunks["GRPS"]
    order_lists = chunks["ORDL"]
    by_list: dict[tuple, list[Vehicle]] = {}

    for index, row in rows.items():
        common = commons.get(index)
        if common is None or common.get("unitnumber", 0) == 0:
            continue  # wagons, articulated parts, aircraft shadows and rotors
        vtype = row["type"]
        owner = common.get("owner", 0xFF)

        # Value, capacity and load are spread over the whole consist.
        value = load = 0
        capacities: dict[int, int] = {}
        part, seen = index, set()
        while part in commons and part not in seen:
            seen.add(part)
            c = commons[part]
            value += c.get("value", 0)
            if c.get("cargo_cap", 0):
                cargo = c.get("cargo_type", 0)
                capacities[cargo] = capacities.get(cargo, 0) + c["cargo_cap"]
            load += sum(packets.get(ref - 1, 0) for ref in c.get("cargo.packets", ()))
            part = c.get("next", 0) - 1
        capacity = sum(capacities.values())
        cargo = cargo_name(max(capacities, key=capacities.get)) if capacities else "None"

        unit = common["unitnumber"]
        group_id = common.get("group_id", 0xFFFF)
        group = _UNGROUPED
        if group_id < _DEFAULT_GROUP_MIN and group_id in groups:
            g = groups[group_id]
            group = g.get("name") or lang.group.format(number=g.get("number", group_id + 1))

        order_ref = common.get("orders", 0)
        engine = snap.engines.get(common.get("engine_type", -1))
        # A tram is a road vehicle to the game; its model says what it runs on.
        kind = engine.type if engine is not None else VEHICLE_TYPES[vtype]
        if kind == TRAM and owner < _MAX_COMPANIES:
            # RoadVehicle::IsBus: the cargo of its first part is passengers.
            share = snap.trams.setdefault(owner, TramShare())
            if cargo_name(common.get("cargo_type", 0)) in _PASSENGER_CARGO:
                share.buses += 1
            else:
                share.lorries += 1
        vehicle = Vehicle(
            company=owner,
            type=kind,
            cargo=cargo,
            name=common.get("name") or lang.vehicles[vtype].format(unit=unit),
            unit=unit,
            group=group,
            line="",
            route="",
            profit_this_year=common.get("profit_this_year", 0) >> 8,
            profit_last_year=common.get("profit_last_year", 0) >> 8,
            value=value,
            age_days=max(common.get("age", 0), 0),
            max_age_days=common.get("max_age", 0),
            reliability=round(common.get("reliability", 0) * 100 / 65536),
            breakdowns=common.get("breakdowns_since_last_service", 0),
            capacity=capacity,
            load=load,
            stopped=bool(common.get("vehstatus", 0) & _VS_STOPPED),
            crashed=bool(common.get("vehstatus", 0) & _VS_CRASHED),
            build_year=common.get("build_year", 0),
            order_list=order_ref,
            broken_down=common.get("breakdown_ctr", 0) == 1,
            capacities={cargo_name(c): n for c, n in capacities.items()},
        )
        if "x_pos" in common and "y_pos" in common:
            vehicle.position = (common["x_pos"] / _TILE_SIZE, common["y_pos"] / _TILE_SIZE)
        if engine is not None:
            vehicle.engine, vehicle.model = engine.index, engine.name
        snap.vehicles.append(vehicle)
        by_list.setdefault((owner, kind, order_ref), []).append(vehicle)

    # A line is what the player made a group for; vehicles left ungrouped
    # form one line per route, so that shared and copied orders both count.
    lines: dict[tuple, Line] = {}
    drawn: dict[tuple, set] = {}
    for (owner, kind, order_ref), vehicles in by_list.items():
        order_list = order_lists.get(order_ref - 1)
        route, stops = _route_name(order_list, stations, lang)
        for v in vehicles:
            v.route = route
            v.line = route if v.group == _UNGROUPED else v.group
            key = (owner, kind, v.line)
            line = lines.get(key)
            if line is None:
                line = lines[key] = Line(owner, kind, v.line)
            line.stations = max(line.stations, stops)
            line.vehicles.append(v)
            _add_legs(line, drawn.setdefault(key, set()), _route_stops(order_list), stations,
                      places or {}, network)
            _add_hops(line, order_list, stations)
    snap.lines = list(lines.values())


def _read_finances(chunks, cargo_name, snap: Snapshot) -> None:
    n = len(EXPENSE_CATEGORIES)
    for index, row in chunks["PLYR"].items():
        expenses = row.get("yearly_expenses", ())
        finances = CompanyFinances(company=index, name=row.get("name", ""))
        # Three years, each with every category. JGR's Patch Pack has two more
        # behind those of OpenTTD, for sharing infrastructure; they are left out.
        per_year = len(expenses) // 3
        if per_year >= n:
            for i, category in enumerate(EXPENSE_CATEGORIES):
                finances.expenses[category] = (expenses[i], expenses[per_year + i])
        for quarter in row.get("old_economy", ())[:1]:
            for cargo, amount in enumerate(quarter.get("delivered_cargo", ())):
                if amount:
                    finances.delivered[cargo_name(cargo)] = amount
        snap.finances.append(finances)


_DAYS_PER_400_YEARS = 146097
#: The GRF id of a model no NewGRF has touched (INVALID_GRFID).
_NO_GRF = 0xFFFFFFFF


def _year(days: int) -> int:
    """The year of a game date, which counts days from 1 January of year 0."""
    cycles, days = divmod(days, _DAYS_PER_400_YEARS)
    # Python's calendar starts at year 1; year 400 has the days of year 0.
    return datetime.date.fromordinal(days - 365 + _DAYS_PER_400_YEARS).year - 400 + 400 * cycles


def _percent(reliability: int) -> int:
    """Reliability is kept as a fraction of 65536."""
    return round(reliability * 100 / 65536)


def _model_name(index: int, vtype: str, identity: dict, lang: Language, cache: NewGrfCache,
                grf_files: dict[int, str]) -> str:
    """What the game calls a model nobody renamed. ``identity`` says whose it
    is: the game's own, or a NewGRF's under that NewGRF's number for it."""
    built_in = lang.models.get(vtype, ())
    number = identity.get("internal_id", 0)
    grfid = identity.get("grfid", _NO_GRF)
    if grfid != _NO_GRF:
        names = cache.vehicle_names(grfid, grf_files.get(grfid, ""), lang.grf_language)
        if names is None:
            return lang.model.format(index=index)   # it may well have a name; it is not known
        name = names.get(vtype, {}).get(number)
        if name:
            return name
    # A model keeps the name the game has for its number until a NewGRF gives
    # it another, also when a NewGRF changed everything else about it.
    return built_in[number] if number < len(built_in) else lang.model.format(index=index)


def _read_engines(chunks, snap: Snapshot, lang: Language = LANGUAGES["en"],
                  cache: Optional[NewGrfCache] = None) -> None:
    """The vehicle models: ENGN has how each one ages, EIDS what it is."""
    cache = cache or NewGrfCache(None)
    grf_files = {row.get("ident.grfid"): row.get("filename", "") for row in chunks["NGRF"].values()}
    never_expire = any(row.get("vehicle.never_expire_vehicles", 0) for row in chunks["PATS"].values())
    for index, row in chunks["ENGN"].items():
        identity = chunks["EIDS"].get(index)
        vtype = VEHICLE_TYPES.get(identity.get("type")) if identity else None
        if vtype is None:
            continue
        name = row.get("name", "") or _model_name(index, vtype, identity, lang, cache, grf_files)
        grfid = identity.get("grfid", _NO_GRF)
        if (vtype == "road" and grfid != _NO_GRF
                and identity.get("internal_id", 0) in cache.trams(grfid, grf_files.get(grfid, ""))):
            vtype = TRAM
        age = row.get("age", 0)
        rising = row.get("duration_phase_1", 0)
        best = row.get("reliability_max", 0)
        if age < rising:
            phase = 0
        elif (age - rising < row.get("duration_phase_2", 0) or never_expire
              or row.get("reliability", 0) == best):   # a wagon, or a model that never ages
            phase = 1
        else:
            phase = 2
        snap.engines[index] = Engine(
            index=index, type=vtype, name=name,
            reliability=_percent(row.get("reliability", 0)), reliability_max=_percent(best),
            intro_year=_year(row.get("intro_date", 0)), phase=phase,
            companies=row.get("company_avail", 0))


#: SourceType of the two ends of a subsidy (source_type.h).
_SUBSIDY_PLACES = {0: "industry", 1: "town"}
#: The subsidy multiplier setting: what a delivery under a subsidy pays, times the usual.
_SUBSIDY_MULTIPLIERS = (1.5, 2.0, 3.0, 4.0)


def _read_subsidies(chunks, cargo_name, snap: Snapshot, size_x: int = 0) -> None:
    places = {"town": ({t.index: t for t in snap.towns}, chunks["CITY"], "xy"),
              "industry": ({i.index: i for i in snap.industries}, chunks["INDY"], "location.tile")}
    setting = next(iter(chunks["PATS"].values()), {}).get("difficulty.subsidy_multiplier")
    multiplier = (_SUBSIDY_MULTIPLIERS[setting]
                  if setting is not None and 0 <= setting < len(_SUBSIDY_MULTIPLIERS) else None)
    for row in chunks["SUBS"].values():
        ends = []
        for end in ("src", "dst"):
            kind = _SUBSIDY_PLACES.get(row.get(end + "_type"))
            known, rows, tile = places.get(kind, ({}, {}, ""))
            place = known.get(row.get(end, -1))
            if place is not None:
                ends.append((kind, place, rows[place.index].get(tile)))
        if len(ends) != 2:
            continue   # an end that is not on the map any more
        (origin_kind, origin, origin_tile), (destination_kind, destination, destination_tile) = ends
        subsidy = Subsidy(
            cargo=cargo_name(row.get("cargo_type", 0)),
            origin=origin.name, origin_kind=origin_kind,
            destination=destination.name, destination_kind=destination_kind,
            months_left=row.get("remaining", 0),
            origin_town=origin.name if origin_kind == "town" else origin.town,
            destination_town=destination.name if destination_kind == "town" else destination.town,
            multiplier=multiplier,
            start=origin.position, end=destination.position)
        if row.get("awarded", 0xFF) < _MAX_COMPANIES:
            subsidy.company = row["awarded"]
        if size_x and origin_tile is not None and destination_tile is not None:
            # From the centre of a town and the northern corner of an industry, as the game does.
            subsidy.distance = (abs(origin_tile % size_x - destination_tile % size_x)
                                + abs(origin_tile // size_x - destination_tile // size_x))
        snap.subsidies.append(subsidy)


def _label(value: int) -> str:
    """The four letters of a rail or road type label."""
    return value.to_bytes(4, "little").decode("latin-1")


def _read_infrastructure(chunks, snap: Snapshot, size_x: int, size_y: int) -> None:
    """Count what every company has built and what the game charges for it."""
    counts = infrastructure.count(size_x, size_y, chunks["MAPT"], chunks["MAPH"], chunks["MAPO"],
                                  chunks["M3LO"], chunks["M3HI"], chunks["MAP5"], chunks["MAPE"],
                                  chunks["MAP7"], chunks["MAP8"])
    if counts is None:
        log.debug("No usable map in this savegame; infrastructure is skipped")
        return

    settings = next(iter(chunks["PATS"].values()), {})
    charged = bool(settings.get("economy.infrastructure_maintenance", 0))
    inflation = next((row.get("inflation_prices") for row in chunks["ECMY"].values()), None)
    # Without the price level there is nothing to multiply.
    price = (infrastructure.prices(settings.get("difficulty.vehicle_costs", 0), inflation)
             if charged and inflation is not None else None)

    def cost(formula, *args) -> Optional[int]:
        if not charged:
            return 0
        if price is None or None in args:
            return None
        return formula(price, *args)

    rail_types = {i: _label(row.get("label", 0)) for i, row in chunks["RAIL"].items() if row.get("label")}
    if not chunks["RAIL"]:
        rail_types = dict(enumerate(infrastructure.DEFAULT_RAIL_LABELS))
    road_types = {i: (_label(row.get("label", 0)), bool(row.get("subtype", 0)))
                  for i, row in chunks["ROTT"].items() if row.get("label")}
    if not chunks["ROTT"]:
        road_types = dict(enumerate(infrastructure.DEFAULT_ROAD_LABELS))

    # An airport is a station, and its upkeep depends on what kind it is.
    airports: dict[int, list] = {}
    for row in chunks["STNN"].values():
        for normal in row.get("normal", ()):
            owner = (normal.get("base") or [{}])[0].get("owner", 0xFF)
            if row.get("facilities", 0) & _FACIL_AIRPORT and owner < _MAX_COMPANIES:
                kind = normal.get("airport.type", -1)
                airports.setdefault(owner, []).append(
                    infrastructure.AIRPORT_FACTORS[kind]
                    if 0 <= kind < len(infrastructure.AIRPORT_FACTORS) else None)

    for company in sorted(set(counts) | set(airports)):
        built = counts.get(company) or infrastructure.Counts()
        out = []
        all_rail = sum(built.rail.values())
        for rail_type, pieces in sorted(built.rail.items()):
            label = rail_types.get(rail_type, "")
            name, factor = infrastructure.RAIL_TYPES.get(label, (f"Rail type {label or rail_type}", None))
            out.append(("rail", name, pieces, cost(infrastructure.rail_cost, factor, pieces, all_rail)))
        out.append(("signals", "signals", built.signals, cost(infrastructure.signal_cost, built.signals)))
        # Road and tram track are two sums: each makes its own pieces dearer.
        trams = {road_type for road_type in built.road if road_types.get(road_type, ("", False))[1]}
        for kind, wanted in (("road", False), ("tram", True)):
            total = sum(pieces for road_type, pieces in built.road.items() if (road_type in trams) == wanted)
            for road_type, pieces in sorted(built.road.items()):
                if (road_type in trams) != wanted:
                    continue
                label = road_types.get(road_type, ("", False))[0]
                name, factor = infrastructure.ROAD_TYPES.get(
                    (label, wanted), (f"Road type {label or road_type}", None))
                out.append((kind, name, pieces, cost(infrastructure.road_cost, factor, pieces, total)))
        out.append(("canals", "canals", built.water, cost(infrastructure.canal_cost, built.water)))
        out.append(("stations", "stations", built.stations,
                    cost(infrastructure.station_cost, built.stations)))
        factors = airports.get(company, [])
        out.append(("airports", "airports", len(factors),
                    cost(infrastructure.airport_cost, None if None in factors else factors)))
        snap.infrastructure.extend(Infrastructure(company, kind, name, pieces, monthly_cost)
                                   for kind, name, pieces, monthly_cost in out if pieces)


# ---------------------------------------------------------------------------
# InfluxDB line protocol
# ---------------------------------------------------------------------------

def _tag(value: str) -> str:
    """Escape a tag value the same way the bridge does."""
    value = str(value).replace("\n", " ").replace("\r", " ")
    return (value.replace("\\", "\\\\").replace(",", "\\,")
            .replace("=", "\\=").replace(" ", "\\ ")) or "-"


def _text(value: str) -> str:
    """A string field: text in quotes, unlike a tag."""
    value = str(value).replace("\n", " ").replace("\r", " ")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def snapshot_to_lines(snap: Snapshot, game_tag: str, ts: str,
                      company_names: Optional[dict[int, str]] = None) -> list[str]:
    """Convert a snapshot to line protocol. Every point shares ``ts``, so a
    query can select "the latest snapshot" by timestamp."""
    known = dict(company_names or {})
    for f in snap.finances:
        if f.name:
            known.setdefault(f.company, f.name)

    def company_tags(company: int) -> str:
        if company >= _MAX_COMPANIES:
            name = "Neutral"
        else:
            name = known.get(company) or f"Company {company + 1}"
        return f"game={_tag(game_tag)},company_id={company},company_name={_tag(name)}"

    def where(position: Optional[tuple[float, float]]) -> str:
        """The fields that put a row on the dashboards' map: the point the map
        panel draws it at, and the tile to look for in the game."""
        if position is None or snap.projection is None:
            return ""
        lon, lat = snap.projection.lonlat(*position)
        return f",lon={lon:.5f},lat={lat:.5f},tile_x={int(position[0])}i,tile_y={int(position[1])}i"

    suffix = f" {ts}" if ts else ""
    out = []

    models: dict[tuple, list[Vehicle]] = {}
    for v in snap.vehicles:
        # The model is a field: as a tag it would start a new series for
        # every vehicle that is replaced by a newer model under its old name.
        model = f",model={_text(v.model)}" if v.model else ""
        out.append(
            f"openttd_vehicle,{company_tags(v.company)},vehicle_type={v.type},"
            f"vehicle={_tag(v.name)},line={_tag(v.line)},route={_tag(v.route)},"
            f"cargo={_tag(v.cargo)} "
            f"profit_this_year={v.profit_this_year}i,profit_last_year={v.profit_last_year}i,"
            f"value={v.value}i,age_days={v.age_days}i,max_age_days={v.max_age_days}i,"
            f"reliability={v.reliability}i,breakdowns={v.breakdowns}i,"
            f"capacity={v.capacity}i,load={v.load}i,"
            f"stopped={int(v.stopped)}i,crashed={int(v.crashed)}i,"
            f"broken_down={int(v.broken_down)}i,"
            f"build_year={v.build_year}i{model}{where(v.position)}{suffix}")
        if v.engine in snap.engines:
            models.setdefault((v.company, v.type, v.model), []).append(v)

    # Models are told apart by name, as a player sees them.
    for (company, vtype, model), vs in models.items():
        engine = snap.engines[vs[0].engine]
        out.append(
            f"openttd_engine,{company_tags(company)},vehicle_type={vtype},model={_tag(model)} "
            f"vehicles={len(vs)}i,"
            f"profit_this_year={sum(v.profit_this_year for v in vs)}i,"
            f"profit_last_year={sum(v.profit_last_year for v in vs)}i,"
            f"value={sum(v.value for v in vs)}i,"
            f"capacity={sum(v.capacity for v in vs)}i,"
            f"breakdowns={sum(v.breakdowns for v in vs)}i,"
            f"reliability={round(sum(v.reliability for v in vs) / len(vs))}i,"
            f"age_days={round(sum(v.age_days for v in vs) / len(vs))}i,"
            f"max_age_days={max(v.max_age_days for v in vs)}i,"
            f"model_reliability={engine.reliability}i,"
            f"model_reliability_max={engine.reliability_max}i,"
            f"intro_year={engine.intro_year}i,phase={engine.phase}i,"
            f"available={engine.companies >> company & 1}i{suffix}")

    for line in snap.lines:
        vs = line.vehicles
        mature = [v for v in vs if v.age_days >= VEHICLE_PROFIT_MIN_AGE]
        cargoes = {v.cargo for v in vs}
        cargo = cargoes.pop() if len(cargoes) == 1 else "Mixed"
        tags = (f"{company_tags(line.company)},vehicle_type={line.type},"
                f"line={_tag(line.name)},cargo={_tag(cargo)}")
        # What the legs of the line repeat, so that the map can colour them.
        health = (f"profit_this_year={sum(v.profit_this_year for v in vs)}i,"
                  f"profit_last_year={sum(v.profit_last_year for v in vs)}i,"
                  f"vehicles_losing={sum(1 for v in mature if v.profit_last_year < 0)}i,"
                  f"oldest_vehicle_days={max(v.age_days for v in vs)}i")
        out.append(
            f"openttd_line,{tags} "
            f"vehicles={len(vs)}i,stations={line.stations}i,"
            f"value={sum(v.value for v in vs)}i,"
            f"capacity={sum(v.capacity for v in vs)}i,"
            f"load={sum(v.load for v in vs)}i,"
            f"worst_vehicle_profit={min(v.profit_last_year for v in vs)}i,"
            f"{health}{suffix}")
        if snap.projection is None:
            continue
        place = snap.projection.lonlat
        pieces: dict[frozenset, tuple] = {}
        for leg in line.legs:
            (lon, lat), (lon2, lat2) = place(*leg.start), place(*leg.end)
            path = list(leg.path) or [leg.start, leg.end]
            middle = place(*routing.middle(path))
            out.append(
                f"openttd_line_leg,{tags},origin={_tag(leg.origin)},destination={_tag(leg.destination)} "
                f"vehicles={len(vs)}i,{health},from_lon={lon:.5f},from_lat={lat:.5f},"
                f"to_lon={lon2:.5f},to_lat={lat2:.5f},lon={middle[0]:.5f},lat={middle[1]:.5f}{suffix}")
            # Legs of one line often share a stretch; it is drawn once.
            for corner, following in zip(path, path[1:]):
                pieces.setdefault(frozenset((corner, following)), (corner, following))
        for number, (corner, following) in enumerate(pieces.values()):
            (lon, lat), (lon2, lat2) = place(*corner), place(*following)
            out.append(
                f"openttd_line_path,{tags},piece={number:04d} "
                f"{health},from_lon={lon:.5f},from_lat={lat:.5f},to_lon={lon2:.5f},to_lat={lat2:.5f}{suffix}")

    # Hops need no map: they tie a line to the links of the cargo distribution.
    for line in snap.lines:
        # What the line can carry of each cargo: its part of a link that
        # several lines travel, and a train's mail van next to its coaches.
        holds: dict[str, list[int]] = {}
        for v in line.vehicles:
            for name, amount in v.capacities.items():
                held = holds.setdefault(name, [0, 0])
                held[0] += amount
                held[1] += 1
        for name, (amount, carrying) in holds.items():
            out.append(
                f"openttd_line_cargo,{company_tags(line.company)},vehicle_type={line.type},"
                f"line={_tag(line.name)},cargo={_tag(name)} "
                f"capacity={amount}i,vehicles={carrying}i,fleet={len(line.vehicles)}i{suffix}")
        cargoes = {v.cargo for v in line.vehicles}
        cargo = cargoes.pop() if len(cargoes) == 1 else "Mixed"
        for origin, destination in line.hops:
            out.append(
                f"openttd_line_hop,{company_tags(line.company)},vehicle_type={line.type},"
                f"line={_tag(line.name)},cargo={_tag(cargo)},origin={_tag(origin)},"
                f"destination={_tag(destination)} vehicles={len(line.vehicles)}i{suffix}")

    for link in snap.links:
        fields = (f"capacity={link.capacity}i,usage={link.usage}i,planned={link.planned}i,"
                  f"waiting={link.waiting}i,travel_days={link.travel_days}i,linked={int(link.linked)}i")
        if snap.projection is not None and link.start is not None and link.end is not None:
            place = snap.projection.lonlat
            (lon, lat), (lon2, lat2) = place(*link.start), place(*link.end)
            # The dot that tells about the link sits a third of the way along,
            # so that the one of the way back does not cover it.
            dot = place(*((2 * a + b) / 3 for a, b in zip(link.start, link.end)))
            fields += (f",from_lon={lon:.5f},from_lat={lat:.5f},to_lon={lon2:.5f},to_lat={lat2:.5f},"
                       f"lon={dot[0]:.5f},lat={dot[1]:.5f}")
        out.append(
            f"openttd_link,{company_tags(link.company)},cargo={_tag(link.cargo)},"
            f"origin={_tag(link.origin)},destination={_tag(link.destination)} {fields}{suffix}")

    for station in snap.stations:
        if not station.cargo:
            continue
        # "facilities" lists what the station has, as in "train+bus"; a station
        # with nothing left on the map (only its sign) gets "none".
        tags = (f"{company_tags(station.company)},station={_tag(station.name)},"
                f"facilities={'+'.join(station.facilities) or 'none'},town={_tag(station.town)}")
        for c in station.cargo:
            more = "".join(f",{name}={value}i" for name, value in (
                ("transfer", c.transfer), ("supply", c.supply)) if value is not None)
            out.append(
                f"openttd_station_cargo,{tags},cargo={_tag(c.cargo)} "
                f"waiting={c.waiting}i,rating={c.rating}i,"
                f"days_since_pickup={c.days_since_pickup}i,unrouted={c.unrouted}i{more}"
                f"{where(station.position)}{suffix}")
        out.append(
            f"openttd_station,{tags} "
            f"waiting={sum(c.waiting for c in station.cargo)}i,"
            f"cargo_types={len(station.cargo)}i,"
            f"rating_min={min(c.rating for c in station.cargo)}i,"
            f"rating_avg={round(sum(c.rating for c in station.cargo) / len(station.cargo))}i"
            f"{where(station.position)}{suffix}")

    for f in snap.finances:
        for category, (this_year, last_year) in f.expenses.items():
            out.append(
                f"openttd_company_expenses,{company_tags(f.company)},category={category} "
                f"this_year={this_year}i,last_year={last_year}i{suffix}")
        for cargo, amount in f.delivered.items():
            out.append(
                f"openttd_company_cargo,{company_tags(f.company)},cargo={_tag(cargo)} "
                f"delivered_last_quarter={amount}i{suffix}")

    def production(p: Production) -> str:
        return (f"produced_last_month={p.produced_last_month}i,"
                f"transported_last_month={p.transported_last_month}i,"
                f"produced_year={p.produced_year}i,transported_year={p.transported_year}i")

    game = f"game={_tag(game_tag)}"
    for town in snap.towns:
        tags = f"{game},town={_tag(town.name)},town_id={town.index}"
        for p in town.cargo:
            out.append(f"openttd_town_cargo,{tags},cargo={_tag(p.cargo)} "
                       f"{production(p)},is_city={int(town.is_city)}i{where(town.position)}{suffix}")
        for company, rating in town.ratings.items():
            out.append(f"openttd_town_rating,{company_tags(company)},town={_tag(town.name)},"
                       f"town_id={town.index} rating={rating}i{where(town.position)}{suffix}")
        if town.houses and snap.houses_known:
            out.append(f"openttd_town,{tags} population={town.population}i,"
                       f"houses={town.houses}i,is_city={int(town.is_city)}i"
                       f"{where(town.position)}{suffix}")
        for a in town.accepts:
            kind = "houses" if a.acceptor == HOUSES else "industry"
            out.append(
                f"openttd_town_acceptance,{tags},cargo={_tag(a.cargo)},kind={kind},"
                f"acceptor={_tag(a.acceptor)} "
                f"acceptance={a.acceptance}i,count={a.count}i,"
                f"delivered_last_month={a.delivered_last_month}i,"
                f"delivered_year={a.delivered_year}i,population={town.population}i{suffix}")

    for industry in snap.industries:
        for p in industry.cargo:
            out.append(
                f"openttd_industry_cargo,{game},industry={_tag(industry.name)},"
                f"industry_id={industry.index},industry_type={_tag(industry.type)},"
                f"cargo={_tag(p.cargo)} {production(p)}{where(industry.position)}{suffix}")

    for subsidy in snap.subsidies:
        awarded = subsidy.company is not None
        fields = f"months_left={subsidy.months_left}i"
        if subsidy.multiplier is not None:
            fields += f",multiplier={subsidy.multiplier}"
        if subsidy.distance is not None:
            fields += f",distance={subsidy.distance}i"
        if snap.projection is not None and subsidy.start is not None and subsidy.end is not None:
            place = snap.projection.lonlat
            (lon, lat), (lon2, lat2) = place(*subsidy.start), place(*subsidy.end)
            middle = place((subsidy.start[0] + subsidy.end[0]) / 2, (subsidy.start[1] + subsidy.end[1]) / 2)
            fields += (f",from_lon={lon:.5f},from_lat={lat:.5f},to_lon={lon2:.5f},to_lat={lat2:.5f},"
                       f"lon={middle[0]:.5f},lat={middle[1]:.5f}")
        # An industry of a game that names its industries without a town has none.
        towns = "".join(f"{end}_town={_tag(town)}," for end, town in (
            ("origin", subsidy.origin_town), ("destination", subsidy.destination_town)) if town)
        out.append(
            f"openttd_subsidy,{company_tags(subsidy.company) if awarded else game},"
            f"cargo={_tag(subsidy.cargo)},origin={_tag(subsidy.origin)},"
            f"destination={_tag(subsidy.destination)},origin_kind={subsidy.origin_kind},"
            f"destination_kind={subsidy.destination_kind},"
            f"{towns}state={'awarded' if awarded else 'offered'} {fields}{suffix}")

    for built in snap.infrastructure:
        monthly_cost = f",monthly_cost={built.monthly_cost}i" if built.monthly_cost is not None else ""
        out.append(
            f"openttd_infrastructure,{company_tags(built.company)},kind={built.kind},"
            f"type={_tag(built.type)} pieces={built.pieces}i{monthly_cost}{suffix}")

    out.append(
        f"openttd_savegame,{game} "
        f"save_version={snap.version}i,game_date={snap.game_days}i,"
        f"paused={int(snap.paused)}i,file_size={snap.file_size}i,parse_ms={snap.parse_ms}i,"
        f"vehicles={len(snap.vehicles)}i,lines={len(snap.lines)}i,"
        f"stations={len(snap.stations)}i,towns={len(snap.towns)}i,"
        f"industries={len(snap.industries)}i,"
        f"towns_named={int(snap.towns_named)}i,"
        f"houses={snap.houses}i,houses_known={int(snap.houses_known)}i,"
        f"links={sum(1 for link in snap.links if link.linked)}i"
        + "".join(f",distribution_{kind}={value}i" for kind, value in snap.distribution.items())
        + suffix)
    return out


# ---------------------------------------------------------------------------
# Watching the save directory
# ---------------------------------------------------------------------------

def map_directory(game_tag: str) -> str:
    """The directory below ``OTTD_MAP_DIR`` a game's map is drawn into: its
    tag, as the dashboards put it into the address of the picture."""
    name = game_tag.replace("/", "_").replace("\\", "_")
    return "_" if name in ("", ".", "..") else name


def list_saves(save_dir: Path) -> list[tuple[float, Path]]:
    """Every ``*.sav`` below ``save_dir`` with the time it was last written."""
    saves = []
    try:
        for path in save_dir.rglob("*.sav"):
            try:
                saves.append((path.stat().st_mtime, path))
            except OSError:
                continue
    except OSError as exc:
        log.warning("Cannot list %s: %s", save_dir, exc)
    return saves


class SaveWatcher(threading.Thread):
    """Publishes a snapshot whenever the game writes a new savegame."""

    #: A save must be untouched this long before it is read, so that a file
    #: the game is still writing is not picked up half-finished.
    SETTLE_SECONDS = 3.0
    #: After the server said it is writing a save (see :meth:`expect`): how
    #: long to look for it, and how often.
    EXPECT_SECONDS = 30.0
    EXPECT_POLL = 0.25
    #: An autosave counts as due from this long before the moment the last
    #: two predict until this long after it.
    AUTOSAVE_EARLY, AUTOSAVE_LATE = 8.0, 4.0
    #: Autosaves closer together than this say nothing about the interval.
    AUTOSAVE_MIN_GAP = 30.0

    def __init__(self, save_dir: str, write: Callable[[list[str]], bool],
                 game_tag: str, *, newgrf_dir: Optional[str] = None, language: str = "en",
                 map_dir: Optional[str] = None,
                 company_names: Optional[Callable[[], dict[int, str]]] = None,
                 timestamp: Callable[[float], int] = int,
                 poll_interval: float = 15.0,
                 stop_event: Optional[threading.Event] = None,
                 on_snapshot: Optional[Callable[[Snapshot], None]] = None):
        super().__init__(name="save-watcher", daemon=True)
        self.save_dir = Path(save_dir)
        self.write = write
        self.game_tag = game_tag
        self.newgrfs = NewGrfCache(newgrf_dir)
        if language not in LANGUAGES:
            raise SystemExit(f"OTTD_LANGUAGE must be one of: {', '.join(LANGUAGES)}")
        self.language = language
        #: Where the picture of the map goes, one directory per game.
        self.map_dir = Path(map_dir) / map_directory(game_tag) if map_dir else None
        self.company_names = company_names or dict
        self.timestamp = timestamp
        self.poll_interval = poll_interval
        self.stop_event = stop_event or threading.Event()
        #: Told every savegame that was read, before its lines are written.
        self.on_snapshot = on_snapshot
        #: Set once the directory has been looked at for the first time.
        self.polled = threading.Event()
        self._seen: Optional[tuple] = None
        self._warned_empty = False
        #: Until when (``time.monotonic``) a save the server announced is looked for.
        self._expect_until = 0.0
        self._wake = threading.Event()
        #: When the last few autosaves were written, the newest first.
        self._autosaves: tuple[float, ...] = ()

    def run(self) -> None:
        log.info("Reading savegames from %s", self.save_dir)
        while not self.stop_event.is_set():
            try:
                self.poll()
            except Exception:  # never let a bad save stop the watcher
                log.exception("Unexpected error while reading a savegame")
            self._sleep()

    def _sleep(self) -> None:
        """Wait for the next look: the poll interval, less while a save is
        expected, and no longer than until one is announced or the bridge stops."""
        until = time.monotonic() + self.poll_interval
        while not self.stop_event.is_set():
            if self.expecting():
                until = min(until, time.monotonic() + self.EXPECT_POLL)
            left = until - time.monotonic()
            if left <= 0:
                return
            if self._wake.wait(min(left, 0.5)):
                self._wake.clear()
                return

    def expect(self) -> None:
        """The server is writing a savegame right now, because the bridge asked
        for it. It is read as soon as it is whole, without waiting for it to
        settle."""
        self._expect_until = time.monotonic() + self.EXPECT_SECONDS
        self._wake.set()

    def expecting(self) -> bool:
        return time.monotonic() < self._expect_until

    def autosave_due(self) -> bool:
        """Whether the server is about to write an autosave, going by the last
        few: the next is expected as long after the newest as the two closest
        to each other are apart, which leaves out the breaks of a paused game.
        The game skips an autosave that falls into another save, so the bridge
        asks for none then. After a pause the guess is wrong, which costs
        nothing: the autosave comes later than expected."""
        times = self._autosaves
        gaps = [a - b for a, b in zip(times, times[1:]) if a - b >= self.AUTOSAVE_MIN_GAP]
        if not gaps:
            return False
        due = times[0] + min(gaps)
        return due - self.AUTOSAVE_EARLY <= time.time() <= due + self.AUTOSAVE_LATE

    def poll(self) -> bool:
        """Publish the newest save if it has not been published yet."""
        try:
            return self._poll()
        finally:
            self.polled.set()

    def _poll(self) -> bool:
        saves = list_saves(self.save_dir)
        self._autosaves = tuple(sorted(
            (mtime for mtime, path in saves if path.name.startswith("autosave")), reverse=True)[:4])
        path = max(saves, key=lambda save: save[0])[1] if saves else None
        if path is None:
            if not self._warned_empty:
                log.warning("No *.sav files in %s yet; enable autosave on the server",
                            self.save_dir)
                self._warned_empty = True
            return False
        self._warned_empty = False
        try:
            stat = path.stat()
        except OSError:
            return False
        key = (str(path), stat.st_mtime_ns, stat.st_size)
        expected = self.expecting()
        if key == self._seen:
            return False
        if not expected and time.time() - stat.st_mtime < self.SETTLE_SECONDS:
            return False

        started = time.monotonic()
        try:
            snap = parse_snapshot(path, self.newgrfs, self.language)
        except SaveError as exc:
            if expected:
                return False   # still being written: the next look is a moment away
            log.warning("Skipping %s: %s", path.name, exc)
            self._seen = key
            return False
        except OSError as exc:
            log.warning("Cannot read %s: %s", path, exc)
            return False
        if expected:
            # Whole only if the game did not write to it while it was read.
            try:
                after = path.stat()
            except OSError:
                return False
            if (after.st_mtime_ns, after.st_size) != (stat.st_mtime_ns, stat.st_size):
                return False
            self._expect_until = 0.0

        snap.file_size = stat.st_size
        snap.parse_ms = int((time.monotonic() - started) * 1000)
        if self.on_snapshot is not None:
            self.on_snapshot(snap)
        ts = str(self.timestamp(stat.st_mtime))
        lines = snapshot_to_lines(snap, self.game_tag, ts, self.company_names())
        if not self.write(lines):
            return False  # keep it unseen, so it is retried on the next poll
        self._seen = key
        log.info("%s: %d vehicles on %d lines, %d stations, %d towns, %d industries (%d ms)",
                 path.name, len(snap.vehicles), len(snap.lines), len(snap.stations),
                 len(snap.towns), len(snap.industries), snap.parse_ms)
        self.draw_map(snap)
        return True

    def draw_map(self, snap: Snapshot) -> None:
        """Draw the map the dashboards show their points on. The metrics are
        written by now; a failure here only costs the picture."""
        if self.map_dir is None:
            return
        if not snap.terrain or snap.projection is None:
            log.warning("This savegame has no usable map; the map picture is not updated")
            return
        started = time.monotonic()
        try:
            changed = worldmap.write_tiles(snap.terrain, snap.projection, self.map_dir)
        except OSError as exc:
            log.warning("Cannot draw the map into %s: %s", self.map_dir, exc)
            return
        log.info("Map drawn into %s: %d tiles changed (%d ms)", self.map_dir, changed,
                 int((time.monotonic() - started) * 1000))

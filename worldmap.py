"""The game map as a picture, and where things are on it.

Grafana's Geomap panel draws on a web map: square tiles of 256 pixels in a
pyramid of zoom levels, and points given as longitude and latitude. This
module turns a savegame's map into such tiles and its tile coordinates into
such points, so that the panel shows the game world instead of the Earth.

The map is drawn the way the game shows it: tile (0, 0) is the top corner,
x runs down to the left, y down to the right, and a tile is twice as wide as
it is high. The whole picture is the "world" of the web map, so longitudes
and latitudes here mean nothing outside it.

Only the standard library is used. A map has a million tiles or more, far
too many to handle one by one in Python, so every step works on whole byte
strings: ``bytes.translate``, slices with a step, and arithmetic on integers
as long as the map.
"""

from __future__ import annotations

import logging
import math
import os
import struct
import zlib
from pathlib import Path
from typing import Iterable, Iterator, Optional

log = logging.getLogger("metrics-bridge.worldmap")

TILE = 256
#: The deepest zoom level that is drawn; the world is ``TILE << MAX_ZOOM``
#: pixels wide. A 1024 x 1024 map fills it at four pixels a tile. The
#: dashboards name this level, so every map is scaled to it.
MAX_ZOOM = 4
WORLD = TILE << MAX_ZOOM

# What a tile shows. Higher numbers win when several tiles share a pixel, so
# that a railway stays visible on a map drawn smaller than it is. Every value
# must stay below 128 for :func:`_max_bytes`.
VOID, WATER = 0, 1
LAND, TREES = 2, 18          # sixteen shades each, by height
ROAD, HOUSE, INDUSTRY, RAIL, STATION = 34, 35, 36, 37, 38
_LEVELS = 16


def _blend(stops: list[tuple[int, int, int]], steps: int) -> list[tuple[int, int, int]]:
    out = []
    for i in range(steps):
        at = i * (len(stops) - 1) / (steps - 1)
        a, b = stops[int(at)], stops[min(int(at) + 1, len(stops) - 1)]
        out.append(tuple(round(a[c] + (b[c] - a[c]) * (at - int(at))) for c in range(3)))
    return out


def _palette() -> bytes:
    # Muted, so that what a dashboard draws on top stands out.
    land = _blend([(44, 82, 56), (86, 110, 66), (128, 118, 80), (160, 156, 148)], _LEVELS)
    colours = {VOID: (0, 0, 0), WATER: (27, 52, 82), ROAD: (74, 76, 80), HOUSE: (150, 134, 118),
               INDUSTRY: (140, 112, 160), RAIL: (214, 214, 214), STATION: (255, 255, 255)}
    for level, colour in enumerate(land):
        colours[LAND + level] = colour
        colours[TREES + level] = tuple(round(c * 0.8) for c in colour)
    return b"".join(bytes(colours.get(i, (0, 0, 0))) for i in range(max(colours) + 1))


PALETTE = _palette()


class Projection:
    """Where a tile of a ``size_x`` by ``size_y`` map is on the web map."""

    def __init__(self, size_x: int, size_y: int):
        self.size_x, self.size_y = size_x, size_y
        span = size_x + size_y
        # World pixels per half a tile width: a power of two, as large as fits.
        self.scale = 1.0
        while 2 * span * self.scale > WORLD:
            self.scale /= 2
        while 4 * span * self.scale <= WORLD:
            self.scale *= 2
        self.width = int(2 * span * self.scale)
        self.height = int(span * self.scale)
        self.left = (WORLD - self.width) // 2
        self.top = (WORLD - self.height) // 2

    def pixel(self, x: float, y: float) -> tuple[float, float]:
        """World pixel of a point given in tiles; tile (3, 4) is centred on (3.5, 4.5)."""
        return (self.left + 2 * (y - x + self.size_x) * self.scale,
                self.top + (x + y) * self.scale)

    def lonlat(self, x: float, y: float) -> tuple[float, float]:
        """Longitude and latitude the web map shows that point at."""
        px, py = self.pixel(x, y)
        lon = px / WORLD * 360 - 180
        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * py / WORLD))))
        return round(lon, 5), round(lat, 5)


# ---------------------------------------------------------------------------
# What every tile shows
# ---------------------------------------------------------------------------

def _table(fn) -> bytes:
    return bytes(fn(i) for i in range(256))


def _join(high: bytes, shift: int, low: bytes) -> bytes:
    """``(high << shift) | low`` for every byte; the values must not overlap."""
    joined = (int.from_bytes(high, "little") << shift) | int.from_bytes(low, "little")
    return joined.to_bytes(len(high), "little")


def _kind_of(code: int) -> int:
    """Tile type and, for a tunnel or bridge, what it carries -> what to draw."""
    tile_type, transport = code >> 2, code & 3
    if tile_type == 9:                                    # TileType::TunnelBridge
        return (RAIL, ROAD, WATER, LAND)[transport]
    return {1: RAIL, 2: ROAD, 3: HOUSE, 4: TREES, 5: STATION, 6: WATER, 7: VOID,
            8: INDUSTRY}.get(tile_type, LAND)             # clear land, objects


# The kinds are numbered again from zero so that a height level fits in the
# same byte.
_SLOTS = (LAND, TREES, WATER, VOID, ROAD, HOUSE, INDUSTRY, RAIL, STATION)


def _shade_of(code: int) -> int:
    """Kind slot and height level -> palette index."""
    slot, level = code >> 4, code & 15
    kind = _SLOTS[slot] if slot < len(_SLOTS) else VOID
    return kind + level if kind in (LAND, TREES) else kind


_TYPE = _table(lambda b: b >> 4)                          # tile_map.h: GetTileType
_TRANSPORT = _table(lambda b: b >> 2 & 3)                 # tunnelbridge_map.h: m5 bits 2..3
_SLOT = _table(lambda code: _SLOTS.index(_kind_of(code)))
_SHADE = _table(_shade_of)


def classify(size_x: int, size_y: int, types: bytes, heights: bytes, m5: bytes) -> Optional[bytes]:
    """One byte per tile saying what the map shows there, or ``None`` when the
    savegame has no usable map."""
    size = size_x * size_y
    if not size or not (len(types) == len(heights) == len(m5) == size):
        return None
    slots = _join(types.translate(_TYPE), 2, m5.translate(_TRANSPORT)).translate(_SLOT)
    top = max(heights) or 1
    levels = heights.translate(_table(lambda h: min(_LEVELS - 1, h * _LEVELS // (top + 1))))
    return _join(slots, 4, levels).translate(_SHADE)


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

def _max_bytes(a: bytes, b: bytes) -> bytes:
    """The larger of every pair of bytes; all of them must be below 128."""
    n = len(a)
    x, y = int.from_bytes(a, "little"), int.from_bytes(b, "little")
    high = int.from_bytes(b"\x80" * n, "little")
    # With the top bit set a byte cannot borrow from its neighbour, and the
    # bit survives the subtraction exactly where a >= b.
    keep_a = ((((x | high) - y) & high) >> 7) * 255
    return ((x & keep_a) | (y & ~keep_a)).to_bytes(n, "little")


def _halve(rows: list[bytes]) -> list[bytes]:
    """Half the size in both directions; every pixel is the most important of four."""
    width = len(rows[0])
    both = _max_bytes(b"".join(rows[0::2]), b"".join(rows[1::2]))
    small = _max_bytes(both[0::2], both[1::2])
    return [small[i:i + width // 2] for i in range(0, len(small), width // 2)]


def _double(rows: Iterable[bytes]) -> Iterator[bytes]:
    for row in rows:
        wide = bytearray(2 * len(row))
        wide[0::2] = row
        wide[1::2] = row
        yield bytes(wide)
        yield bytes(wide)


def _isometric(tiles: bytes, size_x: int, size_y: int) -> Iterator[bytes]:
    """The map seen as in the game, four pixels a tile: ``size_x + size_y``
    rows of twice that many pixels.

    Pixel ``j`` of row ``r`` shows tile ``x = (2 (r + size_x) - j) // 4``,
    ``y = (2 (r - size_x) + 1 + j) // 4``. Every fourth pixel is one tile
    further along the same diagonal, ``size_x - 1`` bytes on in the map, so a
    row is four slices of it.
    """
    span = size_x + size_y
    for r in range(span):
        row = bytearray(2 * span)
        for m in range(4):
            x0 = (2 * (r + size_x) - m) // 4
            y0 = (2 * (r - size_x) + 1 + m) // 4
            first = max(x0 - size_x + 1, -y0, 0)
            last = min(x0, size_y - 1 - y0, (2 * span - 1 - m) // 4)
            if first > last:
                continue
            start = (y0 + first) * size_x + x0 - first
            row[m + 4 * first:m + 4 * last + 1:4] = \
                tiles[start:start + (last - first) * (size_x - 1) + 1:size_x - 1]
        yield bytes(row)


def _picture(tiles: bytes, projection: Projection) -> Iterator[bytes]:
    """The rows of the map at the size the projection gives it."""
    rows = _isometric(tiles, projection.size_x, projection.size_y)
    scale = projection.scale
    while scale > 1:
        rows, scale = _double(rows), scale / 2
    if scale == 1:
        yield from rows
        return
    # A map side is a multiple of 64 tiles, so the rows always come out even.
    band: list[bytes] = []
    for row in rows:
        band.append(row)
        if len(band) == TILE:
            yield from _shrink(band, projection.width)
            band = []
    if band:
        yield from _shrink(band, projection.width)


def _shrink(rows: list[bytes], width: int) -> list[bytes]:
    while len(rows[0]) > width:
        rows = _halve(rows)
    return rows


def _png(rows: list[bytes]) -> bytes:
    """An 8-bit palette PNG; colour 0 is transparent."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\0" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", len(rows[0]), len(rows), 8, 3, 0, 0, 0))
            + chunk(b"PLTE", PALETTE) + chunk(b"tRNS", b"\0")
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


class _Level:
    """Collects the rows of one zoom level, cuts them into tiles and hands
    them on, halved, to the level above."""

    def __init__(self, zoom: int, directory: Path):
        self.zoom, self.directory = zoom, directory
        self.rows: list[bytes] = []
        self.row = 0
        self.written = 0
        self.above = _Level(zoom - 1, directory) if zoom else None

    def add(self, rows: list[bytes]) -> None:
        self.rows += rows
        while len(self.rows) >= TILE:
            band, self.rows = self.rows[:TILE], self.rows[TILE:]
            for column in range(len(band[0]) // TILE):
                tile = _png([row[column * TILE:(column + 1) * TILE] for row in band])
                self.written += _replace(self.directory / str(self.zoom) / str(column) / f"{self.row}.png", tile)
            self.row += 1
            if self.above:
                self.above.add(_halve(band))

    def total(self) -> int:
        return self.written + (self.above.total() if self.above else 0)


def _replace(path: Path, content: bytes) -> int:
    """Write a file in one step, unless it already says the same."""
    try:
        if path.read_bytes() == content:
            return 0
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    partial.write_bytes(content)
    os.replace(partial, path)
    return 1


def write_tiles(tiles: bytes, projection: Projection, directory: str | os.PathLike) -> int:
    """Draw the map into ``directory/<zoom>/<x>/<y>.png`` for every zoom level
    up to :data:`MAX_ZOOM`. Returns how many files changed."""
    directory = Path(directory)
    blank = bytes(WORLD)
    left, right = bytes(projection.left), bytes(WORLD - projection.left - projection.width)
    level = _Level(MAX_ZOOM, directory)
    level.add([blank] * projection.top)
    band: list[bytes] = []
    for row in _picture(tiles, projection):
        band.append(left + row + right)
        if len(band) == TILE:
            level.add(band)
            band = []
    level.add(band + [blank] * (WORLD - projection.top - projection.height))
    return level.total()

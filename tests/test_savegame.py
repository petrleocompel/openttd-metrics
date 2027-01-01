"""Tests for the savegame reader, using savegames built in memory."""

import io
import logging
import lzma
import os
import struct
import sys
import tarfile
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import routing  # noqa: E402
import savegame as sg  # noqa: E402
import worldmap  # noqa: E402


# ---------------------------------------------------------------------------
# A minimal savegame writer (the inverse of savegame.read_chunks)
# ---------------------------------------------------------------------------

TYPES = {"i8": 1, "u8": 2, "i16": 3, "u16": 4, "i32": 5, "u32": 6, "i64": 7, "u64": 8,
         "strid": 9, "str": 10}
FORMATS = {1: "b", 2: "B", 3: "h", 4: "H", 5: "i", 6: "I", 7: "q", 8: "Q", 9: "H"}


def gamma(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    if n < 0x4000:
        return bytes([0x80 | (n >> 8), n & 0xFF])
    if n < 0x200000:
        return bytes([0xC0 | (n >> 16), (n >> 8) & 0xFF, n & 0xFF])
    if n < 0x10000000:
        return bytes([0xE0 | (n >> 24), (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])
    return bytes([0xF0]) + struct.pack(">I", n)


def string(text: str) -> bytes:
    raw = text.encode()
    return gamma(len(raw)) + raw


def header(spec) -> bytes:
    """spec: list of (name, type); type is a name from TYPES, "u32[]" for a
    list, or a nested spec for a struct."""
    out, subs = b"", b""
    for name, ftype in spec:
        if isinstance(ftype, list):
            out += bytes([0x10 | 11]) + string(name)
            subs += header(ftype)
        elif ftype.endswith("[]"):
            out += bytes([0x10 | TYPES[ftype[:-2]]]) + string(name)
        elif ftype == "str":
            out += bytes([0x10 | 10]) + string(name)
        else:
            out += bytes([TYPES[ftype]]) + string(name)
    return out + b"\0" + subs


def record(spec, values: dict) -> bytes:
    out = b""
    for name, ftype in spec:
        if isinstance(ftype, list):
            items = values.get(name, [])
            out += gamma(len(items)) + b"".join(record(ftype, item) for item in items)
        elif ftype.endswith("[]"):
            items = values.get(name, [])
            out += gamma(len(items)) + struct.pack(f">{len(items)}{FORMATS[TYPES[ftype[:-2]]]}", *items)
        elif ftype == "str":
            out += string(values.get(name, ""))
        else:
            out += struct.pack(">" + FORMATS[TYPES[ftype]], values.get(name, 0))
    return out


def table(chunk_id: str, spec, rows: dict, sparse: bool = False) -> bytes:
    head = header(spec)
    out = chunk_id.encode() + bytes([4 if sparse else 3]) + gamma(len(head) + 1) + head
    if sparse:
        for index, values in rows.items():
            body = gamma(index) + record(spec, values)
            out += gamma(len(body) + 1) + body
    else:
        for index in range(max(rows, default=-1) + 1):
            body = record(spec, rows[index]) if index in rows else b""
            out += gamma(len(body) + 1) + body
    return out + gamma(0)


def riff(chunk_id: str, payload: bytes) -> bytes:
    n = len(payload)
    return chunk_id.encode() + bytes([(n >> 24) << 4, (n >> 16) & 0xFF]) + struct.pack(">H", n & 0xFFFF) + payload


def savegame(*chunks: bytes, version: int = 368, tag: bytes = b"OTTX") -> bytes:
    body = b"".join(chunks) + b"\0\0\0\0"
    if tag == b"OTTX":
        body = lzma.compress(body)
    return tag + struct.pack(">HH", version, 0) + body


COMMON = [
    ("next", "u32"), ("name", "str"), ("unitnumber", "u16"), ("owner", "u8"),
    ("vehstatus", "u8"), ("cargo_type", "u8"), ("cargo_cap", "u16"),
    ("cargo.packets", "u32[]"), ("orders", "u32"), ("age", "i32"), ("max_age", "i32"),
    ("reliability", "u16"), ("breakdowns_since_last_service", "u8"), ("build_year", "i32"),
    ("profit_this_year", "i64"), ("profit_last_year", "i64"), ("value", "i64"),
    ("group_id", "u16"),
]
VEHS = [("type", "u8"), ("train", [("common", COMMON)]), ("roadveh", [("common", COMMON)]),
        ("ship", [("common", COMMON)]), ("aircraft", [("common", COMMON)])]
ORDL = [("orders", [("type", "u8"), ("flags", "u8"), ("dest", "u16")])]
GRPS = [("name", "str"), ("owner", "u8"), ("vehicle_type", "u8"), ("number", "u16")]
BASE = [("xy", "u32"), ("town", "u32"), ("string_id", "strid"), ("name", "str"), ("owner", "u8")]
GOODS = [("status", "u8"), ("time_since_pickup", "u8"), ("rating", "u8"),
         ("cargo.reserved_count", "u32"),
         ("cargo", [("first", "u16"), ("second", "u32[]")])]
STNN = [("facilities", "u8"), ("normal", [("base", BASE), ("goods", GOODS)]),
        ("waypoint", [("base", BASE)])]
CAPA = [("count", "u16")]
HISTORY = [("production", "u32"), ("transported", "u32")]
CITY = [("townnamegrfid", "u32"), ("townnametype", "u16"), ("townnameparts", "u32"), ("name", "str"),
        ("have_ratings", "u16"), ("ratings", "i16[]"), ("larger_town", "i8"),
        ("supplied", [("cargo", "u8"), ("history", HISTORY)])]
INDY = [("town", "u32"), ("type", "u8"),
        ("produced", [("cargo", "u8"), ("history", HISTORY)])]
DATE = [("date", "i32"), ("pause_mode", "u8")]
PLYR = [("name", "str"), ("yearly_expenses", "i64[]"),
        ("old_economy", [("income", "i64"), ("delivered_cargo", "u32[]")])]
PATS = [("game_creation.landscape", "u8")]
NGRF = [("filename", "str"), ("ident.grfid", "u32")]
MAPS = [("dim_x", "u32"), ("dim_y", "u32")]
HIDS = [("grfid", "u32"), ("entity_id", "u16"), ("substitute_id", "u16")]
# OpenTTD 16 also records what was delivered to a town and to an industry.
CITY_16 = CITY + [("accepted", [("cargo", "u8"), ("history", [("accepted", "u32")])])]
INDY_16 = INDY + [("accepted", [("cargo", "u8"), ("waiting", "u16"),
                                ("history", [("accepted", "u16"), ("waiting", "u16")])])]


def vehicle(kind: str, **common) -> dict:
    return {"type": ["train", "roadveh", "ship", "aircraft"].index(kind),
            kind: [{"common": [common]}]}


def months(*records) -> list[dict]:
    """A production history: (produced, transported) from the running month back."""
    return [{"production": p, "transported": t} for p, t in records]


def money(value: int) -> int:
    return value << 8


def sample_save() -> bytes:
    goods = [{} for _ in range(12)]
    goods[0] = {"status": 2, "rating": 255, "time_since_pickup": 4,
                "cargo": [{"first": 1, "second": [1, 2]}]}            # passengers: 40 + 2
    goods[1] = {"status": 2, "rating": 51, "cargo.reserved_count": 5,
                "cargo": [{"first": 1, "second": [3]}]}               # coal: 300 + 5 reserved
    goods[2] = {"status": 0, "rating": 175}                           # mail: never picked up

    expenses = list(range(1, 14)) + list(range(101, 114)) + [0] * 13

    return savegame(
        riff("MAPT", b"\x01" * 70000),   # the map: skipped, never decoded
        table("DATE", DATE, {0: {"date": 715495, "pause_mode": 1}}),
        table("PATS", PATS, {0: {"game_creation.landscape": 0}}),
        table("NGRF", NGRF, {}),
        table("IIDS", [("grfid", "u32")], {}),
        table("CITY", CITY, {
            0: {"name": "Alpha", "larger_town": 1, "have_ratings": 0b10, "ratings": [500, -200] + [500] * 13,
                "supplied": [
                    # running month, last month, then 13 older months: only 12 count
                    {"cargo": 0, "history": months((9, 9), (100, 40), *[(10, 1)] * 11, (999, 999), (999, 999))},
                    {"cargo": 2, "history": months((5, 0), (0, 0))},      # nothing produced
                ]},
            2: {"name": "Gamma"},
        }),
        table("INDY", INDY, {
            0: {"town": 3, "type": 0, "produced": [{"cargo": 1, "history": months((1, 1), (80, 20), (70, 0))}]},
            1: {"town": 1, "type": 1, "produced": []},
            2: {"town": 1, "type": 200, "produced": [{"cargo": 30, "history": months((0, 0), (4, 4))}]},
        }),
        table("CAPA", CAPA, {0: {"count": 40}, 1: {"count": 2}, 2: {"count": 300}, 3: {"count": 7}}),
        table("STNN", STNN, {
            0: {"facilities": 0x0d, "normal": [{"base": [{"town": 1, "string_id": 0x6007, "owner": 0}],
                                             "goods": goods}]},
            1: {"facilities": 1, "normal": [{"base": [{"town": 3, "name": "Coal, Inc = Pit", "owner": 0}],
                                             "goods": [{} for _ in range(12)]}]},
            3: {"facilities": 0x80, "waypoint": [{"base": [{"town": 1, "owner": 0}]}]},
        }),
        table("ORDL", ORDL, {
            0: {"orders": [{"type": 1, "dest": 0}, {"type": 2, "dest": 9}, {"type": 0x21, "dest": 1}]},
            1: {"orders": [{"type": 1, "dest": 1}, {"type": 1, "dest": 0}]},
        }),
        table("GRPS", GRPS, {0: {"name": "Coal run", "owner": 0, "number": 1},
                             1: {"name": "", "owner": 0, "number": 2}}),
        table("VEHS", VEHS, {
            # A two-part train: the wagon carries the cargo and part of the value.
            0: vehicle("train", next=2, unitnumber=1, owner=0, orders=1, group_id=0,
                       age=1000, max_age=7000, reliability=32768, value=5000,
                       profit_this_year=money(-120), profit_last_year=money(-3000),
                       breakdowns_since_last_service=2, build_year=1950, cargo_type=1),
            1: vehicle("train", unitnumber=0, owner=0, cargo_cap=160, value=900,
                       **{"cargo.packets": [4]}, cargo_type=1),
            2: vehicle("roadveh", name="Bus One", unitnumber=1, owner=0, orders=2,
                       group_id=0xFFFE, cargo_type=0, cargo_cap=31, value=1200, age=10,
                       profit_this_year=money(50), profit_last_year=money(700)),
            3: vehicle("roadveh", unitnumber=2, owner=0, orders=2, group_id=0xFFFE,
                       cargo_type=2, value=1100, vehstatus=0x02, age=800,
                       profit_last_year=money(-1) - 255),
            7: vehicle("ship", unitnumber=1, owner=1, group_id=1, value=20000),
        }, sparse=True),
        table("PLYR", PLYR, {0: {"name": "Acme Transport", "yearly_expenses": expenses,
                                 "old_economy": [{"delivered_cargo": [120, 4500, 0]},
                                                 {"delivered_cargo": [1, 1, 1]}]},
                             1: {"name": ""}}),
    )


@pytest.fixture
def save_path(tmp_path):
    path = tmp_path / "autosave1.sav"
    path.write_bytes(sample_save())
    return path


# ---------------------------------------------------------------------------
# Container
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("n", [0, 1, 0x7F, 0x80, 0x3FFF, 0x4000, 0x1FFFFF, 0x200000, 0x0FFFFFFF, 0x10000000])
def test_gamma(n):
    assert sg._Reader(gamma(n)).gamma() == n


def test_reads_wanted_chunks_and_skips_the_rest(save_path):
    version, data = sg.read_savegame(save_path)
    assert version == 368
    chunks = sg.read_chunks(data, ["CITY", "VEHS", "XXXX"])
    assert sorted(chunks["CITY"]) == [0, 2]
    assert chunks["CITY"][2] == {"townnamegrfid": 0, "townnametype": 0, "townnameparts": 0, "name": "Gamma",
                                 "have_ratings": 0, "ratings": [], "larger_town": 0, "supplied": []}
    assert chunks["CITY"][0]["supplied"][1] == {"cargo": 2, "history": months((5, 0), (0, 0))}
    assert sorted(chunks["VEHS"]) == [0, 1, 2, 3, 7]
    assert chunks["XXXX"] == {}


def test_map_chunks_are_returned_raw_on_request(save_path):
    _, data = sg.read_savegame(save_path)
    chunks = sg.read_chunks(data, ["DATE"], raw=["MAPT", "MAP2"])
    assert chunks["MAPT"] == b"\x01" * 70000
    assert chunks["MAP2"] == b""          # not in this savegame
    assert chunks["DATE"][0]["date"] == 715495


def test_uncompressed_and_zlib_saves(tmp_path):
    import zlib
    body = table("DATE", DATE, {0: {"date": 7}}) + b"\0\0\0\0"
    for tag, payload in ((b"OTTN", body), (b"OTTZ", zlib.compress(body))):
        path = tmp_path / "x.sav"
        path.write_bytes(tag + struct.pack(">HH", 368, 0) + payload)
        _, data = sg.read_savegame(path)
        assert sg.read_chunks(data, ["DATE"])["DATE"][0]["date"] == 7


@pytest.mark.parametrize("content,message", [
    (b"", "too short"),
    (b"JUNKJUNKJUNK", "not an OpenTTD savegame"),
    (savegame(version=200), "too old"),
    # Not Zstandard at all; without the module it is refused before that shows.
    (b"OTTS" + struct.pack(">HH", 368, 0) + b"x" * 20, "cannot decompress|Zstandard"),
    (b"OTTD" + struct.pack(">HH", 368, 0) + b"x" * 20, "LZO"),
    (sample_save()[:400], "cannot decompress"),
])
def test_rejects_unusable_files(tmp_path, content, message):
    path = tmp_path / "bad.sav"
    path.write_bytes(content)
    with pytest.raises(sg.SaveError, match=message):
        sg.parse_snapshot(path)


def test_truncated_chunk_data_is_a_save_error():
    data = table("CITY", CITY, {0: {"name": "Alpha"}, 1: {"name": "Beta"}})
    with pytest.raises(sg.SaveError, match="truncated"):
        sg.read_chunks(data[:-6], ["CITY"])


# ---------------------------------------------------------------------------
# Snapshot
# ---------------------------------------------------------------------------

def test_vehicles(save_path):
    snap = sg.parse_snapshot(save_path)
    vehicles = {(v.company, v.type, v.unit): v for v in snap.vehicles}
    assert set(vehicles) == {(0, "train", 1), (0, "road", 1), (0, "road", 2), (1, "ship", 1)}

    train = vehicles[(0, "train", 1)]
    assert train.name == "Train #1"
    assert (train.profit_this_year, train.profit_last_year) == (-120, -3000)
    assert train.value == 5900            # engine + wagon
    assert (train.capacity, train.load, train.cargo) == (160, 7, "Coal")
    assert train.capacities == {"Coal": 160}
    assert train.reliability == 50
    assert (train.age_days, train.max_age_days, train.breakdowns, train.build_year) == (1000, 7000, 2, 1950)
    assert not train.stopped

    bus = vehicles[(0, "road", 1)]
    assert (bus.name, bus.cargo, bus.capacities) == ("Bus One", "Passengers", {"Passengers": 31})
    lorry = vehicles[(0, "road", 2)]
    assert lorry.stopped and lorry.cargo == "None" and lorry.capacities == {}   # no capacity at all
    assert lorry.profit_last_year == -2   # fixed point rounds towards minus infinity, as in game


def test_lines_follow_groups_then_routes(save_path):
    snap = sg.parse_snapshot(save_path)
    lines = {(l.company, l.type, l.name): l for l in snap.lines}
    assert set(lines) == {
        (0, "train", "Coal run"),                       # named group
        (0, "road", "Coal, Inc = Pit → Alpha North"),   # ungrouped: by route
        (1, "ship", "Group 2"),                         # unnamed group
    }
    road = lines[(0, "road", "Coal, Inc = Pit → Alpha North")]
    assert sorted(v.name for v in road.vehicles) == ["Bus One", "Road Vehicle #2"]
    assert road.stations == 2

    train = lines[(0, "train", "Coal run")].vehicles[0]
    assert train.route == "Alpha North → Coal, Inc = Pit"   # depot order ignored
    assert lines[(1, "ship", "Group 2")].vehicles[0].route == "No orders"


def test_stations_and_waiting_cargo(save_path):
    snap = sg.parse_snapshot(save_path)
    stations = {s.name: s for s in snap.stations}
    assert set(stations) == {"Alpha North", "Coal, Inc = Pit"}   # no waypoint
    cargo = {c.cargo: c for c in stations["Alpha North"].cargo}
    assert set(cargo) == {"Passengers", "Coal"}                   # mail was never picked up
    assert (cargo["Passengers"].waiting, cargo["Passengers"].rating) == (42, 100)
    assert cargo["Passengers"].days_since_pickup == 10
    assert (cargo["Coal"].waiting, cargo["Coal"].rating) == (305, 20)
    assert stations["Coal, Inc = Pit"].cargo == []
    # What the station consists of, in a fixed order, and the town it belongs to.
    assert stations["Alpha North"].facilities == ("train", "bus", "airport")
    assert stations["Coal, Inc = Pit"].facilities == ("train",)
    assert (stations["Alpha North"].town, stations["Coal, Inc = Pit"].town) == ("Alpha", "Gamma")


def test_finances(save_path):
    snap = sg.parse_snapshot(save_path)
    acme = snap.finances[0]
    assert acme.name == "Acme Transport"
    assert acme.expenses["construction"] == (1, 101)
    assert acme.expenses["train_revenue"] == (8, 108)
    assert acme.expenses["other"] == (13, 113)
    assert acme.delivered == {"Passengers": 120, "Coal": 4500}   # last finished quarter only
    assert snap.finances[1].expenses == {}
    assert snap.game_days == 715495


def test_towns(save_path):
    snap = sg.parse_snapshot(save_path)
    towns = {t.name: t for t in snap.towns}
    assert set(towns) == {"Alpha", "Gamma"}
    alpha = towns["Alpha"]
    assert alpha.is_city and alpha.index == 0
    assert alpha.ratings == {1: -200}                       # only companies the town has rated
    assert alpha.cargo == [sg.Production("Passengers", 100, 40, 100 + 11 * 10, 40 + 11)]
    assert towns["Gamma"].cargo == [] and towns["Gamma"].ratings == {}
    assert snap.paused


def test_industries(save_path):
    snap = sg.parse_snapshot(save_path)
    industries = {i.index: i for i in snap.industries}
    assert (industries[0].name, industries[0].type) == ("Gamma Coal Mine", "Coal Mine")
    assert industries[0].cargo == [sg.Production("Coal", 80, 20, 150, 20)]
    assert (industries[1].name, industries[1].cargo) == ("Alpha Power Station", [])
    assert industries[2].name == "Alpha Industry type 200"
    assert industries[2].cargo[0].cargo == "Cargo 30"


def test_names_the_game_makes_up_follow_the_language(save_path):
    snap = sg.parse_snapshot(save_path, language="cs")
    # Default names are written the Czech way; names a player typed stay.
    assert {s.name for s in snap.stations} == {"Alpha sever", "Coal, Inc = Pit"}
    assert sorted(v.name for v in snap.vehicles) == ["Bus One", "Loď #1", "Silniční vozidlo #2", "Vlak #1"]
    lines = {l.name: l for l in snap.lines}
    assert set(lines) == {"Coal run", "Coal, Inc = Pit → Alpha sever", "Skupina 2"}
    assert lines["Skupina 2"].vehicles[0].route == "Bez příkazů"
    industries = {i.index: i for i in snap.industries}
    assert industries[1].name == "Elektrárna Alpha"
    assert industries[2].name == "Industry type 200 Alpha"       # an unknown type has no Czech name
    # What queries filter on is the same in every language.
    assert industries[1].type == "Power Station"
    assert {v.type for v in snap.vehicles} == {"train", "road", "ship"}
    assert {c.cargo for s in snap.stations for c in s.cargo} == {"Passengers", "Coal"}


def test_every_language_names_the_same_things():
    english = sg.LANGUAGES["en"]
    for code, lang in sg.LANGUAGES.items():
        assert set(lang.station_names) == set(english.station_names), code
        assert set(lang.vehicles) == set(english.vehicles), code
        for fmt in lang.station_names.values():
            assert "{town}" in fmt, (code, fmt)
    assert set(sg.LANGUAGES["cs"].industry_types) == set(sg._INDUSTRY_NAMES)


def test_dashboards_and_bridge_agree_on_czech_industry_names():
    sys.path.insert(0, str(Path(sg.__file__).resolve().parent / "grafana-dashboards"))
    import czech
    names = dict(czech.INDUSTRIES)
    assert names.pop("Houses") == "Domy"
    assert names == sg.LANGUAGES["cs"].industry_types


def test_unknown_language_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="OTTD_LANGUAGE"):
        sg.SaveWatcher(str(tmp_path), lambda lines: True, "g", language="xx")


def test_towns_without_a_readable_name_are_numbered(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(savegame(
        table("CITY", CITY, {4: {"townnametype": 0x20C1, "townnameparts": 99}}),
        table("STNN", STNN, {0: {"facilities": 1, "normal": [{
            "base": [{"town": 5, "string_id": 0x6013}], "goods": []}]}}),
    ))
    snap = sg.parse_snapshot(path)
    assert snap.stations[0].name == "Town #4 Airport"
    assert not snap.towns_named
    assert sg.parse_snapshot(path, language="cs").stations[0].name == "Letiště Město č. 4"


# ---------------------------------------------------------------------------
# NewGRF town names
# ---------------------------------------------------------------------------

def grf(grfid: bytes, *sprites: bytes, container: int = 2, version: int = 8) -> bytes:
    sprites = (b"\x08" + bytes([version]) + grfid + b"Names\0Desc\0",) + sprites
    if container == 2:
        body = b"".join(struct.pack("<I", len(s)) + b"\xff" + s for s in sprites)
        body += struct.pack("<I", 0)
        return b"\x00\x00GRF\x82\x0d\x0a\x1a\x0a" + struct.pack("<I", len(body)) + b"\x00" + body
    return b"".join(struct.pack("<H", len(s)) + b"\xff" + s for s in sprites) + b"\x00\x00"


def town_grf(container: int = 2) -> bytes:
    # Definition 1: a suffix. Definition 0 (final): prefix from bits 0-1,
    # then either a plain ending or definition 1, chosen by bit 2.
    suffix = b"\x0f\x01" + b"\x01" + b"\x02\x03\x01" + b"\x01ville\0" + b"\x01\xc3\x9eb\xc5\x8d\0"
    final = (b"\x0f\x80" + b"\x7fStyle\0\x00"
             + b"\x02"
             + b"\x03\x00\x02" + b"\x01Ka\0" + b"\x02Mi\0" + b"\x01To\0"
             + b"\x02\x02\x01" + b"\x01kyo\0" + b"\x81\x01")
    return grf(b"JTNE", suffix, final, container=container)


@pytest.mark.parametrize("container", [1, 2])
def test_grf_town_names(container):
    names = sg.parse_grf_town_names(town_grf(container))
    assert names.grfid == int.from_bytes(b"JTNE", "little")
    assert names.styles == [0]
    # prefix: bits 0-1 scaled to 4 choices in reverse probability order
    assert names.generate(0, 0b0000) == "Token"[:2] + "bō"
    assert names.generate(0, 0b0011) == "Kabō"
    assert names.generate(0, 0b1001) == "Miville"
    assert names.generate(0, 0b0111) == "Kakyo"
    assert names.generate(5, 0) == ""


def test_grf_without_town_names():
    assert sg.parse_grf_town_names(grf(b"ABCD")) is None
    assert sg.parse_grf_town_names(b"not a grf at all") is None


def test_town_names_are_found_inside_tar_archives(tmp_path):
    newgrf = tmp_path / "newgrf"
    newgrf.mkdir()
    content = town_grf()
    with tarfile.open(newgrf / "4a544e45-Town_Names-1.tar", "w") as tar:
        info = tarfile.TarInfo("Town_Names-1/names.grf")
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))
    (newgrf / "other.grf").write_bytes(grf(b"ABCD"))

    grfid = int.from_bytes(b"JTNE", "little")
    path = tmp_path / "a.sav"
    path.write_bytes(savegame(
        table("NGRF", NGRF, {0: {"filename": "4a544e45-town_names-1.tar/town_names-1/names.grf",
                                 "ident.grfid": grfid}}),
        table("CITY", CITY, {0: {"townnamegrfid": grfid, "townnameparts": 0b0111}}),
        table("STNN", STNN, {0: {"facilities": 1, "normal": [{
            "base": [{"town": 1, "string_id": 0x6016}], "goods": []}]}}),
    ))
    snap = sg.parse_snapshot(path, sg.NewGrfCache(newgrf))
    assert snap.stations[0].name == "Kakyo Docks"
    assert snap.towns_named

    # Without the NewGRF directory the station is still reported.
    snap = sg.parse_snapshot(path, sg.NewGrfCache(None))
    assert snap.stations[0].name == "Town #0 Docks"


# ---------------------------------------------------------------------------
# Houses: town population and what towns accept
# ---------------------------------------------------------------------------

HOUSE_GRFID = int.from_bytes(b"HOUS", "little")


def house_grf() -> bytes:
    """A house set. Action 00: feature, properties, houses, first id, then per
    property its number and one value per house."""
    cargo_table = b"\x00\x08\x01\x03\x00" + b"\x09" + b"PASS" + b"GOOD" + b"BEER"
    # "Disable the built-in house 5", and a property for a house not defined yet.
    not_a_house = b"\x00\x07\x02\x01\x05" + b"\x08\xff" + b"\x0b\x63"
    office = (b"\x00\x07\x06\x01\x04"
              + b"\x08\x00"                          # stands in for the tall office block
              + b"\x0b\x32"                          # population 50
              + b"\x20\x02\x00\x01"                  # watched cargoes: skipped
              + b"\x24\x01\x00\x07\x00"              # badges: skipped
              + b"\x23\x03\x00\x08\x02\x08\x01\x08"  # accepts PASS 8, BEER 8, GOOD 8
              + b"\x15\x03")                         # and replaces the built-in church
    shrines = (b"\x00\x07\x04\x02\x05"
               + b"\x08\x03\x03"                     # both stand in for the church
               + b"\x0d\x04\x02"                     # passengers
               + b"\x0e\x02\x00"                     # mail
               + b"\x0f\xfd\x03")                    # third cargo: 3 of food, 3 of goods
    relabel = b"\x00\x07\x01\x01\x06" + b"\x1e\x01\x00\x09\x00"   # GOOD, PASS, no such cargo
    unknown = b"\x00\x07\x02\x01\x07" + b"\x08\x00" + b"\x7f\x01"  # a property from the future
    late = b"\x00\x07\x01\x01\x08" + b"\x08\x03"
    return grf(b"HOUS", cargo_table, not_a_house, office, shrines, relabel, unknown, late)


def test_grf_houses():
    houses = sg.parse_grf_houses(house_grf())
    assert houses.grfid == HOUSE_GRFID
    assert sorted(houses.houses) == [4, 5, 6, 7, 8]
    assert houses.overrides == {3: 4}
    assert houses.houses[4].population == 50
    assert houses.houses[4].accepts == [["PASS", 8], ["BEER", 8], ["GOOD", 8]]
    assert houses.houses[5].population == 5              # copied from the church
    assert houses.houses[5].accepts == [["PASS", 4], ["MAIL", 2], ["*food", 3]]
    assert houses.houses[6].accepts == [["GOOD", 2], ["PASS", 0], ["*goods", 0]]
    # What was read before the unknown property stays, and so do later sprites.
    assert houses.houses[7].population == 187
    assert houses.houses[8].accepts == [["PASS", 2], ["MAIL", 0], ["GOOD", 0]]


def test_grf_houses_without_a_cargo_table_use_default_cargo_numbers():
    houses = sg.parse_grf_houses(grf(b"HOUS", b"\x00\x07\x02\x01\x00" + b"\x08\x00"
                                     + b"\x23\x02\x00\x08\x0c\x04"))
    assert houses.houses[0].accepts == [[("bit", 0), 8], [("bit", 12), 4]]
    assert sg.parse_grf_houses(grf(b"ABCD")) is None
    assert sg.parse_grf_houses(town_grf()) is None


def test_built_in_house_table():
    assert len(sg.ORIGINAL_HOUSES) == sg.NEW_HOUSE_OFFSET == 110
    assert sg.ORIGINAL_HOUSES[0].population == 187
    assert sg.ORIGINAL_HOUSES[0].accepts == [["PASS", 8], ["MAIL", 3], ["GOOD", 4]]
    assert sg.ORIGINAL_HOUSES[109].accepts == [["PASS", 3], ["MAIL", 2], ["FZDR", 4]]


@pytest.mark.parametrize("landscape,custom,cargo,name", [
    (0, False, "GOOD", "Goods"), (0, False, "FOOD", None), (0, False, "*food", None),
    (1, False, "*food", "Food"), (1, False, ("bit", 12), "Food"), (1, False, ("slot", 10), "Food"),
    (1, False, ("bit", 15), None), (1, False, ("slot", 40), None), (1, False, None, None),
    (3, False, "*goods", "Sweets"), (3, False, "*food", "Fizzy Drinks"), (3, False, "GOOD", None),
    # An industry set replaces the cargo table: only the label is known.
    (0, True, "BEER", "BEER"), (0, True, "*goods", "GOOD"), (0, True, ("bit", 0), None),
])
def test_house_cargo_names(landscape, custom, cargo, name):
    chunks = {"PATS": {0: {"game_creation.landscape": landscape}}, "IIDS": {0: {}} if custom else {}}
    assert sg._house_cargo_names(chunks)(cargo) == name


def test_best_spot_is_what_one_small_station_covers():
    size = 16
    tiles = {y * size + x: amount for (x, y), amount in {
        (0, 0): 1, (6, 0): 2, (7, 0): 4, (3, 6): 8, (0, 9): 16, (15, 3): 32, (9, 15): 64}.items()}

    def brute_force(radius):
        best = 0
        for cy in range(size):
            for cx in range(size):
                best = max(best, sum(amount for tile, amount in tiles.items()
                                     if abs(tile % size - cx) <= radius and abs(tile // size - cy) <= radius))
        return best

    for radius in (0, 1, 3, 4, 9):
        assert sg._best_spot(tiles, size, radius) == brute_force(radius)
    # A stop covers seven by seven tiles: columns 1 to 7 here, not 0 to 7.
    assert sg._best_spot({0: 1, 6: 2, 7: 4}, size, 3) == 6
    assert sg._best_spot({15: 5, 16: 5}, size, 3) == 5    # the map does not wrap around
    assert sg._best_spot({}, size, 3) == 0


def house_map(houses: dict, size: int = 16, version: int = 368) -> list[bytes]:
    """houses: {(x, y): (town, house id, completed)}"""
    n = size * size
    types, m2, m3, m4, m8 = bytearray(n), bytearray(2 * n), bytearray(n), bytearray(n), bytearray(2 * n)
    types[5], m2[10:12] = 0x21, b"\x00\x00"      # a road owned by town 0 is not a house
    for (x, y), (town, house_id, completed) in houses.items():
        tile = y * size + x
        types[tile] = 0x32
        m2[2 * tile:2 * tile + 2] = struct.pack(">H", town)
        m3[tile] = 0x80 if completed else 0x10
        if version >= 348:
            m8[2 * tile:2 * tile + 2] = struct.pack(">H", 0xF000 | house_id)
        else:
            m4[tile] = house_id & 0xFF
            m3[tile] |= (house_id >> 8) << 6
    return [table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}}),
            riff("MAPT", bytes(types)), riff("MAP2", bytes(m2)), riff("M3LO", bytes(m3)),
            riff("M3HI", bytes(m4)), riff("MAP8", bytes(m8))]


def town_save() -> bytes:
    return savegame(
        *house_map({
            (2, 2): (0, 0, True),      # tall office block: 187 people, 8/8 passengers, 3 mail, 4 goods
            (3, 2): (0, 0, False),     # the same, still being built: accepts, but nobody lives there
            (10, 2): (0, 3, True),     # a church, which the house set replaces by its office
            (2, 10): (0, 37, True),    # a sub-arctic house: 15 people, 3 passengers, 1 mail, 1 food
            (12, 12): (2, 110, True),  # house set: 4 passengers, 2 mail, 3 food
            (13, 12): (2, 111, True),  # house set: 2 goods
            (0, 15): (9, 0, True),     # no such town
        }),
        table("PATS", PATS, {0: {"game_creation.landscape": 0}}),
        table("NGRF", NGRF, {0: {"filename": "houses.grf", "ident.grfid": HOUSE_GRFID}}),
        table("HIDS", HIDS, {110: {"grfid": HOUSE_GRFID, "entity_id": 5, "substitute_id": 3},
                             111: {"grfid": HOUSE_GRFID, "entity_id": 6, "substitute_id": 3}}),
        table("CITY", CITY_16, {
            0: {"name": "Alpha", "accepted": [
                {"cargo": 5, "history": [{"accepted": a} for a in (7, 30, 20, *[1] * 11, 999)]},
                {"cargo": 1, "history": [{"accepted": 4}, {"accepted": 4}]},   # not to houses
            ]},
            2: {"name": "Gamma"},
        }),
        table("INDY", INDY_16, {
            0: {"town": 1, "type": 1, "accepted": [
                {"cargo": 1, "history": [{"accepted": 5}, {"accepted": 40}, {"accepted": 60}]}]},
            1: {"town": 1, "type": 1, "accepted": [{"cargo": 1}]},             # nothing delivered yet
            2: {"town": 3, "type": 6, "accepted": [{"cargo": 4}, {"cargo": 6}, {"cargo": 9},
                                                   {"cargo": 0xFF}]},
            3: {"town": 9, "type": 1, "accepted": [{"cargo": 1}]},             # no such town
        }),
    )


def acceptance(town) -> list[tuple]:
    return [(a.cargo, a.acceptor, a.acceptance, a.count, a.delivered_last_month, a.delivered_year)
            for a in town.accepts]


def test_town_population_and_acceptance(tmp_path):
    newgrf = tmp_path / "newgrf"
    newgrf.mkdir()
    (newgrf / "houses.grf").write_bytes(house_grf())
    path = tmp_path / "a.sav"
    path.write_bytes(town_save())
    snap = sg.parse_snapshot(path, sg.NewGrfCache(newgrf))
    alpha, gamma = snap.towns

    assert snap.houses == 6 and snap.houses_known
    assert (alpha.population, alpha.houses) == (187 + 50 + 15, 4)
    assert acceptance(alpha) == [
        # The two office tiles are next to each other; the third goods house is too far away.
        ("Goods", "Houses", 8, 3, 30, 60),
        ("Mail", "Houses", 6, 3, 0, 0),
        ("Passengers", "Houses", 16, 4, 0, 0),
        ("Coal", "Power Station", 8, 2, 40, 100),
    ]
    assert (gamma.population, gamma.houses) == (10, 2)
    assert acceptance(gamma) == [
        ("Goods", "Houses", 2, 1, 0, 0),
        ("Mail", "Houses", 2, 1, 0, 0),
        ("Passengers", "Houses", 4, 1, 0, 0),
        ("Grain", "Factory", 8, 1, 0, 0),
        ("Livestock", "Factory", 8, 1, 0, 0),
        ("Steel", "Factory", 8, 1, 0, 0),
    ]

    lines = sg.snapshot_to_lines(snap, "g", "5")
    assert "openttd_town,game=g,town=Alpha,town_id=0 population=252i,houses=4i,is_city=0i 5" in lines
    assert ("openttd_town_acceptance,game=g,town=Alpha,town_id=0,cargo=Goods,kind=houses,acceptor=Houses "
            "acceptance=8i,count=3i,delivered_last_month=30i,delivered_year=60i,population=252i 5") in lines
    assert ("openttd_town_acceptance,game=g,town=Alpha,town_id=0,cargo=Coal,kind=industry,"
            "acceptor=Power\\ Station "
            "acceptance=8i,count=2i,delivered_last_month=40i,delivered_year=100i,population=252i 5") in lines
    assert lines[-1].endswith(",houses=6i,houses_known=1i,links=0i 5")


def test_unknown_house_set_reports_no_house_acceptance(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(town_save())
    snap = sg.parse_snapshot(path)          # the house set is not available
    alpha, gamma = snap.towns
    assert snap.houses == 6 and not snap.houses_known
    assert (alpha.population, alpha.houses) == (0, 4)
    # A guess would be wrong; industries do not depend on the house set.
    assert acceptance(alpha) == [("Coal", "Power Station", 8, 2, 40, 100)]
    assert [a.acceptor for a in gamma.accepts] == ["Factory"] * 3
    lines = sg.snapshot_to_lines(snap, "g", "5")
    assert not [l for l in lines if l.startswith("openttd_town,") or "kind=houses" in l]
    assert lines[-1].endswith(",houses=6i,houses_known=0i,links=0i 5")


def test_house_ids_of_older_savegames(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(savegame(
        *house_map({(1, 1): (0, 0, True), (2, 1): (0, 3, True)}, version=340),
        table("CITY", CITY, {0: {"name": "Alpha"}}),
        version=340,
    ))
    snap = sg.parse_snapshot(path)
    assert snap.towns[0].population == 187 + 5
    assert acceptance(snap.towns[0]) == [("Goods", "Houses", 4, 1, 0, 0), ("Mail", "Houses", 3, 1, 0, 0),
                                         ("Passengers", "Houses", 10, 2, 0, 0)]


def test_map_of_the_wrong_size_is_ignored(tmp_path):
    path = tmp_path / "a.sav"
    chunks = house_map({(1, 1): (0, 0, True)})
    path.write_bytes(savegame(chunks[0], riff("MAPT", b"\x30" * 10), *chunks[2:],
                              table("CITY", CITY, {0: {"name": "Alpha"}})))
    snap = sg.parse_snapshot(path)
    assert snap.houses == 0 and snap.towns[0].accepts == []


# ---------------------------------------------------------------------------
# Positions and the map
# ---------------------------------------------------------------------------

PLACED_COMMON = COMMON + [("x_pos", "i32"), ("y_pos", "i32"), ("breakdown_ctr", "u8")]


def placed_save(size: int = 64) -> bytes:
    n = size * size
    types = bytearray(n)
    types[5 * size + 3] = 0x10          # a railway under the station sign
    return savegame(
        table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}}),
        riff("MAPT", bytes(types)), riff("MAPH", bytes(n)), riff("MAP5", bytes(n)),
        table("PATS", PATS, {0: {"game_creation.landscape": 0}}),
        table("CITY", CITY + [("xy", "u32")], {
            0: {"name": "Alpha", "xy": 10 * size + 20, "have_ratings": 1, "ratings": [300] + [0] * 14,
                "supplied": [{"cargo": 0, "history": months((0, 0), (5, 1))}]}}),
        table("INDY", INDY + [("location.tile", "u32"), ("location.w", "u8"), ("location.h", "u8")], {
            0: {"town": 1, "type": 0, "location.tile": 30 * size + 40, "location.w": 4, "location.h": 3,
                "produced": [{"cargo": 1, "history": months((0, 0), (8, 2))}]}}),
        table("STNN", STNN, {
            0: {"facilities": 1, "normal": [{"base": [{"xy": 5 * size + 3, "town": 1, "name": "Halt", "owner": 0}],
                                             "goods": [{"status": 2, "rating": 255}]}]}}),
        table("VEHS", [("type", "u8"), ("train", [("common", PLACED_COMMON)])], {
            # A vehicle counts sixteenths of a tile.
            0: vehicle("train", unitnumber=1, owner=0, x_pos=16 * 3 + 8, y_pos=16 * 5 + 4, breakdown_ctr=1),
            1: vehicle("train", unitnumber=2, owner=0, x_pos=0, y_pos=0, breakdown_ctr=2),
        }, sparse=True),
    )


def test_everything_has_a_position(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(placed_save())
    snap = sg.parse_snapshot(path)
    assert snap.towns[0].position == (20.5, 10.5)
    assert snap.industries[0].position == (42.0, 31.5)      # the middle of its 4 x 3 tiles
    assert snap.stations[0].position == (3.5, 5.5)
    assert [(v.position, v.broken_down) for v in snap.vehicles] == [((3.5, 5.25), True), ((0.0, 0.0), False)]
    assert snap.terrain[5 * 64 + 3] == worldmap.RAIL and snap.terrain[0] == worldmap.LAND

    lines = sg.snapshot_to_lines(snap, "g", "5")
    lon, lat = snap.projection.lonlat(3.5, 5.5)
    placed = f",lon={lon:.5f},lat={lat:.5f},tile_x=3i,tile_y=5i 5"
    station = next(l for l in lines if l.startswith("openttd_station,"))
    assert station.endswith("rating_avg=100i" + placed)
    assert next(l for l in lines if l.startswith("openttd_station_cargo,")).endswith(placed)
    train = next(l for l in lines if "vehicle=Train\\ #1," in l)
    lon, lat = snap.projection.lonlat(3.5, 5.25)                     # on the station's tile
    assert train.endswith(f"broken_down=1i,build_year=0i,lon={lon:.5f},lat={lat:.5f},tile_x=3i,tile_y=5i 5")
    lon, lat = snap.projection.lonlat(20.5, 10.5)
    town = f",lon={lon:.5f},lat={lat:.5f},tile_x=20i,tile_y=10i 5"
    assert next(l for l in lines if l.startswith("openttd_town_cargo,")).endswith("is_city=0i" + town)
    assert next(l for l in lines if l.startswith("openttd_town_rating,")).endswith("rating=300i" + town)
    lon, lat = snap.projection.lonlat(42.0, 31.5)
    assert next(l for l in lines if l.startswith("openttd_industry_cargo,")).endswith(
        f"transported_year=2i,lon={lon:.5f},lat={lat:.5f},tile_x=42i,tile_y=31i 5")
    # Positions are numbers with a decimal point, so the field is a float from the first write on.
    assert all(part.split("=")[1].count(".") == 1 for l in lines for part in l.split(",")
               if part.startswith(("lon=", "lat=")))


def test_a_save_without_a_map_has_no_positions(save_path):
    snap = sg.parse_snapshot(save_path)
    assert snap.projection is None and snap.terrain == b""
    assert not [l for l in sg.snapshot_to_lines(snap, "g", "5") if "lon=" in l or "tile_x=" in l]


def routed_save(size: int = 64) -> bytes:
    """Three stations and a waypoint, and lines between them."""
    n = size * size

    def stop(name, x, y):
        return {"base": [{"xy": y * size + x, "town": 1, "name": name, "owner": 0}]}

    def go(dest, kind=1):
        return {"type": kind, "dest": dest}

    return savegame(
        table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}}),
        riff("MAPT", bytes(n)), riff("MAPH", bytes(n)), riff("MAP5", bytes(n)),
        table("PATS", PATS, {0: {"game_creation.landscape": 0}}),
        table("CITY", CITY, {0: {"name": "Alpha"}}),
        table("STNN", STNN, {
            0: {"facilities": 1, "normal": [stop("Halt", 3, 5)]},
            1: {"facilities": 1, "normal": [stop("Far", 40, 20)]},
            2: {"facilities": 0x80, "waypoint": [stop("Bend", 20, 8)]},
            3: {"facilities": 4, "normal": [stop("Side", 10, 50)]}}),
        table("ORDL", ORDL, {
            # By the waypoint, with a depot visit and non-stop flags on the way.
            0: {"orders": [go(0), go(2, 6), go(1, 0x21), go(9, 2)]},
            1: {"orders": [go(1), go(0)]},                  # straight there and back
            2: {"orders": [go(3), go(0), go(3), go(0)]},
            3: {"orders": [go(0), go(7)]},                  # to a station that is gone
            4: {"orders": [go(0, 8), go(3, 8)]},            # only the stops it made by itself
        }),
        table("GRPS", GRPS, {0: {"name": "Main", "owner": 0, "number": 1}}),
        table("VEHS", VEHS, {
            0: vehicle("train", unitnumber=1, owner=0, orders=1, group_id=0, age=900,
                       profit_last_year=money(-50)),
            1: vehicle("train", unitnumber=2, owner=0, orders=2, group_id=0, profit_last_year=money(20)),
            2: vehicle("roadveh", unitnumber=1, owner=0, orders=3, group_id=0xFFFE),
            3: vehicle("ship", unitnumber=1, owner=0, orders=4, group_id=0xFFFE),
            4: vehicle("aircraft", unitnumber=1, owner=0, orders=5, group_id=0xFFFE),
        }, sparse=True),
    )


def test_lines_know_the_way_they_go(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(routed_save())
    snap = sg.parse_snapshot(path)
    legs = {line.name: [(l.origin, l.destination) for l in line.legs] for line in snap.lines}
    assert legs == {
        # Both order lists of the group; Far to Halt is in each and counts once.
        "Main": [("Halt", "Bend"), ("Bend", "Far"), ("Far", "Halt")],
        "Side → Halt": [("Side", "Halt")],              # there and back is one leg
        "Halt → Station #7": [],                        # nowhere to draw the other end
        "Halt → Side": [("Halt", "Side")],
    }
    main = next(line for line in snap.lines if line.name == "Main")
    assert (main.legs[0].start, main.legs[0].end) == ((3.5, 5.5), (20.5, 8.5))

    # A hop is from a stop to the next one, by whatever way: no waypoint, and
    # there and back are two.
    assert {line.name: line.hops for line in snap.lines} == {
        "Main": [("Halt", "Far"), ("Far", "Halt")],
        "Side → Halt": [("Side", "Halt"), ("Halt", "Side")],
        "Halt → Station #7": [],
        "Halt → Side": [("Halt", "Side"), ("Side", "Halt")],
    }
    hops = [l for l in sg.snapshot_to_lines(snap, "g", "5") if l.startswith("openttd_line_hop,")]
    assert len(hops) == 6
    assert hops[0] == ("openttd_line_hop,game=g,company_id=0,company_name=Company\\ 1,vehicle_type=train,"
                       "line=Main,cargo=None,origin=Halt,destination=Far vehicles=2i 5")

    lines = [l for l in sg.snapshot_to_lines(snap, "g", "5") if l.startswith("openttd_line_leg,")]
    assert len(lines) == 5
    lon, lat = snap.projection.lonlat(3.5, 5.5)
    lon2, lat2 = snap.projection.lonlat(20.5, 8.5)
    middle = snap.projection.lonlat(12.0, 7.0)
    assert lines[0] == (
        "openttd_line_leg,game=g,company_id=0,company_name=Company\\ 1,vehicle_type=train,line=Main,"
        "cargo=None,origin=Halt,destination=Bend vehicles=2i,profit_this_year=0i,profit_last_year=-30i,"
        "vehicles_losing=1i,oldest_vehicle_days=900i,"
        f"from_lon={lon:.5f},from_lat={lat:.5f},to_lon={lon2:.5f},to_lat={lat2:.5f},"
        f"lon={middle[0]:.5f},lat={middle[1]:.5f} 5")


def railway_save(size: int = 64) -> bytes:
    """Two stations with a bend of track between them, and a third that only a ship calls at."""
    n = size * size
    types, m2, m5, m6 = bytearray(n), bytearray(2 * n), bytearray(n), bytearray(n)

    def put(x, y, kind, value, station=None):
        tile = y * size + x
        types[tile], m5[tile] = kind << 4, value
        if station is not None:
            m2[2 * tile:2 * tile + 2] = station.to_bytes(2, "big")

    def stop(name, x, y):
        return {"facilities": 1, "normal": [{"base": [{"xy": y * size + x, "town": 1, "name": name, "owner": 0}]}]}

    put(3, 5, 5, 0, station=0)                  # a platform along x
    for x in range(4, 10):
        put(x, 5, 1, 1)                         # track along x
    put(10, 5, 1, 32)                           # bends towards higher y
    for y in range(6, 9):
        put(10, y, 1, 2)                        # track along y
    put(10, 9, 5, 1, station=1)                 # a platform along y
    return savegame(
        table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}}),
        riff("MAPT", bytes(types)), riff("MAPH", bytes(n)), riff("MAP2", bytes(m2)), riff("M3LO", bytes(n)),
        riff("MAP5", bytes(m5)), riff("MAPE", bytes(m6)),
        table("PATS", PATS, {0: {"game_creation.landscape": 0}}),
        table("CITY", CITY, {0: {"name": "Alpha"}}),
        table("STNN", STNN, {0: stop("West", 3, 5), 1: stop("South", 10, 9), 2: stop("Quay", 30, 30)}),
        table("ORDL", ORDL, {0: {"orders": [{"type": 1, "dest": 0}, {"type": 1, "dest": 1}]},
                             1: {"orders": [{"type": 1, "dest": 0}, {"type": 1, "dest": 2}]}}),
        table("VEHS", VEHS, {
            0: vehicle("train", unitnumber=1, owner=0, orders=1, group_id=0xFFFE),
            1: vehicle("ship", unitnumber=1, owner=0, orders=2, group_id=0xFFFE),
            2: vehicle("train", unitnumber=2, owner=0, orders=2, group_id=0xFFFE),
        }, sparse=True),
    )


def test_trains_follow_the_rails(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(railway_save())
    snap = sg.parse_snapshot(path)
    paths = {(line.type, line.name): [leg.path for leg in line.legs] for line in snap.lines}
    assert paths == {
        # Along the track, cutting the corner of the tile where it bends.
        ("train", "West → South"): [((3.5, 5.5), (10.0, 5.5), (10.5, 6.0), (10.5, 9.5))],
        ("ship", "West → Quay"): [((3.5, 5.5), (30.5, 30.5))],         # a ship goes straight
        ("train", "West → Quay"): [((3.5, 5.5), (30.5, 30.5))],        # and so does a train without a way
    }

    lines = sg.snapshot_to_lines(snap, "g", "5")
    place = snap.projection.lonlat
    pieces = [l for l in lines if l.startswith("openttd_line_path,") and "line=West\\ →\\ South," in l]
    assert [l.split(",piece=")[1][:4] for l in pieces] == ["0000", "0001", "0002"]
    (lon, lat), (lon2, lat2) = place(10.0, 5.5), place(10.5, 6.0)
    assert pieces[1].endswith(
        "profit_this_year=0i,profit_last_year=0i,vehicles_losing=0i,oldest_vehicle_days=0i,"
        f"from_lon={lon:.5f},from_lat={lat:.5f},to_lon={lon2:.5f},to_lat={lat2:.5f} 5")
    assert len([l for l in lines if l.startswith("openttd_line_path,")]) == 5

    # The dot of a leg sits half way along its way, not between its ends.
    leg = next(l for l in lines if l.startswith("openttd_line_leg,") and "line=West\\ →\\ South," in l)
    lon, lat = place(*routing.middle([(3.5, 5.5), (10.0, 5.5), (10.5, 6.0), (10.5, 9.5)]))
    assert leg.endswith(f",lon={lon:.5f},lat={lat:.5f} 5")


def test_a_save_without_a_map_has_no_legs(save_path):
    snap = sg.parse_snapshot(save_path)
    assert all(not line.legs for line in snap.lines)
    assert not [l for l in sg.snapshot_to_lines(snap, "g", "5")
                if l.startswith(("openttd_line_leg,", "openttd_line_path,"))]


# ---------------------------------------------------------------------------
# Cargo distribution: the link graph and where waiting cargo goes next
# ---------------------------------------------------------------------------

LINK_GOODS = [("status", "u8"), ("rating", "u8"), ("link_graph", "u16"), ("node", "u16"),
              ("cargo", [("first", "u16"), ("second", "u32[]")]),
              ("flow", [("source", "u16"), ("via", "u16"), ("share", "u32"), ("restricted", "u8")])]
LINK_STNN = [("facilities", "u8"), ("normal", [("base", BASE), ("goods", LINK_GOODS)]),
             ("waypoint", [("base", BASE)])]
LGRP = [("last_compression", "i32"), ("cargo", "u8"),
        ("nodes", [("supply", "u32"), ("station", "u16"),
                   ("edges", [("capacity", "u32"), ("usage", "u32"), ("travel_time_sum", "u64"),
                              ("dest_node", "u16")])])]
LINK_PATS = PATS + [(f"linkgraph.distribution_{kind}", "u8") for kind in sg.DISTRIBUTION_SETTINGS]
ANY_STATION = 0xFFFF


def linked_save(size: int = 0, settings: bool = True) -> bytes:
    """Three stations with passengers (cargo 0) between them, in one link graph
    that was last compressed 59 days ago: what it has added up is two months' worth."""
    def stop(name, x, y, goods):
        return {"facilities": 4, "normal": [{"base": [{"xy": y * size + x, "town": 1, "name": name, "owner": 0}],
                                             "goods": [goods]}]}

    def edge(to, capacity, usage, ticks):
        return {"dest_node": to, "capacity": capacity, "usage": usage, "travel_time_sum": ticks}

    world = [table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}}),
             riff("MAPT", bytes(size * size)), riff("MAPH", bytes(size * size)),
             riff("MAP5", bytes(size * size))] if size else []
    return savegame(
        *world,
        table("DATE", DATE + [("economy_date", "i32")], {0: {"date": 2000, "economy_date": 1059}}),
        table("PATS", LINK_PATS if settings else PATS,
              {0: {"linkgraph.distribution_pax": 1, "linkgraph.distribution_mail": 2}}),
        table("CITY", CITY, {0: {"name": "Alpha"}}),
        table("CAPA", CAPA + [("source", "u16")], {
            0: {"count": 30, "source": 0}, 1: {"count": 12, "source": 2},   # the 12 came from Far
            2: {"count": 5, "source": 0}, 3: {"count": 9, "source": 1}, 4: {"count": 4, "source": 1}}),
        table("STNN", LINK_STNN, {
            0: stop("Hub", 4, 4, {
                "status": 2, "rating": 255, "link_graph": 3, "node": 1,
                "cargo": [{"first": 1, "second": [1, 2]}, {"first": ANY_STATION, "second": [3]}],
                "flow": [{"source": 0, "via": 1, "share": 70}, {"source": 2, "via": 1, "share": 20},
                         {"source": 0, "via": 2, "share": 40}, {"source": 1, "via": 0, "share": 15}]}),
            1: stop("Near", 10, 4, {
                "status": 2, "rating": 128, "link_graph": 3, "node": 0,
                # For a station no link leads to any more, and for one that is gone.
                "cargo": [{"first": 2, "second": [4]}, {"first": 7, "second": [5]}]}),
            # It says it is another node than the one the graph has it at.
            2: stop("Far", 40, 20, {"status": 2, "rating": 128, "link_graph": 3, "node": 5})}),
        table("LGRP", LGRP, {3: {"last_compression": 1000, "cargo": 0, "nodes": [
            {"supply": 100, "station": 1, "edges": [edge(1, 90, 45, 90 * 74 * 3)]},
            {"supply": 400, "station": 0, "edges": [edge(0, 200, 150, 200 * 74 * 8), edge(2, 60, 0, 60 * 74 * 20),
                                                    edge(1, 50, 50, 0), edge(9, 50, 50, 0)]},
            {"supply": 50, "station": 2, "edges": [edge(1, 80, 80, 80 * 74)]}]}}),
        table("ORDL", ORDL, {}), table("GRPS", GRPS, {}), table("VEHS", VEHS, {}),
    )


def test_links_of_the_cargo_distribution(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(linked_save())
    snap = sg.parse_snapshot(path)
    assert snap.distribution == {"pax": 1, "mail": 2, "armoured": 0, "default": 0}
    links = {(l.origin, l.destination): l for l in snap.links}
    # Far disowns its node, so its link is left out; so are a link of a station
    # to itself and one to a node the graph does not have.
    assert set(links) == {("Near", "Hub"), ("Hub", "Near"), ("Hub", "Far"), ("Near", "Far")}
    there = links["Hub", "Near"]
    # Half of what two months added up; the plan is what the flows send that way.
    assert (there.capacity, there.usage, there.planned, there.waiting) == (100, 75, 90, 42)
    assert (there.travel_days, there.linked, there.cargo, there.company) == (8, True, "Passengers", 0)
    assert (links["Hub", "Far"].capacity, links["Hub", "Far"].usage, links["Hub", "Far"].planned) == (30, 0, 40)
    assert (links["Hub", "Far"].waiting, links["Hub", "Far"].travel_days) == (0, 20)
    assert (links["Near", "Hub"].capacity, links["Near", "Hub"].planned) == (45, 0)
    # Cargo waits for a link the game no longer has.
    gone = links["Near", "Far"]
    assert (gone.linked, gone.waiting, gone.capacity, gone.planned) == (False, 9, 0, 0)

    cargo = {s.name: s.cargo[0] for s in snap.stations}
    hub = cargo["Hub"]
    # 47 wait: 5 of them for any station, 12 came from elsewhere.
    assert (hub.waiting, hub.unrouted, hub.transfer, hub.supply) == (47, 5, 12, 200)
    # The 4 for the station that is gone still wait, for no link.
    assert (cargo["Near"].waiting, cargo["Near"].unrouted, cargo["Near"].transfer, cargo["Near"].supply) \
        == (13, 0, 0, 50)
    assert cargo["Far"].supply is None

    lines = sg.snapshot_to_lines(snap, "g", "5")
    assert [l for l in lines if l.startswith("openttd_link,")][1] == (
        "openttd_link,game=g,company_id=0,company_name=Company\\ 1,cargo=Passengers,origin=Hub,"
        "destination=Near capacity=100i,usage=75i,planned=90i,waiting=42i,travel_days=8i,linked=1i 5")
    assert ("openttd_link,game=g,company_id=0,company_name=Company\\ 1,cargo=Passengers,origin=Near,"
            "destination=Far capacity=0i,usage=0i,planned=0i,waiting=9i,travel_days=0i,linked=0i 5") in lines
    assert next(l for l in lines if l.startswith("openttd_station_cargo,") and "station=Hub," in l).endswith(
        " waiting=47i,rating=100i,days_since_pickup=0i,unrouted=5i,transfer=12i,supply=200i 5")
    assert next(l for l in lines if l.startswith("openttd_station_cargo,") and "station=Far," in l).endswith(
        "days_since_pickup=0i,unrouted=0i,transfer=0i 5")
    assert next(l for l in lines if l.startswith("openttd_savegame,")).endswith(
        ",links=3i,distribution_pax=1i,distribution_mail=2i,distribution_armoured=0i,distribution_default=0i 5")


def test_links_are_placed_on_the_map(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(linked_save(size=64))
    snap = sg.parse_snapshot(path)
    there = next(l for l in snap.links if (l.origin, l.destination) == ("Hub", "Near"))
    assert (there.start, there.end) == ((4.5, 4.5), (10.5, 4.5))
    line = next(l for l in sg.snapshot_to_lines(snap, "g", "5")
                if l.startswith("openttd_link,") and "origin=Hub,destination=Near " in l)
    (lon, lat), (lon2, lat2) = snap.projection.lonlat(4.5, 4.5), snap.projection.lonlat(10.5, 4.5)
    dot = snap.projection.lonlat(6.5, 4.5)       # a third of the way, clear of the dot of the way back
    assert line.endswith(f"linked=1i,from_lon={lon:.5f},from_lat={lat:.5f},to_lon={lon2:.5f},to_lat={lat2:.5f},"
                         f"lon={dot[0]:.5f},lat={dot[1]:.5f} 5")


def test_a_game_that_hands_cargo_out_manually(save_path, tmp_path):
    # All cargo waits for any station but what the sample has a next station for,
    # and a savegame without the settings says nothing about the distribution.
    snap = sg.parse_snapshot(save_path)
    assert snap.distribution == {}
    assert [(l.origin, l.destination, l.cargo, l.waiting, l.linked) for l in snap.links] == [
        ("Alpha North", "Coal, Inc = Pit", "Passengers", 42, False),
        ("Alpha North", "Coal, Inc = Pit", "Coal", 300, False)]
    cargo = {c.cargo: c for c in snap.stations[0].cargo}
    assert (cargo["Coal"].unrouted, cargo["Coal"].transfer, cargo["Coal"].supply) == (0, None, None)
    line = next(l for l in sg.snapshot_to_lines(snap, "g", "5") if l.startswith("openttd_station_cargo,"))
    assert line.endswith("days_since_pickup=10i,unrouted=0i 5")

    path = tmp_path / "b.sav"
    path.write_bytes(linked_save(settings=False))
    assert sg.parse_snapshot(path).distribution == {}


# ---------------------------------------------------------------------------
# Subsidies
# ---------------------------------------------------------------------------

SUBS = [("cargo_type", "u8"), ("remaining", "u16"), ("awarded", "u8"), ("src_type", "u8"),
        ("dst_type", "u8"), ("src", "u16"), ("dst", "u16")]
PLACED_CITY = CITY + [("xy", "u32")]
PLACED_INDY = INDY + [("location.tile", "u32"), ("location.w", "u8"), ("location.h", "u8")]
INDUSTRY, TOWN = 0, 1


def subsidy_save(size: int = 64, multiplier: int | None = None) -> bytes:
    chunks = [table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}})] if size else []
    settings, values = PATS, {"game_creation.landscape": 0}
    if multiplier is not None:
        settings = PATS + [("difficulty.subsidy_multiplier", "u8")]
        values["difficulty.subsidy_multiplier"] = multiplier
    return savegame(
        *chunks,
        table("PATS", settings, {0: values}),
        table("CITY", PLACED_CITY, {0: {"name": "Alpha", "xy": 10 * size + 20},
                                    2: {"name": "Gamma", "xy": 50 * size + 8}}),
        table("INDY", PLACED_INDY, {
            3: {"town": 3, "type": 0, "location.tile": 30 * size + 40, "location.w": 4, "location.h": 3}}),
        table("PLYR", PLYR, {1: {"name": "Boats = Us"}}),
        table("SUBS", SUBS, {
            0: {"cargo_type": 0, "remaining": 9, "awarded": 0xFF, "src_type": TOWN, "dst_type": TOWN,
                "src": 0, "dst": 2},
            1: {"cargo_type": 1, "remaining": 23, "awarded": 1, "src_type": INDUSTRY, "dst_type": TOWN,
                "src": 3, "dst": 0},
            # A town that is gone, and a kind of place no subsidy goes to.
            2: {"cargo_type": 0, "remaining": 5, "awarded": 0xFF, "src_type": TOWN, "dst_type": TOWN,
                "src": 0, "dst": 7},
            4: {"cargo_type": 0, "remaining": 5, "awarded": 0xFF, "src_type": 2, "dst_type": TOWN,
                "src": 0, "dst": 0},
        }, sparse=True),
    )


def test_subsidies(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(subsidy_save())
    snap = sg.parse_snapshot(path)
    offered, awarded = snap.subsidies
    assert offered == sg.Subsidy(
        cargo="Passengers", origin="Alpha", origin_kind="town", destination="Gamma", destination_kind="town",
        months_left=9, company=None, origin_town="Alpha", destination_town="Gamma",
        distance=12 + 40, start=(20.5, 10.5), end=(8.5, 50.5))
    # An industry is measured from its northern corner, and shown at its middle.
    assert awarded == sg.Subsidy(
        cargo="Coal", origin="Gamma Coal Mine", origin_kind="industry", destination="Alpha",
        destination_kind="town", months_left=23, company=1, origin_town="Gamma", destination_town="Alpha",
        distance=20 + 20, start=(42.0, 31.5), end=(20.5, 10.5))

    place = snap.projection.lonlat
    lines = [l for l in sg.snapshot_to_lines(snap, "my game", "5") if l.startswith("openttd_subsidy,")]
    (lon, lat), (lon2, lat2), (mid_lon, mid_lat) = place(20.5, 10.5), place(8.5, 50.5), place(14.5, 30.5)
    assert lines[0] == (
        "openttd_subsidy,game=my\\ game,cargo=Passengers,origin=Alpha,destination=Gamma,origin_kind=town,"
        "destination_kind=town,origin_town=Alpha,destination_town=Gamma,state=offered months_left=9i,distance=52i,"
        f"from_lon={lon:.5f},from_lat={lat:.5f},to_lon={lon2:.5f},to_lat={lat2:.5f},"
        f"lon={mid_lon:.5f},lat={mid_lat:.5f} 5")
    assert lines[1].startswith(
        "openttd_subsidy,game=my\\ game,company_id=1,company_name=Boats\\ \\=\\ Us,cargo=Coal,"
        "origin=Gamma\\ Coal\\ Mine,destination=Alpha,origin_kind=industry,destination_kind=town,"
        "origin_town=Gamma,destination_town=Alpha,state=awarded months_left=23i,distance=40i,from_lon=")
    assert len(lines) == 2

    czech = sg.parse_snapshot(path, language="cs")
    assert czech.subsidies[1].origin == "Uhelný důl Gamma"      # as openttd_industry_cargo names it
    assert czech.subsidies[1].origin_town == "Gamma"


@pytest.mark.parametrize("setting, pays", [(0, "1.5"), (1, "2.0"), (3, "4.0"), (9, None)])
def test_subsidy_multiplier(tmp_path, setting, pays):
    """What a subsidy pays is a setting of the game, written with every subsidy."""
    path = tmp_path / "a.sav"
    path.write_bytes(subsidy_save(multiplier=setting))
    snap = sg.parse_snapshot(path)
    assert {s.multiplier for s in snap.subsidies} == {float(pays) if pays else None}
    fields = [l.rsplit(" ", 2)[1] for l in sg.snapshot_to_lines(snap, "g", "5") if l.startswith("openttd_subsidy,")]
    assert all((f"multiplier={pays}," in f) == bool(pays) for f in fields) and len(fields) == 2


def test_subsidies_of_a_save_without_a_map(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(subsidy_save(size=0))
    snap = sg.parse_snapshot(path)
    assert [(s.origin, s.distance) for s in snap.subsidies] == [("Alpha", None), ("Gamma Coal Mine", None)]
    lines = [l for l in sg.snapshot_to_lines(snap, "g", "5") if l.startswith("openttd_subsidy,")]
    assert [l.rsplit(" ", 2)[1] for l in lines] == ["months_left=9i", "months_left=23i"]


# ---------------------------------------------------------------------------
# Vehicle models
# ---------------------------------------------------------------------------

MODEL_COMMON = COMMON + [("engine_type", "u16")]
MODEL_VEHS = [("type", "u8"), ("train", [("common", MODEL_COMMON)]), ("roadveh", [("common", MODEL_COMMON)]),
              ("ship", [("common", MODEL_COMMON)]), ("aircraft", [("common", MODEL_COMMON)])]
ENGN = [("intro_date", "i32"), ("age", "i32"), ("reliability", "u16"), ("reliability_start", "u16"),
        ("reliability_max", "u16"), ("reliability_final", "u16"), ("duration_phase_1", "u16"),
        ("duration_phase_2", "u16"), ("duration_phase_3", "u16"), ("flags", "u8"),
        ("company_avail", "u16"), ("name", "str")]
EIDS = [("grfid", "u32"), ("internal_id", "u16"), ("type", "u8"), ("substitute_id", "u8")]
MODEL_PATS = PATS + [("vehicle.never_expire_vehicles", "u8")]
NO_GRF = 0xFFFFFFFF
TRAIN, ROAD, SHIP, AIRCRAFT = range(4)


def engine(age: int, rising: int = 20, best: int = 300, falling: int = 150, **fields) -> dict:
    return {"age": age, "duration_phase_1": rising, "duration_phase_2": best, "duration_phase_3": falling,
            "reliability_max": 58982, "intro_date": 717034, **fields}        # 90 %, in 1963


def model_save(never_expire: int = 0) -> bytes:
    return savegame(
        table("PATS", MODEL_PATS, {0: {"vehicle.never_expire_vehicles": never_expire}}),
        table("EIDS", EIDS, {
            0: {"grfid": NO_GRF, "internal_id": 15, "type": TRAIN},
            1: {"grfid": NO_GRF, "internal_id": 1, "type": ROAD},
            2: {"grfid": NO_GRF, "internal_id": 2, "type": SHIP},
            3: {"grfid": 0x4F524541, "internal_id": 39, "type": AIRCRAFT},   # a NewGRF's, in a built-in's place
            4: {"grfid": NO_GRF, "internal_id": 27, "type": TRAIN},          # a wagon
            5: {"grfid": NO_GRF, "internal_id": 500, "type": TRAIN},         # no such built-in model
            7: {"grfid": NO_GRF, "internal_id": 0, "type": 9},               # not a vehicle type
        }),
        table("ENGN", ENGN, {
            0: engine(330, reliability=45875, company_avail=0b01),           # falling, bought by company 0 only
            1: engine(100, reliability=58982, company_avail=0b11),
            2: engine(5, reliability=39321, name="Old Faithful", company_avail=0b11),
            3: engine(600, reliability=19661),                               # withdrawn
            4: engine(600, reliability=58982),
            5: engine(0),
            6: engine(0),                                                    # nothing says what it is
            7: engine(0),
        }),
        table("PLYR", PLYR, {0: {"name": "Acme"}, 1: {"name": "Boats"}}),
        table("VEHS", MODEL_VEHS, {
            0: vehicle("train", next=2, unitnumber=1, owner=0, engine_type=0, value=5000, age=1000,
                       max_age=7686, reliability=32768, breakdowns_since_last_service=2,
                       profit_this_year=money(-120), profit_last_year=money(3000)),
            1: vehicle("train", unitnumber=0, owner=0, engine_type=4, value=900, cargo_cap=160),
            2: vehicle("train", unitnumber=2, owner=0, engine_type=0, value=4000, age=500, max_age=7686,
                       reliability=49152, breakdowns_since_last_service=1, profit_last_year=money(1000)),
            3: vehicle("train", unitnumber=1, owner=1, engine_type=0, max_age=7686),
            4: vehicle("roadveh", unitnumber=1, owner=0, engine_type=1, cargo_cap=31),
            5: vehicle("ship", unitnumber=1, owner=1, engine_type=2),
            6: vehicle("aircraft", unitnumber=1, owner=0, engine_type=3),
            7: vehicle("aircraft", unitnumber=2, owner=0, engine_type=99),   # a model the save does not have
        }, sparse=True),
    )


def test_vehicle_models(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(model_save())
    snap = sg.parse_snapshot(path)
    engines = snap.engines
    assert sorted(engines) == [0, 1, 2, 3, 4, 5]
    assert [(e.type, e.name) for e in engines.values()] == [
        ("train", "Floss '47' (Diesel)"), ("road", "Hereford Leopard Bus"), ("ship", "Old Faithful"),
        ("aircraft", "Model #3"), ("train", "Passenger Carriage"), ("train", "Model #5")]
    # New and rising, at its best, past it; a wagon and a model that is gone keep what they have.
    assert [e.phase for e in engines.values()] == [2, 1, 0, 2, 1, 0]
    assert (engines[0].reliability, engines[0].reliability_max, engines[0].intro_year) == (70, 90, 1963)
    assert [e.companies for e in engines.values()] == [1, 3, 3, 0, 0, 0]

    models = {(v.company, v.type, v.unit): (v.engine, v.model) for v in snap.vehicles}
    assert models == {
        (0, "train", 1): (0, "Floss '47' (Diesel)"),        # the engine in front, not the wagon
        (0, "train", 2): (0, "Floss '47' (Diesel)"), (1, "train", 1): (0, "Floss '47' (Diesel)"),
        (0, "road", 1): (1, "Hereford Leopard Bus"), (1, "ship", 1): (2, "Old Faithful"),
        (0, "aircraft", 1): (3, "Model #3"), (0, "aircraft", 2): (None, ""),
    }

    czech = sg.parse_snapshot(path, language="cs")
    assert [e.name for e in czech.engines.values()] == [
        "Floss '47' (dieselová)", "Autobus Hereford Leopard", "Old Faithful", "Model #3",
        "Osobní vagon", "Model #5"]


def test_models_that_never_expire_stay_at_their_best(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(model_save(never_expire=1))
    assert [e.phase for e in sg.parse_snapshot(path).engines.values()] == [1, 1, 0, 1, 1, 0]


def test_model_line_protocol(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(model_save())
    lines = sg.snapshot_to_lines(sg.parse_snapshot(path), "g", "5")

    # The model is a field of the vehicle, in quotes, and missing where it is not known.
    vehicles = [l for l in lines if l.startswith("openttd_vehicle,")]
    train = next(l for l in vehicles if "company_id=0," in l and "vehicle=Train\\ #1," in l)
    assert train.endswith(""",build_year=0i,model="Floss '47' (Diesel)" 5""")
    assert next(l for l in vehicles if "vehicle=Aircraft\\ #2," in l).endswith(",build_year=0i 5")

    models = [l for l in lines if l.startswith("openttd_engine,")]
    assert models[0] == (
        "openttd_engine,game=g,company_id=0,company_name=Acme,vehicle_type=train,"
        "model=Floss\\ '47'\\ (Diesel) vehicles=2i,profit_this_year=-120i,profit_last_year=4000i,"
        "value=9900i,capacity=160i,breakdowns=3i,reliability=62i,age_days=750i,max_age_days=7686i,"
        "model_reliability=70i,model_reliability_max=90i,intro_year=1963i,phase=2i,available=1i 5")
    assert [l.rsplit(" ", 2)[0].split(",", 1)[1] for l in models[1:]] == [
        "game=g,company_id=1,company_name=Boats,vehicle_type=train,model=Floss\\ '47'\\ (Diesel)",
        "game=g,company_id=0,company_name=Acme,vehicle_type=road,model=Hereford\\ Leopard\\ Bus",
        "game=g,company_id=1,company_name=Boats,vehicle_type=ship,model=Old\\ Faithful",
        "game=g,company_id=0,company_name=Acme,vehicle_type=aircraft,model=Model\\ #3"]
    # The other company cannot buy the model its train is.
    assert "vehicles=1i," in models[1] and models[1].endswith(",phase=2i,available=0i 5")
    assert models[3].endswith(",phase=0i,available=1i 5")


def test_text_fields_are_quoted():
    assert sg._text('The "Flyer" \\ 2') == '"The \\"Flyer\\" \\\\ 2"'
    assert sg._text("two\nlines") == '"two lines"'


def test_game_years():
    # Year 0 is a leap year; 701265 is 1 January 1920, where the game's own models start.
    assert [sg._year(days) for days in (0, 365, 366, 701264, 701265, 717034, 730119, 730120)] == [
        0, 0, 1, 1919, 1920, 1963, 1998, 1999]
    assert sg._year(5_000_000 * 365) > 4_990_000         # a NewGRF's "never"


def test_built_in_model_names_exist_in_every_language():
    import engines
    assert {vehicle_type: len(names) for vehicle_type, names in engines.NAMES["en"].items()} == {
        "train": 116, "road": 88, "ship": 11, "aircraft": 41}
    for code, lang in sg.LANGUAGES.items():
        assert lang.models is engines.NAMES[code]
        assert {t: len(n) for t, n in lang.models.items()} == {t: len(n) for t, n in engines.NAMES["en"].items()}
        assert all(name.strip() == name and name for names in lang.models.values() for name in names), code
    assert sg.LANGUAGES["cs"].model == sg.LANGUAGES["en"].model == "Model #{index}"


# ---------------------------------------------------------------------------
# Vehicle models of a NewGRF
# ---------------------------------------------------------------------------

PLANES_GRFID = int.from_bytes(b"PLNE", "little")
ANY, CZECH, ENGLISH, AMERICAN, GERMAN = 0x7F, 0x15, 0x01, 0x00, 0x02
UTF8 = "\u00de".encode()          # what a GRF text in UTF-8 starts with


def names(feature: int, language: int, first: int, *texts: bytes, wide: bool = False) -> bytes:
    """An Action 04: feature, language, how many, the first id, the texts."""
    number = b"\xff" + struct.pack("<H", first) if wide else bytes([first])
    return bytes([0x04, feature, language, len(texts)]) + number + b"".join(t + b"\0" for t in texts)


def vehicle_grf() -> bytes:
    return grf(
        b"PLNE",
        names(TRAIN, ANY, 300, b"Big Engine", wide=True),
        names(AIRCRAFT, ANY, 5, b"\x8bJumbo \x98", UTF8 + "Škoda Jet".encode(), b"", wide=True),
        names(AIRCRAFT, CZECH, 5, UTF8 + "Velké letadlo".encode()),
        # A text with a number of its own, which is no vehicle, and a station's name.
        struct.pack("<BBBBH", 0x04, AIRCRAFT, 0x80 | CZECH, 1, 5) + b"Not a model\0",
        names(4, ANY, 6, b"Not a vehicle"),
        names(AIRCRAFT, AMERICAN, 8, b"Airplane"),
        names(AIRCRAFT, ENGLISH, 8, b"Aeroplane"),
        names(AIRCRAFT, GERMAN, 8, b"Flugzeug"),
        names(AIRCRAFT, GERMAN, 9, b"Nur Deutsch"),
        names(AIRCRAFT, ENGLISH, 10, b"English"),
        names(AIRCRAFT, ANY, 10, b"First"),
        names(AIRCRAFT, ANY, 10, b"Any language")[:-1],          # the last text may end with the sprite
        names(ROAD, ANY, 5, b"Bus"),
    )


def test_grf_vehicle_names():
    czech = sg.parse_grf_vehicle_names(vehicle_grf(), sg.LANGUAGES["cs"].grf_language)
    assert czech == {
        "train": {300: "Big Engine"},
        "aircraft": {5: "Velké letadlo",       # the language asked for
                     6: "Škoda Jet",           # else the name for any language
                     8: "Airplane",            # else the first English one
                     9: "Nur Deutsch",         # else what there is
                     10: "Any language"},      # the last of several, before an English one
        "road": {5: "Bus"},
    }
    english = sg.parse_grf_vehicle_names(vehicle_grf(), sg.LANGUAGES["en"].grf_language)
    assert english["aircraft"] == {5: "Jumbo", 6: "Škoda Jet", 8: "Aeroplane", 9: "Nur Deutsch", 10: "English"}
    assert sg.parse_grf_vehicle_names(vehicle_grf()) == english
    assert sg.parse_grf_vehicle_names(vehicle_grf(), GERMAN)["aircraft"][8] == "Flugzeug"
    assert sg.parse_grf_vehicle_names(grf(b"ABCD")) == {}
    assert sg.parse_grf_vehicle_names(town_grf()) == {}
    assert sg.parse_grf_vehicle_names(b"not a grf at all") == {}


def test_old_grfs_have_a_bit_per_language():
    old = grf(
        b"PLNE",
        names(AIRCRAFT, 0x1F, 1, b"All five"),              # English among them: English it is
        names(AIRCRAFT, 0x7F, 2, b"Every bit"),             # not "any language" here
        names(AIRCRAFT, 0x04, 2, b"Deutsch"),
        names(AIRCRAFT, 0x18, 3, b"Latin"),                 # French and Spanish
        names(AIRCRAFT, 0x01, 4, b"American"),
        names(AIRCRAFT, 0x60, 5, b"Nobody's"),              # none of the five
        names(AIRCRAFT, 0x9F, 1, b"\x01\x00A text"),        # one for the GRF's own use, a word for its number
        version=6)
    assert sg.parse_grf_vehicle_names(old, ENGLISH) == {
        "aircraft": {1: "All five", 2: "Every bit", 3: "Latin", 4: "American"}}
    assert sg.parse_grf_vehicle_names(old, GERMAN)["aircraft"][2] == "Deutsch"
    assert sg.parse_grf_vehicle_names(old, 0x03)["aircraft"][3] == "Latin"       # French
    # The same bytes in a GRF of today are language ids.
    assert sg.parse_grf_vehicle_names(grf(b"PLNE", names(AIRCRAFT, 0x04, 2, b"Deutsch"),
                                          names(AIRCRAFT, 0x7F, 2, b"Any")), ENGLISH) == {"aircraft": {2: "Any"}}


def picture(kind: int, packed: bytes, unpacked: int) -> bytes:
    """A real sprite of a version 1 container: the size it unpacks to, its
    kind, seven bytes of size and offsets, and the data."""
    return struct.pack("<HB", unpacked + 8, kind) + bytes(7) + packed


def old_container(*parts: bytes) -> bytes:
    return grf(b"PLNE", container=1)[:-2] + b"".join(parts) + b"\x00\x00"


def code(sprite: bytes) -> bytes:
    return struct.pack("<H", len(sprite)) + b"\xff" + sprite


def test_vehicle_names_behind_the_pictures_of_an_old_container():
    # Three bytes as they are, two repeated from before, 128 as they are: 133 bytes when unpacked.
    packed = picture(0x01, b"\x03abc" + b"\xf0\x05" + b"\x00" + bytes(128), 133)
    stored = picture(0x0a, b"\xff" * 20, 20)                # bit 1: not packed at all
    data = old_container(code(names(AIRCRAFT, ANY, 1, b"Before")), packed, stored,
                         code(names(AIRCRAFT, ANY, 2, b"After")))
    assert sg.parse_grf_vehicle_names(data) == {"aircraft": {1: "Before", 2: "After"}}
    assert sg._grf_id(data) == PLANES_GRFID
    assert [sprite[:1] for sprite in sg._grf_pseudo_sprites(data)] == [b"\x08", b"\x04"]   # as far as town names look

    # A house set in such a container defines its houses between their pictures.
    house = b"\x00\x07\x02\x01\x04" + b"\x08\x00" + b"\x0b\x32"   # population 50
    houses = sg.parse_grf_houses(old_container(packed, code(house), stored))
    assert {number: spec.population for number, spec in houses.houses.items()} == {4: 50}

    # A picture that does not end where it says it does: nothing after it can be trusted.
    broken = old_container(code(names(AIRCRAFT, ANY, 1, b"Before")), picture(0x01, b"\x03abc", 9),
                           code(names(AIRCRAFT, ANY, 2, b"After")))
    assert sg.parse_grf_vehicle_names(broken) == {"aircraft": {1: "Before"}}


def grf_model_save() -> bytes:
    return savegame(
        table("NGRF", NGRF, {0: {"filename": "504c4e45-planes-2.tar/planes-2/planes.grf",
                                 "ident.grfid": PLANES_GRFID}}),
        table("EIDS", EIDS, {
            0: {"grfid": NO_GRF, "internal_id": 0, "type": AIRCRAFT},
            1: {"grfid": PLANES_GRFID, "internal_id": 5, "type": AIRCRAFT},      # named by the NewGRF
            2: {"grfid": PLANES_GRFID, "internal_id": 6, "type": AIRCRAFT},
            3: {"grfid": PLANES_GRFID, "internal_id": 2, "type": AIRCRAFT},      # the game's FFP Dart, changed
            4: {"grfid": PLANES_GRFID, "internal_id": 77, "type": AIRCRAFT},     # one it never named
            5: {"grfid": PLANES_GRFID, "internal_id": 5, "type": ROAD},
            6: {"grfid": PLANES_GRFID, "internal_id": 300, "type": TRAIN},
        }),
        table("ENGN", ENGN, {0: engine(0), 1: engine(0), 2: engine(0, name="Blue Bird"), 3: engine(0),
                             4: engine(0), 5: engine(0), 6: engine(0)}),
        table("VEHS", MODEL_VEHS, {0: vehicle("aircraft", unitnumber=1, owner=0, engine_type=1)}, sparse=True),
    )


def planes_dir(tmp_path) -> Path:
    newgrf = tmp_path / "newgrf"
    newgrf.mkdir()
    content = vehicle_grf()
    with tarfile.open(newgrf / "504c4e45-Planes-2.tar", "w") as tar:
        info = tarfile.TarInfo("Planes-2/planes.grf")
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))
    (newgrf / "towns.grf").write_bytes(town_grf())
    return newgrf


def test_models_of_a_newgrf_have_its_names(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(grf_model_save())
    cache = sg.NewGrfCache(planes_dir(tmp_path))
    snap = sg.parse_snapshot(path, cache, language="cs")
    assert [e.name for e in snap.engines.values()] == [
        "Sampson U52",          # the game's own
        "Velké letadlo",
        "Blue Bird",            # a player's name comes first
        "FFP Dart",             # no name from the NewGRF: the game keeps its own for that number
        "Model #4",             # and has none for a number it never had
        "Bus", "Big Engine"]
    assert snap.vehicles[0].model == "Velké letadlo"
    assert 'model="Velké letadlo"' in sg.snapshot_to_lines(snap, "g", "5")[0]
    assert "model=Velké\\ letadlo " in sg.snapshot_to_lines(snap, "g", "5")[1]

    english = sg.parse_snapshot(path, cache)
    assert [e.name for e in english.engines.values()][1:3] == ["Jumbo", "Blue Bird"]


def test_a_newgrf_is_read_for_its_names_once(tmp_path, monkeypatch, caplog):
    path = tmp_path / "a.sav"
    path.write_bytes(grf_model_save())
    cache = sg.NewGrfCache(planes_dir(tmp_path))
    read = []
    find = cache._find
    monkeypatch.setattr(cache, "_find", lambda *args: read.append(args[0]) or find(*args))
    caplog.set_level(logging.INFO, logger="metrics-bridge.savegame")
    for _ in range(3):
        sg.parse_snapshot(path, cache, language="cs")
    assert read == [PLANES_GRFID]
    assert [r.getMessage() for r in caplog.records if "vehicle model" in r.getMessage()] == [
        "7 vehicle model names loaded from 504c4e45-planes-2.tar/planes-2/planes.grf"]
    # Only the names are kept, whatever the size of the NewGRF.
    assert cache._vehicle_names == {(PLANES_GRFID, CZECH): {
        "train": {300: "Big Engine"}, "road": {5: "Bus"},
        "aircraft": {5: "Velké letadlo", 6: "Škoda Jet", 8: "Airplane", 9: "Nur Deutsch", 10: "Any language"}}}


def test_models_of_a_newgrf_that_is_not_there_are_numbered(tmp_path, caplog):
    path = tmp_path / "a.sav"
    path.write_bytes(grf_model_save())
    empty = tmp_path / "newgrf"
    empty.mkdir()
    for cache in (sg.NewGrfCache(None), sg.NewGrfCache(empty)):
        caplog.clear()
        for _ in range(2):
            snap = sg.parse_snapshot(path, cache)
        # Also the one with a number the game has a model for: it may be anything now.
        assert [e.name for e in snap.engines.values()] == [
            "Sampson U52", "Model #1", "Blue Bird", "Model #3", "Model #4", "Model #5", "Model #6"]
        warnings = [r.getMessage() for r in caplog.records if "Vehicle models come from NewGRF" in r.getMessage()]
        assert len(warnings) == 1 and "504c4e45" in warnings[0]


# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------

INFRA_PATS = PATS + [("difficulty.vehicle_costs", "u8"), ("economy.infrastructure_maintenance", "u8")]
ECMY = [("inflation_prices", "u64")]
AIRPORT_STNN = [("facilities", "u8"), ("normal", [("base", BASE), ("airport.type", "u8")])]


def label(text: str) -> int:
    return int.from_bytes(text.encode(), "little")


def built_save(maintenance: int = 1, size: int = 16, economy: bool = True, labels: bool = True) -> bytes:
    n = size * size
    types, m1, m3, m4, m5, m6, m7, m8 = (bytearray(n) for _ in range(8))
    m8 = bytearray(2 * n)

    def put(x, y, kind, value=0, owner=0, rail=0, road=63, tram=63, station=0, canal=False, tram_owner=15):
        tile = y * size + x
        types[tile], m5[tile], m6[tile] = kind << 4, value, station << 3
        m1[tile], m3[tile], m4[tile], m7[tile] = owner | canal << 5, tram_owner << 4, road, owner
        m8[2 * tile:2 * tile + 2] = (tram << 6 | rail).to_bytes(2, "big")

    for x in range(1, 11):
        put(x, 1, 1, 1)                                  # ten pieces of railway
    for x in range(1, 5):
        put(x, 2, 1, 1, rail=1)                          # four electrified
    put(5, 2, 1, 1, rail=5)                              # one piece of a NewGRF's rail type
    put(6, 2, 1, 1, rail=9)                              # and one of a type the save does not list
    m5[2 * size + 1], m3[2 * size + 1] = 0x41, 0x30      # two signals
    for x in range(1, 4):
        put(x, 4, 2, 0x0A, road=0)                       # three tiles of road, two halves each
    put(4, 4, 2, 0x0A, owner=15, road=0, tram=1, tram_owner=0)    # tram track on a town's road
    m3[4 * size + 4] |= 0x0A
    put(5, 4, 2, 0x0A, road=7)                           # a NewGRF's road type
    put(1, 6, 6, canal=True)
    put(1, 8, 5, station=0)                              # two platform tiles
    put(2, 8, 5, station=0)
    put(8, 8, 1, 1, owner=1)                             # the other company has one piece of track
    rail_types = {0: "RAIL", 1: "ELRL", 2: "MONO", 3: "MGLV", 5: "SAAN"}
    road_types = {0: ("ROAD", 0), 1: ("ELRL", 1), 7: ("ISR_", 0)}
    chunks = []
    if labels:
        chunks += [table("RAIL", [("label", "u32")], {i: {"label": label(rail_types.get(i, "\0\0\0\0"))}
                                                      for i in range(64)}),
                   table("ROTT", [("label", "u32"), ("subtype", "u8")],
                         {i: {"label": label(road_types.get(i, ("\0\0\0\0", 0))[0]),
                              "subtype": road_types.get(i, ("", 0))[1]} for i in range(63)})]
    if economy:
        chunks.append(table("ECMY", ECMY, {0: {"inflation_prices": 1 << 16}}))
    return savegame(
        table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}}),
        riff("MAPT", bytes(types)), riff("MAPH", bytes(n)), riff("MAPO", bytes(m1)), riff("MAP2", bytes(2 * n)),
        riff("M3LO", bytes(m3)), riff("M3HI", bytes(m4)), riff("MAP5", bytes(m5)), riff("MAPE", bytes(m6)),
        riff("MAP7", bytes(m7)), riff("MAP8", bytes(m8)),
        table("PATS", INFRA_PATS, {0: {"difficulty.vehicle_costs": 1,
                                       "economy.infrastructure_maintenance": maintenance}}),
        table("PLYR", PLYR, {0: {"name": "Acme"}, 1: {"name": "Boats"}, 2: {"name": "Wings"}}),
        table("STNN", AIRPORT_STNN, {
            0: {"facilities": 0x01, "normal": [{"base": [{"owner": 0}]}]},
            1: {"facilities": 0x08, "normal": [{"base": [{"owner": 0}], "airport.type": 0}]},    # small: 7
            2: {"facilities": 0x09, "normal": [{"base": [{"owner": 0}], "airport.type": 1}]},    # city: 24
            3: {"facilities": 0x08, "normal": [{"base": [{"owner": 2}], "airport.type": 40}]},   # a NewGRF's
            4: {"facilities": 0x08, "normal": [{"base": [{"owner": 17}], "airport.type": 9}]},   # an oil rig
        }),
        *chunks,
    )


def built(snap, company: int = 0) -> list[tuple]:
    return [(i.kind, i.type, i.pieces, i.monthly_cost) for i in snap.infrastructure if i.company == company]


def test_infrastructure(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(built_save())
    snap = sg.parse_snapshot(path)
    # At the prices of a game without inflation on medium running costs. Eighteen
    # pieces of rail in all, so each costs 1 + 4 times its base; eight of road, two of tram.
    assert built(snap) == [
        ("rail", "Railway", 12, 10 * 8 * 12 * 5 >> 11),         # the two platforms have track too
        ("rail", "Electrified railway", 4, 10 * 12 * 4 * 5 >> 11),
        ("rail", "Rail type SAAN", 1, None),            # what a NewGRF's type costs is in the NewGRF
        ("rail", "Rail type 9", 1, None),
        ("signals", "signals", 2, 10 * 15 * 2 * 2 >> 8),
        ("road", "Road", 6, 10 * 16 * 6 * 4 >> 12),
        ("road", "Road type ISR_", 2, None),
        ("tram", "Tramway", 2, 10 * 24 * 2 * 2 >> 12),
        ("canals", "canals", 1, 8 * 1 * 2 >> 6),
        ("stations", "stations", 2, 100 * 2 * 2 >> 7),
        ("airports", "airports", 2, 5000 * (7 + 24) >> 3),
    ]
    assert built(snap, 1) == [("rail", "Railway", 1, 10 * 8 * 1 * 2 >> 11)]
    assert built(snap, 2) == [("airports", "airports", 1, None)]
    assert {i.company for i in snap.infrastructure} == {0, 1, 2}       # not the town, not the oil rig

    lines = [l for l in sg.snapshot_to_lines(snap, "g", "5") if l.startswith("openttd_infrastructure,")]
    assert lines[:3] == [
        "openttd_infrastructure,game=g,company_id=0,company_name=Acme,kind=rail,type=Railway "
        "pieces=12i,monthly_cost=2i 5",
        "openttd_infrastructure,game=g,company_id=0,company_name=Acme,kind=rail,type=Electrified\\ railway "
        "pieces=4i,monthly_cost=1i 5",
        "openttd_infrastructure,game=g,company_id=0,company_name=Acme,kind=rail,type=Rail\\ type\\ SAAN "
        "pieces=1i 5",
    ]
    assert lines[-1] == ("openttd_infrastructure,game=g,company_id=2,company_name=Wings,kind=airports,"
                         "type=airports pieces=1i 5")
    assert len(lines) == 13


def test_infrastructure_costs_nothing_while_the_game_does_not_charge_for_it(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(built_save(maintenance=0))
    snap = sg.parse_snapshot(path)
    assert [(i.type, i.pieces) for i in snap.infrastructure][:2] == [("Railway", 12), ("Electrified railway", 4)]
    assert {i.monthly_cost for i in snap.infrastructure} == {0}


def test_infrastructure_without_a_price_level_or_a_list_of_types(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(built_save(economy=False, labels=False))
    snap = sg.parse_snapshot(path)
    # The four rail and two road types every game starts with are assumed.
    assert [(kind, name, pieces) for kind, name, pieces, _ in built(snap)[:4]] == [
        ("rail", "Railway", 12), ("rail", "Electrified railway", 4), ("rail", "Rail type 5", 1),
        ("rail", "Rail type 9", 1)]
    assert ("tram", "Tramway", 2, None) in built(snap)
    assert {i.monthly_cost for i in snap.infrastructure} == {None}


def test_a_save_without_these_chunks_has_none_of_it(save_path):
    snap = sg.parse_snapshot(save_path)
    assert (snap.subsidies, snap.engines, snap.infrastructure) == ([], {}, [])
    assert all(v.engine is None and v.model == "" for v in snap.vehicles)
    lines = sg.snapshot_to_lines(snap, "g", "5")
    assert not [l for l in lines if l.startswith(("openttd_subsidy,", "openttd_engine,", "openttd_infrastructure,"))]
    assert not [l for l in lines if "model=" in l]


# ---------------------------------------------------------------------------
# Line protocol
# ---------------------------------------------------------------------------

def test_line_protocol(save_path):
    snap = sg.parse_snapshot(save_path)
    snap.file_size, snap.parse_ms = 1234, 56
    lines = sg.snapshot_to_lines(snap, "my game", "1700000000", {0: "Admin Name", 1: "Boats"})
    assert all(line.endswith(" 1700000000") for line in lines)
    by_measurement = {}
    for line in lines:
        by_measurement.setdefault(line.split(",", 1)[0], []).append(line)
    assert {m: len(v) for m, v in by_measurement.items()} == {
        "openttd_vehicle": 4, "openttd_line": 3, "openttd_station_cargo": 2,
        "openttd_station": 1, "openttd_company_expenses": 13, "openttd_company_cargo": 2,
        "openttd_town_cargo": 1, "openttd_town_rating": 1, "openttd_industry_cargo": 2,
        "openttd_savegame": 1, "openttd_line_hop": 4, "openttd_link": 2, "openttd_line_cargo": 2,
    }
    # What a line holds of each cargo: the lorry of the road line holds nothing.
    assert sorted(l.split(",vehicle_type=")[1] for l in by_measurement["openttd_line_cargo"]) == [
        "road,line=Coal\\,\\ Inc\\ \\=\\ Pit\\ →\\ Alpha\\ North,cargo=Passengers "
        "capacity=31i,vehicles=1i,fleet=2i 1700000000",
        "train,line=Coal\\ run,cargo=Coal capacity=160i,vehicles=1i,fleet=1i 1700000000",
    ]

    train = next(l for l in by_measurement["openttd_vehicle"] if "vehicle_type=train" in l)
    assert train.startswith(
        "openttd_vehicle,game=my\\ game,company_id=0,company_name=Admin\\ Name,"
        "vehicle_type=train,vehicle=Train\\ #1,line=Coal\\ run,"
        "route=Alpha\\ North\\ →\\ Coal\\,\\ Inc\\ \\=\\ Pit,cargo=Coal ")
    assert "profit_last_year=-3000i" in train and "value=5900i" in train

    coal = next(l for l in by_measurement["openttd_line"] if "line=Coal\\ run,cargo=Coal " in l)
    assert ("vehicles=1i" in coal and "profit_last_year=-3000i" in coal
            and "vehicles_losing=1i" in coal and "worst_vehicle_profit=-3000i" in coal)
    road = next(l for l in by_measurement["openttd_line"] if "vehicle_type=road" in l)
    assert ",cargo=Mixed " in road
    # Two vehicles; the young bus is not judged yet, the old lorry loses money.
    assert "vehicles=2i" in road and "profit_last_year=698i" in road and "vehicles_losing=1i" in road

    assert by_measurement["openttd_station"][0].endswith(
        "station=Alpha\\ North,facilities=train+bus+airport,town=Alpha "
        "waiting=347i,cargo_types=2i,rating_min=20i,rating_avg=60i 1700000000")
    assert all(",station=Alpha\\ North,facilities=train+bus+airport,town=Alpha,cargo=" in line
               for line in by_measurement["openttd_station_cargo"])
    assert ("openttd_company_expenses,game=my\\ game,company_id=0,company_name=Admin\\ Name,"
            "category=train_revenue this_year=8i,last_year=108i 1700000000") in lines
    assert ("openttd_company_cargo,game=my\\ game,company_id=0,company_name=Admin\\ Name,"
            "cargo=Coal delivered_last_quarter=4500i 1700000000") in lines
    assert by_measurement["openttd_savegame"][0] == (
        "openttd_savegame,game=my\\ game save_version=368i,game_date=715495i,paused=1i,file_size=1234i,"
        "parse_ms=56i,vehicles=4i,lines=3i,stations=2i,towns=2i,industries=3i,towns_named=1i,"
            "houses=0i,houses_known=1i,links=0i 1700000000")
    assert by_measurement["openttd_town_cargo"] == [
        "openttd_town_cargo,game=my\\ game,town=Alpha,town_id=0,cargo=Passengers produced_last_month=100i,"
        "transported_last_month=40i,produced_year=210i,transported_year=51i,is_city=1i 1700000000"]
    assert by_measurement["openttd_town_rating"] == [
        "openttd_town_rating,game=my\\ game,company_id=1,company_name=Boats,town=Alpha,town_id=0 "
        "rating=-200i 1700000000"]
    assert by_measurement["openttd_industry_cargo"][0] == (
        "openttd_industry_cargo,game=my\\ game,industry=Gamma\\ Coal\\ Mine,industry_id=0,"
        "industry_type=Coal\\ Mine,cargo=Coal produced_last_month=80i,transported_last_month=20i,"
        "produced_year=150i,transported_year=20i 1700000000")


def test_company_name_falls_back_to_the_savegame_then_a_number(save_path):
    snap = sg.parse_snapshot(save_path)
    lines = sg.snapshot_to_lines(snap, "g", "", {})
    assert any("company_id=0,company_name=Acme\\ Transport," in l for l in lines)
    assert any("company_id=1,company_name=Company\\ 2," in l for l in lines)
    assert not any(l.endswith(" ") for l in lines)


# ---------------------------------------------------------------------------
# Watcher
# ---------------------------------------------------------------------------

def make_watcher(tmp_path, written, ok=True, map_dir=None):
    def write(lines):
        if ok is True or ok():
            written.append(lines)
            return True
        return False
    return sg.SaveWatcher(str(tmp_path), write, "g", timestamp=lambda t: int(t * 1000), map_dir=map_dir)


def age(path, seconds):
    t = time.time() - seconds
    os.utime(path, (t, t))
    return t


def test_watcher_publishes_each_save_once(tmp_path):
    written = []
    watcher = make_watcher(tmp_path, written)
    assert watcher.poll() is False                    # empty directory

    old = tmp_path / "autosave0.sav"
    old.write_bytes(sample_save())
    age(old, 600)
    sub = tmp_path / "autosave"
    sub.mkdir()
    new = sub / "autosave1.sav"
    new.write_bytes(sample_save())
    mtime = age(new, 60)

    assert watcher.poll() is True
    assert len(written) == 1
    assert written[0][0].endswith(f" {int(mtime * 1000)}")   # stamped with the save time
    assert f"file_size={new.stat().st_size}i" in written[0][-1]
    assert watcher.poll() is False                    # nothing new
    assert len(written) == 1

    age(old, 30)                                      # the game overwrote the other slot
    assert watcher.poll() is True
    assert len(written) == 2


def test_watcher_waits_for_a_save_to_settle(tmp_path):
    written = []
    watcher = make_watcher(tmp_path, written)
    path = tmp_path / "autosave0.sav"
    path.write_bytes(sample_save())                   # written just now
    assert watcher.poll() is False
    age(path, 10)
    assert watcher.poll() is True


def test_watcher_reads_an_expected_save_as_soon_as_it_is_whole(tmp_path):
    written = []
    watcher = make_watcher(tmp_path, written)
    old = tmp_path / "autosave0.sav"
    old.write_bytes(sample_save())
    age(old, 60)
    assert watcher.poll() is True

    watcher.expect()                                  # the server said it is saving
    assert watcher.expecting()
    assert watcher.poll() is False                    # nothing new yet
    live = tmp_path / "metrics-live.sav"
    whole = sample_save()
    live.write_bytes(b"")                             # opened by the game
    assert watcher.poll() is False
    live.write_bytes(whole[:len(whole) // 2])         # half written
    assert watcher.poll() is False and len(written) == 1
    live.write_bytes(whole)
    assert watcher.poll() is True                     # read at once, without settling
    assert len(written) == 2 and not watcher.expecting()
    assert watcher.poll() is False

    live.write_bytes(whole)                           # a save nobody announced settles first
    assert watcher.poll() is False
    age(live, 10)
    assert watcher.poll() is True


def test_watcher_does_not_trust_a_save_that_changed_while_it_was_read(tmp_path, monkeypatch):
    written = []
    watcher = make_watcher(tmp_path, written)
    live = tmp_path / "metrics-live.sav"
    live.write_bytes(sample_save())
    parse = sg.parse_snapshot

    def parse_while_the_game_writes(path, *args):
        snap = parse(path, *args)
        age(path, -1)                                 # the game wrote to it meanwhile
        return snap

    watcher.expect()
    monkeypatch.setattr(sg, "parse_snapshot", parse_while_the_game_writes)
    assert watcher.poll() is False and written == []
    monkeypatch.setattr(sg, "parse_snapshot", parse)
    assert watcher.poll() is True and len(written) == 1


def test_an_expected_save_that_never_comes_is_given_up(tmp_path):
    written = []
    watcher = make_watcher(tmp_path, written)
    watcher.EXPECT_SECONDS = 0.05
    watcher.expect()
    path = tmp_path / "metrics-live.sav"
    path.write_bytes(b"OTTX" + struct.pack(">HH", 368, 0) + b"garbage")
    assert watcher.poll() is False                    # could still be on its way
    time.sleep(0.06)
    assert not watcher.expecting()
    age(path, 10)
    assert watcher.poll() is False and written == []  # now it is a bad save like any other


def test_watcher_wakes_up_for_an_expected_save(tmp_path):
    written = []
    watcher = make_watcher(tmp_path, written)
    watcher.poll_interval = 60
    watcher.start()
    try:
        assert watcher.polled.wait(2)
        (tmp_path / "metrics-live.sav").write_bytes(sample_save())
        watcher.expect()
        deadline = time.monotonic() + 10
        while not written:
            assert time.monotonic() < deadline
            time.sleep(0.01)
    finally:
        watcher.stop_event.set()
        watcher.join(timeout=3)
    assert not watcher.is_alive()


def test_watcher_knows_when_an_autosave_is_due(tmp_path):
    watcher = make_watcher(tmp_path, [])
    sub = tmp_path / "autosave"
    sub.mkdir()
    for name, seconds in (("autosave0.sav", 1205), ("autosave1.sav", 600), ("exit.sav", 2), ("metrics-live.sav", 1)):
        (sub / name).write_bytes(sample_save())
        age(sub / name, seconds)
    watcher.poll()
    assert watcher.autosave_due()                     # 605 s apart, the last one 600 s ago
    (sub / "autosave2.sav").write_bytes(sample_save())
    age(sub / "autosave2.sav", 5)
    age(sub / "autosave1.sav", 90000)
    age(sub / "autosave0.sav", 90605)
    watcher.poll()
    assert not watcher.autosave_due()                 # one was just written
    age(sub / "autosave2.sav", 603)
    watcher.poll()
    assert watcher.autosave_due()                     # a day's break before it does not count
    (sub / "autosave2.sav").unlink()
    age(sub / "autosave0.sav", 1205)
    age(sub / "autosave1.sav", 300)
    watcher.poll()
    assert not watcher.autosave_due()                 # half way
    age(sub / "autosave1.sav", 1500)
    watcher.poll()
    assert not watcher.autosave_due()                 # long overdue: the game was paused
    (sub / "autosave0.sav").unlink()
    watcher.poll()
    assert not watcher.autosave_due()                 # one autosave says nothing


def test_watcher_retries_after_a_failed_write_but_not_a_bad_save(tmp_path):
    written, healthy = [], [False]
    watcher = make_watcher(tmp_path, written, ok=lambda: healthy[0])
    path = tmp_path / "autosave0.sav"
    path.write_bytes(sample_save())
    age(path, 10)
    assert watcher.poll() is False                    # InfluxDB down
    healthy[0] = True
    assert watcher.poll() is True                     # same save, retried

    path.write_bytes(b"OTTX" + struct.pack(">HH", 368, 0) + b"garbage")
    age(path, 10)
    assert watcher.poll() is False
    assert watcher.poll() is False
    assert len(written) == 1


def test_watcher_draws_the_map_after_the_metrics(tmp_path):
    saves, maps = tmp_path / "save", tmp_path / "maps"
    saves.mkdir()
    written = []
    watcher = make_watcher(saves, written, map_dir=str(maps))
    path = saves / "autosave0.sav"
    path.write_bytes(placed_save())
    age(path, 10)
    assert watcher.poll() is True
    # One directory per game, named after its tag.
    assert (maps / "g" / "0" / "0" / "0.png").read_bytes().startswith(b"\x89PNG")
    assert len(list((maps / "g").rglob("*.png"))) == 341

    # A save without a map leaves the picture alone.
    path.write_bytes(sample_save())
    age(path, 5)
    assert watcher.poll() is True and len(written) == 2
    assert len(list((maps / "g").rglob("*.png"))) == 341


def test_a_map_that_cannot_be_drawn_does_not_hold_up_the_metrics(tmp_path):
    saves, blocked = tmp_path / "save", tmp_path / "maps"
    saves.mkdir()
    blocked.write_text("not a directory")
    written = []
    watcher = make_watcher(saves, written, map_dir=str(blocked))
    path = saves / "autosave0.sav"
    path.write_bytes(placed_save())
    age(path, 10)
    assert watcher.poll() is True and len(written) == 1
    assert watcher.poll() is False


@pytest.mark.parametrize("tag, directory", [("default", "default"), ("my game", "my game"),
                                            ("a/b\\c", "a_b_c"), ("..", "_"), ("", "_")])
def test_map_directory(tag, directory):
    assert sg.map_directory(tag) == directory


# ---------------------------------------------------------------------------
# Trams
# ---------------------------------------------------------------------------

TRAM_GRFID = int.from_bytes(b"TRAM", "little")
TRAM_COMMON = MODEL_COMMON + [("cargo_type", "u8")]
TRAM_VEHS = [("type", "u8"), ("roadveh", [("common", TRAM_COMMON)])]
IS_TRAM = b"\x1c\x01"                 # miscellaneous flags: runs on tram track


def road_vehicles(first: bytes, count: int, *properties: bytes) -> bytes:
    """An Action 00 for road vehicles: how many properties, how many
    vehicles, the first one's id, then each property with a value a vehicle."""
    return b"\x00\x01" + bytes([len(properties), count]) + first + b"".join(properties)


def tram_grf() -> bytes:
    return grf(
        b"TRAM",
        road_vehicles(b"\x05", 2, b"\x08\x30\x40", b"\x1c\x01\x02"),      # speed; 5 is a tram, 6 is not
        road_vehicles(b"\x07", 1,
                      b"\x24\x02\x00\x01",          # cargoes it can be refitted to: two of them
                      b"\x20\xff\x09\x00",          # its place in the list, as an extended byte
                      b"\x2a\x01\x00\x07\x00",      # one badge
                      b"\x0a\x01\x02\x03\x04",      # running cost base, four bytes
                      b"\x1c\x05"),                  # a tram, with another flag
        road_vehicles(b"\x08", 1, b"\x7f\x01", IS_TRAM),                    # behind a property nobody knows
        b"\x00\x00\x01\x01\x09" + IS_TRAM,                                  # a train with the same flag set
        road_vehicles(b"\xff\x2c\x01", 1, IS_TRAM),                         # id 300, in two bytes
        road_vehicles(b"\x09", 1, IS_TRAM),
        road_vehicles(b"\x09", 1, b"\x1c\x00"),                             # the last word counts
        names(ROAD, ANY, 5, b"Streetcar", b"Omnibus"),
    )


def test_grf_trams():
    assert sg.parse_grf_trams(tram_grf()) == {5, 7, 300}
    assert sg.parse_grf_trams(vehicle_grf()) == set()
    # Cut short in the middle of a value: what came before it stays.
    assert sg.parse_grf_trams(grf(b"TRAM", road_vehicles(b"\x05", 1, IS_TRAM),
                                  road_vehicles(b"\x06", 1, b"\x0a\x01"))) == {5}


def tram_save(size: int = 16) -> bytes:
    """Two trams and a bus, and three stations. Station 0 has a bus stop on
    tram track alone and a lorry stop on a street with track; station 1 has a
    bus stop on a plain road; station 2 has one bus stop of either kind."""
    n = size * size
    types, m2, m4, m6, m8 = bytearray(n), bytearray(2 * n), bytearray(n), bytearray(n), bytearray(2 * n)
    bus, lorry = 3, 2

    def stop(tile: int, station: int, kind: int, road: bool, tram: bool) -> None:
        types[tile] = 0x50
        m2[2 * tile + 1] = station
        m6[tile] = kind << 3
        m4[tile] = 0 if road else 63
        m8[2 * tile:2 * tile + 2] = ((1 if tram else 63) << 6).to_bytes(2, "big")

    stop(20, 0, bus, road=False, tram=True)
    stop(21, 0, lorry, road=True, tram=True)
    stop(40, 1, bus, road=True, tram=False)
    stop(60, 2, bus, road=True, tram=False)
    stop(61, 2, bus, road=False, tram=True)
    types[70], m6[70] = 0x50, 0                          # a railway station is nobody's road stop
    # Cargo with a rating, as a station is only reported once something was picked up there.
    station = lambda bits, name: {"facilities": bits, "normal": [{
        "base": [{"name": name, "owner": 0}], "goods": [{"status": 2, "rating": 200}]}]}
    return savegame(
        table("MAPS", MAPS, {0: {"dim_x": size, "dim_y": size}}),
        riff("MAPT", bytes(types)), riff("MAP2", bytes(m2)), riff("M3HI", bytes(m4)),
        riff("MAPE", bytes(m6)), riff("MAP8", bytes(m8)),
        table("PATS", PATS, {0: {"game_creation.landscape": 0}}),
        table("NGRF", NGRF, {0: {"filename": "trams.grf", "ident.grfid": TRAM_GRFID}}),
        table("EIDS", EIDS, {0: {"grfid": NO_GRF, "internal_id": 0, "type": ROAD},
                             1: {"grfid": TRAM_GRFID, "internal_id": 5, "type": ROAD},
                             2: {"grfid": TRAM_GRFID, "internal_id": 6, "type": ROAD}}),
        table("ENGN", ENGN, {0: engine(0), 1: engine(0), 2: engine(0)}),
        table("STNN", STNN, {0: station(2 | 4, "Depot Street"), 1: station(4, "Market"),
                             2: station(4, "Square")}),
        table("VEHS", TRAM_VEHS, {
            0: vehicle("roadveh", unitnumber=1, owner=0, engine_type=1, cargo_type=0),   # passengers
            1: vehicle("roadveh", unitnumber=2, owner=0, engine_type=1, cargo_type=2),   # mail
            2: vehicle("roadveh", unitnumber=3, owner=0, engine_type=2, cargo_type=0),
            3: vehicle("roadveh", unitnumber=4, owner=0, engine_type=0, cargo_type=0),
        }, sparse=True),
    )


def tram_dir(tmp_path) -> Path:
    newgrf = tmp_path / "newgrf"
    newgrf.mkdir()
    (newgrf / "trams.grf").write_bytes(tram_grf())
    return newgrf


def test_trams_are_told_from_road_vehicles(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(tram_save())
    snap = sg.parse_snapshot(path, sg.NewGrfCache(tram_dir(tmp_path)))
    assert [(e.name, e.type) for e in snap.engines.values()] == [
        ("MPS Regal Bus", "road"), ("Streetcar", "tram"), ("Omnibus", "road")]
    assert [(v.unit, v.type, v.model) for v in snap.vehicles] == [
        (1, "tram", "Streetcar"), (2, "tram", "Streetcar"), (3, "road", "Omnibus"), (4, "road", "MPS Regal Bus")]
    # The trams make a line of their own, apart from the buses that share their name.
    assert sorted((line.type, len(line.vehicles)) for line in snap.lines) == [("road", 2), ("tram", 2)]
    assert {s.name: s.facilities for s in snap.stations} == {
        "Depot Street": ("lorry", "tram"), "Market": ("bus",), "Square": ("bus", "tram")}
    # What the game's own statistics count as buses, lorries and their stops.
    assert snap.trams == {0: sg.TramShare(buses=1, lorries=1, bus_stops=1, lorry_stations=0, stations=2)}

    lines = sg.snapshot_to_lines(snap, "g", "5")
    assert sum(",vehicle_type=tram," in line for line in lines if line.startswith("openttd_vehicle,")) == 2
    assert any(line.startswith("openttd_line,") and ",vehicle_type=tram," in line for line in lines)
    assert any(line.startswith("openttd_engine,") and "vehicle_type=tram,model=Streetcar " in line for line in lines)
    assert any(line.startswith("openttd_station,") and ",facilities=lorry+tram," in line for line in lines)


def test_without_the_newgrf_or_a_map_nothing_is_a_tram(tmp_path, save_path):
    path = tmp_path / "a.sav"
    path.write_bytes(tram_save())
    snap = sg.parse_snapshot(path)                       # no NewGRF directory: the models are unknown
    assert {v.type for v in snap.vehicles} == {"road"}
    assert [s.facilities for s in snap.stations] == [("lorry", "tram"), ("bus",), ("bus", "tram")]
    assert snap.trams == {0: sg.TramShare(bus_stops=1, stations=2)}

    plain = sg.parse_snapshot(save_path)                 # no map: the stations are what the game calls them
    assert all("tram" not in s.facilities for s in plain.stations)
    assert all(share == sg.TramShare() for share in plain.trams.values())


def test_watcher_tells_what_it_read(tmp_path):
    seen, written = [], []
    watcher = sg.SaveWatcher(str(tmp_path), lambda lines: written.append(lines) or True, "g",
                             on_snapshot=seen.append)
    assert not watcher.polled.is_set()
    assert watcher.poll() is False                       # nothing there yet, but it has looked
    assert watcher.polled.is_set() and seen == []
    path = tmp_path / "autosave0.sav"
    path.write_bytes(sample_save())
    age(path, 10)
    assert watcher.poll() is True
    assert len(seen) == 1 and isinstance(seen[0], sg.Snapshot)


def test_each_game_of_a_bridge_reads_its_own_saves_and_draws_its_own_map(tmp_path):
    import bridge

    class Writer:
        def __init__(self):
            self.lines = []

        def timestamp(self, unix_seconds=None):
            return 42

        def write(self, lines):
            self.lines += lines
            return True

    games = []
    for name, save in (("one", placed_save()), ("two", sample_save())):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "autosave0.sav").write_bytes(save)
        age(directory / "autosave0.sav", 60)
        games.append(bridge.BridgeConfig(
            host="127.0.0.1", port=1, game_tag=name, reconnect_delay=60,   # nobody answers there
            save_dir=str(directory), map_dir=str(tmp_path / "map"),
        ))
    writer, stop = Writer(), threading.Event()
    threads = bridge.start(games, writer, stop)
    try:
        deadline = time.monotonic() + 5
        while sum(line.startswith("openttd_savegame,") for line in writer.lines) < 2:
            assert time.monotonic() < deadline
            time.sleep(0.01)
    finally:
        stop.set()
        for thread in threads:
            thread.join(timeout=3)
    assert [(thread.name, thread.game) for thread in threads] == [
        ("admin-one", "one"), ("save-watcher", "one"), ("admin-two", "two"), ("save-watcher", "two")]
    by_game = {name: {line.split(",")[0] for line in writer.lines if f",game={name}" in line}
               for name in ("one", "two")}
    assert "openttd_savegame" in by_game["one"] and "openttd_savegame" in by_game["two"]
    assert len(writer.lines) == sum(f",game={name}" in line for line in writer.lines for name in by_game)
    # Only the first save has a map; it is drawn below the game's own name.
    assert sorted(p.name for p in (tmp_path / "map").iterdir()) == ["one"]


# ---------------------------------------------------------------------------
# JGR's Patch Pack: Zstandard, a list of features, the map in one chunk
# ---------------------------------------------------------------------------

JGRPP = 0x8124
JGRPP_TABLES = ("table_vehicle_sl", "table_station_sl", "table_industry_sl", "table_linkgraph_sl",
                "table_plyr", "table_misc_sl")


def slxi(features: dict, upstream: int = 368) -> bytes:
    """The chunk of a JGRPP savegame that lists its features: name -> version."""
    items = struct.pack(">IH", 4, 2) + string("upstream_version") + struct.pack(">IH", 2, upstream)
    # One with a list of the chunks it adds, as "WMAP" has.
    for name, version in features.items():
        chunk = name == "whole_map_chunk"
        items += struct.pack(">IH", 8 if chunk else 0, version) + string(name)
        if chunk:
            items += struct.pack(">I", 1) + b"WMAP"
    return riff("SLXI", struct.pack(">III", 0, 0, len(features) + 1) + items)


def whole_map(tiles: list[dict]) -> bytes:
    """"WMAP": the tiles as JGRPP keeps them in memory."""
    main = b"".join(struct.pack("<BBHBBBB", t.get("type", 0), t.get("height", 0), t.get("m2", 0),
                                t.get("m1", 0), t.get("m3", 0), t.get("m4", 0), t.get("m5", 0))
                    for t in tiles)
    return main + b"".join(struct.pack("<BBH", t.get("m6", 0), t.get("m7", 0), t.get("m8", 0)) for t in tiles)


def test_jgrpp_features():
    chunk = slxi({"whole_map_chunk": 2, "more_houses": 3}, upstream=361)
    assert sg.jgrpp_features(chunk[8:]) == {"upstream_version": 361, "whole_map_chunk": 2, "more_houses": 3}
    with pytest.raises(sg.SaveError, match="SLXI"):
        sg.jgrpp_features(chunk[8:-3])


def test_the_whole_map_of_jgrpp_is_split_into_the_chunks_of_openttd():
    tiles = [{"type": 0x10 + n, "height": n, "m1": 0x20 + n, "m2": 0x0100 * n + 0x30, "m3": 0x40 + n,
              "m4": 0x50 + n, "m5": 0x60 + n, "m6": 0x70 + n, "m7": 0x80 + n, "m8": 0x0200 * n + 0x90}
             for n in range(6)]
    parts = sg._split_whole_map(whole_map(tiles), 6, 2)
    assert parts["MAPT"] == bytes(0x10 + n for n in range(6))
    assert parts["MAPH"] == bytes(range(6))
    assert [parts[name][3] for name in ("MAPO", "M3LO", "M3HI", "MAP5", "MAPE", "MAP7")] \
        == [0x23, 0x43, 0x53, 0x63, 0x73, 0x83]
    # The two-byte fields with the high byte first, as OpenTTD writes them.
    assert parts["MAP2"][6:8] == b"\x03\x30" and parts["MAP8"][6:8] == b"\x06\x90"
    # Before version 2 the chunk had no m8, and a chunk of another size is no map.
    old = whole_map(tiles)[:6 * 8] + b"".join(bytes([0x70 + n, 0x80 + n]) for n in range(6))
    assert sg._split_whole_map(old, 6, 1)["MAP7"] == bytes(0x80 + n for n in range(6))
    assert sg._split_whole_map(old, 6, 1)["MAP8"] == bytes(12)
    assert sg._split_whole_map(old, 6, 2) == {} and sg._split_whole_map(b"", 0, 2) == {}


def test_a_long_chunk_of_jgrpp_has_a_header_of_its_own():
    payload = b"map"
    # The flag for 32 more bits of length, the length as ever, and those bits.
    long_chunk = b"WMAP" + bytes([15]) + struct.pack(">I", 1) + bytes([0, 0, 0, len(payload)]) \
        + struct.pack(">I", 0) + payload
    data = long_chunk + table("DATE", DATE, {0: {"date": 7}}) + b"\0\0\0\0"
    chunks = sg.read_chunks(data, ["DATE"], raw=["WMAP"])
    assert chunks["WMAP"] == b"map" and chunks["DATE"][0]["date"] == 7
    with pytest.raises(sg.SaveError, match="unknown chunk flags"):
        sg.read_chunks(b"WMAP" + bytes([15]) + struct.pack(">I", 2) + bytes(8), [], raw=["WMAP"])


JGRPP_GOODS = [("status", "u8"), ("rating", "u8"), ("link_graph", "u16"), ("node", "u16"),
               ("cargo", [("first", "u16"), ("second", "u32[]")]),
               ("flow", [("source", "u16"), ("flags", "u16"),
                         ("flow", [("via", "u16"), ("share", "u32"), ("restricted", "i8")])])]
JGRPP_STNN = [("facilities", "u8"), ("normal", [("base", BASE), ("goods", JGRPP_GOODS)]),
              ("waypoint", [("base", BASE)])]
JGRPP_LGRP = [("last_compression", "u64"), ("cargo", "u8"),
              ("nodes", [("supply", "u32"), ("station", "u16"),
                         ("edges", [("to", "u16"), ("capacity", "u32"), ("usage", "u32"),
                                    ("travel_time_sum", "u64")])])]
JGRPP_ORDL = [("order_vector", [("type", "u8"), ("flags", "u16"), ("dest", "u16")])]


def jgrpp_save(features=None, compress=None) -> bytes:
    """The game of ``linked_save`` as JGRPP writes it, with days twice as
    long, a train between Hub and Near and a map of 4 by 4 tiles."""
    def stop(name, tile, goods):
        return {"facilities": 1, "normal": [{"base": [{"xy": tile, "town": 1, "name": name, "owner": 0}],
                                             "goods": [goods]}]}

    def edge(to, capacity, usage, ticks):
        return {"to": to, "capacity": capacity, "usage": usage, "travel_time_sum": ticks}

    day = 74 * 2
    now = 5_000_000
    tiles = [{"type": 0x30, "height": 1, "m2": 513, "m8": 0x123}] * 16      # houses of town 513
    if features is None:
        features = dict.fromkeys(JGRPP_TABLES, 1) | {"whole_map_chunk": 2, "more_houses": 3}
    body = b"".join([
        slxi(features),
        table("MAPS", MAPS, {0: {"dim_x": 4, "dim_y": 4}}),
        riff("WMAP", whole_map(tiles)),
        table("DATE", DATE + [("economy_date", "i32"), ("scaled_tick_counter", "u64")],
              {0: {"date": 2000, "economy_date": 1059, "scaled_tick_counter": now}}),
        table("PATS", LINK_PATS + [("economy.day_length_factor", "u8")],
              {0: {"linkgraph.distribution_pax": 1, "economy.day_length_factor": 2}}),
        table("CITY", CITY, {0: {"name": "Alpha"}}),
        table("CAPA", CAPA + [("source", "u16")], {0: {"count": 30, "source": 0}}),
        table("STNN", JGRPP_STNN, {
            0: stop("Hub", 5, {
                "status": 2, "rating": 255, "link_graph": 3, "node": 1,
                "cargo": [{"first": 1, "second": [1]}],
                # What comes from two places goes on to Near, some of the first to Far.
                "flow": [{"source": 0, "flow": [{"via": 1, "share": 70}, {"via": 2, "share": 40}]},
                         {"source": 2, "flow": [{"via": 1, "share": 20}]}]}),
            1: stop("Near", 6, {"status": 2, "rating": 128, "link_graph": 3, "node": 0}),
            2: stop("Far", 10, {"status": 2, "rating": 128, "link_graph": 3, "node": 2})}),
        # Last compressed 60 days of 148 ticks ago.
        table("LGRP", JGRPP_LGRP, {3: {"last_compression": now - 60 * day, "cargo": 0, "nodes": [
            {"supply": 100, "station": 1, "edges": [edge(1, 90, 45, 90 * day * 3)]},
            {"supply": 400, "station": 0, "edges": [edge(0, 200, 150, 200 * day * 8), edge(2, 60, 0, 60 * day * 20)]},
            {"supply": 50, "station": 2, "edges": []}]}}),
        table("ORDL", JGRPP_ORDL, {0: {"order_vector": [
            {"type": 1, "dest": 0}, {"type": 6, "dest": 9}, {"type": 1, "dest": 1}]}}),
        table("GRPS", GRPS, {}),
        table("VEHS", VEHS, {4: {"type": 0, "train": [{"common": [
            {"unitnumber": 1, "owner": 0, "orders": 1, "max_age": 7000}]}]}}, sparse=True),
        # Fifteen kinds of expenses a year where OpenTTD has thirteen.
        table("PLYR", PLYR, {0: {"name": "Acme", "yearly_expenses":
                                 [100 + n for n in range(15)] + [200 + n for n in range(15)] + [0] * 15}}),
        b"\0\0\0\0"])
    tag = b"OTTN"
    if compress:
        tag, body = b"OTTS", compress(body)
    return tag + struct.pack(">HH", JGRPP, 0) + body


def test_a_savegame_of_jgrpp(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(jgrpp_save())
    snap = sg.parse_snapshot(path)
    # The version is that of the OpenTTD it is built on.
    assert (snap.version, snap.jgrpp, snap.game_days) == (368, True, 2000)
    # The map came out of the one chunk: sixteen house tiles of a town that is not there.
    assert snap.projection is not None and len(snap.terrain) == 16
    # Its orders are read: a line from Hub to Near.
    assert [(line.name, line.stations, len(line.vehicles)) for line in snap.lines] == [("Hub \u2192 Near", 2, 1)]

    links = {(l.origin, l.destination): l for l in snap.links}
    assert set(links) == {("Near", "Hub"), ("Hub", "Near"), ("Hub", "Far")}
    there = links["Hub", "Near"]
    # Half of what two months added up, though a day has twice the ticks; the
    # plan is what the flows of both sources send that way.
    assert (there.capacity, there.usage, there.planned, there.waiting, there.travel_days) == (100, 75, 90, 30, 8)
    assert (links["Hub", "Far"].capacity, links["Hub", "Far"].planned, links["Hub", "Far"].travel_days) \
        == (30, 40, 20)
    assert links["Near", "Hub"].capacity == 45
    cargo = {s.name: s.cargo[0] for s in snap.stations}
    assert (cargo["Hub"].waiting, cargo["Hub"].supply, cargo["Near"].supply) == (30, 200, 50)
    # This year and the last, each from its own fifteen.
    assert snap.finances[0].expenses["construction"] == (100, 200)
    assert snap.finances[0].expenses["other"] == (112, 212)

    assert next(l for l in sg.snapshot_to_lines(snap, "g", "5") if l.startswith("openttd_savegame,")) \
        .startswith("openttd_savegame,game=g save_version=368i,")


def test_a_jgrpp_savegame_from_before_its_tables_is_refused(tmp_path):
    path = tmp_path / "a.sav"
    path.write_bytes(jgrpp_save(features={"whole_map_chunk": 2, "table_plyr": 1}))
    with pytest.raises(sg.SaveError, match="too old: it has no table_vehicle_sl"):
        sg.parse_snapshot(path)


def test_zstandard_savegames(tmp_path):
    if sg._zstd is None:
        pytest.skip("needs Python 3.14 or backports.zstd")
    path = tmp_path / "a.sav"
    path.write_bytes(jgrpp_save(compress=sg._zstd.compress))
    assert len(sg.parse_snapshot(path).links) == 3
    # A file the game is still writing.
    path.write_bytes(jgrpp_save(compress=sg._zstd.compress)[:300])
    with pytest.raises(sg.SaveError, match="cannot decompress"):
        sg.parse_snapshot(path)

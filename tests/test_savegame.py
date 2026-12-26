"""Tests for the savegame reader, using savegames built in memory."""

import io
import lzma
import os
import struct
import sys
import tarfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import savegame as sg  # noqa: E402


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
            0: {"facilities": 1, "normal": [{"base": [{"town": 1, "string_id": 0x6007, "owner": 0}],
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
    (b"OTTS" + struct.pack(">HH", 368, 0) + b"x" * 20, "Zstandard"),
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
    assert train.reliability == 50
    assert (train.age_days, train.max_age_days, train.breakdowns, train.build_year) == (1000, 7000, 2, 1950)
    assert not train.stopped

    bus = vehicles[(0, "road", 1)]
    assert (bus.name, bus.cargo) == ("Bus One", "Passengers")
    lorry = vehicles[(0, "road", 2)]
    assert lorry.stopped and lorry.cargo == "None"   # no capacity at all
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


# ---------------------------------------------------------------------------
# NewGRF town names
# ---------------------------------------------------------------------------

def grf(grfid: bytes, *sprites: bytes, container: int = 2) -> bytes:
    sprites = (b"\x08\x08" + grfid + b"Names\0Desc\0",) + sprites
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
    snap = sg.parse_snapshot(path, sg.TownNameCache(newgrf))
    assert snap.stations[0].name == "Kakyo Docks"
    assert snap.towns_named

    # Without the NewGRF directory the station is still reported.
    snap = sg.parse_snapshot(path, sg.TownNameCache(None))
    assert snap.stations[0].name == "Town #0 Docks"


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
        "openttd_savegame": 1,
    }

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
        "station=Alpha\\ North waiting=347i,cargo_types=2i,rating_min=20i,rating_avg=60i 1700000000")
    assert ("openttd_company_expenses,game=my\\ game,company_id=0,company_name=Admin\\ Name,"
            "category=train_revenue this_year=8i,last_year=108i 1700000000") in lines
    assert ("openttd_company_cargo,game=my\\ game,company_id=0,company_name=Admin\\ Name,"
            "cargo=Coal delivered_last_quarter=4500i 1700000000") in lines
    assert by_measurement["openttd_savegame"][0] == (
        "openttd_savegame,game=my\\ game save_version=368i,game_date=715495i,paused=1i,file_size=1234i,"
        "parse_ms=56i,vehicles=4i,lines=3i,stations=2i,towns=2i,industries=3i,towns_named=1i 1700000000")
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

def make_watcher(tmp_path, written, ok=True):
    def write(lines):
        if ok is True or ok():
            written.append(lines)
            return True
        return False
    return sg.SaveWatcher(str(tmp_path), write, "g", timestamp=lambda t: int(t * 1000))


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

"""Tests for counting and pricing infrastructure, on maps built in memory."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import infrastructure  # noqa: E402

RAILWAY, ROAD, STATION, WATER, TUNNELBRIDGE, OBJECT = 1, 2, 5, 6, 9, 10
TOWN, NOBODY = 15, 16
SEA, CANAL = 0, 1
NE, SE, SW, NW = range(4)
BRIDGE = 0x80
NONE = 63                # no road, or no tram track, on a tile


class Map:
    """A square map with nothing on it, to put single tiles on."""

    def __init__(self, size: int = 16):
        self.size = size
        n = size * size
        self.types, self.heights = bytearray(n), bytearray(n)
        self.m1, self.m3, self.m4, self.m5 = bytearray(n), bytearray(n), bytearray(n), bytearray(n)
        self.m6, self.m7, self.m8 = bytearray(n), bytearray(n), bytearray(2 * n)

    def put(self, x, y, kind, m5=0, *, owner=0, water=SEA, m3=0, station=0, rail=0,
            road=NONE, tram=NONE, road_owner=NOBODY, tram_owner=TOWN):
        tile = y * self.size + x
        self.types[tile] = kind << 4
        self.m1[tile] = owner | water << 5
        self.m3[tile] = m3 | (tram_owner << 4 if kind in (ROAD, STATION, TUNNELBRIDGE) else 0)
        self.m4[tile], self.m5[tile], self.m6[tile], self.m7[tile] = road, m5, station << 3, road_owner
        self.m8[2 * tile:2 * tile + 2] = (tram << 6 | rail).to_bytes(2, "big")

    def raise_tile(self, x, y):
        for corner in (y * self.size + x, y * self.size + x + 1, (y + 1) * self.size + x, (y + 1) * self.size + x + 1):
            self.heights[corner] = 1

    def parts(self):
        return [bytes(part) for part in (self.types, self.heights, self.m1, self.m3, self.m4, self.m5,
                                         self.m6, self.m7, self.m8)]

    def count(self):
        return infrastructure.count(self.size, self.size, *self.parts())


def test_an_empty_map_has_no_infrastructure():
    assert Map().count() == {}


def test_a_map_that_is_not_all_there_is_not_counted():
    parts = Map().parts()
    assert infrastructure.count(0, 0, *[b""] * 9) is None
    assert infrastructure.count(16, 16, *parts[:-1], parts[-1][:-2]) is None
    assert infrastructure.count(16, 16, *parts[:6], b"", *parts[7:]) is None


def test_track_counts_per_piece_and_squared_where_it_crosses():
    world = Map()
    world.put(1, 1, RAILWAY, 0x01)                       # one piece
    world.put(2, 1, RAILWAY, 0x0C)                       # two that run side by side
    world.put(3, 1, RAILWAY, 0x30)                       # the same, the other way
    world.put(4, 1, RAILWAY, 0x03)                       # a crossing: 2 pieces count as 4
    world.put(5, 1, RAILWAY, 0x0D)                       # three that join: 9
    world.put(6, 1, RAILWAY, 0xC0)                       # a depot
    world.put(7, 1, RAILWAY, 0x01, rail=1)               # electrified
    world.put(8, 1, RAILWAY, 0x41, m3=0x30, rail=1)      # with a signal each way
    world.put(9, 1, RAILWAY, 0x01, m3=0xF0)              # these bits mean nothing without signals
    world.put(1, 2, RAILWAY, 0x01, owner=1)
    world.put(2, 2, RAILWAY, 0x3F, owner=NOBODY)
    counts = world.count()
    assert set(counts) == {0, 1}
    assert counts[0].rail == {0: 1 + 2 + 2 + 4 + 9 + 1 + 1, 1: 2}
    assert counts[0].signals == 2
    assert counts[1].rail == {0: 1} and counts[1].signals == 0


def test_road_and_tram_track_have_their_own_type_and_owner():
    world = Map()
    world.put(1, 1, ROAD, 0x05, road=0)                                     # two halves of road
    world.put(2, 1, ROAD, 0x0F, owner=TOWN, road=0)                         # the town's
    world.put(3, 1, ROAD, 0x0A, owner=TOWN, road=0, tram=1, tram_owner=1, m3=0x07)   # our tram on their road
    world.put(4, 1, ROAD, 0x00, tram=1, tram_owner=1, m3=0x03)              # tram track alone
    # A level crossing: company 1's rails over company 0's road.
    world.put(5, 1, ROAD, 0x40, owner=1, rail=2, road=0, road_owner=0)
    world.put(6, 1, ROAD, 0x80, owner=2, road=4)                            # a depot of a third type
    world.put(7, 1, ROAD, 0x80, owner=2, tram=1)                            # a tram depot
    counts = world.count()
    assert counts[0].road == {0: 2 + 2} and counts[0].rail == {}
    assert counts[1].road == {1: 3 + 2} and counts[1].rail == {2: 2}
    assert counts[2].road == {4: 2, 1: 2}
    assert TOWN not in counts and NOBODY not in counts


def test_station_tiles():
    rail_station, airport, truck, bus, dock, buoy, rail_waypoint, road_waypoint = 0, 1, 2, 3, 5, 6, 7, 8
    world = Map()
    world.put(1, 1, STATION, station=rail_station, rail=1)
    world.put(2, 1, STATION, station=rail_station, rail=1, m3=1)    # a tile without track
    world.put(3, 1, STATION, station=rail_waypoint)
    world.put(4, 1, STATION, station=airport)                       # counted as an airport, not as tiles
    world.put(5, 1, STATION, station=bus, road=0, road_owner=0)
    world.put(6, 1, STATION, station=truck, road=0, road_owner=TOWN, tram=1, tram_owner=1)  # on a town's road
    world.put(7, 1, STATION, station=road_waypoint, road=0, road_owner=0)
    world.put(8, 1, STATION, station=dock, water=CANAL)
    world.put(9, 1, STATION, station=dock)
    world.put(10, 1, STATION, station=buoy, water=CANAL)            # a buoy is no station tile
    world.put(11, 1, STATION, station=buoy, owner=NOBODY, water=CANAL)
    counts = world.count()
    assert counts[0].stations == 8
    assert counts[0].rail == {1: 1, 0: 1}
    assert counts[0].road == {0: 4} and counts[1].road == {1: 2}
    assert counts[0].water == 2
    assert counts[1].stations == 0


def test_canals_locks_and_ship_depots():
    lock, depot = 0x20, 0x30
    world = Map()
    world.put(1, 1, WATER, water=CANAL)
    world.put(2, 1, WATER, owner=NOBODY, water=CANAL)       # dug by nobody
    world.put(3, 1, WATER, owner=17)                        # the sea
    world.put(4, 1, WATER, depot)                           # two tiles of a depot at sea
    world.put(5, 1, WATER, depot | 1)
    world.put(6, 1, WATER, depot, water=CANAL)              # and one on a canal: the canal counts too
    world.put(1, 2, WATER, lock | 1 << 2, water=CANAL)      # the lower end of a lock
    world.put(2, 2, WATER, lock, water=CANAL)               # its middle stands for all three tiles
    world.put(3, 2, WATER, lock | 2 << 2)                   # the upper end, on a river
    world.put(1, 3, OBJECT, water=CANAL)                    # an object standing in a canal
    world.put(2, 3, OBJECT)
    counts = world.count()
    assert set(counts) == {0}
    assert counts[0].water == 1 + 2 + 2 + 3 + 1 + 6 + 0 + 1
    assert counts[0].stations == 0 and counts[0].rail == {}


def test_bridges_and_tunnels_count_once_and_four_times_over():
    world = Map()
    # A railway bridge along x: both heads and three tiles between them.
    world.put(2, 8, TUNNELBRIDGE, BRIDGE | SW, rail=1)
    world.put(6, 8, TUNNELBRIDGE, BRIDGE | NE, rail=1)
    # A road tunnel along y with a tram line in it, under a hill that has a tunnel of its own.
    world.put(3, 10, TUNNELBRIDGE, 1 << 2 | SE, road=0, road_owner=0, tram=1, tram_owner=1)
    world.put(3, 12, TUNNELBRIDGE, 1 << 2 | NW, road=0, road_owner=2)
    world.raise_tile(3, 12)
    world.put(3, 13, TUNNELBRIDGE, 1 << 2 | NW, road=0, road_owner=0, tram=1, tram_owner=1)
    # An aqueduct of two tiles, and a bridge head that leads nowhere.
    world.put(8, 2, TUNNELBRIDGE, BRIDGE | 2 << 2 | SE, owner=1)
    world.put(8, 3, TUNNELBRIDGE, BRIDGE | 2 << 2 | NW, owner=1)
    world.put(12, 12, TUNNELBRIDGE, BRIDGE | SW, owner=2)
    counts = world.count()
    assert counts[0].rail == {1: 5 * 4}
    assert counts[0].road == {0: 4 * 4 * 2}
    assert counts[1].road == {1: 4 * 4 * 2}
    assert counts[1].water == 2 * 4
    assert 2 not in counts


def game_int_sqrt(num: int) -> int:
    """IntSqrt of core/math_func.cpp, line by line."""
    res, bit = 0, 1 << 30
    while bit > num:
        bit >>= 2
    while bit != 0:
        if num >= res + bit:
            num -= res + bit
            res = (res >> 1) + bit
        else:
            res >>= 1
        bit >>= 2
    return res + 1 if num > res else res


def test_square_root_rounds_as_the_game_does():
    assert [infrastructure.int_sqrt(n) for n in (0, 1, 2, 3, 6, 7, 20, 50, 59, 934)] == [0, 1, 1, 2, 2, 3, 4, 7, 8, 31]
    for n in [*range(3000), 12218, 2 ** 31, 2 ** 32 - 1]:
        assert infrastructure.int_sqrt(n) == game_int_sqrt(n), n


@pytest.mark.parametrize("running_costs,inflation,expected", [
    (1, 1 << 16, {"rail": 10, "road": 10, "water": 8, "station": 100, "airport": 5000}),
    (0, 1 << 16, {"rail": 7, "road": 7, "water": 6, "station": 75, "airport": 3750}),
    (2, 1 << 16, {"rail": 11, "road": 11, "water": 9, "station": 112, "airport": 5625}),
    (1, 3 << 15, {"rail": 15, "road": 15, "water": 12, "station": 150, "airport": 7500}),   # prices up by half
])
def test_prices_follow_the_running_cost_setting_and_inflation(running_costs, inflation, expected):
    assert infrastructure.prices(running_costs, inflation) == expected


def test_upkeep():
    price = infrastructure.prices(1, 1 << 16)
    # Every piece is dearer the more of them a company has: 1 + the root of all its pieces.
    assert infrastructure.rail_cost(price, 8, 100, 100) == 10 * 8 * 100 * 11 >> 11 == 42
    assert infrastructure.rail_cost(price, 8, 100, 400) == 10 * 8 * 100 * 21 >> 11 == 82
    assert infrastructure.rail_cost(price, 24, 100, 100) == 128             # maglev: three times railway
    assert infrastructure.signal_cost(price, 20) == 10 * 15 * 20 * 5 >> 8 == 58
    assert infrastructure.road_cost(price, 16, 50, 50) == 10 * 16 * 50 * 8 >> 12 == 15
    assert infrastructure.canal_cost(price, 59) == 8 * 59 * 9 >> 6 == 66
    assert infrastructure.station_cost(price, 934) == 100 * 934 * 32 >> 7 == 23350
    assert infrastructure.airport_cost(price, [7, 24]) == 5000 * 31 >> 3 == 19375
    assert infrastructure.signal_cost(price, 0) == infrastructure.canal_cost(price, 0) == 0


def test_built_in_types():
    assert [infrastructure.RAIL_TYPES[label][0] for label in infrastructure.DEFAULT_RAIL_LABELS] == [
        "Railway", "Electrified railway", "Monorail", "Maglev"]
    assert [infrastructure.ROAD_TYPES[label][0] for label in infrastructure.DEFAULT_ROAD_LABELS] == [
        "Road", "Tramway"]
    assert len(infrastructure.AIRPORT_FACTORS) == 10        # the airports before the first NewGRF one

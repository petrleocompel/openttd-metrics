"""Tests for routing.py: finding the way of a line over a hand-made map."""

import pytest

import routing
from routing import NE, NW, RAIL, ROAD, SE, SW, TRAM

SIZE = 16
X, Y, UPPER, LOWER, LEFT, RIGHT = 1, 2, 4, 8, 16, 32          # the pieces of track of a tile
ROAD_NW, ROAD_SW, ROAD_SE, ROAD_NE = 1, 2, 4, 8                # the halves of a road
ROAD_X, ROAD_Y = ROAD_NE | ROAD_SW, ROAD_NW | ROAD_SE
RAIL_STATION, TRUCK, BUS, RAIL_WAYPOINT = 0, 2, 3, 7           # StationType


class Map:
    """A map to build tile by tile."""

    def __init__(self, size: int = SIZE):
        n = size * size
        self.size = size
        self.types, self.heights = bytearray(n), bytearray(n)
        self.m2, self.m3, self.m5, self.m6 = bytearray(2 * n), bytearray(n), bytearray(n), bytearray(n)

    def tile(self, x: int, y: int) -> int:
        return y * self.size + x

    def put(self, x, y, kind, m5=0, m3=0):
        tile = self.tile(x, y)
        self.types[tile], self.m5[tile], self.m3[tile] = kind << 4, m5, m3
        return tile

    def rail(self, x, y, tracks):
        self.put(x, y, 1, tracks)

    def road(self, x, y, bits, tram=0):
        self.put(x, y, 2, bits, tram)

    def station(self, x, y, index, kind=RAIL_STATION, gfx=0):
        tile = self.put(x, y, 5, gfx)
        self.m6[tile] = kind << 3
        self.m2[2 * tile:2 * tile + 2] = index.to_bytes(2, "big")

    def head(self, x, y, towards, transport=0, bridge=True):
        self.put(x, y, 9, (0x80 if bridge else 0) | transport << 2 | towards)

    def network(self) -> routing.Network:
        return routing.Network(self.size, self.size, bytes(self.types), bytes(self.heights), bytes(self.m2),
                               bytes(self.m3), bytes(self.m5), bytes(self.m6))


def way(network, kind, origin, destination):
    found = network.path(kind, origin, destination)
    return found and routing.simplify(found)


def straight_line() -> Map:
    """Station 1 at (2, 5), station 2 at (9, 5), and track between them."""
    world = Map()
    world.station(2, 5, 1)
    world.station(9, 5, 2)
    for x in range(3, 9):
        world.rail(x, 5, X)
    return world


def test_straight_track():
    network = straight_line().network()
    assert network.stops == {(RAIL, 1): [5 * SIZE + 2], (RAIL, 2): [5 * SIZE + 9]}
    assert way(network, RAIL, 1, 2) == [(2.5, 5.5), (9.5, 5.5)]
    assert way(network, RAIL, 2, 1) == [(9.5, 5.5), (2.5, 5.5)]
    assert network.path(RAIL, 1, 3) is None             # no such station
    assert network.path(ROAD, 1, 2) is None             # and no road vehicle stops at these


def test_a_gap_in_the_track_is_no_way():
    world = straight_line()
    world.put(6, 5, 0)
    assert world.network().path(RAIL, 1, 2) is None


def test_a_depot_is_a_dead_end():
    world = straight_line()
    world.rail(6, 5, 3 << 6 | SW)
    assert world.network().path(RAIL, 1, 2) is None


def test_track_bends_through_the_corners_of_tiles():
    world = Map()
    world.station(2, 5, 1)
    for x in range(3, 6):
        world.rail(x, 5, X)
    world.rail(6, 5, RIGHT)         # from the north-east side to the south-east one
    world.rail(6, 6, LEFT)
    world.rail(7, 6, RIGHT)
    world.rail(7, 7, Y)
    world.rail(7, 8, Y)
    world.station(7, 9, 2, gfx=1)   # a platform along the other axis
    # Straight on, diagonally across three tiles, straight on.
    assert way(world.network(), RAIL, 1, 2) == [(2.5, 5.5), (6.0, 5.5), (7.5, 7.0), (7.5, 9.5)]


def test_the_shorter_of_two_ways_is_taken():
    world = straight_line()
    world.rail(3, 5, X | RIGHT)     # a loop that leaves the line and comes back
    world.rail(3, 6, LEFT)
    world.rail(4, 6, X | UPPER)
    world.rail(5, 6, X)
    world.rail(6, 6, UPPER)
    world.rail(6, 5, X | LOWER)
    assert way(world.network(), RAIL, 1, 2) == [(2.5, 5.5), (9.5, 5.5)]


def test_a_platform_is_entered_from_its_end_only():
    world = Map()
    world.station(2, 5, 1)
    for x in range(3, 9):
        world.rail(x, 5, X)
    world.station(9, 5, 2, gfx=1)   # lies across the track
    assert world.network().path(RAIL, 1, 2) is None


def test_waypoints_and_level_crossings_carry_track():
    world = straight_line()
    world.station(5, 5, 7, kind=RAIL_WAYPOINT)
    world.put(7, 5, 2, 1 << 6 | 1)                      # a crossing with the road along y
    network = world.network()
    assert way(network, RAIL, 1, 2) == [(2.5, 5.5), (9.5, 5.5)]
    assert way(network, RAIL, 1, 7) == [(2.5, 5.5), (5.5, 5.5)]
    world.put(7, 5, 2, 1 << 6 | 0)                      # the road along x: the rails cross it
    assert world.network().path(RAIL, 1, 2) is None


def test_bridges_and_tunnels():
    world = straight_line()
    for x in range(5, 8):
        world.put(x, 5, 6)                              # water under the bridge
    world.head(4, 5, SW)
    world.head(8, 5, NE)
    assert way(world.network(), RAIL, 1, 2) == [(2.5, 5.5), (9.5, 5.5)]

    world.head(8, 5, NE, transport=1)                   # a road bridge does not carry a train
    assert world.network().path(RAIL, 1, 2) is None

    # A tunnel comes out at the first mouth at its own height that faces back.
    world.head(4, 5, SW, bridge=False)
    world.head(6, 5, NE, bridge=False)
    world.head(8, 5, NE, bridge=False)
    for x, y in ((6, 5), (7, 5), (6, 6), (7, 6)):
        world.heights[world.tile(x, y)] = 3             # the mouth in between is up the hill
    network = world.network()
    assert network.links(RAIL, world.tile(4, 5)) == {NE: [(world.tile(8, 5), SW, 50)]}
    assert way(network, RAIL, 1, 2) == [(2.5, 5.5), (9.5, 5.5)]


def test_roads():
    world = Map()
    world.station(2, 5, 1, kind=BUS, gfx=SW)            # a bay that opens to the south-west
    world.road(3, 5, ROAD_X)
    world.road(4, 5, ROAD_NE | ROAD_SE)                 # a corner
    world.road(4, 6, ROAD_Y, tram=0)
    world.road(4, 7, ROAD_Y)
    world.station(4, 8, 2, kind=TRUCK, gfx=4 + 1)       # drive-through along y
    world.road(4, 9, ROAD_NW)
    network = world.network()
    assert network.stops == {(ROAD, 1): [world.tile(2, 5)], (ROAD, 2): [world.tile(4, 8)]}
    assert way(network, ROAD, 1, 2) == [(2.5, 5.5), (4.0, 5.5), (4.5, 6.0), (4.5, 8.5)]
    assert way(network, ROAD, 2, 1) == [(4.5, 8.5), (4.5, 6.0), (4.0, 5.5), (2.5, 5.5)]
    assert network.path(RAIL, 1, 2) is None
    assert network.path(TRAM, 1, 2) is None             # a road without tram track

    world.station(2, 5, 1, kind=BUS, gfx=NW)            # the bay opens away from the road
    assert world.network().path(ROAD, 1, 2) is None


def test_a_tram_keeps_to_its_track_and_a_bus_to_the_road():
    """Two stops joined by a straight road, and by tram track that goes round."""
    world = Map()
    world.station(2, 5, 1, kind=BUS, gfx=4 + 0)         # drive-through along x
    world.road(3, 5, ROAD_X, tram=ROAD_NE | ROAD_SE)    # the track turns off the road here
    world.road(4, 5, ROAD_X)
    world.road(5, 5, ROAD_X, tram=ROAD_SW | ROAD_SE)    # and comes back to it here
    world.station(6, 5, 2, kind=BUS, gfx=4 + 0)
    world.road(3, 6, 0, tram=ROAD_NW | ROAD_SW)         # track alone, a tile further south
    world.road(4, 6, 0, tram=ROAD_X)
    world.road(5, 6, 0, tram=ROAD_NE | ROAD_NW)
    network = world.network()
    assert way(network, ROAD, 1, 2) == [(2.5, 5.5), (6.5, 5.5)]
    # Off the road at the first tile, along the row to the south, and back.
    assert way(network, TRAM, 1, 2) == [(2.5, 5.5), (3, 5.5), (4, 6.5), (5, 6.5), (6, 5.5), (6.5, 5.5)]
    assert network.stops == {(ROAD, 1): [world.tile(2, 5)], (ROAD, 2): [world.tile(6, 5)]}


def test_road_bridge_and_crossing():
    world = Map()
    world.station(2, 5, 1, kind=BUS, gfx=4)
    world.road(3, 5, ROAD_X)
    world.head(4, 5, SW, transport=1)
    world.head(6, 5, NE, transport=1)
    world.put(7, 5, 2, 1 << 6 | 0)                      # a level crossing, the road along x
    world.station(8, 5, 2, kind=BUS, gfx=4)
    assert way(world.network(), ROAD, 1, 2) == [(2.5, 5.5), (8.5, 5.5)]


def test_a_map_of_the_wrong_size_has_no_ways():
    world = straight_line()
    network = routing.Network(SIZE, SIZE, bytes(world.types), bytes(world.heights), bytes(world.m2),
                              bytes(world.m3), bytes(world.m5), b"")
    assert not network.usable and network.path(RAIL, 1, 2) is None
    assert routing.Network(0, 0, b"", b"", b"", b"", b"", b"").path(RAIL, 1, 2) is None


def test_track_does_not_lead_off_the_map():
    world = Map()
    world.station(0, 5, 1)
    world.rail(SIZE - 1, 4, X)                          # the tile before (0, 5) in memory
    world.station(SIZE - 2, 4, 2)
    assert world.network().path(RAIL, 1, 2) is None


@pytest.mark.parametrize("tolerance, corners", [
    (0.0, [(0, 0), (4, 0), (5, 0.3), (6, 0), (10, 0), (10, 5)]),
    (0.5, [(0, 0), (10, 0), (10, 5)]),
])
def test_simplify(tolerance, corners):
    line = [(0, 0), (2, 0), (4, 0), (5, 0.3), (6, 0), (10, 0), (10, 2), (10, 5)]
    assert routing.simplify(line, tolerance) == corners
    assert routing.simplify(line[:2], tolerance) == line[:2]


def test_simplify_keeps_a_way_there_and_back():
    assert routing.simplify([(0, 0), (5, 0), (0, 0)]) == [(0, 0), (5, 0), (0, 0)]


def test_middle():
    assert routing.middle([(0, 0), (4, 0), (4, 6)]) == (4, 1)
    assert routing.middle([(0, 0), (10, 0)]) == (5, 0)
    assert routing.middle([(3, 3), (3, 3)]) == (3, 3)

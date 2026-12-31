"""The way a line takes over the map: along the rails for a train and along the
roads for a road vehicle, from one stop of its orders to the next.

The game's own pathfinder weighs signals, slopes, speed limits and one-way
roads. This one only wants to draw a line on a map: it follows the tracks and
roads that are there and takes the shortest way, which is nearly always the
one the vehicles take. It works on the tiles of the savegame as they are
stored (see ``docs/landscape.html`` of OpenTTD) and uses nothing but the
standard library.
"""

from __future__ import annotations

import heapq
import re
from typing import Optional

Point = tuple[float, float]

RAIL, ROAD, TRAM = "rail", "road", "tram"

#: The sides of a tile, numbered as the game numbers diagonal directions:
#: north-east (towards lower x), south-east (higher y), south-west, north-west.
NE, SE, SW, NW = range(4)

_STRAIGHT, _BEND = 10, 7   # crossing a tile from side to side, and cutting its corner
#: The pieces of track a railway tile can have: bit in m5 and the two sides it joins.
_TRACKS = ((1, NE, SW, _STRAIGHT), (2, NW, SE, _STRAIGHT), (4, NW, NE, _BEND),
           (8, SW, SE, _BEND), (16, NW, SW, _BEND), (32, NE, SE, _BEND))
#: The four halves of a road: bit in m5 (road) or m3 (tram track) and the side it leads to.
_ROAD_BITS = ((1, NW), (2, SW), (4, SE), (8, NE))
_AXIS = (((NE, SW, _STRAIGHT),), ((NW, SE, _STRAIGHT),))   # Axis::X, Axis::Y

_RAILWAY, _ROAD_TILE, _STATION, _TUNNELBRIDGE = 1, 2, 5, 9
_DEPOT_RAIL, _CROSSING, _DEPOT_ROAD = 3, 1, 2      # bits 6..7 of m5
#: StationType, in bits 3..6 of m6, of the tiles a vehicle stops or passes at.
_STATION_KINDS = {0: RAIL, 7: RAIL, 2: ROAD, 3: ROAD, 8: ROAD}
_DRIVE_THROUGH = 4        # station graphics from here on are drive-through road stops
_TRANSPORT = {RAIL: 0, ROAD: 1, TRAM: 1}
_TILE_STATION = re.compile(b"[\x50-\x5f]")

#: Searching gives up after this many steps and the leg is drawn straight.
_BUDGET = 300_000


class Network:
    """The rails and roads of a map, and the stops on them."""

    def __init__(self, size_x: int, size_y: int, types: bytes, heights: bytes,
                 m2: bytes, m3: bytes, m5: bytes, m6: bytes):
        size = size_x * size_y
        self.usable = bool(size) and (len(types) == len(heights) == len(m3) == len(m5) == len(m6) == size
                                      and len(m2) == 2 * size)
        self.size_x, self.size = size_x, size
        self.types, self.heights, self.m3, self.m5, self.m6 = types, heights, m3, m5, m6
        self.step = (-1, size_x, 1, -size_x)
        self._links: dict[str, dict[int, dict]] = {RAIL: {}, ROAD: {}, TRAM: {}}
        self._paths: dict[tuple, Optional[list[Point]]] = {}
        #: (kind, station) -> the tiles of that station a vehicle of the kind uses.
        #: A tram stops where a road vehicle does: see :meth:`_stops`.
        self.stops: dict[tuple[str, int], list[int]] = {}
        if not self.usable:
            return
        for match in _TILE_STATION.finditer(types):
            tile = match.start()
            kind = _STATION_KINDS.get(m6[tile] >> 3 & 0xF)
            if kind:
                self.stops.setdefault((kind, m2[2 * tile] << 8 | m2[2 * tile + 1]), []).append(tile)

    # -- what a tile joins ---------------------------------------------------

    def links(self, kind: str, tile: int) -> dict[int, list[tuple[int, int, int]]]:
        """Where a vehicle that enters ``tile`` through a side can leave:
        side -> [(tile it leaves from, side it leaves through, cost)]. A side
        that is missing cannot be entered."""
        known = self._links[kind]
        found = known.get(tile)
        if found is None:
            found = known[tile] = self._rail(tile) if kind == RAIL else self._road(tile, kind == TRAM)
        return found

    def _stops(self, kind: str, station: int) -> list[int]:
        return self.stops.get((ROAD if kind == TRAM else kind, station), [])

    @staticmethod
    def _through(tile: int, pieces) -> dict:
        links: dict[int, list] = {}
        for a, b, cost in pieces:
            links.setdefault(a, []).append((tile, b, cost))
            links.setdefault(b, []).append((tile, a, cost))
        return links

    def _rail(self, tile: int) -> dict:
        kind, m5 = self.types[tile] >> 4, self.m5[tile]
        if kind == _RAILWAY:
            if m5 >> 6 == _DEPOT_RAIL:
                return {}
            return self._through(tile, [piece[1:] for piece in _TRACKS if m5 & piece[0]])
        if kind == _ROAD_TILE and m5 >> 6 == _CROSSING:
            return self._through(tile, _AXIS[1 - (m5 & 1)])      # across the road
        if kind == _STATION and _STATION_KINDS.get(self.m6[tile] >> 3 & 0xF) == RAIL:
            return self._through(tile, _AXIS[m5 & 1])
        if kind == _TUNNELBRIDGE:
            return self._wormhole(tile, RAIL)
        return {}

    def _road(self, tile: int, tram: bool = False) -> dict:
        """What a road vehicle can do on a tile, or a tram. On a piece of road
        each has halves of its own: a tram cannot leave its track, and a bus
        cannot follow track that has no road beside it."""
        kind, m5 = self.types[tile] >> 4, self.m5[tile]
        if kind == _ROAD_TILE:
            if m5 >> 6 == _CROSSING:
                return self._through(tile, _AXIS[m5 & 1])
            if m5 >> 6 == _DEPOT_ROAD:
                return {}
            bits = (self.m3[tile] if tram else m5) & 0xF
            sides = [side for bit, side in _ROAD_BITS if bits & bit]
            links: dict[int, list] = {side: [] for side in sides}
            for a in sides:
                for b in sides:
                    if a != b:
                        links[a].append((tile, b, _STRAIGHT if a ^ 2 == b else _BEND))
            return links
        if kind == _STATION and _STATION_KINDS.get(self.m6[tile] >> 3 & 0xF) == ROAD:
            if m5 >= _DRIVE_THROUGH:
                return self._through(tile, _AXIS[(m5 - _DRIVE_THROUGH) & 1])
            return {m5 & 3: []}                                  # a bay: in and out the same way
        if kind == _TUNNELBRIDGE:
            return self._wormhole(tile, TRAM if tram else ROAD)
        return {}

    def _lowest(self, tile: int) -> int:
        """The height of the lowest corner of a tile."""
        heights, last = self.heights, self.size - 1
        return min(heights[tile], heights[min(tile + 1, last)], heights[min(tile + self.size_x, last)],
                   heights[min(tile + self.size_x + 1, last)])

    def _wormhole(self, tile: int, kind: str) -> dict:
        """A tunnel mouth or a bridge ramp: entered from outside, left at the far end."""
        m5 = self.m5[tile]
        if m5 >> 2 & 3 != _TRANSPORT[kind]:
            return {}
        towards, bridge = m5 & 3, m5 & 0x80
        step, level = self.step[towards], self._lowest(tile)
        # The far end is the same kind of head, facing back, and for a tunnel at the same height.
        wanted = bridge | (m5 & 0x0C) | towards ^ 2
        other = tile
        for length in range(1, self.size_x + self.size // self.size_x):
            other += step
            if not 0 <= other < self.size:
                break
            if (self.types[other] >> 4 == _TUNNELBRIDGE and self.m5[other] & 0x8F == wanted
                    and (bridge or self._lowest(other) == level)):
                return {towards ^ 2: [(other, towards, _STRAIGHT * (length + 1))]}
        return {}

    # -- finding the way -------------------------------------------------------

    def path(self, kind: str, origin: int, destination: int) -> Optional[list[Point]]:
        """The way from one station to another, as the corners of a line in
        tiles from the top corner of the map; ``None`` when there is none."""
        key = (kind, origin, destination)
        if key not in self._paths:
            back = self._paths.get((kind, destination, origin))
            found = back[::-1] if back else self._search(kind, origin, destination)
            self._paths[key] = found
        return self._paths[key]

    def _search(self, kind: str, origin: int, destination: int) -> Optional[list[Point]]:
        starts = self._stops(kind, origin)
        goals = set(self._stops(kind, destination))
        if not self.usable or not starts or not goals:
            return None
        size_x, step = self.size_x, self.step
        goal_x = sum(tile % size_x for tile in goals) / len(goals)
        goal_y = sum(tile // size_x for tile in goals) / len(goals)

        def remaining(tile: int) -> float:
            # Never more than what is left: a bend covers half a tile each way.
            return _BEND * (abs(tile % size_x - goal_x) + abs(tile // size_x - goal_y))

        def beyond(tile: int, side: int) -> int:
            """The tile on the other side of ``side``, or -1 off the map."""
            if (side == NE and tile % size_x == 0) or (side == SW and (tile + 1) % size_x == 0):
                return -1
            there = tile + step[side]
            return there if 0 <= there < self.size else -1

        # A state is a tile and the side it was entered through.
        cost: dict[int, int] = {}
        came: dict[int, tuple[int, int, int]] = {}      # state -> (state before, left tile, through side)
        queue: list[tuple[float, int, int]] = []
        for tile in starts:
            for side in self.links(kind, tile):
                there = beyond(tile, side)
                if there >= 0:
                    state = there * 4 + (side ^ 2)
                    if cost.get(state, 1 << 60) > _STRAIGHT // 2:
                        cost[state] = _STRAIGHT // 2
                        came[state] = (-1, tile, side)
                        heapq.heappush(queue, (_STRAIGHT // 2 + remaining(there), _STRAIGHT // 2, state))

        for _ in range(_BUDGET):
            if not queue:
                return None
            _, spent, state = heapq.heappop(queue)
            if spent > cost[state]:
                continue
            tile, entered = state >> 2, state & 3
            ways = self.links(kind, tile).get(entered)
            if ways is None:
                continue
            if tile in goals:
                return self._trace(came, state)
            for left, side, price in ways:
                there = beyond(left, side)
                if there < 0:
                    continue
                onward, total = there * 4 + (side ^ 2), spent + price
                if total < cost.get(onward, 1 << 60):
                    cost[onward] = total
                    came[onward] = (state, left, side)
                    heapq.heappush(queue, (total + remaining(there), total, onward))
        return None

    def _trace(self, came: dict, state: int) -> list[Point]:
        """The line from the first tile to the last: through the middle of
        every side crossed on the way."""
        size_x = self.size_x
        last = state >> 2
        points = [(last % size_x + 0.5, last // size_x + 0.5)]
        while state >= 0:
            state, tile, side = came[state]
            x, y = tile % size_x, tile // size_x
            points.append(((x, x + 0.5, x + 1, x + 0.5)[side], (y + 0.5, y + 1, y + 0.5, y)[side]))
        points.append((tile % size_x + 0.5, tile // size_x + 0.5))
        return points[::-1]


# ---------------------------------------------------------------------------
# Lines
# ---------------------------------------------------------------------------

def simplify(points: list[Point], tolerance: float = 0.0) -> list[Point]:
    """The same line with fewer corners: none that lies within ``tolerance``
    tiles of the line between the corners kept (Douglas-Peucker)."""
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    spans = [(0, len(points) - 1)]
    while spans:
        first, last = spans.pop()
        (ax, ay), (bx, by) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length = (dx * dx + dy * dy) ** 0.5
        worst, at = tolerance, -1
        for i in range(first + 1, last):
            px, py = points[i]
            if length:
                away = abs(dx * (py - ay) - dy * (px - ax)) / length
            else:
                away = ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
            if away > worst:
                worst, at = away, i
        if at >= 0:
            keep[at] = True
            spans += [(first, at), (at, last)]
    return [point for point, kept in zip(points, keep) if kept]


def middle(points: list[Point]) -> Point:
    """The point half way along a line."""
    lengths = [((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 for (ax, ay), (bx, by) in zip(points, points[1:])]
    left = sum(lengths) / 2
    for (ax, ay), (bx, by), length in zip(points, points[1:], lengths):
        if length and left <= length:
            return ax + (bx - ax) * left / length, ay + (by - ay) * left / length
        left -= length
    return points[0]

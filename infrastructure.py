"""What every company has built, counted and priced as the game does it.

The company's infrastructure window lists pieces of rail per rail type,
signals, pieces of road and tram track, canal tiles, station tiles and
airports, and what each costs a month. None of the counts is in a savegame:
the game adds them up from the map every time it loads one
(``AfterLoadCompanyStats`` in ``saveload/company_sl.cpp``). This module walks
the map the same way, and prices the result with the game's own formulas
(``rail.h``, ``road_func.h``, ``water.h``, ``station_func.h``, ``station.cpp``).

It works on the tiles as they are stored (see ``docs/landscape.html`` of
OpenTTD) and uses nothing but the standard library.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

#: Companies are owners 0 to 14; above that a tile belongs to a town or to nobody.
MAX_COMPANIES = 15

_RAILWAY, _ROAD, _STATION, _WATER, _TUNNELBRIDGE, _OBJECT = 1, 2, 5, 6, 9, 10
#: The tiles that can hold something a company pays upkeep for.
_BUILT = re.compile(b"[\x10-\x2f\x50-\x6f\x90-\xaf]")

_SIGNALS, _DEPOT = 1, 3                    # bits 6..7 of m5 of a railway tile
_CROSSING = 1                              # the same bits of a road tile; 0 is plain road
_HORIZONTAL, _VERTICAL = 0x0C, 0x30        # two pieces of track that do not touch
_NO_ROAD_TYPE = 63
_CANAL = 1                                 # WaterClass, bits 5..6 of m1
_LOCK, _SHIP_DEPOT = 2, 3                  # WaterTileType, bits 4..7 of m5
# StationType, bits 3..6 of m6.
_ST_RAIL, _ST_AIRPORT, _ST_TRUCK, _ST_BUS, _ST_DOCK, _ST_BUOY, _ST_RAIL_WAYPOINT, _ST_ROAD_WAYPOINT = (
    0, 1, 2, 3, 5, 6, 7, 8)
_TRANSPORT_RAIL, _TRANSPORT_ROAD, _TRANSPORT_WATER = 0, 1, 2

# How much more than a plain piece the game counts these as (economy_type.h).
_TUNNELBRIDGE_FACTOR = 4
_CROSSING_FACTOR = 2
_ROAD_STOP_FACTOR = 2      # also a road depot and a level crossing
_LOCK_DEPOT_FACTOR = 2

_BITS = bytes(bin(i).count("1") for i in range(256))

#: Label -> (the name in the build menu, maintenance cost factor) of the rail
#: types built into the game (table/railtypes.h, lang/english.txt).
RAIL_TYPES = {"RAIL": ("Railway", 8), "ELRL": ("Electrified railway", 12),
              "MONO": ("Monorail", 16), "MGLV": ("Maglev", 24)}
#: (label, is a tram type) -> the same for the road types (table/roadtypes.h).
ROAD_TYPES = {("ROAD", False): ("Road", 16), ("ELRL", True): ("Tramway", 24)}
#: The types of a savegame that does not list its own, by their number.
DEFAULT_RAIL_LABELS = ("RAIL", "ELRL", "MONO", "MGLV")
DEFAULT_ROAD_LABELS = (("ROAD", False), ("ELRL", True))
#: Maintenance cost factor of the built-in airports, by their type
#: (table/airport_defaults.h); the last one is the heliport of an oil rig.
AIRPORT_FACTORS = (7, 24, 4, 28, 42, 20, 7, 72, 14, 0)

# Base prices before inflation (table/pricebase.h). All are "running" prices,
# so the vehicle running cost setting scales them: low, medium, high.
_BASE_PRICES = {"rail": 10, "road": 10, "water": 8, "station": 100, "airport": 5000}
_RUNNING_COSTS = (6, 8, 9)


@dataclass
class Counts:
    """What one company has on the map, in the units of its infrastructure window."""
    #: Rail type -> pieces of track.
    rail: dict[int, int] = field(default_factory=dict)
    #: Road or tram type -> pieces of road.
    road: dict[int, int] = field(default_factory=dict)
    signals: int = 0
    water: int = 0
    stations: int = 0


def count(size_x: int, size_y: int, types: bytes, heights: bytes, m1: bytes, m3: bytes,
          m4: bytes, m5: bytes, m6: bytes, m7: bytes, m8: bytes) -> Optional[dict[int, Counts]]:
    """Add up the map per company; ``None`` when the map is not all there.
    Airports are not counted here: they are stations, not tiles."""
    size = size_x * size_y
    if not size or len(m8) != 2 * size or any(
            len(part) != size for part in (types, heights, m1, m3, m4, m5, m6, m7)):
        return None
    out: dict[int, Counts] = {}
    steps = (-1, size_x, 1, -size_x)       # north-east, south-east, south-west, north-west
    last = size - 1

    def of(owner: int) -> Optional[Counts]:
        if owner >= MAX_COMPANIES:
            return None
        found = out.get(owner)
        if found is None:
            found = out[owner] = Counts()
        return found

    def add_rail(tile: int, pieces: int) -> None:
        company = of(m1[tile] & 0x1F)
        if company is not None:
            rail_type = m8[2 * tile + 1] & 0x3F
            company.rail[rail_type] = company.rail.get(rail_type, 0) + pieces

    def add_road(tile: int, road_owner: int, tram_owner: int, pieces: int,
                 tram_pieces: Optional[int] = None) -> None:
        """Road and tram track of a tile each have a type, and mostly an owner, of their own."""
        road_type = m4[tile] & 0x3F
        tram_type = (m8[2 * tile] << 8 | m8[2 * tile + 1]) >> 6 & 0x3F
        for kind, owner, amount in ((road_type, road_owner & 0x1F, pieces),
                                    (tram_type, tram_owner, pieces if tram_pieces is None else tram_pieces)):
            company = of(owner) if kind != _NO_ROAD_TYPE else None
            if company is not None:
                company.road[kind] = company.road.get(kind, 0) + amount

    def lowest(tile: int) -> int:
        return min(heights[tile], heights[min(tile + 1, last)], heights[min(tile + size_x, last)],
                   heights[min(tile + size_x + 1, last)])

    def other_end(tile: int) -> int:
        """The far end of a tunnel or a bridge, or -1 for one that has none."""
        head = m5[tile]
        towards, bridge = head & 3, head & 0x80
        wanted = bridge | towards ^ 2      # the same kind of head, facing back
        level = 0 if bridge else lowest(tile)
        other = tile
        for _ in range(size_x + size_y):
            other += steps[towards]
            if not 0 <= other < size:
                break
            if (types[other] >> 4 == _TUNNELBRIDGE and m5[other] & 0x83 == wanted
                    and (bridge or lowest(other) == level)):
                return other
        return -1

    for match in _BUILT.finditer(types):
        tile = match.start()
        kind, five = types[tile] >> 4, m5[tile]

        if kind == _RAILWAY:
            pieces = 1                     # a depot
            if five >> 6 != _DEPOT:
                tracks = five & 0x3F
                pieces = _BITS[tracks]
                # Tracks that cross or join need points, and count squared.
                if pieces > 1 and tracks not in (_HORIZONTAL, _VERTICAL):
                    pieces *= pieces
            add_rail(tile, pieces)
            if five >> 6 == _SIGNALS:
                company = of(m1[tile] & 0x1F)
                if company is not None:
                    company.signals += _BITS[m3[tile] >> 4]

        elif kind == _ROAD:
            # The owner of tram track is four bits of m3: a company, or 15 for nobody.
            if five >> 6 == 0:
                add_road(tile, m1[tile], m3[tile] >> 4, _BITS[five & 0x0F], _BITS[m3[tile] & 0x0F])
            elif five >> 6 == _CROSSING:
                add_rail(tile, _CROSSING_FACTOR)
                add_road(tile, m7[tile], m3[tile] >> 4, _ROAD_STOP_FACTOR)
            else:
                # A depot has one owner, whatever is laid in it.
                add_road(tile, m1[tile], m1[tile] & 0x1F, _ROAD_STOP_FACTOR)

        elif kind == _STATION:
            station = m6[tile] >> 3 & 0x0F
            company = of(m1[tile] & 0x1F)
            if company is not None and station not in (_ST_AIRPORT, _ST_BUOY):
                company.stations += 1
            if station in (_ST_RAIL, _ST_RAIL_WAYPOINT):
                if not m3[tile] & 1:       # a tile no train can pass has no track
                    add_rail(tile, 1)
            elif station in (_ST_BUS, _ST_TRUCK, _ST_ROAD_WAYPOINT):
                add_road(tile, m7[tile], m3[tile] >> 4, _ROAD_STOP_FACTOR)
            elif station in (_ST_DOCK, _ST_BUOY):
                if company is not None and m1[tile] >> 5 & 3 == _CANAL:
                    company.water += 1

        elif kind == _WATER:
            part = five >> 4
            company = of(m1[tile] & 0x1F) if part in (_LOCK, _SHIP_DEPOT) else None
            if company is not None:
                if part == _SHIP_DEPOT:
                    company.water += _LOCK_DEPOT_FACTOR
                elif five >> 2 & 3 == 0:
                    # The middle of a lock stands for all three of its tiles,
                    # and is not a canal tile besides.
                    company.water += 3 * _LOCK_DEPOT_FACTOR
                    continue
            if m1[tile] >> 5 & 3 == _CANAL:
                company = of(m1[tile] & 0x1F)
                if company is not None:
                    company.water += 1

        elif kind == _OBJECT:
            if m1[tile] >> 5 & 3 == _CANAL:
                company = of(m1[tile] & 0x1F)
                if company is not None:
                    company.water += 1

        else:
            # A tunnel or a bridge is counted once, from its northern end, and
            # four times over for all the structure it takes.
            other = other_end(tile)
            if tile < other:
                length = abs(other % size_x + other // size_x - tile % size_x - tile // size_x) + 1
                pieces = length * _TUNNELBRIDGE_FACTOR
                transport = five >> 2 & 3
                if transport == _TRANSPORT_RAIL:
                    add_rail(tile, pieces)
                elif transport == _TRANSPORT_ROAD:
                    add_road(tile, m7[tile], m3[tile] >> 4, 2 * pieces)
                elif transport == _TRANSPORT_WATER:
                    company = of(m1[tile] & 0x1F)
                    if company is not None:
                        company.water += pieces
    return out


# ---------------------------------------------------------------------------
# What it costs a month
# ---------------------------------------------------------------------------

def int_sqrt(number: int) -> int:
    """The square root rounded to the nearest whole number (``IntSqrt``)."""
    root = int(number ** 0.5)
    while root * root > number:
        root -= 1
    while (root + 1) * (root + 1) <= number:
        root += 1
    return root + 1 if number - root * root > root else root


def prices(running_costs: int, inflation: int) -> dict[str, int]:
    """The base prices of upkeep at a savegame's price level (``RecomputePrices``).
    ``running_costs`` is the vehicle running cost setting, ``inflation`` the
    savegame's price inflation, 65536 for none. A NewGRF that changes base
    costs is not known here."""
    scale = _RUNNING_COSTS[min(max(running_costs, 0), len(_RUNNING_COSTS) - 1)]
    return {name: (start * scale * inflation >> 19) or 1 for name, start in _BASE_PRICES.items()}


def rail_cost(price: dict[str, int], factor: int, pieces: int, all_pieces: int) -> int:
    """Upkeep of ``pieces`` of one rail type, for a company with ``all_pieces``
    of rail in all: the more it has, the more each piece costs."""
    return price["rail"] * factor * pieces * (1 + int_sqrt(all_pieces)) >> 11


def signal_cost(price: dict[str, int], signals: int) -> int:
    return price["rail"] * 15 * signals * (1 + int_sqrt(signals)) >> 8


def road_cost(price: dict[str, int], factor: int, pieces: int, all_pieces: int) -> int:
    """As :func:`rail_cost`; road and tram track are added up apart."""
    return price["road"] * factor * pieces * (1 + int_sqrt(all_pieces)) >> 12


def canal_cost(price: dict[str, int], tiles: int) -> int:
    return price["water"] * tiles * (1 + int_sqrt(tiles)) >> 6


def station_cost(price: dict[str, int], tiles: int) -> int:
    return price["station"] * tiles * (1 + int_sqrt(tiles)) >> 7


def airport_cost(price: dict[str, int], factors: list[int]) -> int:
    """Upkeep of airports, given the maintenance cost factor of each."""
    return price["airport"] * sum(factors) >> 3

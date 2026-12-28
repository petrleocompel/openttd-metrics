"""Tests for the map picture and the projection the dashboards' map uses."""

import math
import random
import struct
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import worldmap as wm  # noqa: E402


def pixels(png: bytes) -> list[bytes]:
    """The rows of palette indices of a PNG that :func:`worldmap._png` wrote."""
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    pos, chunks = 8, {}
    while pos < len(png):
        length, kind = struct.unpack(">I4s", png[pos:pos + 8])
        data = png[pos + 8:pos + 8 + length]
        assert struct.unpack(">I", png[pos + 8 + length:pos + 12 + length])[0] == zlib.crc32(kind + data)
        chunks[kind] = data
        pos += 12 + length
    width, height, depth, colour = struct.unpack(">IIBB", chunks[b"IHDR"][:10])
    assert (depth, colour) == (8, 3) and chunks[b"PLTE"] == wm.PALETTE and chunks[b"tRNS"] == b"\0"
    raw = zlib.decompress(chunks[b"IDAT"])
    assert len(raw) == height * (width + 1)
    return [raw[row * (width + 1) + 1:(row + 1) * (width + 1)] for row in range(height)]


class Tiles:
    """Reads pixels of the written pyramid by world position."""

    def __init__(self, directory: Path):
        self.directory, self.cache = directory, {}

    def at(self, zoom: int, px: float, py: float) -> int:
        shrink = 1 << (wm.MAX_ZOOM - zoom)
        px, py = int(px / shrink), int(py / shrink)
        key = (zoom, px // wm.TILE, py // wm.TILE)
        if key not in self.cache:
            self.cache[key] = pixels((self.directory / str(zoom) / str(key[1]) / f"{key[2]}.png").read_bytes())
        return self.cache[key][py % wm.TILE][px % wm.TILE]


# ---------------------------------------------------------------------------
# Projection
# ---------------------------------------------------------------------------

def test_the_map_is_shown_as_in_the_game():
    p = wm.Projection(1024, 1024)
    assert (p.scale, p.width, p.height, p.left, p.top) == (1, 4096, 2048, 0, 1024)
    # Tile (0, 0) is the top corner, x runs down to the left, y down to the right.
    assert p.pixel(0, 0) == (2048, 1024)
    assert p.pixel(1024, 0) == (0, 2048)
    assert p.pixel(0, 1024) == (4096, 2048)
    assert p.pixel(1024, 1024) == (2048, 3072)
    assert p.lonlat(0, 0) == (0.0, 66.51326)
    assert p.lonlat(1024, 0) == (-180.0, 0.0)
    assert p.lonlat(1024, 1024) == (0.0, -66.51326)


@pytest.mark.parametrize("size_x, size_y, scale, width, height", [
    (64, 64, 16, 4096, 2048),          # a small map is enlarged
    (2048, 2048, 0.5, 4096, 2048),     # a large one reduced
    (4096, 4096, 0.25, 4096, 2048),
    (512, 1024, 1, 3072, 1536),        # what does not fill the world is centred
    (4096, 64, 0.25, 2080, 1040),
])
def test_every_map_fits_the_same_world(size_x, size_y, scale, width, height):
    p = wm.Projection(size_x, size_y)
    assert (p.scale, p.width, p.height) == (scale, width, height)
    assert (p.left, p.top) == ((wm.WORLD - width) // 2, (wm.WORLD - height) // 2)
    for x, y in ((0, 0), (size_x, 0), (0, size_y), (size_x, size_y)):
        px, py = p.pixel(x, y)
        assert p.left <= px <= p.left + width and p.top <= py <= p.top + height


def test_latitude_is_what_a_web_map_draws_at_that_pixel():
    p = wm.Projection(1024, 1024)
    for x, y in ((100, 900), (512.5, 3.25), (1000, 1000)):
        lon, lat = p.lonlat(x, y)
        px, py = p.pixel(x, y)
        assert (lon + 180) / 360 * wm.WORLD == pytest.approx(px, abs=0.01)
        mercator = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
        assert (1 - mercator / math.pi) / 2 * wm.WORLD == pytest.approx(py, abs=0.01)


# ---------------------------------------------------------------------------
# What a tile shows
# ---------------------------------------------------------------------------

def test_classify():
    size = 64
    n = size * size
    types, heights, m5 = bytearray(n), bytearray(n), bytearray(n)
    for tile, (tile_type, height, five) in enumerate([
            (0, 0, 0), (0, 31, 0),          # clear land, low and at the highest point
            (1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 16, 0), (5, 0, 0), (6, 0, 0), (7, 0, 0), (8, 0, 0),
            (9, 0, 0 << 2), (9, 0, 1 << 2), (9, 0, 2 << 2),   # a rail bridge, a road tunnel, an aqueduct
            (10, 0, 0)]):                                     # an object, such as owned land
        types[tile], heights[tile], m5[tile] = tile_type << 4 | 0b0101, height, five | 0b11
    kinds = wm.classify(size, size, bytes(types), bytes(heights), bytes(m5))
    assert list(kinds[:14]) == [
        wm.LAND, wm.LAND + 15, wm.RAIL, wm.ROAD, wm.HOUSE, wm.TREES + 8, wm.STATION, wm.WATER, wm.VOID,
        wm.INDUSTRY, wm.RAIL, wm.ROAD, wm.WATER, wm.LAND]
    assert len(kinds) == n and max(kinds) < 128 and max(kinds) * 3 < len(wm.PALETTE)


def test_classify_needs_the_whole_map():
    assert wm.classify(64, 64, bytes(4096), bytes(4096), b"") is None
    assert wm.classify(64, 64, bytes(4096), bytes(10), bytes(4096)) is None
    assert wm.classify(0, 0, b"", b"", b"") is None
    assert wm.classify(64, 64, bytes(4096), bytes(4096), bytes(4096)) == bytes([wm.LAND]) * 4096   # flat land


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------

def test_max_bytes_and_halve():
    rng = random.Random(1)
    a, b = bytes(rng.randrange(128) for _ in range(500)), bytes(rng.randrange(128) for _ in range(500))
    assert wm._max_bytes(a, b) == bytes(map(max, a, b))
    assert wm._max_bytes(b"\x7f\x00", b"\x00\x7f") == b"\x7f\x7f"
    assert wm._halve([bytes([1, 2, 3, 3]), bytes([5, 0, 0, 0]),
                      bytes([0, 0, 9, 1]), bytes([0, 7, 1, 1])]) == [bytes([5, 3]), bytes([7, 9])]


@pytest.mark.parametrize("size_x, size_y", [(6, 4), (4, 6), (8, 8), (2, 7)])
def test_isometric_shows_the_tile_under_every_pixel(size_x, size_y):
    tiles = bytes(range(1, size_x * size_y + 1))
    rows = list(wm._isometric(tiles, size_x, size_y))
    span = size_x + size_y
    assert len(rows) == span and all(len(row) == 2 * span for row in rows)
    for r, row in enumerate(rows):
        for j, shown in enumerate(row):
            # The middle of the pixel, in tiles: across is y - x, down is x + y.
            across, down = (j + 0.5) / 2 - size_x, r + 0.5
            x, y = math.floor((down - across) / 2), math.floor((down + across) / 2)
            inside = 0 <= x < size_x and 0 <= y < size_y
            assert shown == (tiles[y * size_x + x] if inside else 0), (r, j)
    assert set(b"".join(rows)) == set(tiles) | {0}        # no tile is left out


def test_every_tile_is_drawn_where_its_position_points(tmp_path):
    size = 64
    rng = random.Random(7)
    tiles = bytes(rng.randrange(1, 39) for _ in range(size * size))
    p = wm.Projection(size, size)
    assert wm.write_tiles(tiles, p, tmp_path) == sum(4 ** zoom for zoom in range(wm.MAX_ZOOM + 1))
    drawn = Tiles(tmp_path)
    for y in range(size):
        for x in range(size):
            assert drawn.at(wm.MAX_ZOOM, *p.pixel(x + 0.5, y + 0.5)) == tiles[y * size + x], (x, y)
    # Outside the map nothing is drawn.
    assert drawn.at(wm.MAX_ZOOM, 5, 5) == 0 and drawn.at(wm.MAX_ZOOM, 2048, p.top - 1) == 0
    assert drawn.at(wm.MAX_ZOOM, 2048, p.top) != 0
    # The same picture again changes no file.
    assert wm.write_tiles(tiles, p, tmp_path) == 0
    assert not list(tmp_path.rglob("*.part"))


def test_a_railway_survives_every_zoom_level(tmp_path):
    size = 64
    tiles = bytearray([wm.LAND]) * (size * size)
    tiles[20 * size + 30] = wm.RAIL
    p = wm.Projection(size, size)
    wm.write_tiles(bytes(tiles), p, tmp_path)
    drawn = Tiles(tmp_path)
    for zoom in range(wm.MAX_ZOOM + 1):
        assert drawn.at(zoom, *p.pixel(30.5, 20.5)) == wm.RAIL, zoom
        assert drawn.at(zoom, *p.pixel(10.5, 50.5)) == wm.LAND, zoom
    assert len(pixels((tmp_path / "0" / "0" / "0.png").read_bytes())) == wm.TILE


def test_a_large_map_is_reduced_without_losing_thin_things():
    size_x, size_y = 2048, 64
    tiles = bytearray([wm.LAND]) * (size_x * size_y)
    tiles[40 * size_x + 1000] = wm.RAIL                  # one tile of railway: half a pixel wide
    p = wm.Projection(size_x, size_y)
    rows = list(wm._picture(bytes(tiles), p))
    assert p.scale == 0.5 and len(rows) == p.height and {len(row) for row in rows} == {p.width}
    px, py = p.pixel(1000.5, 40.5)
    assert rows[int(py) - p.top][int(px) - p.left] == wm.RAIL
    assert b"".join(rows).count(bytes([wm.RAIL])) <= 4

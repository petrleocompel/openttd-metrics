#!/usr/bin/env python3
"""
OpenTTD Metrics Bridge
======================
Connects to the OpenTTD admin port, collects company metrics and GameScript
JSON messages, and writes them to InfluxDB (v1 or v2) using the line protocol.

Works with OpenTTD 14, 15 and 16 using the encrypted admin login
(AdminJoinSecure), and with older servers using the legacy plain-text login.
JGR's Patch Pack has the same admin port; savegame.py reads its savegames.

Configuration (environment variables):
    OTTD_HOST          OpenTTD server host               (default: localhost)
    OTTD_PORT          OpenTTD *admin* port              (default: 3977)
    OTTD_PASSWORD      Admin password (admin_password)   (required unless a key is used)
    OTTD_AUTH          "secure", "insecure" or "auto"    (default: secure)
    OTTD_SECRET_KEY    Hex X25519 secret key for         (default: unset)
                       admin_authorized_keys login
    OTTD_APP_NAME      Name shown in OpenTTD admin list  (default: "Metrics Bridge")

    METRICS_INTERVAL   Seconds between company polls;    (default: 15)
                       0 disables polling (GameScript
                       messages only)

    OTTD_SAVE_DIR      Directory the server writes its   (default: unset)
                       savegames to. When set, the newest
                       save is read for vehicle, line,
                       station, town, industry and
                       expense metrics
    OTTD_NEWGRF_DIR    The server's NewGRF directory;    (default: unset)
                       only needed when town names,
                       houses or vehicles come from a
                       NewGRF
    OTTD_LANGUAGE      Language of the names the game    (default: en)
                       makes up itself, such as default
                       station and vehicle names: en, cs
    OTTD_MAP_DIR       Directory to draw the game map    (default: unset)
                       into, as tiles for the Map
                       dashboard; Grafana must serve it
    SAVE_POLL_INTERVAL Seconds between checks for a new  (default: 15)
                       savegame
    OTTD_LIVE_INTERVAL Seconds between savegames the     (default: 0, off)
                       bridge asks the server for, so
                       that the savegame metrics do not
                       wait for an autosave. The server
                       writes them to metrics-live.sav in
                       OTTD_SAVE_DIR, only while the game
                       runs

    INFLUX_URL         InfluxDB base URL                 (default: http://localhost:8086)
    INFLUX_VERSION     "v1" or "v2"                      (default: v2)
    INFLUX_TOKEN       Token for v2 / "user:pass" for v1
    INFLUX_ORG         v2 organisation                   (default: openttd)
    INFLUX_BUCKET      v2 bucket / v1 database           (default: openttd)
    INFLUX_PRECISION   Time precision "s" or "ms"        (default: s)

    GAME_TAG           Tag added to every metric to      (default: default)
                       identify the server instance

Several games (one bridge for several servers):
    OTTD_GAMES         Names of the games, separated by  (default: unset)
                       commas. A name is the game's tag;
                       GAME_TAG is not used then. Any
                       OTTD_* setting above can be given
                       for one game as OTTD_<NAME>_...,
                       for example OTTD_MAIN_PORT; the
                       plain variable is what the games
                       share
    OTTD_CONFIG        A TOML file with the same         (default: unset)
                       settings: [defaults] and one
                       [games.<name>] for each game. See
                       "Several games" in the README
    LOG_LEVEL          Logging level                     (default: INFO)
    RECONNECT_DELAY    Seconds between reconnect tries   (default: 10)
"""

import base64
import datetime
import hashlib
import json
import logging
import os
import re
import select
import signal
import socket
import struct
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Mapping, Optional

__version__ = "2.16.0"


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

class _GameName(logging.Filter):
    """Puts the name of the game in front of what its threads log. Only the
    threads of a bridge that serves several games carry one (see :func:`start`)."""

    def filter(self, record: logging.LogRecord) -> bool:
        game = getattr(threading.current_thread(), "game", "")
        record.game = f"[{game}] " if game else ""
        return True


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)-8s %(game)s%(message)s",
)
for _handler in logging.getLogger().handlers:
    _handler.addFilter(_GameName())
log = logging.getLogger("metrics-bridge")


# ---------------------------------------------------------------------------
# Admin port constants (from OpenTTD src/network/core/tcp_admin.h)
# ---------------------------------------------------------------------------

class PktType:
    # Admin → Server
    ADMIN_JOIN             = 0
    ADMIN_QUIT             = 1
    ADMIN_UPDATE_FREQUENCY = 2
    ADMIN_POLL             = 3
    ADMIN_RCON             = 5
    ADMIN_PING             = 7
    ADMIN_JOIN_SECURE      = 9
    ADMIN_AUTH_RESPONSE    = 10

    # Server → Admin (values ≥ 100)
    SERVER_FULL            = 100
    SERVER_BANNED          = 101
    SERVER_ERROR           = 102
    SERVER_PROTOCOL        = 103
    SERVER_WELCOME         = 104
    SERVER_NEW_GAME        = 105
    SERVER_SHUTDOWN        = 106
    SERVER_DATE            = 107
    SERVER_CLIENT_INFO     = 109
    SERVER_COMPANY_INFO    = 114
    SERVER_COMPANY_UPDATE  = 115
    SERVER_COMPANY_REMOVE  = 116
    SERVER_COMPANY_ECONOMY = 117
    SERVER_COMPANY_STATS   = 118
    SERVER_RCON            = 120
    SERVER_GAMESCRIPT      = 124
    SERVER_RCON_END        = 125
    SERVER_PONG            = 126
    SERVER_AUTH_REQUEST    = 128
    SERVER_ENABLE_ENC      = 129


class UpdateType:
    DATE            = 0
    CLIENT_INFO     = 1
    COMPANY_INFO    = 2
    COMPANY_ECONOMY = 3
    COMPANY_STATS   = 4
    CHAT            = 5
    CONSOLE         = 6
    CMD_NAMES       = 7
    CMD_LOGGING     = 8
    GAMESCRIPT      = 9


class UpdateFrequency:
    # Bit positions in the AdminUpdateFrequencies bitset
    POLL      = 1 << 0
    DAILY     = 1 << 1
    WEEKLY    = 1 << 2
    MONTHLY   = 1 << 3
    QUARTERLY = 1 << 4
    ANNUALLY  = 1 << 5
    AUTOMATIC = 1 << 6


class AuthMethod:
    # NetworkAuthenticationMethod (src/network/network_crypto.h)
    X25519_KEY_EXCHANGE_ONLY = 0   # never accepted on the admin port
    X25519_PAKE              = 1   # password
    X25519_AUTHORIZED_KEY    = 2   # admin_authorized_keys


class ErrorCode:
    # NetworkErrorCode (src/network/network_type.h)
    ILLEGAL_PACKET = 4
    NOT_AUTHORIZED = 7
    WRONG_PASSWORD = 11
    NO_AUTH_METHOD = 23

    NAMES = {
        0: "general error",
        4: "illegal packet",
        7: "not authorized (plain-text admin login is disabled: allow_insecure_admin_login = false)",
        8: "packet not expected",
        11: "wrong password",
        13: "kicked",
        15: "server full",
        17: "timeout waiting for password",
        23: "no authentication method available (is admin_password set on the server?)",
    }

    @classmethod
    def describe(cls, code: int) -> str:
        return f"{cls.NAMES.get(code, 'unknown error')} (code {code})"


POLL_ALL = 0xFFFFFFFF
#: The savegame the server writes for the bridge between its autosaves, without
#: the ``.sav`` the game adds. Always the same file, so the autosaves stay what
#: they are: the backups of the game.
LIVE_SAVE = "metrics-live"
#: The least OTTD_LIVE_INTERVAL: the game stands still while it copies its state.
MIN_LIVE_INTERVAL = 10
SERVER_CLIENT_ID = 1      # the server lists itself as a client
SPECTATOR = 255           # company id of clients that are not in a company


class AdminError(ConnectionError):
    """The admin port refused us or the connection is unusable."""


class AuthRejected(AdminError):
    """The server rejected our credentials; retrying another method will not help."""


# ---------------------------------------------------------------------------
# Packet I/O helpers
# ---------------------------------------------------------------------------

class PacketReader:
    """Reads typed values from a raw bytes buffer (little-endian)."""

    def __init__(self, data: bytes) -> None:
        self._buf = data
        self._pos = 0

    def remaining(self) -> int:
        return len(self._buf) - self._pos

    def _unpack(self, fmt: str, size: int) -> int:
        if self.remaining() < size:
            raise ValueError("packet is shorter than expected")
        v = struct.unpack_from(fmt, self._buf, self._pos)[0]
        self._pos += size
        return v

    def read_uint8(self) -> int:
        return self._unpack("<B", 1)

    def read_uint16(self) -> int:
        return self._unpack("<H", 2)

    def read_uint32(self) -> int:
        return self._unpack("<I", 4)

    def read_uint64(self) -> int:
        return self._unpack("<Q", 8)

    def read_int64(self) -> int:
        return self._unpack("<q", 8)

    def read_bool(self) -> bool:
        return self.read_uint8() != 0

    def read_bytes(self, n: int) -> bytes:
        if self.remaining() < n:
            raise ValueError("packet is shorter than expected")
        v = self._buf[self._pos:self._pos + n]
        self._pos += n
        return v

    def read_string(self) -> str:
        end = self._buf.find(b"\x00", self._pos)
        if end < 0:
            raise ValueError("unterminated string in packet")
        s = self._buf[self._pos:end].decode("utf-8", errors="replace")
        self._pos = end + 1
        return s


class PacketBuilder:
    """Builds the payload of a packet (everything after the type byte)."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def uint8(self, v: int) -> "PacketBuilder":
        self._buf += struct.pack("<B", v)
        return self

    def uint16(self, v: int) -> "PacketBuilder":
        self._buf += struct.pack("<H", v)
        return self

    def uint32(self, v: int) -> "PacketBuilder":
        self._buf += struct.pack("<I", v)
        return self

    def string(self, s: str) -> "PacketBuilder":
        self._buf += s.encode("utf-8") + b"\x00"
        return self

    def raw(self, data: bytes) -> "PacketBuilder":
        self._buf += data
        return self

    def build(self) -> bytes:
        return bytes(self._buf)


# ---------------------------------------------------------------------------
# Cryptography for the secure admin login (OpenTTD ≥ 14)
#
# OpenTTD uses Monocypher: an X25519 key exchange, BLAKE2b to derive the
# session keys (mixing in the password), and XChaCha20-Poly1305 to encrypt
# every packet after the handshake. The key is ratcheted after each packet.
# ---------------------------------------------------------------------------

KEY_SIZE = 32
NONCE_SIZE = 24
MAC_SIZE = 16
KEY_EXCHANGE_MESSAGE_SIZE = 8

_CHACHA_CONSTANTS = struct.unpack("<4I", b"expand 32-byte k")


def _require_cryptography():
    try:
        import cryptography  # noqa: F401
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise AdminError(
            "The secure admin login needs the 'cryptography' package "
            "(pip install cryptography), or set OTTD_AUTH=insecure for old servers"
        ) from exc


def _chacha20(key: bytes, nonce8: bytes, counter: int, data: bytes) -> bytes:
    """ChaCha20 in the original (DJB) layout: 64-bit counter, 64-bit nonce."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

    iv = struct.pack("<Q", counter) + nonce8
    return Cipher(algorithms.ChaCha20(key, iv), mode=None).encryptor().update(data)


def hchacha20(key: bytes, nonce16: bytes) -> bytes:
    """HChaCha20: derives the XChaCha20 sub-key from a key and 16 nonce bytes.

    The ChaCha20 block function outputs ``rounds(state) + state``; HChaCha20 is
    words 0-3 and 12-15 of ``rounds(state)``, so it is recovered from one
    keystream block by subtracting the known initial state.
    """
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

    block = Cipher(algorithms.ChaCha20(key, nonce16), mode=None).encryptor().update(bytes(64))
    words = struct.unpack("<16I", block)
    nonce_words = struct.unpack("<4I", nonce16)
    out = [(words[i] - _CHACHA_CONSTANTS[i]) & 0xFFFFFFFF for i in range(4)]
    out += [(words[12 + i] - nonce_words[i]) & 0xFFFFFFFF for i in range(4)]
    return struct.pack("<8I", *out)


def _poly1305_tag(auth_key: bytes, ad: bytes, ciphertext: bytes) -> bytes:
    from cryptography.hazmat.primitives import poly1305

    def pad16(data: bytes) -> bytes:
        return bytes(-len(data) % 16)

    mac = poly1305.Poly1305(auth_key)
    mac.update(ad + pad16(ad) + ciphertext + pad16(ciphertext))
    mac.update(struct.pack("<QQ", len(ad), len(ciphertext)))
    return mac.finalize()


class AeadStream:
    """Monocypher's incremental XChaCha20-Poly1305 (crypto_aead_init_x/write/read).

    The first message is plain XChaCha20-Poly1305; after every message the key
    is replaced by the second half of the ChaCha20 block that produced the
    Poly1305 key, so each packet is encrypted with a fresh key.
    """

    def __init__(self, key: bytes, nonce: bytes) -> None:
        if len(key) != KEY_SIZE or len(nonce) != NONCE_SIZE:
            raise ValueError("invalid key or nonce size")
        self._key = hchacha20(key, nonce[:16])
        self._nonce = nonce[16:]

    def encrypt(self, plaintext: bytes, ad: bytes = b"") -> tuple[bytes, bytes]:
        """Returns (mac, ciphertext)."""
        block = _chacha20(self._key, self._nonce, 0, bytes(64))
        ciphertext = _chacha20(self._key, self._nonce, 1, plaintext)
        mac = _poly1305_tag(block[:32], ad, ciphertext)
        self._key = block[32:]
        return mac, ciphertext

    def decrypt(self, mac: bytes, ciphertext: bytes, ad: bytes = b"") -> bytes:
        import hmac

        block = _chacha20(self._key, self._nonce, 0, bytes(64))
        if not hmac.compare_digest(mac, _poly1305_tag(block[:32], ad, ciphertext)):
            raise AdminError("Packet authentication failed (corrupt or tampered data)")
        plaintext = _chacha20(self._key, self._nonce, 1, ciphertext)
        self._key = block[32:]
        return plaintext


class KeyExchange:
    """Client side of OpenTTD's X25519 authentication (PAKE and authorized key)."""

    def __init__(self, secret_key: Optional[bytes] = None) -> None:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

        if secret_key is None:
            self._secret = X25519PrivateKey.generate()
        else:
            self._secret = X25519PrivateKey.from_private_bytes(secret_key)
        self.public_key = self._secret.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        self._client_to_server = b""
        self._server_to_client = b""

    def respond(self, server_public_key: bytes, nonce: bytes, extra_payload: bytes) -> bytes:
        """Derives the session keys and builds the authentication response.

        ``extra_payload`` is the password for PAKE and empty for authorized keys.
        A server that does not know it derives different keys and fails to
        verify our response, without the password ever being transmitted.
        """
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey

        try:
            shared = self._secret.exchange(X25519PublicKey.from_public_bytes(server_public_key))
        except ValueError as exc:
            raise AdminError("Server sent an invalid public key") from exc

        keys = hashlib.blake2b(
            shared + server_public_key + self.public_key + extra_payload, digest_size=64
        ).digest()
        self._client_to_server, self._server_to_client = keys[:KEY_SIZE], keys[KEY_SIZE:]

        message = os.urandom(KEY_EXCHANGE_MESSAGE_SIZE)
        mac, ciphertext = AeadStream(self._client_to_server, nonce).encrypt(message, ad=self.public_key)
        return self.public_key + mac + ciphertext

    def streams(self, encryption_nonce: bytes) -> tuple[AeadStream, AeadStream]:
        """Returns the (send, receive) packet encryption streams."""
        return (
            AeadStream(self._client_to_server, encryption_nonce),
            AeadStream(self._server_to_client, encryption_nonce),
        )


# ---------------------------------------------------------------------------
# InfluxDB writer
# ---------------------------------------------------------------------------

def _escape_tag(value: str) -> str:
    """Escape special characters in InfluxDB tag values."""
    value = value.replace("\n", " ").replace("\r", " ")
    return value.replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")


def _to_int(value) -> int:
    """Coerce a (possibly non-integer) JSON value to an integer field."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


_PRECISION_DIVISORS = {"s": 10**9, "ms": 10**6, "us": 10**3, "ns": 1}


@dataclass
class InfluxConfig:
    url: str = "http://localhost:8086"
    version: str = "v2"
    token: str = ""
    org: str = "openttd"
    bucket: str = "openttd"
    precision: str = "s"

    @classmethod
    def from_env(cls) -> "InfluxConfig":
        cfg = cls(
            url=os.getenv("INFLUX_URL", "http://localhost:8086").rstrip("/"),
            version=os.getenv("INFLUX_VERSION", "v2"),
            token=os.getenv("INFLUX_TOKEN", ""),
            org=os.getenv("INFLUX_ORG", "openttd"),
            bucket=os.getenv("INFLUX_BUCKET", "openttd"),
            precision=os.getenv("INFLUX_PRECISION", "s"),
        )
        if cfg.precision not in _PRECISION_DIVISORS:
            raise SystemExit(f"INFLUX_PRECISION must be one of {', '.join(_PRECISION_DIVISORS)}")
        return cfg


class InfluxWriter:
    def __init__(self, cfg: InfluxConfig) -> None:
        self._cfg = cfg
        if cfg.version == "v1":
            query = urllib.parse.urlencode({"db": cfg.bucket, "precision": cfg.precision})
            self._write_url = f"{cfg.url}/write?{query}"
        else:
            query = urllib.parse.urlencode(
                {"org": cfg.org, "bucket": cfg.bucket, "precision": cfg.precision}
            )
            self._write_url = f"{cfg.url}/api/v2/write?{query}"

    def timestamp(self, unix_seconds: Optional[float] = None) -> int:
        """Now, or the given Unix time, in the configured precision."""
        ns = time.time_ns() if unix_seconds is None else int(unix_seconds * 10**9)
        return ns // _PRECISION_DIVISORS[self._cfg.precision]

    def _headers(self) -> dict:
        h = {"Content-Type": "text/plain; charset=utf-8"}
        if self._cfg.token:
            if self._cfg.version == "v1":
                encoded = base64.b64encode(self._cfg.token.encode()).decode()
                h["Authorization"] = f"Basic {encoded}"
            else:
                h["Authorization"] = f"Token {self._cfg.token}"
        return h

    def write(self, lines: list[str]) -> bool:
        if not lines:
            return True
        body = "\n".join(lines).encode("utf-8")
        req = urllib.request.Request(
            self._write_url,
            data=body,
            headers=self._headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status not in (200, 204):
                    log.warning("InfluxDB returned HTTP %s", resp.status)
                    return False
        except urllib.error.HTTPError as exc:
            log.error("InfluxDB HTTP error %s: %s", exc.code, exc.read().decode("utf-8", "replace"))
            return False
        except (urllib.error.URLError, OSError) as exc:
            log.error("InfluxDB connection error: %s", getattr(exc, "reason", exc))
            return False
        return True


# ---------------------------------------------------------------------------
# Metrics → line protocol conversion
# ---------------------------------------------------------------------------

VEHICLE_FIELDS = ("trains", "lorries", "buses", "planes", "ships")
STATION_FIELDS = ("train_stations", "lorry_stations", "bus_stops", "airports", "harbours")

_DAYS_PER_400_YEARS = 146097


def game_date_to_ymd(days: int) -> tuple[int, int, int]:
    """Convert an OpenTTD calendar date (days since 1 January of year 0) to Y/M/D."""
    # Python's calendar starts at year 1; shift by one 400-year Gregorian cycle.
    d = datetime.date.fromordinal(days - 365 + _DAYS_PER_400_YEARS)
    return d.year - 400, d.month, d.day


def _company_tags(game_tag: str, company_id: int, name: str) -> str:
    return f"game={_escape_tag(game_tag)},company_id={company_id},company_name={_escape_tag(name)}"


def economy_to_line(reader: PacketReader, names: dict[int, str], game_tag: str, ts: int) -> str:
    """Convert a SERVER_COMPANY_ECONOMY packet to a line."""
    company_id = reader.read_uint8()
    fields = [
        f"balance={reader.read_int64()}i",
        f"loan={reader.read_int64()}i",
        f"income={reader.read_int64()}i",
        f"cargo_this_quarter={reader.read_uint16()}i",
    ]
    for quarter in ("last", "prev"):
        fields += [
            f"value_{quarter}_quarter={reader.read_int64()}i",
            f"performance_{quarter}_quarter={reader.read_uint16()}i",
            f"cargo_{quarter}_quarter={reader.read_uint16()}i",
        ]
    tags = _company_tags(game_tag, company_id, names.get(company_id, f"company_{company_id}"))
    return f"openttd_company_economy,{tags} {','.join(fields)} {ts}"


def stats_to_line(reader: PacketReader, names: dict[int, str], game_tag: str, ts: int,
                  trams: Optional[dict] = None) -> str:
    """Convert a SERVER_COMPANY_STATS packet to a line.

    The game counts a tram as a bus when it carries passengers and as a lorry
    otherwise, and its stops alike. ``trams`` is what the newest savegame says
    of that, per company (``savegame.TramShare``): those are taken off the
    buses, lorries and their stops and reported as ``trams`` and
    ``tram_stops``. The totals stay what the game says. A tram bought since
    that savegame is a bus or a lorry until the next one.
    """
    company_id = reader.read_uint8()
    vehicles = {name: reader.read_uint16() for name in VEHICLE_FIELDS}
    stations = {name: reader.read_uint16() for name in STATION_FIELDS}
    total_vehicles, total_stations = sum(vehicles.values()), sum(stations.values())
    share = (trams or {}).get(company_id)
    tram_count = tram_stops = 0
    if share is not None:
        for field, counted in (("buses", share.buses), ("lorries", share.lorries)):
            counted = min(counted, vehicles[field])
            vehicles[field] -= counted
            tram_count += counted
        for field, counted in (("bus_stops", share.bus_stops), ("lorry_stations", share.lorry_stations)):
            stations[field] -= min(counted, stations[field])
        tram_stops = share.stations
    fields = [f"{name}={value}i" for name, value in vehicles.items()]
    fields.append(f"total_vehicles={total_vehicles}i")
    fields += [f"{name}={value}i" for name, value in stations.items()]
    fields.append(f"total_stations={total_stations}i")
    fields += [f"trams={tram_count}i", f"tram_stops={tram_stops}i"]
    tags = _company_tags(game_tag, company_id, names.get(company_id, f"company_{company_id}"))
    return f"openttd_company_fleet,{tags} {','.join(fields)} {ts}"


def game_to_lines(
    days: int, companies: dict[int, str], clients: dict[int, int], game_tag: str, ts: int
) -> list[str]:
    """Build the game summary and the per-company player counts of one poll.

    ``clients`` maps each connected client to the company it plays as.
    """
    year, month, day = game_date_to_ymd(days)
    players = sum(1 for company_id in clients.values() if company_id != SPECTATOR)
    fields = (
        f"game_date={days}i,game_year={year}i,game_month={month}i,game_day={day}i,"
        f"companies={len(companies)}i,clients={len(clients)}i,players={players}i,"
        f"spectators={len(clients) - players}i"
    )
    lines = [f"openttd_game,game={_escape_tag(game_tag)} {fields} {ts}"]
    for company_id, name in sorted(companies.items()):
        online = sum(1 for playing_as in clients.values() if playing_as == company_id)
        tags = _company_tags(game_tag, company_id, name)
        lines.append(f"openttd_company_players,{tags} players_online={online}i {ts}")
    return lines


def msg_to_lines(msg: dict, game_tag: str, ts: int) -> list[str]:
    """Convert a GameScript JSON message to InfluxDB line protocol strings."""
    if not isinstance(msg, dict):
        return []
    mtype = msg.get("type")
    lines = []

    def field(name: str, key: Optional[str] = None) -> str:
        return f"{name}={_to_int(msg.get(key or name, 0))}i"

    if mtype == "company":
        company_id = _to_int(msg.get("id", 0))
        tags = _company_tags(game_tag, company_id, str(msg.get("name", f"company_{company_id}")))
        fields = ",".join([
            field("balance"),
            field("income"),
            field("expenses"),
            field("cargo_delivered"),
            field("performance"),
            field("company_value"),
            field("trains"),
            field("road_vehicles", "rvs"),
            field("ships"),
            field("aircraft"),
            field("profit_last_year"),
            field("game_year", "year"),
            field("game_month", "month"),
        ])
        lines.append(f"openttd_company,{tags} {fields} {ts}")

    elif mtype == "industry":
        tags = (
            f"game={_escape_tag(game_tag)},industry_id={_to_int(msg.get('id', 0))},"
            f"cargo_id={_to_int(msg.get('cargo', 0))}"
        )
        fields = ",".join([
            field("produced"),
            field("transported"),
            field("game_year", "year"),
            field("game_month", "month"),
        ])
        lines.append(f"openttd_industry,{tags} {fields} {ts}")

    else:
        log.debug("Unknown message type: %s", mtype)

    return lines


# ---------------------------------------------------------------------------
# Admin port client
# ---------------------------------------------------------------------------

@dataclass
class BridgeConfig:
    """What the bridge needs to know about one game."""

    host: str = "localhost"
    port: int = 3977
    password: str = ""
    auth: str = "secure"
    secret_key: Optional[bytes] = None
    app_name: str = "Metrics Bridge"
    game_tag: str = "default"
    reconnect_delay: float = 10
    metrics_interval: float = 15
    save_dir: str = ""
    newgrf_dir: str = ""
    language: str = "en"
    map_dir: str = ""
    save_poll_interval: float = 15
    live_interval: float = 0


#: What every game can have of its own. The name is the key in the file of
#: ``OTTD_CONFIG``; in the environment it is in upper case, after ``OTTD_``
#: for all games and after ``OTTD_<GAME>_`` for one.
GAME_SETTINGS = ("host", "port", "password", "auth", "secret_key", "app_name",
                 "save_dir", "newgrf_dir", "language", "map_dir", "live_interval")


def game_env_key(game: str) -> str:
    """How a game is spelled in the name of an environment variable: in upper
    case, without accents, and with ``_`` for whatever else is not a letter or
    a digit. ``Tramvajové impérium`` reads ``OTTD_TRAMVAJOVE_IMPERIUM_PORT``."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", game) if not unicodedata.combining(c))
    return re.sub(r"[^A-Z0-9]+", "_", plain.upper()).strip("_")


def _read_games_file(path: str) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """The file of ``OTTD_CONFIG``: what the games share and what each has of its own."""
    try:
        import tomllib
    except ImportError:  # pragma: no cover - Python 3.10
        raise SystemExit("OTTD_CONFIG needs Python 3.11 or newer")
    try:
        with open(path, "rb") as handle:
            data = tomllib.load(handle)
    except OSError as exc:
        raise SystemExit(f"Cannot read OTTD_CONFIG {path}: {exc}")
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(f"OTTD_CONFIG {path} is not valid TOML: {exc}")

    def settings(table, where: str) -> dict[str, str]:
        if not isinstance(table, dict):
            raise SystemExit(f"{where} in {path} must be a table of settings")
        out = {}
        for name, value in table.items():
            if name not in GAME_SETTINGS:
                raise SystemExit(
                    f"{where} in {path} has an unknown setting '{name}'; "
                    f"known are: {', '.join(GAME_SETTINGS)}")
            if isinstance(value, bool) or not isinstance(value, (str, int)):
                raise SystemExit(f"{name} of {where} in {path} must be text or a number")
            out[name] = str(value)
        return out

    unknown = sorted(set(data) - {"defaults", "games"})
    if unknown:
        raise SystemExit(
            f"{path} has an unknown section '{unknown[0]}'; "
            "known are [defaults] and [games.<name>]")
    games = data.get("games", {})
    if not isinstance(games, dict):
        raise SystemExit(f"games in {path} must be one [games.<name>] table for each game")
    return (settings(data.get("defaults", {}), "[defaults]"),
            {name: settings(table, f"[games.{name}]") for name, table in games.items()})


def load_games(env: Mapping[str, str] = os.environ) -> list[BridgeConfig]:
    """The games to serve, from the environment and the file of ``OTTD_CONFIG``.

    Without ``OTTD_GAMES`` and ``OTTD_CONFIG`` that is one game, named by
    ``GAME_TAG`` and set up by the plain ``OTTD_*`` variables. With them every
    game has a name, which is its tag, and a setting is looked for in this
    order: ``OTTD_<GAME>_<SETTING>``, the game's table in the file,
    ``OTTD_<SETTING>``, ``[defaults]`` in the file. So what a game has of its
    own wins over what the games share, and the environment wins over the
    file. A setting a game has of its own counts even when it is empty: that
    is how one game goes without the save directory the others share.
    """
    path = env.get("OTTD_CONFIG", "").strip()
    shared, tables = _read_games_file(path) if path else ({}, {})
    listed = [name.strip() for name in env.get("OTTD_GAMES", "").split(",") if name.strip()]
    names = list(tables) + [name for name in dict.fromkeys(listed) if name not in tables]
    named = bool(names)
    if not names:
        if path:
            raise SystemExit(f"OTTD_CONFIG {path} names no game: add a [games.<name>] table")
        names = [env.get("GAME_TAG", "default")]
    elif env.get("GAME_TAG"):
        log.warning("GAME_TAG is not used when the games are named by OTTD_GAMES or OTTD_CONFIG")

    keys: dict[str, str] = {}
    for name in names if named else ():
        key = game_env_key(name)
        if not key:
            raise SystemExit(f"Game '{name}' needs a letter or a digit in its name")
        if key in keys:
            raise SystemExit(
                f"Games '{keys[key]}' and '{name}' would share their variables "
                f"(OTTD_{key}_...): rename one")
        keys[key] = name
    keys = {name: key for key, name in keys.items()}

    def interval(variable: str, default: str) -> float:
        try:
            return float(env.get(variable, default))
        except ValueError:
            raise SystemExit(f"{variable} must be a number")

    games = []
    for name in names:
        def setting(setting: str, default: str = "") -> tuple[str, str]:
            """A setting of this game and where it came from, for error messages."""
            plain = f"OTTD_{setting.upper()}"
            if named:
                own = f"OTTD_{keys[name]}_{setting.upper()}"
                if own in env:
                    return env[own], own
                if setting in tables.get(name, {}):
                    return tables[name][setting], f"{setting} of [games.{name}] in {path}"
            if plain in env:
                return env[plain], plain
            if setting in shared:
                return shared[setting], f"{setting} of [defaults] in {path}"
            return default, plain

        auth, source = setting("auth", "secure")
        auth = auth.strip().lower()
        if auth not in ("secure", "insecure", "auto"):
            raise SystemExit(f"{source} must be 'secure', 'insecure' or 'auto'")

        secret_key = None
        secret_hex, source = setting("secret_key")
        if secret_hex.strip():
            try:
                secret_key = bytes.fromhex(secret_hex.strip())
            except ValueError:
                secret_key = b""
            if len(secret_key) != KEY_SIZE:
                raise SystemExit(f"{source} must be 64 hexadecimal characters")

        port, source = setting("port", "3977")
        try:
            port = int(port)
        except ValueError:
            raise SystemExit(f"{source} must be a number")

        save_dir = setting("save_dir")[0].strip()
        live, source = setting("live_interval", "0")
        try:
            live = float(live.strip() or 0)
        except ValueError:
            raise SystemExit(f"{source} must be a number")
        if live != 0 and not live >= MIN_LIVE_INTERVAL:
            raise SystemExit(f"{source} must be 0 (off) or at least {MIN_LIVE_INTERVAL} seconds")
        if live and not save_dir:
            # Not an error: the games may share the interval and one go without savegames.
            log.warning("Game '%s' has no save directory, so %s is not used for it", name, source)
            live = 0

        games.append(BridgeConfig(
            host=setting("host", "localhost")[0].strip(),
            port=port,
            password=setting("password")[0],
            auth=auth,
            secret_key=secret_key,
            app_name=setting("app_name", "Metrics Bridge")[0],
            game_tag=name,
            reconnect_delay=interval("RECONNECT_DELAY", "10"),
            metrics_interval=interval("METRICS_INTERVAL", "15"),
            save_dir=save_dir,
            newgrf_dir=setting("newgrf_dir")[0].strip(),
            language=setting("language")[0].strip().lower() or "en",
            map_dir=setting("map_dir")[0].strip(),
            save_poll_interval=max(interval("SAVE_POLL_INTERVAL", "15"), 1),
            live_interval=live,
        ))

    # Two games that read the same server or the same saves would write one
    # game's numbers under two names.
    servers: dict[tuple[str, int], str] = {}
    saves: dict[str, str] = {}
    for game in games:
        server = (game.host.lower(), game.port)
        if server in servers:
            raise SystemExit(
                f"Games '{servers[server]}' and '{game.game_tag}' both use the admin port "
                f"{game.host}:{game.port}: give each its own OTTD_<GAME>_HOST or OTTD_<GAME>_PORT")
        servers[server] = game.game_tag
        if game.save_dir:
            directory = os.path.normpath(game.save_dir)
            if directory in saves:
                raise SystemExit(
                    f"Games '{saves[directory]}' and '{game.game_tag}' both read their saves "
                    f"from {game.save_dir}: give each its own OTTD_<GAME>_SAVE_DIR")
            saves[directory] = game.game_tag
    return games


class Stopped(Exception):
    """The bridge is shutting down."""


class AdminClient:
    """OpenTTD admin port client that forwards company metrics and GameScript JSON to InfluxDB."""

    _IO_TIMEOUT = 10          # seconds for connecting and for the handshake
    _IDLE_TIMEOUT_MIN = 60    # seconds without any packet before we reconnect
    _BATCH_WINDOW = 0.25      # seconds to wait for more packets before writing
    _STOP_CHECK = 0.5         # seconds between looks at the stop event while waiting
    _LIVE_TIMEOUT = 30        # seconds to wait for the server's answer to a live save
    _LIVE_RETRY = 10          # seconds to stay clear of an autosave that is due
    _LIVE_SLOW = 1.0          # seconds of a save's answer that are worth a warning

    def __init__(self, cfg: BridgeConfig, writer: InfluxWriter,
                 stop: Optional[threading.Event] = None) -> None:
        self._cfg = cfg
        self._writer = writer
        self._stop = stop or threading.Event()
        self._sock: Optional[socket.socket] = None
        self._rbuf = bytearray()
        self._send_stream: Optional[AeadStream] = None
        self._recv_stream: Optional[AeadStream] = None
        self._companies: dict[int, str] = {}
        # What the current poll has reported so far; reset when its date arrives.
        self._polled_companies: set[int] = set()
        self._polled_clients: dict[int, int] = {}
        self._lines: list[str] = []
        #: Company -> what of its road vehicles and stops is for trams, from
        #: the newest savegame (see :func:`stats_to_line`).
        self._trams: dict = {}
        #: Whether the fleet can be reported yet. With savegames it waits for
        #: the first look at them, or every start would report trams as buses once.
        self.fleet_ready: Callable[[], bool] = lambda: True
        #: The game date of the last poll, and of the last live save.
        self._date: Optional[int] = None
        self._live_date: Optional[int] = None
        #: When the live save the server has not answered yet was asked for.
        self._live_sent: Optional[float] = None
        self._live_failed = False
        #: Told that the server has started writing a live save.
        self.live_saved: Callable[[], None] = lambda: None
        #: Whether the server is about to write an autosave (see :meth:`_live_save`).
        self.autosave_due: Callable[[], bool] = lambda: False

    # ------------------------------------------------------------------ #
    # Public
    # ------------------------------------------------------------------ #

    def company_names(self) -> dict[int, str]:
        """Company names as last reported by the server (id -> name)."""
        return dict(self._companies)

    def saw_snapshot(self, snap) -> None:
        """Take from a savegame what the admin port does not say: which of the
        road vehicles and road stops are trams."""
        self._trams = dict(snap.trams)

    def run_forever(self) -> None:
        """Stay connected until the stop event is set, reconnecting when the
        connection breaks."""
        while not self._stop.is_set():
            try:
                self._connect()
                self._loop()
            except Stopped:
                pass
            except (AdminError, OSError) as exc:
                log.warning("Connection lost: %s", exc)
            except Exception as exc:
                log.error("Unexpected error: %s", exc, exc_info=True)
            finally:
                self._flush()   # what arrived before the connection ended still counts
                self.close()
            if self._stop.is_set():
                break
            log.info("Reconnecting in %g s …", self._cfg.reconnect_delay)
            self._stop.wait(self._cfg.reconnect_delay)

    def close(self) -> None:
        if self._sock:
            try:
                self._send(PktType.ADMIN_QUIT)
            except Exception:
                pass
            try:
                self._sock.close()
            except Exception:
                pass
        self._sock = None
        self._rbuf.clear()
        self._send_stream = None
        self._recv_stream = None

    # ------------------------------------------------------------------ #
    # Connection lifecycle
    # ------------------------------------------------------------------ #

    def _connect(self) -> None:
        modes = ["secure", "insecure"] if self._cfg.auth == "auto" else [self._cfg.auth]
        for attempt, mode in enumerate(modes):
            log.info("Connecting to %s:%s (%s login) …", self._cfg.host, self._cfg.port, mode)
            self._sock = socket.create_connection(
                (self._cfg.host, self._cfg.port), timeout=self._IO_TIMEOUT
            )
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            try:
                if mode == "secure":
                    self._join_secure()
                else:
                    self._join_insecure()
                break
            except AuthRejected:
                raise
            except (AdminError, OSError) as exc:
                if attempt == len(modes) - 1:
                    raise
                log.warning("Secure login failed (%s); falling back to plain-text login", exc)
                self.close()

        self._subscribe(UpdateType.GAMESCRIPT, UpdateFrequency.AUTOMATIC)
        self._live_sent = None
        log.info("Connected; collecting metrics every %g s", self._cfg.metrics_interval)
        if self._cfg.live_interval > 0:
            log.info("Asking the server to save %s.sav every %g s while the game runs",
                     LIVE_SAVE, self._cfg.live_interval)

    def _join_insecure(self) -> None:
        self._send(
            PktType.ADMIN_JOIN,
            PacketBuilder()
            .string(self._cfg.password)
            .string(self._cfg.app_name)
            .string(__version__)
            .build(),
        )
        self._await_welcome(None)

    def _join_secure(self) -> None:
        _require_cryptography()
        exchange = KeyExchange(self._cfg.secret_key)
        methods = 0
        if self._cfg.password:
            methods |= 1 << AuthMethod.X25519_PAKE
        if self._cfg.secret_key:
            methods |= 1 << AuthMethod.X25519_AUTHORIZED_KEY
            log.info("Authorized-key login available, public key: %s", exchange.public_key.hex().upper())
        if not methods:
            raise AuthRejected("Neither OTTD_PASSWORD nor OTTD_SECRET_KEY is set")

        self._send(
            PktType.ADMIN_JOIN_SECURE,
            PacketBuilder()
            .string(self._cfg.app_name)
            .string(__version__)
            .uint16(methods)
            .build(),
        )
        self._await_welcome(exchange)

    def _await_welcome(self, exchange: Optional[KeyExchange]) -> None:
        """Run the handshake until the server welcomes us."""
        deadline = time.monotonic() + self._IO_TIMEOUT
        responded = exchange is None
        while True:
            try:
                packet = self._recv(deadline - time.monotonic())
            except (AdminError, OSError) as exc:
                # The admin port drops the connection without sending its error packet,
                # so a disconnect at this point is the only sign of a rejected login.
                if exchange is None:
                    raise AdminError(
                        f"{exc}: the server rejected the plain-text login. The admin password "
                        "is wrong, or allow_insecure_admin_login is false (use OTTD_AUTH=secure)"
                    ) from exc
                if responded:
                    raise AuthRejected(
                        f"{exc}: the server rejected our credentials. Check OTTD_PASSWORD against "
                        "admin_password in secrets.cfg (not the server or rcon password)"
                    ) from exc
                raise AdminError(
                    f"{exc}: the server did not accept the secure login. It needs OpenTTD 14 "
                    "or newer with admin_password set (use OTTD_AUTH=insecure for older servers)"
                ) from exc
            if packet is None:
                raise AdminError(
                    "Timed out waiting for the server's welcome. Is this the admin port "
                    "(server_admin_port, default 3977) and not the game port?"
                )
            ptype, reader = packet

            if ptype == PktType.SERVER_ERROR:
                code = reader.read_uint8()
                message = f"Server refused the login: {ErrorCode.describe(code)}"
                if code in (ErrorCode.WRONG_PASSWORD, ErrorCode.NO_AUTH_METHOD):
                    raise AuthRejected(message)
                if code == ErrorCode.NOT_AUTHORIZED and exchange is not None:
                    raise AuthRejected(message)
                raise AdminError(message)
            if ptype == PktType.SERVER_FULL:
                raise AdminError("Server admin port is full")
            if ptype == PktType.SERVER_BANNED:
                raise AdminError("Banned from admin port")

            if ptype == PktType.SERVER_AUTH_REQUEST and exchange is not None:
                method = reader.read_uint8()
                server_public_key = reader.read_bytes(KEY_SIZE)
                nonce = reader.read_bytes(NONCE_SIZE)
                if method == AuthMethod.X25519_PAKE:
                    payload = self._cfg.password.encode("utf-8")
                elif method == AuthMethod.X25519_AUTHORIZED_KEY:
                    payload = b""
                else:
                    raise AdminError(f"Server requested unsupported authentication method {method}")
                log.debug("Authentication request, method %s", method)
                self._send(
                    PktType.ADMIN_AUTH_RESPONSE,
                    exchange.respond(server_public_key, nonce, payload),
                )
                responded = True
            elif ptype == PktType.SERVER_ENABLE_ENC and exchange is not None:
                self._send_stream, self._recv_stream = exchange.streams(reader.read_bytes(NONCE_SIZE))
                log.debug("Authenticated, connection is now encrypted")
            elif ptype == PktType.SERVER_PROTOCOL:
                log.debug("Admin protocol version: %s", reader.read_uint8())
            elif ptype == PktType.SERVER_WELCOME:
                self._handle_welcome(reader)
                return
            elif ptype < PktType.SERVER_FULL:
                raise AdminError(
                    f"Port {self._cfg.port} does not speak the admin protocol; it looks like the "
                    "game port. Set OTTD_PORT to server_admin_port (default 3977)"
                )
            else:
                raise AdminError(f"Unexpected packet type {ptype} during login")

    def _subscribe(self, update_type: int, frequency: int) -> None:
        self._send(
            PktType.ADMIN_UPDATE_FREQUENCY,
            PacketBuilder().uint16(update_type).uint16(frequency).build(),
        )

    def _poll(self, update_type: int, arg: int = 0) -> None:
        self._send(PktType.ADMIN_POLL, PacketBuilder().uint8(update_type).uint32(arg).build())

    # ------------------------------------------------------------------ #
    # Live saves
    # ------------------------------------------------------------------ #

    def _live_save(self) -> float:
        """Ask the server for a savegame, unless this is not the moment for
        one. Returns the seconds until the next look.

        The server answers a ``save`` that arrives during another save as if
        it had saved, and skips an autosave that falls into ours the same
        way. So one is asked for only after the last was answered, and not
        when an autosave is due. A game that stands still is not saved again:
        its savegame would say what the last one said."""
        cfg, now = self._cfg, time.monotonic()
        if self._live_sent is not None:
            if now - self._live_sent < self._LIVE_TIMEOUT:
                return min(1.0, cfg.live_interval)
            log.warning("The server did not answer 'save %s' within %g s", LIVE_SAVE, self._LIVE_TIMEOUT)
            self._live_sent = None
        if cfg.metrics_interval > 0 and (self._date is None or self._date == self._live_date):
            # Paused, or the first poll is not answered yet. The next poll that
            # reports another date is soon enough. Without polls nobody says
            # the date, and every interval is a save.
            return min(cfg.live_interval, max(cfg.metrics_interval, 1.0))
        if self.autosave_due():
            log.debug("An autosave is due; the live save waits")
            return self._LIVE_RETRY
        self._send(PktType.ADMIN_RCON, PacketBuilder().string(f"save {LIVE_SAVE}").build())
        self._live_sent, self._live_date, self._live_failed = now, self._date, False
        return cfg.live_interval

    def _handle_rcon(self, reader: PacketReader) -> None:
        """A line the server's console printed for our command."""
        reader.read_uint16()   # colour
        text = reader.read_string()
        log.debug("Server console: %s", text)
        if self._live_sent is not None and "failed" in text.lower():
            self._live_failed = True
            log.warning("The server could not write %s.sav (%s). Can it write to its save "
                        "directory?", LIVE_SAVE, text)

    def _handle_rcon_end(self, reader: PacketReader) -> None:
        """The server is done with a command. For ``save`` that means the game
        state is copied and the game runs again; the file follows shortly."""
        if reader.read_string() != f"save {LIVE_SAVE}" or self._live_sent is None:
            return
        took = time.monotonic() - self._live_sent
        self._live_sent = None
        if self._live_failed:
            return
        if took > self._LIVE_SLOW:
            log.warning("The server took %.1f s to answer 'save %s'; the game stands still "
                        "that long. Consider a longer OTTD_LIVE_INTERVAL", took, LIVE_SAVE)
        else:
            log.debug("The server answered 'save %s' in %d ms", LIVE_SAVE, took * 1000)
        self.live_saved()

    # ------------------------------------------------------------------ #
    # Main receive loop
    # ------------------------------------------------------------------ #

    def _loop(self) -> None:
        interval = self._cfg.metrics_interval
        idle_timeout = max(self._IDLE_TIMEOUT_MIN, 3 * interval)
        next_poll = time.monotonic()
        last_packet = time.monotonic()
        ping_id = 0
        live = self._cfg.live_interval
        next_live = time.monotonic() + live if live > 0 else float("inf")

        while True:
            now = time.monotonic()
            if now >= next_poll:
                if interval > 0:
                    # Company names first, so the metrics that follow are tagged correctly.
                    # The date comes last: its answer marks the end of this poll.
                    self._poll(UpdateType.COMPANY_INFO, POLL_ALL)
                    self._poll(UpdateType.COMPANY_ECONOMY)
                    self._poll(UpdateType.COMPANY_STATS)
                    self._poll(UpdateType.CLIENT_INFO, POLL_ALL)
                    self._poll(UpdateType.DATE)
                    next_poll = now + interval
                else:
                    # GameScript-only mode: ping so that a dead connection is noticed.
                    ping_id = (ping_id + 1) & 0xFFFFFFFF
                    self._send(PktType.ADMIN_PING, PacketBuilder().uint32(ping_id).build())
                    next_poll = now + self._IDLE_TIMEOUT_MIN / 3
            if now >= next_live:
                next_live = now + self._live_save()

            # While lines are pending only wait briefly for the rest of the burst,
            # so one poll ends up as one InfluxDB write.
            wait = max(0.0, min(next_poll, next_live) - time.monotonic())
            packet = self._recv(min(wait, self._BATCH_WINDOW) if self._lines else wait)
            if packet is None:
                self._flush()
                if time.monotonic() - last_packet > idle_timeout:
                    raise AdminError(f"No data from the server for {idle_timeout:g} s")
                continue

            last_packet = time.monotonic()
            ptype, reader = packet
            try:
                self._handle(ptype, reader)
            except ValueError as exc:
                log.warning("Ignoring malformed packet type %s: %s", ptype, exc)

    def _handle(self, ptype: int, reader: PacketReader) -> None:
        if ptype == PktType.SERVER_COMPANY_ECONOMY:
            self._lines.append(
                economy_to_line(reader, self._companies, self._cfg.game_tag, self._writer.timestamp())
            )
        elif ptype == PktType.SERVER_COMPANY_STATS:
            line = stats_to_line(reader, self._companies, self._cfg.game_tag,
                                 self._writer.timestamp(), self._trams)
            if self.fleet_ready():
                self._lines.append(line)
        elif ptype in (PktType.SERVER_COMPANY_INFO, PktType.SERVER_COMPANY_UPDATE):
            company_id = reader.read_uint8()
            self._companies[company_id] = reader.read_string()
            self._polled_companies.add(company_id)
        elif ptype == PktType.SERVER_COMPANY_REMOVE:
            self._companies.pop(reader.read_uint8(), None)
        elif ptype == PktType.SERVER_CLIENT_INFO:
            client_id = reader.read_uint32()
            reader.read_string()   # address
            reader.read_string()   # name
            reader.read_uint8()    # unused, formerly the language
            reader.read_uint32()   # join date
            if client_id != SERVER_CLIENT_ID:
                self._polled_clients[client_id] = reader.read_uint8()
        elif ptype == PktType.SERVER_DATE:
            days = reader.read_uint32()
            self._date = days
            # Companies that were not reported by this poll no longer exist.
            self._companies = {
                cid: name for cid, name in self._companies.items() if cid in self._polled_companies
            }
            self._lines += game_to_lines(
                days, self._companies, self._polled_clients,
                self._cfg.game_tag, self._writer.timestamp(),
            )
            self._polled_companies = set()
            self._polled_clients = {}
        elif ptype == PktType.SERVER_GAMESCRIPT:
            self._handle_gamescript(reader)
        elif ptype == PktType.SERVER_RCON:
            self._handle_rcon(reader)
        elif ptype == PktType.SERVER_RCON_END:
            self._handle_rcon_end(reader)
        elif ptype == PktType.SERVER_WELCOME:
            self._handle_welcome(reader)
        elif ptype == PktType.SERVER_NEW_GAME:
            log.info("Server started a new game")
            self._date = self._live_date = None
            self._companies.clear()
            self._polled_companies.clear()
            self._polled_clients.clear()
        elif ptype == PktType.SERVER_SHUTDOWN:
            raise AdminError("Server is shutting down")
        elif ptype == PktType.SERVER_ERROR:
            raise AdminError(f"Server error: {ErrorCode.describe(reader.read_uint8())}")
        elif ptype == PktType.SERVER_PONG:
            pass
        else:
            log.debug("Ignoring packet type %s", ptype)

    def _handle_welcome(self, reader: PacketReader) -> None:
        server_name = reader.read_string()
        version = reader.read_string()
        log.info("Welcome from '%s' (OpenTTD %s)", server_name, version)

    def _handle_gamescript(self, reader: PacketReader) -> None:
        raw = reader.read_string()
        log.debug("GameScript JSON: %s", raw)
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as exc:
            log.warning("Invalid JSON from GameScript: %s — %s", exc, raw)
            return
        self._lines += msg_to_lines(msg, self._cfg.game_tag, self._writer.timestamp())

    def _flush(self) -> None:
        """Write the collected lines; called whenever the socket runs dry."""
        if not self._lines:
            return
        lines, self._lines = self._lines, []
        for line in lines:
            log.debug("Line: %s", line)
        if self._writer.write(lines):
            log.debug("Wrote %d line(s) to InfluxDB", len(lines))

    # ------------------------------------------------------------------ #
    # Low-level socket helpers
    # ------------------------------------------------------------------ #

    def _send(self, ptype: int, payload: bytes = b"") -> None:
        """Frame and send a packet: [size:2][mac:16 if encrypted][type:1][payload]."""
        assert self._sock is not None
        body = bytes([ptype]) + payload
        if self._send_stream is not None:
            mac, ciphertext = self._send_stream.encrypt(body)
            body = mac + ciphertext
        self._sock.settimeout(self._IO_TIMEOUT)
        self._sock.sendall(struct.pack("<H", len(body) + 2) + body)

    def _recv(self, timeout: float) -> Optional[tuple[int, PacketReader]]:
        """Read one complete packet; returns None if none arrived within the timeout.
        Raises :class:`Stopped` once the bridge is shutting down."""
        assert self._sock is not None
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            packet = self._parse_packet()
            if packet is not None:
                return packet
            if self._stop.is_set():
                raise Stopped()
            remaining = max(0.0, deadline - time.monotonic())
            readable, _, _ = select.select([self._sock], [], [], min(remaining, self._STOP_CHECK))
            if not readable:
                if time.monotonic() >= deadline:
                    return None
                continue
            chunk = self._sock.recv(65536)
            if not chunk:
                raise AdminError("connection closed by server")
            self._rbuf += chunk

    def _parse_packet(self) -> Optional[tuple[int, PacketReader]]:
        if len(self._rbuf) < 2:
            return None
        size = struct.unpack_from("<H", self._rbuf)[0]
        min_size = 3 + (MAC_SIZE if self._recv_stream is not None else 0)
        if size < min_size:
            raise AdminError(f"Received malformed packet: size={size}")
        if len(self._rbuf) < size:
            return None
        body = bytes(self._rbuf[2:size])
        del self._rbuf[:size]
        if self._recv_stream is not None:
            body = self._recv_stream.decrypt(body[:MAC_SIZE], body[MAC_SIZE:])
        return body[0], PacketReader(body[1:])


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def start(games: list[BridgeConfig], writer: InfluxWriter,
          stop: threading.Event) -> list[threading.Thread]:
    """Start what serves each game: a thread on its admin port and, where the
    game has a save directory, one that reads its savegames. They run until
    ``stop`` is set; a game that is down or refuses the login keeps trying on
    its own and does not hold up the others."""
    threads: list[threading.Thread] = []
    for cfg in games:
        client = AdminClient(cfg, writer, stop)
        mine = [threading.Thread(target=client.run_forever, name=f"admin-{cfg.game_tag}", daemon=True)]
        if cfg.save_dir:
            from savegame import SaveWatcher

            watcher = SaveWatcher(
                cfg.save_dir,
                writer.write,
                cfg.game_tag,
                newgrf_dir=cfg.newgrf_dir or None,
                language=cfg.language,
                map_dir=cfg.map_dir or None,
                company_names=client.company_names,
                timestamp=writer.timestamp,
                poll_interval=cfg.save_poll_interval,
                stop_event=stop,
                on_snapshot=client.saw_snapshot,
            )
            client.fleet_ready = watcher.polled.is_set
            if cfg.live_interval > 0:
                client.live_saved = watcher.expect
                client.autosave_due = watcher.autosave_due
            mine.append(watcher)
        if len(games) > 1:
            for thread in mine:
                thread.game = cfg.game_tag   # what _GameName puts in front of its log lines
        threads += mine
    for thread in threads:
        thread.start()
    return threads


def _handle_signal(signum, _frame) -> None:
    raise SystemExit(0)


def main() -> None:
    games = load_games()
    influx_cfg = InfluxConfig.from_env()

    log.info(
        "OpenTTD Metrics Bridge %s — InfluxDB %s → %s (bucket/db: %s)",
        __version__,
        influx_cfg.version,
        influx_cfg.url,
        influx_cfg.bucket,
    )
    for cfg in games:
        if len(games) > 1:
            log.info("Game '%s': admin port %s:%s, savegames %s%s",
                     cfg.game_tag, cfg.host, cfg.port, cfg.save_dir or "not read",
                     f", a live save every {cfg.live_interval:g} s" if cfg.live_interval else "")
        if not cfg.password and not cfg.secret_key:
            log.warning("Game '%s' has no password: the admin port needs admin_password "
                        "to be configured and given as OTTD_PASSWORD.", cfg.game_tag)

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    stop = threading.Event()
    threads = start(games, InfluxWriter(influx_cfg), stop)
    try:
        while not stop.wait(3600):
            pass
    finally:
        # Every admin connection says goodbye to its server before the process ends.
        stop.set()
        deadline = time.monotonic() + 5
        for thread in threads:
            thread.join(max(0.0, deadline - time.monotonic()))
        log.info("Stopped")


if __name__ == "__main__":
    main()

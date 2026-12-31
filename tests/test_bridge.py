"""Tests for the OpenTTD metrics bridge.

The login tests run the real client against an in-process admin server that
implements the server side of OpenTTD's X25519-PAKE handshake.
"""

import hashlib
import logging
import os
import socket
import struct
import sys
import threading
import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import bridge  # noqa: E402
from bridge import AeadStream, PacketReader, PktType  # noqa: E402


# ---------------------------------------------------------------------------
# Cryptography
# ---------------------------------------------------------------------------

def test_hchacha20_matches_xchacha_draft_vector():
    # draft-irtf-cfrg-xchacha-03, section 2.2.1
    key = bytes(range(32))
    nonce = bytes.fromhex("000000090000004a0000000031415927")
    assert bridge.hchacha20(key, nonce).hex() == (
        "82413b4227b27bfed30e42508a877d73a0f9e4d58a74a853c12ec41326d3ecdc"
    )


def test_first_message_is_standard_xchacha20_poly1305():
    # draft-irtf-cfrg-xchacha-03, appendix A.3.1
    plaintext = (
        b"Ladies and Gentlemen of the class of '99: If I could offer you "
        b"only one tip for the future, sunscreen would be it."
    )
    ad = bytes.fromhex("50515253c0c1c2c3c4c5c6c7")
    key = bytes(range(0x80, 0xA0))
    nonce = bytes(range(0x40, 0x58))
    mac, ciphertext = AeadStream(key, nonce).encrypt(plaintext, ad)
    assert mac.hex() == "c0875924c1c7987947deafd8780acf49"
    assert ciphertext.hex().startswith("bd6d179d3e83d43b9576579493c0e939")
    assert AeadStream(key, nonce).decrypt(mac, ciphertext, ad) == plaintext


def test_stream_ratchets_key_after_every_message():
    key, nonce = os.urandom(32), os.urandom(24)
    sender, receiver = AeadStream(key, nonce), AeadStream(key, nonce)
    first = sender.encrypt(b"same message")
    second = sender.encrypt(b"same message")
    assert first != second
    assert receiver.decrypt(*first) == b"same message"
    assert receiver.decrypt(*second) == b"same message"


def test_stream_rejects_tampered_packet():
    key, nonce = os.urandom(32), os.urandom(24)
    mac, ciphertext = AeadStream(key, nonce).encrypt(b"hello")
    tampered = bytes([ciphertext[0] ^ 1]) + ciphertext[1:]
    with pytest.raises(bridge.AdminError):
        AeadStream(key, nonce).decrypt(mac, tampered)


# ---------------------------------------------------------------------------
# Line protocol
# ---------------------------------------------------------------------------

def test_game_date_to_ymd():
    assert bridge.game_date_to_ymd(0) == (0, 1, 1)
    assert bridge.game_date_to_ymd(366) == (1, 1, 1)
    assert bridge.game_date_to_ymd(714577) == (1956, 6, 12)


def test_economy_packet_to_line():
    payload = struct.pack(
        "<BqqqHqHHqHH", 3, -1500, 230000, 2472, 1825, 260590, 274, 3119, 237933, 247, 2363
    )
    line = bridge.economy_to_line(PacketReader(payload), {3: "Yuzu Transport"}, "main", 42)
    assert line == (
        "openttd_company_economy,game=main,company_id=3,company_name=Yuzu\\ Transport "
        "balance=-1500i,loan=230000i,income=2472i,cargo_this_quarter=1825i,"
        "value_last_quarter=260590i,performance_last_quarter=274i,cargo_last_quarter=3119i,"
        "value_prev_quarter=237933i,performance_prev_quarter=247i,cargo_prev_quarter=2363i 42"
    )


def test_stats_packet_to_line_uses_fallback_name():
    payload = struct.pack("<B10H", 1, 9, 8, 14, 0, 2, 9, 13, 12, 1, 0)
    line = bridge.stats_to_line(PacketReader(payload), {}, "main", 42)
    assert line == (
        "openttd_company_fleet,game=main,company_id=1,company_name=company_1 "
        "trains=9i,lorries=8i,buses=14i,planes=0i,ships=2i,total_vehicles=33i,"
        "train_stations=9i,lorry_stations=13i,bus_stops=12i,airports=1i,harbours=0i,"
        "total_stations=35i,trams=0i,tram_stops=0i 42"
    )


def test_stats_packet_tells_trams_from_buses_and_lorries():
    """The game counts a tram as a bus or a lorry; the newest savegame says how many are."""
    import savegame

    payload = struct.pack("<B10H", 1, 9, 8, 14, 0, 2, 9, 13, 12, 1, 0)
    trams = {1: savegame.TramShare(buses=10, lorries=3, bus_stops=4, lorry_stations=1, stations=6),
             2: savegame.TramShare(buses=99)}
    line = bridge.stats_to_line(PacketReader(payload), {}, "main", 42, trams)
    assert line.split(" ")[1] == (
        "trains=9i,lorries=5i,buses=4i,planes=0i,ships=2i,total_vehicles=33i,"
        "train_stations=9i,lorry_stations=12i,bus_stops=8i,airports=1i,harbours=0i,"
        "total_stations=35i,trams=13i,tram_stops=6i"
    )
    # A savegame older than a sale: no more trams than the game has buses and lorries.
    stale = {1: savegame.TramShare(buses=20, lorries=20, bus_stops=50, lorry_stations=50)}
    line = bridge.stats_to_line(PacketReader(payload), {}, "main", 42, stale)
    assert "lorries=0i,buses=0i," in line and "lorry_stations=0i,bus_stops=0i," in line
    assert line.endswith("trams=22i,tram_stops=0i 42")


def test_game_lines_count_clients_per_company():
    lines = bridge.game_to_lines(
        714577, {0: "Yuzu Transport", 1: "Red Trucks"}, {5: 0, 6: 0, 7: bridge.SPECTATOR}, "main", 42
    )
    assert lines == [
        "openttd_game,game=main game_date=714577i,game_year=1956i,game_month=6i,game_day=12i,"
        "companies=2i,clients=3i,players=2i,spectators=1i 42",
        "openttd_company_players,game=main,company_id=0,company_name=Yuzu\\ Transport players_online=2i 42",
        "openttd_company_players,game=main,company_id=1,company_name=Red\\ Trucks players_online=0i 42",
    ]


def test_short_packet_raises_value_error():
    with pytest.raises(ValueError):
        bridge.economy_to_line(PacketReader(b"\x00\x01"), {}, "main", 42)


def test_gamescript_industry_message():
    msg = {"type": "industry", "id": 7, "cargo": 2, "year": 1956, "month": 6,
           "produced": 120, "transported": 80}
    assert bridge.msg_to_lines(msg, "main", 42) == [
        "openttd_industry,game=main,industry_id=7,cargo_id=2 "
        "produced=120i,transported=80i,game_year=1956i,game_month=6i 42"
    ]


def test_gamescript_company_message_escapes_tags():
    lines = bridge.msg_to_lines({"type": "company", "id": 0, "name": "A, B = C"}, "main", 42)
    assert lines[0].startswith("openttd_company,game=main,company_id=0,company_name=A\\,\\ B\\ \\=\\ C ")


def test_gamescript_unknown_or_invalid_messages_are_ignored():
    assert bridge.msg_to_lines({"type": "other"}, "main", 42) == []
    assert bridge.msg_to_lines(["not", "a", "dict"], "main", 42) == []


# ---------------------------------------------------------------------------
# Login against a fake admin server
# ---------------------------------------------------------------------------

class FakeAdminServer:
    """Server side of the admin login, mirroring OpenTTD's network_admin.cpp."""

    def __init__(self, password: str, allow_insecure: bool = False) -> None:
        self.password = password
        self.allow_insecure = allow_insecure
        self.received: list[tuple[int, bytes]] = []
        self._listener = socket.create_server(("127.0.0.1", 0))
        self.port = self._listener.getsockname()[1]
        self._send_stream = None
        self._recv_stream = None
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def join(self) -> None:
        self._thread.join(timeout=5)
        self._listener.close()

    def _serve(self) -> None:
        conn, _ = self._listener.accept()
        with conn:
            conn.settimeout(5)
            try:
                self._handle(conn)
            except (OSError, EOFError):
                pass

    def _read(self, conn) -> tuple[int, bytes]:
        def exact(n: int) -> bytes:
            data = b""
            while len(data) < n:
                chunk = conn.recv(n - len(data))
                if not chunk:
                    raise EOFError
                data += chunk
            return data

        size = struct.unpack("<H", exact(2))[0]
        body = exact(size - 2)
        if self._recv_stream is not None:
            body = self._recv_stream.decrypt(body[:16], body[16:])
        return body[0], body[1:]

    def _write(self, conn, ptype: int, payload: bytes = b"") -> None:
        body = bytes([ptype]) + payload
        if self._send_stream is not None:
            mac, ciphertext = self._send_stream.encrypt(body)
            body = mac + ciphertext
        conn.sendall(struct.pack("<H", len(body) + 2) + body)

    def _handle(self, conn) -> None:
        ptype, payload = self._read(conn)
        if ptype == PktType.ADMIN_JOIN:
            password = PacketReader(payload).read_string()
            if not self.allow_insecure or password != self.password:
                return  # OpenTTD closes the connection without sending the error
        elif ptype == PktType.ADMIN_JOIN_SECURE:
            if not self._authenticate(conn):
                return
        else:
            return

        self._write(conn, PktType.SERVER_PROTOCOL, b"\x03\x00")
        self._write(conn, PktType.SERVER_WELCOME, b"Test Server\x0016.0\x00\x01")
        while True:
            packet = self._read(conn)
            self.received.append(packet)
            if packet[0] == PktType.ADMIN_QUIT:
                return
            if packet[0] == PktType.ADMIN_POLL and packet[1][0] == bridge.UpdateType.COMPANY_STATS:
                self._write(conn, PktType.SERVER_COMPANY_INFO, b"\x00Yuzu Transport\x00Boss\x00")
                self._write(conn, PktType.SERVER_COMPANY_STATS, struct.pack("<B10H", 0, *range(10)))
            if packet[0] == PktType.ADMIN_POLL and packet[1][0] == bridge.UpdateType.DATE:
                # The server itself (client 1), one player in company 0 and one spectator.
                for client_id, company in ((1, 255), (7, 0), (8, 255)):
                    self._write(
                        conn, PktType.SERVER_CLIENT_INFO,
                        struct.pack("<I", client_id) + b"10.0.0.1\x00Name\x00\x00"
                        + struct.pack("<IB", 714000, company),
                    )
                self._write(conn, PktType.SERVER_DATE, struct.pack("<I", 714577))
                self._write(conn, PktType.SERVER_SHUTDOWN)

    def _authenticate(self, conn) -> bool:
        secret = X25519PrivateKey.generate()
        public = secret.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        nonce = os.urandom(24)
        self._write(conn, PktType.SERVER_AUTH_REQUEST, bytes([bridge.AuthMethod.X25519_PAKE]) + public + nonce)

        ptype, payload = self._read(conn)
        assert ptype == PktType.ADMIN_AUTH_RESPONSE and len(payload) == 32 + 16 + 8
        peer_public, mac, message = payload[:32], payload[32:48], payload[48:]
        shared = secret.exchange(X25519PublicKey.from_public_bytes(peer_public))
        keys = hashlib.blake2b(
            shared + public + peer_public + self.password.encode(), digest_size=64
        ).digest()
        try:
            AeadStream(keys[:32], nonce).decrypt(mac, message, ad=peer_public)
        except bridge.AdminError:
            return False  # wrong password: drop the connection, like OpenTTD does

        encryption_nonce = os.urandom(24)
        self._write(conn, PktType.SERVER_ENABLE_ENC, encryption_nonce)
        self._recv_stream = AeadStream(keys[:32], encryption_nonce)
        self._send_stream = AeadStream(keys[32:], encryption_nonce)
        return True


class RecordingWriter:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def timestamp(self) -> int:
        return 42

    def write(self, lines: list[str]) -> bool:
        self.lines += lines
        return True


def make_client(server: FakeAdminServer, password: str, auth: str = "secure"):
    cfg = bridge.BridgeConfig(host="127.0.0.1", port=server.port, password=password, auth=auth)
    writer = RecordingWriter()
    return bridge.AdminClient(cfg, writer), writer


def test_secure_login_and_encrypted_metrics():
    server = FakeAdminServer("s3cret")
    client, writer = make_client(server, "s3cret")
    client._connect()
    with pytest.raises(bridge.AdminError, match="shutting down"):
        client._loop()
    client._flush()
    client.close()
    server.join()

    # The server could decrypt everything we sent after the handshake.
    assert [ptype for ptype, _ in server.received][:2] == [
        PktType.ADMIN_UPDATE_FREQUENCY, PktType.ADMIN_POLL,
    ]
    assert writer.lines == [
        "openttd_company_fleet,game=default,company_id=0,company_name=Yuzu\\ Transport "
        "trains=0i,lorries=1i,buses=2i,planes=3i,ships=4i,total_vehicles=10i,"
        "train_stations=5i,lorry_stations=6i,bus_stops=7i,airports=8i,harbours=9i,"
        "total_stations=35i,trams=0i,tram_stops=0i 42",
        "openttd_game,game=default game_date=714577i,game_year=1956i,game_month=6i,game_day=12i,"
        "companies=1i,clients=2i,players=1i,spectators=1i 42",
        "openttd_company_players,game=default,company_id=0,company_name=Yuzu\\ Transport "
        "players_online=1i 42",
    ]


def test_the_fleet_waits_for_the_first_look_at_the_savegames():
    server = FakeAdminServer("s3cret")
    client, writer = make_client(server, "s3cret")
    client.fleet_ready = lambda: False                   # the save watcher has not looked yet
    client._connect()
    with pytest.raises(bridge.AdminError, match="shutting down"):
        client._loop()
    client._flush()
    client.close()
    server.join()
    assert [line.split(",")[0] for line in writer.lines] == ["openttd_game", "openttd_company_players"]


def test_secure_login_with_wrong_password_is_rejected():
    server = FakeAdminServer("s3cret")
    client, _ = make_client(server, "wrong")
    with pytest.raises(bridge.AuthRejected, match="admin_password"):
        client._connect()
    client.close()
    server.join()


def test_insecure_login():
    server = FakeAdminServer("s3cret", allow_insecure=True)
    client, _ = make_client(server, "s3cret", auth="insecure")
    client._connect()
    client.close()
    server.join()
    assert server.received[-1][0] == PktType.ADMIN_QUIT


def test_insecure_login_disabled_on_server_is_explained():
    server = FakeAdminServer("s3cret", allow_insecure=False)
    client, _ = make_client(server, "s3cret", auth="insecure")
    with pytest.raises(bridge.AdminError, match="allow_insecure_admin_login"):
        client._connect()
    client.close()
    server.join()


# ---------------------------------------------------------------------------
# Several games
# ---------------------------------------------------------------------------

def test_one_game_is_set_up_by_the_plain_variables():
    games = bridge.load_games({
        "OTTD_HOST": "ottd.example", "OTTD_PORT": "14000", "OTTD_PASSWORD": "pw",
        "GAME_TAG": "main", "OTTD_SAVE_DIR": " /save ", "OTTD_LANGUAGE": "CS",
        "METRICS_INTERVAL": "5",
        "OTTD_MAIN_PORT": "1",   # only read once the games are named
    })
    assert games == [bridge.BridgeConfig(
        host="ottd.example", port=14000, password="pw", game_tag="main",
        save_dir="/save", language="cs", metrics_interval=5,
    )]
    assert bridge.load_games({}) == [bridge.BridgeConfig()]


def test_named_games_share_the_plain_variables_and_have_their_own(caplog):
    games = bridge.load_games({
        "OTTD_GAMES": "main, Test server ,main",
        "GAME_TAG": "ignored",
        "OTTD_HOST": "ottd.example", "OTTD_PASSWORD": "shared", "OTTD_LANGUAGE": "cs",
        "OTTD_SAVE_DIR": "/save/main", "OTTD_MAP_DIR": "/map",
        "OTTD_MAIN_PORT": "14000",
        "OTTD_TEST_SERVER_PORT": "14001", "OTTD_TEST_SERVER_PASSWORD": "own",
        "OTTD_TEST_SERVER_SAVE_DIR": "",   # this game goes without the shared directory
        "OTTD_TEST_SERVER_AUTH": "auto", "OTTD_TEST_SERVER_SECRET_KEY": "ab" * 32,
    })
    assert [g.game_tag for g in games] == ["main", "Test server"]
    main, test = games
    assert (main.host, main.port, main.password, main.save_dir) == ("ottd.example", 14000, "shared", "/save/main")
    assert (test.host, test.port, test.password, test.save_dir) == ("ottd.example", 14001, "own", "")
    assert (main.auth, main.secret_key) == ("secure", None)
    assert (test.auth, test.secret_key) == ("auto", b"\xab" * 32)
    assert main.language == test.language == "cs" and main.map_dir == test.map_dir == "/map"
    assert "GAME_TAG is not used" in caplog.text


def test_games_from_a_file_and_what_wins_over_what(tmp_path):
    path = tmp_path / "games.toml"
    path.write_text(
        '[defaults]\nhost = "from-defaults"\nlanguage = "cs"\napp_name = "Shared"\n\n'
        '[games.main]\nport = 14000\nsave_dir = "/save/main"\napp_name = "Main"\n\n'
        '[games."second game"]\nhost = "other"\nport = "14001"\npassword = "in-file"\n'
    )
    games = bridge.load_games({
        "OTTD_CONFIG": str(path),
        "OTTD_GAMES": "main,third",                 # one more than the file has
        "OTTD_APP_NAME": "Plain",                   # over [defaults], under the game's table
        "OTTD_SECOND_GAME_PASSWORD": "in-env",      # over the game's table
        "OTTD_THIRD_PORT": "14002",
    })
    assert [g.game_tag for g in games] == ["main", "second game", "third"]
    main, second, third = games
    assert (main.host, main.port, main.save_dir, main.app_name) == ("from-defaults", 14000, "/save/main", "Main")
    assert (second.host, second.port, second.password, second.app_name) == ("other", 14001, "in-env", "Plain")
    assert (third.host, third.port, third.language, third.app_name) == ("from-defaults", 14002, "cs", "Plain")


def test_a_game_with_accents_in_its_name_reads_plain_variables():
    assert bridge.game_env_key("Tramvajové impérium") == "TRAMVAJOVE_IMPERIUM"
    assert bridge.game_env_key(" Žluťoučký kůň #2 ") == "ZLUTOUCKY_KUN_2"
    games = bridge.load_games({"OTTD_GAMES": "Tramvajové impérium", "OTTD_TRAMVAJOVE_IMPERIUM_PORT": "14003"})
    assert [(g.game_tag, g.port) for g in games] == [("Tramvajové impérium", 14003)]


@pytest.mark.parametrize("env, message", [
    ({"OTTD_GAMES": "a,b"}, "'a' and 'b' both use the admin port localhost:3977"),
    ({"OTTD_GAMES": "a,b", "OTTD_B_PORT": "1", "OTTD_SAVE_DIR": "/save"},
     "'a' and 'b' both read their saves from /save"),
    ({"OTTD_GAMES": "my game,my-game"}, r"'my game' and 'my-game' would share .*OTTD_MY_GAME_"),
    ({"OTTD_GAMES": "a,!!"}, "'!!' needs a letter or a digit"),
    ({"OTTD_GAMES": "a", "OTTD_A_PORT": "x"}, "OTTD_A_PORT must be a number"),
    ({"OTTD_GAMES": "a", "OTTD_A_AUTH": "x"}, "OTTD_A_AUTH must be"),
    ({"OTTD_GAMES": "a", "OTTD_SECRET_KEY": "abc"}, "OTTD_SECRET_KEY must be 64"),
    ({"OTTD_PORT": "x"}, "OTTD_PORT must be a number"),
    ({"METRICS_INTERVAL": "x"}, "METRICS_INTERVAL must be a number"),
])
def test_settings_that_cannot_work_stop_the_bridge(env, message):
    with pytest.raises(SystemExit, match=message):
        bridge.load_games(env)


@pytest.mark.parametrize("text, message", [
    ("[defaults]\nhost = 'h'\n", "names no game"),
    ("[games.a]\nprot = 1\n", r"\[games.a\] in .* has an unknown setting 'prot'"),
    ("[game.a]\nport = 1\n", "unknown section 'game'"),
    ("[games.a]\nport = 1.5\n", r"port of \[games.a\] in .* must be text or a number"),
    ("[games.a]\nport = 'x'\n", r"port of \[games.a\] in .* must be a number"),
    ("[games.a\n", "is not valid TOML"),
])
def test_a_file_that_cannot_work_stops_the_bridge(tmp_path, text, message):
    path = tmp_path / "games.toml"
    path.write_text(text)
    with pytest.raises(SystemExit, match=message):
        bridge.load_games({"OTTD_CONFIG": str(path)})
    with pytest.raises(SystemExit, match="Cannot read OTTD_CONFIG"):
        bridge.load_games({"OTTD_CONFIG": str(tmp_path / "missing.toml")})


def wait_for(done, seconds: float = 5) -> bool:
    deadline = time.monotonic() + seconds
    while not done():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def stop_all(stop: threading.Event, threads: list[threading.Thread]) -> None:
    stop.set()
    for thread in threads:
        thread.join(timeout=3)
    assert not any(thread.is_alive() for thread in threads)


def closed_port() -> int:
    with socket.create_server(("127.0.0.1", 0)) as listener:
        return listener.getsockname()[1]


def test_two_games_at_once_keep_their_metrics_apart():
    servers = {"one": FakeAdminServer("first"), "two": FakeAdminServer("second")}
    games = [
        bridge.BridgeConfig(host="127.0.0.1", port=server.port, password=server.password,
                            game_tag=name, reconnect_delay=60)
        for name, server in servers.items()
    ]
    writer, stop = RecordingWriter(), threading.Event()
    threads = bridge.start(games, writer, stop)
    assert [thread.game for thread in threads] == ["one", "two"]
    try:
        assert wait_for(lambda: len(writer.lines) == 6)
    finally:
        stop_all(stop, threads)
    for server in servers.values():
        server.join()
    for name in servers:
        mine = [line.split(",")[0] for line in writer.lines if f",game={name}" in line]
        assert mine == ["openttd_company_fleet", "openttd_game", "openttd_company_players"]


def test_a_game_that_is_down_does_not_hold_up_the_others(caplog):
    server = FakeAdminServer("s3cret")
    games = [
        bridge.BridgeConfig(host="127.0.0.1", port=closed_port(), password="x",
                            game_tag="down", reconnect_delay=0.02),
        bridge.BridgeConfig(host="127.0.0.1", port=server.port, password="s3cret",
                            game_tag="up", reconnect_delay=60),
    ]
    writer, stop = RecordingWriter(), threading.Event()
    with caplog.at_level("WARNING", logger="metrics-bridge"):
        threads = bridge.start(games, writer, stop)
        try:
            assert wait_for(lambda: len(writer.lines) == 3)
            # The game that is down has been tried more than once meanwhile.
            assert wait_for(lambda: sum("Connection lost" in r.message and r.threadName == "admin-down"
                                        for r in caplog.records) >= 2)
        finally:
            stop_all(stop, threads)
    server.join()
    assert all(",game=up" in line for line in writer.lines)


def test_stopping_says_goodbye_to_the_server():
    server = FakeAdminServer("s3cret")
    cfg = bridge.BridgeConfig(host="127.0.0.1", port=server.port, password="s3cret",
                              metrics_interval=0)   # no polls: the connection just stays open
    stop = threading.Event()
    threads = bridge.start([cfg], RecordingWriter(), stop)
    assert not hasattr(threads[0], "game")           # one game: log lines stay as they were
    assert wait_for(lambda: any(ptype == PktType.ADMIN_PING for ptype, _ in server.received))
    stop_all(stop, threads)
    server.join()
    assert server.received[-1][0] == PktType.ADMIN_QUIT


def test_log_lines_of_a_game_carry_its_name():
    def formatted() -> str:
        record = logging.LogRecord("metrics-bridge", logging.INFO, __file__, 1, "Connecting", None, None)
        bridge._GameName().filter(record)
        return logging.Formatter("%(game)s%(message)s").format(record)

    seen = []
    thread = threading.Thread(target=lambda: seen.append(formatted()))
    thread.game = "main"
    thread.start()
    thread.join()
    assert seen == ["[main] Connecting"]
    assert formatted() == "Connecting"               # a thread that belongs to no game

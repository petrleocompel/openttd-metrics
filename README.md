# OpenTTD Metrics

Exports live metrics from an [OpenTTD](https://www.openttd.org/) dedicated server to
InfluxDB, ready to be graphed in Grafana.

The bridge is a small Python service that logs in to the OpenTTD **admin port**, polls
company finances and fleet sizes, and writes them to InfluxDB (v1 or v2) as line
protocol. It needs no changes to the game: no NewGRF, no GameScript and no savegame
modification. An optional GameScript adds per-industry production metrics.

```
OpenTTD server ──admin port (encrypted)──▶ bridge ──HTTP line protocol──▶ InfluxDB ──▶ Grafana
```

Works with OpenTTD 14, 15 and 16 using the encrypted admin login, which is the only
login OpenTTD accepts by default since version 14. Older servers are supported through
the legacy plain-text login.

## Quick start

```sh
docker run -d --name openttd-metrics --restart unless-stopped \
  -e OTTD_HOST=openttd.example.com \
  -e OTTD_PORT=3977 \
  -e OTTD_PASSWORD='<admin password>' \
  -e INFLUX_URL=http://influxdb:8086 \
  -e INFLUX_TOKEN='<influx token>' \
  ghcr.io/petrleocompel/openttd-metrics:latest
```

A complete example stack with InfluxDB 2 and a provisioned Grafana dashboard is in
[`deploy/`](deploy/):

```sh
cd deploy
cp .env.example .env    # fill in the values
docker compose up -d
```

Grafana is then available on port 3000 with two provisioned dashboards:

- **OpenTTD Overview**: everything on one 1920×1080 screen. Server status, money,
  cargo, ratings, fleet composition and a table of current company standings.
- **OpenTTD Metrics**: a longer, scrolling dashboard that also has the industry panel
  for the optional GameScript.

## Preparing the OpenTTD server

The bridge talks to the admin port, which is separate from the game port players use.

| What | Where | Default |
| --- | --- | --- |
| Admin port | `server_admin_port` in `[network]` of `openttd.cfg` | `3977` |
| Admin password | `admin_password` in `[network]` of `secrets.cfg` | empty (admin port disabled) |

1. Set an `admin_password`. The admin port refuses every connection while it is empty.
   This password is separate from `server_password` (joining the game) and
   `rcon_password`; those two do not work on the admin port.
2. Make the admin port reachable from the bridge. In Docker, either publish the port or
   put the bridge on the same Docker network as the server.
3. Leave `allow_insecure_admin_login` at `false`. The bridge uses the encrypted login.

The admin port gives full control over the server (including remote console commands),
so do not expose it to the internet.

### openttd-server-manager

[openttd-server-manager](https://github.com/Siupahc/openttd-server-manager) picks the
admin port and generates the admin password for each server itself. Both are in the
server's data directory:

```sh
grep server_admin_port data/servers/<server id>/openttd.cfg
grep admin_password    data/servers/<server id>/secrets.cfg
```

The manager's container only publishes the game ports, so add the admin port to its
`ports:` (for example `"14000:14000"`) or attach the bridge to the manager's network.

### Key-based login

Instead of a password the bridge can authenticate with an X25519 key. Set
`OTTD_SECRET_KEY` to 64 random hexadecimal characters (`openssl rand -hex 32`), start
the bridge, and add the public key it logs to the `[admin_authorized_keys]` section of
the server's `private.cfg`.

## Configuration

All settings are environment variables.

| Variable | Default | Description |
| --- | --- | --- |
| `OTTD_HOST` | `localhost` | OpenTTD server host. |
| `OTTD_PORT` | `3977` | OpenTTD **admin** port. |
| `OTTD_PASSWORD` | | Admin password. Required unless `OTTD_SECRET_KEY` is used. |
| `OTTD_AUTH` | `secure` | `secure`: encrypted login (OpenTTD 14+). `insecure`: plain-text login for older servers or `allow_insecure_admin_login = true`. `auto`: try `secure`, fall back to `insecure`. |
| `OTTD_SECRET_KEY` | | Hex X25519 secret key for key-based login. |
| `OTTD_APP_NAME` | `Metrics Bridge` | Name shown in the server's admin list. |
| `METRICS_INTERVAL` | `15` | Seconds between polls of company metrics. `0` disables polling and forwards GameScript messages only. |
| `GAME_TAG` | `default` | Value of the `game` tag on every point. Use one per server. |
| `RECONNECT_DELAY` | `10` | Seconds to wait before reconnecting. |
| `INFLUX_URL` | `http://localhost:8086` | InfluxDB base URL. |
| `INFLUX_VERSION` | `v2` | `v2` or `v1`. |
| `INFLUX_TOKEN` | | API token for v2, `user:password` for v1. |
| `INFLUX_ORG` | `openttd` | Organisation (v2). |
| `INFLUX_BUCKET` | `openttd` | Bucket (v2) or database (v1). |
| `INFLUX_PRECISION` | `s` | Timestamp precision: `s`, `ms`, `us` or `ns`. |
| `LOG_LEVEL` | `INFO` | `DEBUG` also logs every line written. |

`auto` sends the password in plain text whenever the encrypted login fails, so prefer
`secure` unless the server really is older than OpenTTD 14.

## Metrics

Every point carries the tag `game` (from `GAME_TAG`). Company measurements also carry
`company_id` and `company_name`. All fields are integers, and money is in the game's
base currency (pounds).

### `openttd_company_economy`

| Field | Description |
| --- | --- |
| `balance` | Money in the bank. |
| `loan` | Current loan. |
| `income` | Income minus expenses of the current year. |
| `cargo_this_quarter` | Cargo units delivered in the running quarter. |
| `value_last_quarter`, `value_prev_quarter` | Company value at the end of the last two quarters. |
| `performance_last_quarter`, `performance_prev_quarter` | Performance rating (0–1000) of the last two quarters. |
| `cargo_last_quarter`, `cargo_prev_quarter` | Cargo units delivered in the last two quarters. |

Cargo counts are capped at 65535 by the admin protocol.

### `openttd_company_fleet`

| Field | Description |
| --- | --- |
| `trains`, `lorries`, `buses`, `planes`, `ships` | Number of vehicles by type. |
| `total_vehicles` | Sum of the above. |
| `train_stations`, `lorry_stations`, `bus_stops`, `airports`, `harbours` | Number of stations that have that facility. |
| `total_stations` | Sum of the above. |

### `openttd_game`

| Field | Description |
| --- | --- |
| `game_year`, `game_month`, `game_day` | Current in-game date. |
| `game_date` | In-game date as days since year 0. It stops advancing while the game is paused. |
| `companies` | Number of companies. |
| `clients` | Connected clients, not counting the server itself. |
| `players`, `spectators` | Clients that are in a company, and clients that are only watching. |

### `openttd_company_players`

| Field | Description |
| --- | --- |
| `players_online` | Connected clients currently playing as this company. |

### `openttd_industry` and `openttd_company` (GameScript)

Only written when the GameScript below is running.

- `openttd_industry`, tagged with `industry_id` and `cargo_id`: `produced` and
  `transported` for last month, plus `game_year` and `game_month`.
- `openttd_company`: `balance`, `income`, `expenses`, `cargo_delivered`, `performance`,
  `company_value`, `trains`, `road_vehicles`, `ships`, `aircraft`, `profit_last_year`,
  `game_year` and `game_month`.

## Optional GameScript

The admin port has no data about industries. [`gamescript/`](gamescript/) contains a
GameScript that sends industry production (and a company summary) through the admin
port as JSON, which the bridge converts to the two measurements above.

1. Copy the `gamescript` directory to `game/openttd-metrics/` in the server's data
   directory.
2. Select it for new games in `openttd.cfg`:

   ```ini
   [game_scripts]
   OpenTTD Metrics =
   ```

OpenTTD loads a GameScript only when a game is created, so it cannot be added to a game
that is already running. The script targets GameScript API 15 and has not yet been run
on OpenTTD 16.

## Troubleshooting

| Log message | Cause |
| --- | --- |
| `the server rejected our credentials` | `OTTD_PASSWORD` is not the server's `admin_password`. |
| `does not speak the admin protocol; it looks like the game port` | `OTTD_PORT` points at the game port (3979) instead of `server_admin_port`. |
| `Connection refused` or a timeout while connecting | The admin port is not published, is firewalled, or `admin_password` is empty. |
| `the server did not accept the secure login` | The server is older than OpenTTD 14 (use `OTTD_AUTH=insecure`) or has no `admin_password`. |
| `the server rejected the plain-text login` | Wrong password, or `allow_insecure_admin_login` is `false` (use `OTTD_AUTH=secure`). |
| `InfluxDB HTTP error 401` | Wrong `INFLUX_TOKEN`, or the token cannot write to the bucket. |

OpenTTD closes the admin connection without an error message when a login is rejected,
so the bridge infers the reason from the point at which the connection was dropped.
The server's own log shows the exact reason.

## How it works

On connect the bridge sends `ADMIN_JOIN_SECURE` and performs OpenTTD's X25519
password-authenticated key exchange: both sides derive session keys with BLAKE2b from
the X25519 shared secret, both public keys and the password, so the password itself is
never transmitted. From then on every packet is encrypted with XChaCha20-Poly1305, and
the key is replaced after each packet.

Once logged in, every `METRICS_INTERVAL` seconds the bridge polls the company names,
economy, statistics, connected clients and the game date, converts the answers to line protocol and sends
them to InfluxDB in one write. GameScript messages are forwarded as they arrive. If the
connection drops or the server stays silent for too long, the bridge reconnects.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
pytest
```

The tests cover the cryptography against published test vectors and run the client
against an in-process fake admin server.

Run the bridge from source with the same environment variables as the container:

```sh
OTTD_HOST=localhost OTTD_PASSWORD=secret LOG_LEVEL=DEBUG python bridge.py
```

Pushing to `main` builds and publishes `ghcr.io/petrleocompel/openttd-metrics:latest`
for `linux/amd64` and `linux/arm64`. Pushing a tag such as `v2.0.0` also publishes
`2.0.0` and `2.0`.

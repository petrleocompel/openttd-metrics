# OpenTTD Metrics

Exports live metrics from an [OpenTTD](https://www.openttd.org/) dedicated server to
InfluxDB, ready to be graphed in Grafana.

The bridge is a small Python service that logs in to the OpenTTD **admin port**, polls
company finances and fleet sizes, and writes them to InfluxDB (v1 or v2) as line
protocol. It needs no changes to the game: no NewGRF, no GameScript and no savegame
modification.

Given read access to the server's savegames it also reports what the admin port cannot:
the profit of every vehicle and line, the cargo waiting at every station, what every
town and industry produces and how much of it is carried, and what each company spends
its money on, as of the last autosave or, with [live snapshots](#live-snapshots), of a
minute ago. An optional GameScript adds per-industry production metrics.

```
OpenTTD server ──admin port (encrypted)──▶ bridge ──HTTP line protocol──▶ InfluxDB ──▶ Grafana
       └────────autosaves (read-only)────────┘
```

Works with OpenTTD 14, 15 and 16 using the encrypted admin login, which is the only
login OpenTTD accepts by default since version 14. Older servers are supported through
the legacy plain-text login. A server of [JGR's Patch Pack](#jgrs-patch-pack) works the
same way.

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

A complete example stack with InfluxDB 2 and Grafana with its dashboards provisioned is
in [`deploy/`](deploy/):

```sh
cd deploy
cp .env.example .env    # fill in the values
docker compose up -d
```

Grafana is then available on port 3000 with the dashboards from
[`grafana-dashboards/`](grafana-dashboards/):

- **OpenTTD Overview**: everything on one 1920×1080 screen. Server status, money,
  cargo, ratings, fleet composition and a table of current company standings.
- **OpenTTD Map**: the game map with the problems on it: full and badly rated stations,
  towns and industries nobody serves, vehicles that lose money or are worn out, and heat
  maps of waiting cargo and of traffic.
- **OpenTTD Lines**: which lines and vehicles lose money.
- **OpenTTD Stations**: where passengers and cargo pile up, and which stations are
  rated badly, with filters for cargo, station type (for example only airports) and name.
- **OpenTTD Finances**: revenue and running costs per transport type, and what the rest
  of the money was spent on.
- **OpenTTD Fleet**: age, reliability and load of every vehicle.
- **OpenTTD Opportunities**: towns and industries that produce a lot and have little
  or none of it carried away.
- **OpenTTD Cargo**: production, carried share, waiting cargo, fleet capacity and
  deliveries per cargo type.
- **OpenTTD Acceptance**: which town accepts which cargo, through its houses or one of
  its industries, with filters for cargo, population and town name.
- **OpenTTD Company**: how a company develops from quarter to quarter.
- **OpenTTD Server**: game clock and speed, who is online, play time, savegame size.
- **OpenTTD Metrics**: a longer, scrolling dashboard that also has the industry panel
  for the optional GameScript.

All of them except Overview, Company, Server and Metrics are built on the
[savegame metrics](#savegame-metrics).

Every dashboard comes in four sets, each in its own Grafana folder: for several companies
([`multi-company/`](grafana-dashboards/multi-company/)), for a game with a single company
([`single-company/`](grafana-dashboards/single-company/): the same panels with every
company selector, column and legend removed), and both of them in Czech
([`multi-company-cz/`](grafana-dashboards/multi-company-cz/),
[`single-company-cz/`](grafana-dashboards/single-company-cz/)).

Each of the four also exists for a game that plays with cargo distribution, in the
directories that end in `-cargodist`: those set lines and stations against the links of
the game's link graph and add **OpenTTD Links** and **OpenTTD Advice**. See
[Cargo distribution](grafana-dashboards/README.md#cargo-distribution).

Money is shown in Czech koruna, converted at the game's own rate. Another currency is one
command away: see [Currency](grafana-dashboards/README.md#currency).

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

All settings are environment variables. One bridge can also serve
[several games](#several-games), each with settings of its own.

| Variable | Default | Description |
| --- | --- | --- |
| `OTTD_HOST` | `localhost` | OpenTTD server host. |
| `OTTD_PORT` | `3977` | OpenTTD **admin** port. |
| `OTTD_PASSWORD` | | Admin password. Required unless `OTTD_SECRET_KEY` is used. |
| `OTTD_AUTH` | `secure` | `secure`: encrypted login (OpenTTD 14+). `insecure`: plain-text login for older servers or `allow_insecure_admin_login = true`. `auto`: try `secure`, fall back to `insecure`. |
| `OTTD_SECRET_KEY` | | Hex X25519 secret key for key-based login. |
| `OTTD_APP_NAME` | `Metrics Bridge` | Name shown in the server's admin list. |
| `METRICS_INTERVAL` | `15` | Seconds between polls of company metrics. `0` disables polling and forwards GameScript messages only. |
| `OTTD_SAVE_DIR` | | Directory the server writes its savegames to. Enables the [savegame metrics](#savegame-metrics). |
| `OTTD_NEWGRF_DIR` | | The server's NewGRF directory. Only needed when the game uses a town name, house or vehicle NewGRF. |
| `OTTD_LANGUAGE` | `en` | Language of the names the game makes up itself, such as default station and vehicle names: `en` or `cs`. See [Names](#names). |
| `OTTD_MAP_DIR` | | Directory to draw the game map into, for the *OpenTTD Map* dashboard. Grafana must serve it; see [Map](#map). |
| `OTTD_LIVE_INTERVAL` | `0` | Seconds between savegames the bridge asks the server for, so that the savegame metrics do not wait for an autosave. `0` is off; otherwise at least 10. See [Live snapshots](#live-snapshots). |
| `SAVE_POLL_INTERVAL` | `15` | Seconds between checks for a new savegame. |
| `GAME_TAG` | `default` | Value of the `game` tag on every point. Use one per server. |
| `OTTD_GAMES` | | Names of the games of a bridge that serves [several](#several-games), separated by commas. |
| `OTTD_CONFIG` | | A TOML file with the games and their settings; see [Several games](#several-games). |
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

## Several games

One bridge can serve several OpenTTD servers. Name the games in `OTTD_GAMES`: a name is
the `game` tag of everything that game reports, and so what the *Game* selector of the
dashboards lists. `GAME_TAG` is not used then.

```yaml
environment:
  OTTD_GAMES: main,creative
  # What the games share
  OTTD_HOST: openttd.example.com
  OTTD_LANGUAGE: cs
  OTTD_MAP_DIR: /map
  # What each has of its own
  OTTD_MAIN_PORT: "3977"
  OTTD_MAIN_PASSWORD: ${MAIN_PASSWORD}
  OTTD_MAIN_SAVE_DIR: /openttd/main/save
  OTTD_CREATIVE_PORT: "3978"
  OTTD_CREATIVE_PASSWORD: ${CREATIVE_PASSWORD}
  OTTD_CREATIVE_SAVE_DIR: /openttd/creative/save
```

Every `OTTD_*` setting of the table above, from `OTTD_HOST` to `OTTD_LIVE_INTERVAL`, can be
given for one game as `OTTD_<GAME>_...`. The name of the game is written in upper case
there, without accents and with `_` for anything else that is not a letter or a digit:
the game `Main server` reads `OTTD_MAIN_SERVER_PORT`, and `Tramvajové impérium` reads
`OTTD_TRAMVAJOVE_IMPERIUM_PORT`. The plain variable is what the games share.
`METRICS_INTERVAL`, `SAVE_POLL_INTERVAL`, `RECONNECT_DELAY`, `LOG_LEVEL` and the
`INFLUX_*` settings are the same for all games.

The same can be written to a TOML file, named by `OTTD_CONFIG`:

```toml
# What the games share
[defaults]
host = "openttd.example.com"
language = "cs"
map_dir = "/map"

[games.main]
port = 3977
save_dir = "/openttd/main/save"

[games.creative]
port = 3978
save_dir = "/openttd/creative/save"
```

The settings are those of the variables, in lower case and without `OTTD_`: `host`,
`port`, `password`, `auth`, `secret_key`, `app_name`, `save_dir`, `newgrf_dir`,
`language`, `map_dir` and `live_interval`. The file and the variables work together, so the passwords
can stay out of the file as `OTTD_MAIN_PASSWORD` and `OTTD_CREATIVE_PASSWORD`.
`OTTD_GAMES` adds games to those of the file.

A setting is looked for in this order, and the first place that has it wins:

1. `OTTD_<GAME>_<SETTING>` in the environment
2. the game's table in the file
3. `OTTD_<SETTING>` in the environment
4. `[defaults]` in the file

A setting a game has of its own counts even when it is empty. `OTTD_CREATIVE_SAVE_DIR: ""`
is how that game goes without the save directory the others share.

What to know:

- A game that already has history keeps it under the tag it had: `default`, unless
  `GAME_TAG` said otherwise. Name it that way.
- The games do not wait for each other. One that is down or refuses the password keeps
  trying every `RECONNECT_DELAY` seconds while the others report.
- Each game needs its own admin port, and its own save directory if it has one. The
  bridge does not start with two games on the same one, as one game's numbers would
  be written under two names.
- One `OTTD_MAP_DIR` is enough: every game's map goes into a directory of its name
  below it.
- With several games every log line starts with the name of the game it is about.
- The dashboards choose the game with their *Game* selector. A game can also have a
  Grafana folder of its own; see
  [A folder for one game](grafana-dashboards/README.md#a-folder-for-one-game).

## Savegame metrics

The admin port reports company totals only. Which vehicle loses money, where cargo
waits and what a company spends its money on exists only inside the game state, and
OpenTTD writes that state to disk with every autosave. When `OTTD_SAVE_DIR` is set, the
bridge reads the newest `*.sav` file in that directory (and below it) whenever one
appears. It only ever reads: nothing is written to the savegame or its directory, and
the running game is not touched. Only with [live snapshots](#live-snapshots) switched on
does the bridge ask the server for savegames of its own.

Mount the server's save directory read-only into the container:

```yaml
services:
  bridge:
    image: ghcr.io/petrleocompel/openttd-metrics:latest
    environment:
      OTTD_SAVE_DIR: /openttd/save
      OTTD_NEWGRF_DIR: /openttd/newgrf   # only for town name, house and vehicle NewGRFs
    volumes:
      - /path/to/openttd/save:/openttd/save:ro
      - /path/to/openttd/newgrf:/openttd/newgrf:ro
```

Things to check:

- **Autosave must be on.** `autosave_interval` in `openttd.cfg` is the number of minutes
  between saves (10 by default). Metrics are as fresh as the last save, and a dedicated
  server does not save while it is paused. For fresher metrics see
  [Live snapshots](#live-snapshots).
- **File permissions.** The container runs as `nobody`. Autosaves are world-readable by
  default; if the directory or the NewGRFs are not, run the bridge as the owner of the
  files with `user: "1000:1000"`.
- **SELinux.** If the directory belongs to another container and carries that
  container's private label, give the bridge `security_opt: ["label=disable"]` rather
  than relabelling the game server's files.
- **Savegame format.** `lzma` (the default), `zlib`, `none` and `zstd` (the default of
  JGR's Patch Pack) are supported.

A **line** is what the player made a vehicle group for: all vehicles of a group form
one line, named after the group. Vehicles that are not in a group form one line per
route, named after the stations in their orders, so shared and copied orders both end
up on the same line.

Station names are rebuilt from the town they belong to. Custom names are stored in the
savegame, and names generated by a town name NewGRF are regenerated from that NewGRF
(hence `OTTD_NEWGRF_DIR`). Towns named by one of OpenTTD's built-in generators, whose
name tables live inside the game, are reported as `Town #12`, and so are their
stations. Cargo and industry types are named for the four default climates; with an
industry NewGRF they are reported as `Cargo 3` and `Industry type 7`.

### Live snapshots

An autosave comes every ten minutes, so that is how long a change in the game takes to
show in the dashboards. With `OTTD_LIVE_INTERVAL` the bridge does not wait: every so many
seconds it sends the console command `save metrics-live` through the admin port, the
server writes `metrics-live.sav` into its save directory, and the bridge reads it as soon
as it is whole. A snapshot is in InfluxDB a few seconds after it was asked for.

```yaml
environment:
  OTTD_SAVE_DIR: /openttd/save
  OTTD_LIVE_INTERVAL: "60"
```

- **It is always the same file.** The autosaves stay what they are, the backups of the
  game, and the bridge still reads them.
- **The game stands still while it copies its state**, as it does for every autosave and
  for every player who joins: some hundredths of a second for a small map, a few tenths
  for a large one with hundreds of vehicles. Compressing and writing the file happens
  beside the game. The bridge logs a warning when the server takes more than a second to
  answer.
- **Sixty seconds is a good interval.** A game month takes about a minute, and most
  numbers of a savegame are those of a month or a year. Every snapshot writes all its
  points again, a few hundred for a small game and several thousand for a large one, so
  a tenth of the interval is ten times the data in InfluxDB.
- **A paused game is not saved.** The bridge asks for a savegame only when the game date
  has moved since the last one. With `METRICS_INTERVAL=0` it does not know the date and
  asks every time.
- **Autosaves come first.** The game skips a save that falls into another one. The bridge
  therefore asks for none while the server has not answered the last, nor around the
  moment the next autosave is due, which it guesses from the last few.
- The server must be able to write to its save directory, and the bridge needs
  `OTTD_SAVE_DIR`: without it the interval is not used.

### Map

The *OpenTTD Map* dashboard shows stations, towns, industries and vehicles where they are
in the game, and the routes of the lines along their rails and roads. Their positions
come with the savegame metrics. The picture underneath is
drawn by the bridge: set `OTTD_MAP_DIR` and it writes the map of every savegame there as
small PNG files, in the layout web maps use (`<game tag>/<zoom>/<x>/<y>.png`). Grafana
serves whatever is below its `public` directory, so mount the same directory there:

```yaml
services:
  bridge:
    environment:
      OTTD_MAP_DIR: /map
    volumes:
      - ./data/map:/map
  grafana:
    volumes:
      - ./data/map:/usr/share/grafana/public/maps/openttd:ro
```

- The directory must be writable by the user the bridge runs as (`nobody` unless the
  compose file says otherwise) and readable by Grafana.
- The map is drawn as the game shows it: the northern corner at the top, a tile twice as
  wide as it is high. Land is shaded by height; water, houses, industries, roads,
  railways and stations have a colour each.
- A 1024 x 1024 map is drawn at four pixels a tile, a smaller one larger. A larger map
  is reduced to the same picture size, and railways and roads stay visible in it.
- The picture changes with every savegame. Browsers keep Grafana's static files for an
  hour, so the dashboard asks for the picture under the time of the newest savegame;
  reload the dashboard if it shows an older map.
- The dashboards expect the picture at `/public/maps/openttd`. If Grafana is served
  below a path, or the files are served from elsewhere, generate the dashboards with
  `--map-url`: see [the dashboards' README](grafana-dashboards/README.md#map).

Without `OTTD_MAP_DIR` the dashboard still shows every point, on an empty background.

### Names

A savegame holds only the names a player typed. Everything else the game writes out in
the language of whoever is looking: a station nobody renamed, `Train #5`, the name of an
industry. The bridge does the same and `OTTD_LANGUAGE` picks the language, `en` (the
default) or `cs`:

| | `en` | `cs` |
| --- | --- | --- |
| Station | `Praha Airport`, `Praha North` | `Letiště Praha`, `Praha sever` |
| Vehicle | `Train #5`, `Road Vehicle #2` | `Vlak #5`, `Silniční vozidlo #2` |
| Vehicle group | `Group 3` | `Skupina 3` |
| Industry | `Praha Power Station` | `Elektrárna Praha` |
| Vehicle model | `MPS Regal Bus`, `SH '40' (Electric)` | `Autobus MPS Regal`, `SH '40' (elektrická)` |

Lines without a group are named after their stations, so they follow the station names.
A vehicle model is named as the game names it if it is one of the 256 models built into
the game, and by the name a player gave it if it was renamed. The models of a vehicle
NewGRF have their names inside the NewGRF, not in the savegame, so the bridge reads them
from the NewGRF (hence `OTTD_NEWGRF_DIR`, once more): in the language of `OTTD_LANGUAGE`
if the NewGRF has the name in it, otherwise in the one it gives for every language or
in English, as the game does. Without the NewGRF file such a model is reported as `Model #291`, the
number being the one the game keeps the model under.
Cargo names, industry types and vehicle types stay English in every language, because
queries filter on them; the Czech dashboards translate those themselves.

The names are tags, so changing the language of a running setup starts new series: a
station's history continues under its new name and the old name keeps the history up to
that point.

**What a town accepts** is not stored anywhere: the game adds it up from the tiles around
a station. The bridge does the same. It walks the house tiles of the map, looks up what
each house accepts, and reports per town and cargo what a bus or lorry stop (the
smallest catchment there is) would collect on the best spot of the town. From 8/8 a
station accepts the cargo. The same walk gives the population of every town. Houses of a
house NewGRF are read from that NewGRF (hence `OTTD_NEWGRF_DIR`, again): its properties
are used, so a set that decides acceptance in a callback or by its parameters can be
off. Without the NewGRF file, population and house acceptance are left out rather than
guessed. Industries are simpler: an industry lists the cargo it takes, and is counted
for the town it belongs to.

**What a company has built** is not stored either. The game counts the pieces of track,
road, canal and station of every company from the map each time it loads a savegame,
and the bridge counts them the same way, so the numbers are those of the company's
infrastructure window. What they cost a month is worked out with the game's formulas at
the price level of the savegame; see `openttd_infrastructure` below for what that leaves
out.

**Where cargo goes next** is the game's cargo distribution (the settings under
*Environment → Cargo distribution*). The game keeps a *link graph* for every cargo: a link
leads from a station to the next one a vehicle stops at, and the game adds up what the
vehicles on it could carry and what they did carry. With a distribution other than manual
it also plans how much cargo to send over every link, and cargo at a station then waits
for one particular next station. The bridge reports the links with the numbers the game's
own link graph overlay shows, and how much waits for each. It reads the link graphs that
are in use; the copies the game is still calculating on are left alone.

Tested with OpenTTD 16.0. Savegames of OpenTTD 12 and later use the same self-describing
format and are read as far as their fields match: industry acceptance needs OpenTTD 14,
and the amounts delivered to towns and industries exist only in recent versions; older
savegames report zero.

### JGR's Patch Pack

A server of [JGR's Patch Pack](https://github.com/JGRennison/OpenTTD-patches) is set up
like one of OpenTTD: its admin port speaks the same protocol, and its savegames hold the
same tables. Where they differ the bridge translates: the Zstandard compression, the
map, which is one chunk, the orders of a vehicle, the flows of a station, and the link
graph, whose age is counted in ticks and so depends on the day length. Tested with
JGRPP 0.74.0; a savegame from before the patch pack wrote tables is refused with
`too old`.

What only the patch pack has is read as plain OpenTTD would read it:

- **Routes.** A bridge head with track or road of its own (a custom bridge head) is a
  plain ramp to the bridge here. A leg whose only way leads over such a turn is drawn
  as a straight line.
- **Infrastructure.** Signals on bridges and in tunnels, the extra track of a custom
  bridge head, and a second rail type on a tile with two tracks are not counted, so
  `pieces` can be a little below what the game's own window shows.
- **Orders.** Conditional orders, slots, counters and labels are left out of a route,
  as conditional orders are for OpenTTD.
- **Expenses.** What a company pays and earns for sharing infrastructure is in no
  category of `openttd_company_expenses`.

### Trams

To the game a tram is a road vehicle: a savegame and the admin port have one type for
both. The bridge tells them apart the way the game does, by the model. A tram is a
vehicle of a model its NewGRF marks as running on tram track (every tram comes from a
NewGRF, so this needs `OTTD_NEWGRF_DIR`). Such a vehicle is reported with
`vehicle_type` `tram` instead of `road`, and so are its model, its line and what its
line carries. A group that holds both buses and trams makes two lines of the same name,
one of each type.

A station has the facility `tram` when one of its road stops stands on tram track. A
stop of a tile with both road and tram track serves buses and trams, and the station is
`bus+tram`. Where every bus stop of a station is on tram track alone, `bus` is left out,
and `lorry` likewise.

The route of a tram follows tram track only, and that of a road vehicle the road only,
so two lines along the same street can take different ways where the track leaves it.

What the game adds up itself stays as it is: in `openttd_company_expenses` the trams are
part of `road_running` and `road_revenue`.

## Metrics

Every point carries the tag `game` (from `GAME_TAG`). Company measurements also carry
`company_id` and `company_name`. Fields are integers unless their description says
otherwise, and money is in the game's base currency (pounds). The dashboards convert it
to the currency they were generated for, see
[Currency](grafana-dashboards/README.md#currency).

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
| `trams` | Number of trams. See below. |
| `total_vehicles` | Sum of the above. |
| `train_stations`, `lorry_stations`, `bus_stops`, `airports`, `harbours` | Number of stations that have that facility. |
| `tram_stops` | Number of stations with a stop on tram track. See below. |
| `total_stations` | What the game counts: the sum of the five kinds two rows up. |

The game itself knows no trams here: it counts a tram that carries passengers as a bus
and any other as a lorry, and their stops alike. With `OTTD_SAVE_DIR` set the bridge
takes the trams of the newest savegame out of `buses` and `lorries` and reports them as
`trams`, so the vehicle fields still add up to `total_vehicles`. A stop on tram track
alone leaves `bus_stops` or `lorry_stations` and counts in `tram_stops`; a station that
has both a tram stop and a bus stop on a road counts in both. Without savegames `trams`
and `tram_stops` are `0`. See [Trams](#trams).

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

### Savegame measurements

Written once per savegame when `OTTD_SAVE_DIR` is set. All points of one savegame share
its modification time as their timestamp. Profit is income minus running costs, as in
the vehicle window; "last year" is the last finished game year.

`openttd_vehicle`, tagged with `vehicle` (name), `vehicle_type` (`train`, `road`,
`tram`, `ship`, `aircraft`; see [Trams](#trams)), `line`, `route` and `cargo` (what
most of its capacity carries):

| Field | Description |
| --- | --- |
| `profit_this_year`, `profit_last_year` | Profit of the running and of the last finished year. |
| `value` | Current value of the whole consist. |
| `age_days`, `max_age_days` | Age and design life in days. |
| `build_year` | Year the vehicle was built. |
| `reliability` | Current reliability in percent. |
| `breakdowns` | Breakdowns since the last service. |
| `broken_down` | `1` while the vehicle stands still with a breakdown. |
| `capacity`, `load` | Total capacity of the consist and the cargo on board when the game was saved. |
| `stopped`, `crashed` | `1` if the vehicle is stopped or is a wreck. |
| `model` | Text: the model of the vehicle, for a train the model of the engine in front, such as `Floss '47' (Diesel)`. See [Names](#names). It is a field and not a tag, so that a vehicle keeps its history when it is replaced by a newer model. |

`openttd_engine`, tagged with `vehicle_type` and `model`: one point for every model a
company has at least one vehicle of. A train counts for the model of the engine in
front. Two models that carry the same name (a player can rename them) are reported as
one.

The models of a vehicle NewGRF get their names from the NewGRF file, which needs
`OTTD_NEWGRF_DIR`: `Douglas DC-3` with it, `Model #291` without, here and in the
`model` field of `openttd_vehicle`. The file is read once, when the first savegame is
read, and only the names are kept. A name is a tag, so setting the directory on a
running setup starts new series for these models; see [Names](#names).

| Field | Description |
| --- | --- |
| `vehicles` | Vehicles of the company that are this model. |
| `profit_this_year`, `profit_last_year`, `value`, `capacity`, `breakdowns` | Sum over those vehicles, each as in `openttd_vehicle`: a train with all its wagons. |
| `reliability`, `age_days` | Mean reliability in percent and mean age in days of those vehicles. |
| `max_age_days` | Design life in days: the longest among those vehicles. |
| `model_reliability`, `model_reliability_max` | Reliability of the model itself in percent, which is what a vehicle built now starts with: its value now, and at the model's best. |
| `intro_year` | The year the model appeared. |
| `phase` | Where the model is in its life: `0` while it is new and its reliability still rises, `1` at its best, `2` once its reliability falls. With "vehicles never expire" a model stays at `1`. |
| `available` | `1` if the company can still buy the model, `0` if not. |

`openttd_line`, tagged with `line`, `vehicle_type` and `cargo` (`Mixed` when its
vehicles carry different cargo):

| Field | Description |
| --- | --- |
| `vehicles` | Number of vehicles on the line. |
| `stations` | Number of different stations in its orders. |
| `profit_this_year`, `profit_last_year` | Sum over its vehicles. |
| `value`, `capacity`, `load` | Sum over its vehicles. |
| `vehicles_losing` | Vehicles at least two years old that lost money last year. |
| `worst_vehicle_profit` | Lowest `profit_last_year` among its vehicles. |
| `oldest_vehicle_days` | Age of its oldest vehicle. |

`openttd_station_cargo`, tagged with `station`, `cargo`, `town` and `facilities`, one
point for every cargo a station has a rating for. `facilities` lists what the station
consists of, out of `train`, `lorry`, `bus`, `tram`, `airport` and `dock`, joined with
`+` as in `train+bus`. `town` is the town the station belongs to. See [Trams](#trams)
for when a road stop is `tram`.

| Field | Description |
| --- | --- |
| `waiting` | Units waiting at the station. |
| `rating` | Station rating for this cargo in percent. |
| `days_since_pickup` | Days since a vehicle last loaded this cargo. |
| `unrouted` | The part of `waiting` that goes to "any station": the game has planned no way for it, and the next vehicle of any line takes it. With manual distribution that is all of it. |
| `transfer` | The part of `waiting` that was first loaded at another station and changes vehicles here. Missing for a savegame that does not say where cargo came from. |
| `supply` | Units that arrive at the station in a month to be carried away, as the game's link graph counts them. Missing while the station is in no link graph. |

`openttd_station`, tagged with `station`, `town` and `facilities`: `waiting` (all cargo together),
`cargo_types`, `rating_min` and `rating_avg`.

`openttd_company_expenses`, tagged with `category`, with the fields `this_year` and
`last_year`. The categories are those of the finance window: `construction`,
`new_vehicles`, `train_running`, `road_running`, `aircraft_running`, `ship_running`,
`property`, `train_revenue`, `road_revenue`, `aircraft_revenue`, `ship_revenue`,
`loan_interest` and `other`. Costs are positive and revenue is negative, as the game
stores them.

`openttd_company_cargo`, tagged with `cargo`: `delivered_last_quarter`.

`openttd_town_cargo`, tagged with `town`, `town_id` and `cargo`, and
`openttd_industry_cargo`, tagged with `industry` (town and type, such as
`Fukaya Coal Mine`), `industry_id`, `industry_type` and `cargo`. One point for every
cargo a town or industry produced in the last twelve months:

| Field | Description |
| --- | --- |
| `produced_last_month`, `transported_last_month` | Units produced in the last finished month, and how many of them were carried away. |
| `produced_year`, `transported_year` | The same over the last twelve finished months. |
| `is_city` | Towns only: `1` if the town is a city. |

These are not tagged with a company: "transported" counts what any company carried.

`openttd_town_rating`, tagged with `town` and `town_id`: `rating`, the local authority
rating of the company on the game's scale from -1000 to 1000. Only towns that have
rated the company are reported; at -200 or below the authority refuses new stations.

`openttd_town`, tagged with `town` and `town_id`: `population`, `houses` (house tiles)
and `is_city`.

Everything that has a place on the map also says where it is: `openttd_vehicle`,
`openttd_station_cargo`, `openttd_station`, `openttd_town_cargo`, `openttd_town_rating`,
`openttd_town` and `openttd_industry_cargo` carry these fields when the savegame has a
map:

| Field | Description |
| --- | --- |
| `tile_x`, `tile_y` | The tile, counted from the northern corner as the game does: of a station its sign, of a town its centre, of an industry its middle, of a vehicle where it was when the game was saved. |
| `lon`, `lat` | The same place on the picture of the map, as the longitude and latitude Grafana's map panel expects. They mean nothing outside that picture; see [Map](#map). |

Two measurements say which way a line goes, for drawing it on the map. Both are only
written when the savegame has a map.

`openttd_line_leg` has one point for every leg: the way from one stop in the line's
orders to the next, the last one leading back to the first. Waypoints and buoys count as
stops, depots do not. A pair of stops is reported once per line, whichever direction the
vehicles take and however many of the line's vehicles have it in their orders. It has the
tags of `openttd_line` and `origin` and `destination`, the names of the two stops:

| Field | Description |
| --- | --- |
| `from_lon`, `from_lat`, `to_lon`, `to_lat` | The two stops on the picture of the map, as `lon` and `lat` above. |
| `lon`, `lat` | The point half way along the leg, where the map puts the dot that tells about it. |
| `vehicles`, `profit_this_year`, `profit_last_year`, `vehicles_losing`, `oldest_vehicle_days` | The same as in `openttd_line`, repeated on every leg so that it can be coloured by them. |

`openttd_line_hop` says from which station to which a line carries cargo: one point for
every stop in the line's orders together with the stop that follows it, the last one
with the first. Unlike a leg it has a direction, so a line that goes there and back has
two, and it skips the waypoints on the way. That makes a hop the same thing as a link
of the cargo distribution (`openttd_link` below), and it is written without a map too.
It has the tags of `openttd_line` and `origin` and `destination`, and the field
`vehicles`, the number of vehicles of the line.

`openttd_line_cargo` says what a line can carry: one point for every cargo its vehicles
have room for, with the tags `vehicle_type`, `line` and `cargo`. A train of coaches and
a mail van has two. `capacity` is the room for that cargo in all its vehicles together,
`vehicles` how many of them carry it and `fleet` how many the line has. It is what a
link several lines travel is split by.

`openttd_line_path` has the way itself, in straight pieces: one point for every piece,
with the tags of `openttd_line` and `piece`, a number within the line. A train's way
follows the rails, a road vehicle's the roads and a tram's the tram track, over bridges,
through tunnels and across level crossings. It is the shortest way there is, which leaves out what the game's
own pathfinder also weighs: signals, one-way roads, slopes and speed limits. Where no way
is found, and for ships and aircraft, the leg is one straight piece from stop to stop. A
stretch that several legs of a line share is reported once.

| Field | Description |
| --- | --- |
| `from_lon`, `from_lat`, `to_lon`, `to_lat` | Both ends of the piece on the picture of the map. |
| `profit_this_year`, `profit_last_year`, `vehicles_losing`, `oldest_vehicle_days` | The same as in `openttd_line`. |

`openttd_town_acceptance`, tagged with `town`, `town_id`, `cargo`, `kind` (`houses` or
`industry`) and `acceptor` (`Houses`, or the industry type such as `Power Station`). One
point for every cargo the houses of a town accept at all, and for every cargo an
industry type of the town takes:

| Field | Description |
| --- | --- |
| `acceptance` | Eighths of a tile. For houses, what a bus or lorry stop on the best spot of the town collects; a station accepts the cargo from `8`. For industries always `8`. |
| `count` | House tiles that accept the cargo, or industries of that type in the town. |
| `delivered_last_month`, `delivered_year` | Units delivered there in the last finished month and the last twelve, by all companies. For houses this is what the town's stations took that did not go to an industry. |
| `population` | Population of the town, repeated here so that a query can filter on it. |

`openttd_subsidy`, one point for every subsidy the game has open. It is tagged with
`cargo`; `origin` and `destination`, the names of the town or industry at each end,
written as `openttd_town` and `openttd_industry_cargo` write them; `origin_kind` and
`destination_kind` (`town` or `industry`); `origin_town` and `destination_town`, the
town at each end: the place itself, or the town an industry belongs to, as `openttd_station`
has it in `town`; and `state`: `offered` while any company can still win it, `awarded`
once one has. An awarded subsidy also carries `company_id` and
`company_name` of the company that won it; an offered one has neither.

| Field | Description |
| --- | --- |
| `months_left` | Months until the offer lapses, or until an awarded subsidy ends. |
| `multiplier` | Float: how many times the usual payment a delivery under a subsidy earns (1.5, 2, 3 or 4), from the game's subsidy multiplier setting. The same on every point. |
| `distance` | Tiles between the two places, east-west plus north-south, measured as the game does when it picks them: from the centre of a town and the northern corner of an industry. Only with a map in the savegame. |
| `from_lon`, `from_lat`, `to_lon`, `to_lat` | Floats: the two places on the picture of the map, where `openttd_town` and `openttd_industry_cargo` put them. Only with a map. |
| `lon`, `lat` | Floats: the point half way between them. |

`openttd_link`, one point for every link of the game's link graphs: one cargo from a
station to the next one a vehicle stops at. It is tagged with `cargo`, `origin` and
`destination` (the names of the two stations) and the company of the station it starts
at. Cargo that waits for a next station the game has no link to any more gets a point as
well, with `linked` 0. The amounts are per month, scaled the way the game's link graph
overlay scales them.

| Field | Description |
| --- | --- |
| `capacity` | What the vehicles that travelled the link could have carried in a month. |
| `usage` | What they did carry. |
| `planned` | What the game plans to send over the link. `0` with manual distribution, which plans nothing. It can be far more than `capacity`: the game hands out all the cargo there is, whether it fits or not. |
| `waiting` | Units that wait at `origin` for exactly this link. |
| `travel_days` | How long the vehicles take from one station to the other, in days. |
| `linked` | `1` if the game has the link, `0` if cargo only still waits for it. |
| `from_lon`, `from_lat`, `to_lon`, `to_lat` | Floats: the two stations on the picture of the map. Only with a map in the savegame. |
| `lon`, `lat` | Floats: the point a third of the way along, for the dot that tells about the link, clear of the dot of the link back. |

The game colours a link by the larger of `usage` and `planned`, divided by `capacity`;
the dashboards call that its load.

`openttd_infrastructure`, one point for every line of a company's infrastructure window
that is not empty. It is tagged with `kind` and `type`:

| `kind` | `type` | `pieces` counts |
| --- | --- | --- |
| `rail` | The rail type as the build menu names it in English: `Railway`, `Electrified railway`, `Monorail`, `Maglev`. A rail type of a NewGRF is `Rail type` and its four-letter label, as in `Rail type SAAN`. | Pieces of track. A tile has one for each piece of track on it, squared where they cross or join. A level crossing counts 2, a depot and a station tile 1, a bridge or tunnel 4 for each tile of its length. |
| `signals` | `signals` | Signals. |
| `road`, `tram` | `Road` and `Tramway`, or `Road type` and the label for a type of a NewGRF. | Halves of a road tile: 2 for a straight piece, 4 for a crossroads. A road stop, a depot and a level crossing count 2, a bridge or tunnel 8 for each tile. |
| `canals` | `canals` | Canal tiles, those under a dock or a buoy among them. A ship depot counts 2 a tile, a lock 6, an aqueduct 4 for each tile. |
| `stations` | `stations` | Station tiles of every kind except airports. |
| `airports` | `airports` | Airports. |

| Field | Description |
| --- | --- |
| `pieces` | See above. Only what the company itself owns is counted: a road stop on a town's road is a station tile, but not road. |
| `monthly_cost` | What the game charges the company for it every month, at the prices of the savegame. `0` while the setting "infrastructure maintenance" is off, as it is by default; the game then charges nothing. The field is missing where the cost depends on a NewGRF: for rail and road types and airports a NewGRF adds. |

The cost follows the game's formulas: every piece is dearer the more of them a company
has, which is why the cost of a type is not its pieces times a price. Three things are
not in a savegame and are assumed to be as the game ships them: the cost factor of the
built-in rail and road types, the upkeep of the built-in airports, and the base costs,
which a NewGRF can change.

`openttd_savegame`, one point per savegame read: `save_version`, `game_date`, `paused`,
`file_size` (bytes), `parse_ms` (time the bridge took to read it), the number of
`vehicles`, `lines`, `stations`, `towns`, `industries` and `houses` (house tiles),
`towns_named` (`0` if some town names could not be rebuilt), `houses_known` (`0` if
some houses come from a NewGRF that was not found) and `links`, the number of links in
the game's link graphs. Where the savegame has the settings, `distribution_pax`,
`distribution_mail`, `distribution_armoured` and `distribution_default` say how the game
hands out passengers, mail, valuables and everything else: `0` manually, `1`
asymmetrically, `2` symmetrically.

Stations that belong to no company, such as oil rigs, are reported under the company
name `Neutral`.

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

## Network report

For a game that plays with cargo distribution, [`tools/network_report.py`](tools/network_report.py)
reads one savegame and says what its network needs. It uses the standard library alone
and needs neither the bridge nor InfluxDB:

```sh
python tools/network_report.py autosave3.sav --newgrf /path/to/newgrf --language cs --rate 41 --unit Kč
```

It works with the game's own link graph, the numbers of the cargo flow overlay: for
every link, one cargo from a station to the next one its vehicles stop at, what the
vehicles could have carried in a month, what they did carry, what the game plans to send
and what waits for it. A link belongs to the lines that travel it and can carry its
cargo; where several do, its numbers are split by what their vehicles hold of that cargo.

| Section | What it lists |
| --- | --- |
| Strengthen | Lines by the capacity they miss per month, with an estimate of the vehicles to add. |
| The most overloaded links | The links themselves, with every line that travels them. |
| Backlog | Links with six or more months of their capacity waiting. |
| Refit | Two stations between which one cargo is overloaded and another has idle capacity. |
| Thin out | Lines with several vehicles whose busiest link is under half full. |
| Losing money | Lines whose vehicles of two years or more lost money last year. |
| Fix | Cargo that waits while vehicles leave part-empty, a way that takes far longer than the way back, cargo without a route, cargo nothing picked up for 20 days. |
| Watch | Links with more planned than their capacity, but little carried and little waiting. |
| Fleet care | Vehicles that are stopped, crashed, past their lifespan, unreliable or without orders. |

`--line NAME` prints one line stop by stop instead, and `--station NAME` what waits at a
station with the lines that stop there. `--cargo NAME` keeps to one cargo, `--company N`
to one company, and `--top N` sets the rows per section. The estimates are linear and describe one month
of the link graph: add vehicles in steps and run it again on a later autosave.

The *OpenTTD Advice* dashboard of the sets for cargo distribution shows the same numbers
for the newest savegame. For an agent,
[`.claude/skills/network-advice`](.claude/skills/network-advice/SKILL.md) is a Claude
Code skill that runs the report and turns it into advice: what to strengthen, what to
adjust and what to cut back.

## Troubleshooting

| Log message | Cause |
| --- | --- |
| `the server rejected our credentials` | `OTTD_PASSWORD` is not the server's `admin_password`. |
| `does not speak the admin protocol; it looks like the game port` | `OTTD_PORT` points at the game port (3979) instead of `server_admin_port`. |
| `Connection refused` or a timeout while connecting | The admin port is not published, is firewalled, or `admin_password` is empty. |
| `the server did not accept the secure login` | The server is older than OpenTTD 14 (use `OTTD_AUTH=insecure`) or has no `admin_password`. |
| `the server rejected the plain-text login` | Wrong password, or `allow_insecure_admin_login` is `false` (use `OTTD_AUTH=secure`). |
| `InfluxDB HTTP error 401` | Wrong `INFLUX_TOKEN`, or the token cannot write to the bucket. |
| `No *.sav files in ... yet` | `OTTD_SAVE_DIR` is not the server's save directory, or autosave is off. |
| `has no save directory, so OTTD_LIVE_INTERVAL is not used for it` | [Live snapshots](#live-snapshots) need `OTTD_SAVE_DIR`: the bridge reads the savegame the server writes. |
| `The server could not write metrics-live.sav` | The server cannot write to its save directory. |
| `The server took ... s to answer 'save metrics-live'` | The game stood still that long to copy its state. Raise `OTTD_LIVE_INTERVAL`, or switch it off for this game. |
| `The server did not answer 'save metrics-live'` | The server was busy for half a minute, or the connection is stuck. The bridge asks again. |
| `Cannot list ...` or `Cannot read ...: Permission denied` | The container user cannot read the savegames; see [Savegame metrics](#savegame-metrics) for permissions and SELinux. |
| `Skipping ...: cannot decompress` | The save was read while the game was still writing it. The next save is picked up normally. |
| `Zstandard-compressed savegames need Python 3.14 or the package backports.zstd` | Only outside the Docker image: install `requirements.txt` again, which names that package for older Pythons. |
| `Town names come from NewGRF ..., which was not found` | Set `OTTD_NEWGRF_DIR` to the server's NewGRF directory. Until then towns and stations are numbered. |
| `Houses come from NewGRF ..., which was not found` | Set `OTTD_NEWGRF_DIR` to the server's NewGRF directory. Until then town population and what houses accept are not reported; industries still are. |
| `Vehicle models come from NewGRF ..., which was not found` | Set `OTTD_NEWGRF_DIR` to the server's NewGRF directory. Until then the models of that NewGRF are reported as `Model #291`, and its trams as road vehicles. |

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
With [several games](#several-games) each has such a connection of its own, and a
savegame reader of its own, in separate threads; all they share is the writer to
InfluxDB.

For [live snapshots](#live-snapshots) the same connection carries a console command,
`save metrics-live`. The server copies the game state, answers, and compresses and
writes the file in a thread of its own. The answer tells the savegame reader that a file
is on its way: it then looks every quarter of a second and takes the file once it can be
read to its end and did not change while it was read.

The savegame reader ([`savegame.py`](savegame.py)) runs in its own thread. Since OpenTTD
12 a savegame describes its own layout: every table chunk starts with a header that
names each field and its type. The reader decompresses the file and decodes only the
tables it needs (vehicles and their models, order lists, groups, stations, cargo
packets, towns, industries, companies and subsidies). Of the map it reads the ten byte
arrays that describe a tile: the house tiles for population and acceptance, tile type
and height for the picture of the map, the tracks, roads and stations for the routes of
the lines, and who owns what for the infrastructure. All of it takes a fraction of a
second.

The picture is drawn by [`worldmap.py`](worldmap.py) with the standard library alone. A
map has a million tiles or more, so nothing is done tile by tile: tiles are classified
with `bytes.translate`, a row of the picture is four slices of the map taken with a
step, and the smaller zoom levels are reduced with arithmetic on integers as long as
the picture. Drawing a 1024 x 1024 map into its 341 files takes a quarter of a second.

The routes are found by [`routing.py`](routing.py), also with the standard library
alone. It reads from a tile what the game does: which sides its pieces of track or road
join, where a bridge or a tunnel comes out, and which station a platform or a road stop
belongs to. From one stop to the next it searches the shortest way (A*), tile side by
tile side, so a train cannot turn round on a junction. Only the tiles a search touches
are looked at, which keeps a map with a few hundred legs at some hundredths of a second.

What a company has built is counted by [`infrastructure.py`](infrastructure.py), a
port of the loop the game itself runs over the map after loading a savegame, together
with its maintenance cost formulas. [`engines.py`](engines.py) holds the names of the
models built into the game in English and Czech; it is written by
[`tools/make_engine_names.py`](tools/make_engine_names.py) from the game's language
files.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
pytest
```

The tests cover the cryptography against published test vectors, run the client
against an in-process fake admin server, and read savegames and NewGRFs that are built
in memory.

Run the bridge from source with the same environment variables as the container:

```sh
OTTD_HOST=localhost OTTD_PASSWORD=secret LOG_LEVEL=DEBUG python bridge.py
```

Pushing to `main` builds and publishes `ghcr.io/petrleocompel/openttd-metrics:latest`
for `linux/amd64` and `linux/arm64`. Pushing a tag such as `v2.0.0` also publishes
`2.0.0` and `2.0`.

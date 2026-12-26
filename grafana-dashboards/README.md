# Grafana dashboards

Dashboards for the metrics the bridge writes. Each one fits a 1920×1080 screen without
scrolling, except *OpenTTD Metrics*. They are tagged `openttd` and link to each other
from the top right corner, keeping the selected game, companies and time range.

| File | Dashboard | Answers | Data source |
| --- | --- | --- | --- |
| `openttd-overview.json` | OpenTTD Overview | How is the server and every company doing right now? | Admin port |
| `openttd-lines.json` | OpenTTD Lines | Which lines lose money, and which vehicles on them? | Savegame |
| `openttd-stations.json` | OpenTTD Stations | Where do passengers and cargo pile up? Which stations are served badly? | Savegame |
| `openttd-finances.json` | OpenTTD Finances | Which transport type pays for itself, and where does the rest of the money go? | Savegame |
| `openttd-fleet.json` | OpenTTD Fleet | Which vehicles are old, unreliable, stopped or running empty? | Savegame |
| `openttd-opportunities.json` | OpenTTD Opportunities | Where to build next: which towns and industries produce a lot and have little or none of it carried? | Savegame |
| `openttd-cargo.json` | OpenTTD Cargo | Per cargo type: what the map produces, how much is carried, what waits, what the fleet can hold and what was delivered. | Savegame |
| `openttd-company.json` | OpenTTD Company | How does the company develop from quarter to quarter: value, rating, cargo, cash, yearly result, local authority ratings? | Admin port, savegame for two panels |
| `openttd-server.json` | OpenTTD Server | Is the game running, who is online, how long did people play, how big is the savegame? | Admin port, savegame for four panels |
| `openttd-metrics.json` | OpenTTD Metrics | Long scrolling dashboard, with the industry panel for the optional GameScript. | Admin port, GameScript |

Dashboards marked *Savegame* stay empty until the bridge reads the server's savegames;
see [Savegame metrics](../README.md#savegame-metrics).

Every dashboard is laid out for a server with a single company: no panel needs a second
company to make sense. On a server with several, the *Company* variable narrows the
dashboard down to one or more of them, charts draw one line per company, and tables get
their rows per company. Towns and industries belong to nobody, so *Opportunities* has no
company filter.

## Installing

The example stack in [`deploy/`](../deploy/) mounts this directory into Grafana and
provisions every file in it.

To add them to an existing Grafana, either import a file through
**Dashboards → New → Import**, or provision the directory:

```yaml
# /etc/grafana/provisioning/dashboards/openttd.yml
apiVersion: 1
providers:
  - name: OpenTTD
    type: file
    options:
      path: /etc/grafana/dashboards   # where this directory is mounted
```

The dashboards expect an InfluxDB data source that uses the **Flux** query language and
a bucket named `openttd`. The data source is picked with the *Data source* variable, so
its name does not matter.

## How the savegame dashboards read data

A savegame is one consistent picture of the game, so the bridge writes all of its points
with the same timestamp, the time the save was written. Tables, bars and single values
show the **newest snapshot inside the selected time range**: they first look up the last
`openttd_savegame` point and then keep only points with exactly that timestamp. Vehicles
that were sold and stations that were removed therefore disappear with the next save
instead of lingering until they fall out of the time range.

Time series show one point per snapshot. Profit values are those of the *last finished
game year*, which is the number the game itself uses to judge a vehicle; the running
year restarts every 1 January and says little early in the year.

A new snapshot arrives with every autosave. At normal game speed a game year takes about
13 minutes, so with the default autosave every 10 minutes each game year is sampled once
or twice. Lower `autosave_interval` on the server for a finer history.

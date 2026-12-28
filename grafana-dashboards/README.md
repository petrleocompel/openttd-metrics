# Grafana dashboards

Dashboards for the metrics the bridge writes. Each one fits a 1920×1080 screen without
scrolling, except *OpenTTD Metrics*. They link to each other from the top right corner,
keeping the selected game and time range.

There are four sets of the same dashboards, one directory each:

| Directory | Grafana folder | For |
| --- | --- | --- |
| [`multi-company/`](multi-company/) | Multi company | Servers with several companies. Every dashboard has a *Company* variable, tables have a company column and charts draw one line per company. |
| [`single-company/`](single-company/) | Single company | A game with one company. Nothing mentions a company: no variable, no column, no legend entry. If the game does have several companies, their numbers are added up. |
| [`multi-company-cz/`](multi-company-cz/) | Multi company CZ | The multi-company set in Czech. |
| [`single-company-cz/`](single-company-cz/) | Single company CZ | The single-company set in Czech. |

All sets can be installed side by side; their UIDs and tags differ (`openttd-lines`,
`openttd-lines-single`, `openttd-lines-cs`, `openttd-lines-single-cs`; tags `openttd`,
`openttd-single-company`, `openttd-cs`, `openttd-single-company-cs`).

| File | Dashboard | Answers | Data source |
| --- | --- | --- | --- |
| `openttd-overview.json` | OpenTTD Overview | How is the server and every company doing right now? | Admin port |
| `openttd-lines.json` | OpenTTD Lines | Which lines lose money, and which vehicles on them? Filters: vehicle type, line name. | Savegame |
| `openttd-stations.json` | OpenTTD Stations | Where do passengers and cargo pile up? Which stations are served badly? Filters: cargo, station type (for example only airports), station or town name. | Savegame |
| `openttd-finances.json` | OpenTTD Finances | Which transport type pays for itself, and where does the rest of the money go? | Savegame |
| `openttd-fleet.json` | OpenTTD Fleet | Which vehicles are old, unreliable, stopped or running empty? Filters: vehicle type, cargo, vehicle or line name. | Savegame |
| `openttd-opportunities.json` | OpenTTD Opportunities | Where to build next: which towns and industries produce a lot and have little or none of it carried? Filters: industry cargo, industry type, town name. | Savegame |
| `openttd-cargo.json` | OpenTTD Cargo | Per cargo type: what the map produces, how much is carried, what waits, what the fleet can hold and what was delivered. | Savegame |
| `openttd-acceptance.json` | OpenTTD Acceptance | Which town accepts which cargo, through its houses or an industry, and has anything been delivered there? Filters: cargo, houses or industries, population, town name. | Savegame |
| `openttd-company.json` | OpenTTD Company | How does the company develop from quarter to quarter: value, rating, cargo, cash, yearly result, local authority ratings? | Admin port, savegame for two panels |
| `openttd-server.json` | OpenTTD Server | Is the game running, who is online, how long did people play, how big is the savegame? | Admin port, savegame for four panels |
| `openttd-metrics.json` | OpenTTD Metrics | Long scrolling dashboard, with the industry panel for the optional GameScript. | Admin port, GameScript |

Dashboards marked *Savegame* stay empty until the bridge reads the server's savegames;
see [Savegame metrics](../README.md#savegame-metrics).

*OpenTTD Metrics* exists only in `multi-company/`. Towns and industries belong to nobody,
so *Opportunities* and *Acceptance* have no company filter in any set.

## Filters

A filter applies to every panel of its dashboard, the single numbers at the top included.
Text filters match a part of the name and ignore case.

*Station type* on *OpenTTD Stations* selects by what a station consists of: train station,
lorry station, bus stop, airport, harbour. A station with several parts is found under
each of them, so *Airport* lists every station that has an airport, whatever else it has.
Oil rigs are stations with an airport and a harbour. The bridge reports the parts since
version 2.5.0; snapshots older than that only show up while no type is selected.

## Installing

The example stack in [`deploy/`](../deploy/) mounts this directory into Grafana and
provisions every set into a folder of its own.

To add them to an existing Grafana, either import a file through
**Dashboards → New → Import**, or provision the directories. One provider per set, as in
[`deploy/grafana/provisioning/dashboards/provider.yml`](../deploy/grafana/provisioning/dashboards/provider.yml):

```yaml
# /etc/grafana/provisioning/dashboards/openttd.yml
apiVersion: 1
providers:
  - name: OpenTTD single company
    type: file
    folder: Single company
    folderUid: openttd-single-company
    options:
      path: /etc/grafana/dashboards/single-company   # where the directory is mounted
```

To use only some sets, leave out the providers of the others.

Grafana's file provisioning cannot put a folder inside another one. To collect the sets
under one folder, create it in Grafana (say *OpenTTD*) and move the folders into it. They
are found by their `folderUid`, so the dashboards follow them to the new place and stay
there.

## Changing the dashboards

All dashboards except *OpenTTD Metrics* are generated by [`generate.py`](generate.py),
which writes all four sets from one definition:

```sh
python grafana-dashboards/generate.py
```

Change the script rather than the JSON, otherwise the sets drift apart and the next run
overwrites the edit. A dashboard that was changed in the Grafana UI can still be exported
and committed, as long as the same change is made in the script.

## Languages

The script holds the English texts. [`czech.py`](czech.py) has the Czech ones: every
title, description, column, legend entry and filter, and the names OpenTTD itself uses in
Czech for cargoes and industries. The script stops when a text has no translation or a
translation is no longer used, so the Czech sets cannot fall behind.

Cargoes and industry types are always stored in English. They are translated in the
queries, and a filter shows the Czech name while it keeps selecting by the English value,
so a link from one dashboard to another carries the selection over.

Names of towns, stations, lines and vehicles are shown as the bridge wrote them, in every
set. Whether a station nobody renamed is *Praha Airport* or *Letiště Praha*, and a vehicle
*Train #5* or *Vlak #5*, is decided by the bridge's
[`OTTD_LANGUAGE`](../README.md#savegame-metrics): set it to the language you play in.

To add a language, write a module like `czech.py`, add it to `LANGUAGES` and add its
sets to `VARIANTS` in the script.

## Currency

OpenTTD keeps all money in pounds and multiplies it by a fixed rate when it shows
another currency; the bridge stores the pounds. The dashboards do what the game does:
their queries multiply by the game's rate and their panels use the currency's symbol, so
the numbers match what you see in the game. The committed dashboards show **Czech koruna**
(`Kč`, 41 to the pound). To get another currency, generate them again:

```sh
python grafana-dashboards/generate.py --currency EUR
```

`--currency` takes any currency of the game that is still in use: BRL, CHF, CNY, CZK,
DKK, EUR, GBP, GEL, HKD, HUF, IDR, INR, IRR, ISK, JPY, KRW, MXN, MYR, NOK, NTD, PLN, RON,
RUB, SEK, TRY, UAH, USD, VND, ZAR. For the game's *custom* currency, or any other, give
the rate and the [Grafana unit](https://grafana.com/docs/grafana/latest/panels-visualizations/configure-standard-options/#unit)
yourself:

```sh
python grafana-dashboards/generate.py --currency XYZ --rate 25 --unit "count:XYZ"
```

`--unit` alone changes only how amounts are written. Amounts are abbreviated by default
(`1.2M Kč`); `--unit "currency:financial:Kč:suffix"` writes them out in full.

The currency is fixed when the dashboards are generated: Grafana cannot take a panel's
unit from a dashboard variable. *OpenTTD Metrics* is hand-made, and the script only
rewrites its money units and one marked line in its queries.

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

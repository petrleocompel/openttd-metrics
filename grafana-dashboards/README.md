# Grafana dashboards

Dashboards for the metrics the bridge writes. Each one fits a 1920×1080 screen without
scrolling, except *OpenTTD Metrics*. The *Dashboards* menu in the top right corner leads
to the others of the same set, keeping the selected game and time range.

There are eight sets of the same dashboards, one directory each: four for a game that
hands cargo out manually and the same four for a game with cargo distribution.

| Directory | Grafana folder | For |
| --- | --- | --- |
| [`multi-company/`](multi-company/) | Multi company | Servers with several companies. Every dashboard has a *Company* variable, tables have a company column and charts draw one line per company. |
| [`single-company/`](single-company/) | Single company | A game with one company. Nothing mentions a company: no variable, no column, no legend entry. If the game does have several companies, their numbers are added up. |
| [`multi-company-cz/`](multi-company-cz/) | Multi company CZ | The multi-company set in Czech. |
| [`single-company-cz/`](single-company-cz/) | Single company CZ | The single-company set in Czech. |
| [`multi-company-cargodist/`](multi-company-cargodist/) | Multi company cargo distribution | The multi-company set for a game that plays with [cargo distribution](#cargo-distribution): six dashboards differ and *OpenTTD Links* and *OpenTTD Advice* are added. |
| [`single-company-cargodist/`](single-company-cargodist/) | Single company cargo distribution | The single-company set for cargo distribution. |
| [`multi-company-cz-cargodist/`](multi-company-cz-cargodist/) | Multi company CZ cargo distribution | The multi-company set for cargo distribution in Czech. |
| [`single-company-cz-cargodist/`](single-company-cz-cargodist/) | Single company CZ cargo distribution | The single-company set for cargo distribution in Czech. |

All sets can be installed side by side; their UIDs and tags differ (`openttd-lines`,
`openttd-lines-single`, `openttd-lines-cs`, `openttd-lines-single-cs`; tags `openttd`,
`openttd-single-company`, `openttd-cs`, `openttd-single-company-cs`). The sets for cargo
distribution add `-cd` to the UID and `-cargodist` to the tag (`openttd-lines-single-cs-cd`,
`openttd-single-company-cs-cargodist`).

| File | Dashboard | Answers | Data source |
| --- | --- | --- | --- |
| `openttd-overview.json` | OpenTTD Overview | How is the server and every company doing right now? | Admin port |
| `openttd-map.json` | OpenTTD Map | Where on the map are the problems? Stations by waiting cargo and rating, towns and industries by what is carried away, vehicles by profit, reliability or life left, the routes of the lines by their profit, and heat maps of waiting cargo and traffic. Filters: layers, cargo, station type, vehicle type, industry cargo. | Savegame, map picture |
| `openttd-lines.json` | OpenTTD Lines | Which lines lose money, and which vehicles on them? Filters: vehicle type, line name. | Savegame |
| `openttd-stations.json` | OpenTTD Stations | Where do passengers and cargo pile up? Which stations are served badly? Filters: cargo, station type (for example only airports), station or town name. | Savegame |
| `openttd-finances.json` | OpenTTD Finances | Which transport type pays for itself, and where does the rest of the money go? | Savegame |
| `openttd-fleet.json` | OpenTTD Fleet | Which vehicles are old, unreliable, stopped or running empty? Filters: vehicle type, cargo, vehicle or line name. | Savegame |
| `openttd-opportunities.json` | OpenTTD Opportunities | Where to build next: which towns and industries produce a lot and have little or none of it carried? Filters: industry cargo, industry type, town name. | Savegame |
| `openttd-cargo.json` | OpenTTD Cargo | Per cargo type: what the map produces, how much is carried, what waits, what the fleet can hold and what was delivered. | Savegame |
| `openttd-acceptance.json` | OpenTTD Acceptance | Which town accepts which cargo, through its houses or an industry, and has anything been delivered there? Filters: cargo, houses or industries, population, town name. | Savegame |
| `openttd-company.json` | OpenTTD Company | How does the company develop from quarter to quarter: value, rating, cargo, cash, yearly result, local authority ratings? | Admin port, savegame for two panels |
| `openttd-server.json` | OpenTTD Server | Is the game running, who is online, how long did people play, how big is the savegame? | Admin port, savegame for four panels |
| `openttd-capacity.json` | OpenTTD Capacity | Which lines need more vehicles, and which have more than they fill? Every line is set against what waits at its stops. Filters: vehicle type, line name. | Savegame with a map |
| `openttd-line.json` | OpenTTD Line | One line in detail: its profit and use over time, its route on the map, its vehicles and its stops. | Savegame with a map |
| `openttd-station.json` | OpenTTD Station | One station in detail: what waits there and how it is rated for each cargo over time, the lines that call there and where they go. | Savegame, a map for the lines |
| `openttd-changes.json` | OpenTTD Changes | What changed since a number of game years ago: which lines earn less, where ratings fell and piles grew, which industries and towns changed. | Savegame |
| `openttd-growth.json` | OpenTTD Towns and Industries | How do the towns grow and what do the industries produce over the time range? Filters: industry cargo, industry type, town name. | Savegame |
| `openttd-subsidies.json` | OpenTTD Subsidies | Which subsidies are on offer, for how long, are there stations at both ends already, and which are awarded? | Savegame, a map for the map and the distances |
| `openttd-models.json` | OpenTTD Vehicle Models | What does each vehicle model earn per vehicle, how reliable is it, and which models are past their best or no longer sold? Filter: vehicle type. | Savegame |
| `openttd-infrastructure.json` | OpenTTD Infrastructure | How much rail, road, signals, canals, station tiles and airports have been built, how did that grow, and what does it cost a month? | Savegame |
| `openttd-links.json` | OpenTTD Links | Which links of the cargo distribution carry more than they hold, which carry nothing, and where does cargo wait without a route? Filters: cargo, station name. Only in the sets for cargo distribution. | Savegame, a map for the map |
| `openttd-advice.json` | OpenTTD Advice | Which lines to strengthen and by how many vehicles, which to thin out, where other vehicles would do more than further ones, where cargo queues up and what nothing picks up? Filters: vehicle type, cargo, line name. Only in the sets for cargo distribution. | Savegame |
| `openttd-metrics.json` | OpenTTD Metrics | Long scrolling dashboard, with the industry panel for the optional GameScript. | Admin port, GameScript |

Dashboards marked *Savegame* stay empty until the bridge reads the server's savegames;
see [Savegame metrics](../README.md#savegame-metrics).

*OpenTTD Metrics* exists only in `multi-company/`. Towns and industries belong to nobody,
so *Opportunities*, *Acceptance* and *Towns and Industries* have no company filter in any
set.

*Subsidies*, *Vehicle Models* and *Infrastructure* show what the bridge reports since
version 2.10.0, and the sets for cargo distribution what it reports since 2.11.0; *OpenTTD Advice* needs 2.12.0.

## From one dashboard to the next

The name of a line, a station, a vehicle or a town in a table or on a map is a link.
A line leads to *OpenTTD Line* and a station to *OpenTTD Station*, which show that one
line or station; a vehicle leads to *OpenTTD Fleet* and a town or an industry to
*OpenTTD Opportunities*, filtered by the name. The game and the time range come along.

## Capacity

*OpenTTD Capacity* ties a line to its stops by its route and to its cargo by its
vehicles, and sets what its vehicles hold against what waits at those stops. A pile at a
stop that several lines call at is split between them by what their vehicles hold.
*Fleet loads* is what waits for a line in loads of all its vehicles together. Every line
and cargo gets one of four verdicts:

| Verdict | When |
| --- | --- |
| Far behind | 5 fleet loads or more wait at its stops. |
| More vehicles | At least 1 fleet load waits, or one of its stops is rated below 38 % for the cargo. |
| Could spare some | It has several vehicles, less than 10 % of a fleet load waits, every stop is rated 62 % or better and the vehicles were less than 30 % full when the game was saved. |
| Fine | Anything else. |

How full the vehicles are comes from a single savegame, which can catch a line at a bad
moment: *Capacity in use* on *OpenTTD Line* shows it over time.

## Cargo distribution

With *Distribution mode* set to *asymmetric* or *symmetric* in the game, cargo no longer
boards whatever comes first. The game gives every unit a next station and plans how much
goes over each **link**: one cargo from one station straight to the next one. Cargo for a
link that is full stays at the station while vehicles to other places leave half empty,
so a pile at a station no longer says which line is short of vehicles.

The sets whose directory ends in `-cargodist` read the game's own link graph instead. The
other four do not use it and stay as they are, for a game with *manual* distribution or
for going back to it. For a link the game knows, each a month's worth:

| | |
| --- | --- |
| Capacity | What the vehicles that travelled the link could hold. |
| Carried | What they did carry. |
| Planned | What the game plans to send over it. This is the number that grows when cargo has nowhere else to go, and it can be many times the capacity. |
| Load | The larger of carried and planned, against the capacity. The game colours its own link overlay by the same number. Amber from 80 %, red from 100 %. |
| Waiting | Cargo at the first station whose next station is the second one. |

*Without a route* is cargo at a station that has no next station: it boards anything that
loads it. With manual distribution that is all cargo.

What differs from the other sets:

| Dashboard | With cargo distribution |
| --- | --- |
| OpenTTD Links | Added. The most loaded links, all links with their numbers, the links on the map coloured by their load, the stations with the most cargo without a route, and carried and planned cargo against the capacity over time. |
| OpenTTD Advice | Added. What the network needs, as [`tools/network_report.py`](../README.md#network-report) works it out: the lines that miss capacity with the vehicles to add, the lines to thin out, the pairs of stations where one cargo is overloaded and another has idle room, the links with long queues or with cargo left behind, and the cargo nothing picks up. A link several lines travel is split by what each holds of its cargo (`openttd_line_cargo`). |
| OpenTTD Capacity | A line is set against the cargo that waits for the links it serves, not against everything at its stops. It also shows what its links carry and what is planned for them, the emptiest links and the links of the lines listed. |
| OpenTTD Line | What waits for the line is drawn for each of its links, and a table lists them. |
| OpenTTD Station | Cargo to transfer, cargo without a route and what the station receives a month are added to *Cargo now*; *Where its cargo goes* lists the links that leave the station. |
| OpenTTD Stations | Columns for cargo to transfer and cargo without a route. |
| OpenTTD Map | A layer with the links, coloured by their load. |

A line serves a link when two stops that follow each other in its orders are the two
stations of the link and its vehicles carry the cargo. What waits for a link that several
lines serve is split between them by what their vehicles hold, and so is cargo without a
route at a stop several lines call at. The verdicts of *OpenTTD Capacity* are the ones
[above](#capacity); *In use* is what the game measured on the line's links, a month's worth,
where the other sets have the load of the vehicles at the moment of the save.

The links are in the savegame with manual distribution too, with their capacity and what
they carried, but nothing is planned for them and nothing waits for them.

## Changes

*OpenTTD Changes* compares the newest savegame with an earlier one, chosen under
*Compare with* by the game's own date: the last savegame that is at least that many game
years older, or the oldest there is when the history is shorter. *Compared over* says
how far apart the two really are. The time range of the dashboard does not matter for
the earlier one, which is looked for in the last 90 days.

## Filters

A filter applies to every panel of its dashboard, the single numbers at the top included.
Text filters match a part of the name and ignore case.

*Station type* on *OpenTTD Stations* selects by what a station consists of: train station,
lorry station, bus stop, tram stop, airport, harbour. A station with several parts is
found under each of them, so *Airport* lists every station that has an airport, whatever
else it has.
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

## Map

*OpenTTD Map* draws on the picture of the game map that the bridge writes when
`OTTD_MAP_DIR` is set and Grafana serves from its `public` directory; see
[Map](../README.md#map) for the two volumes this takes. Positions are reported by the
bridge since version 2.7.0 and the routes of lines since 2.9.0, so the map shows
savegames read from then on.

*Layers* chooses what is drawn. Each kind has its own shape, so it can be told apart
without the colour:

| Layer | Shape | Size | Colour |
| --- | --- | --- | --- |
| Stations | Circle | Cargo waiting | Worst rating: red below 38 %, amber below 50 % |
| Towns | Square | Passengers or mail generated per year (*Towns by*) | Share carried: red none, amber under half |
| Industries | Triangle | Cargo produced per year | Share carried: red none, amber under half |
| Vehicles | Star | | *Vehicles by*: profit last year, reliability or life left |
| Line routes | Line along the rails or roads, with a dot on every leg | | Profit of the line last year: red a loss, amber a losing vehicle or a line too new to judge |
| Waiting heat map | | | Where the selected cargo piles up |
| Traffic heat map | | | Where vehicles crowd |

Pointing at a shape shows its numbers, and its name links to the dashboard with the
details. The lists beside the map are not affected by *Layers*.

A route goes from each stop in the orders of a line to the next: along the rails for a
train, along the roads for a road vehicle and along the tram track for a tram, straight
for ships and aircraft, and
straight as well where the bridge finds no way between two stops. It is the shortest way
over the tracks that are there; the game may send a train another way round where
signals or one-way track say so. *Vehicle type* narrows the routes down as it does the
vehicles.

Grafana's map panel has no layer for lines that come from a query, so the panel carries
one transformation (*Spatial operations*, *Line builder*) that turns the two ends of
every piece of a route into a line, which a markers layer then draws. Grafana shows
nothing for such a line under the pointer. That is what the dot on every leg is for: it
is a marker of a second layer, half way between two stops, and pointing at it shows the
line, the two stops and the line's numbers.

The dashboards load the picture from `/public/maps/openttd/<game>/...`. For a Grafana
that is served below a path, or a picture that is served from elsewhere, give the place:

```sh
python grafana-dashboards/generate.py --map-url /grafana/public/maps/openttd
```

## Changing the dashboards

All dashboards except *OpenTTD Metrics* are generated by [`generate.py`](generate.py),
which writes all sets from one definition:

```sh
python grafana-dashboards/generate.py
```

Change the script rather than the JSON, otherwise the sets drift apart and the next run
overwrites the edit. A dashboard that was changed in the Grafana UI can still be exported
and committed, as long as the same change is made in the script.

## A folder for one game

Every dashboard has a *Game* selector, so one set serves all the games of a bridge that
reads [several](../README.md#several-games). A game can also have a Grafana folder of
its own, with dashboards that show that game alone:

```sh
python grafana-dashboards/generate.py --game "My game" --set single-company \
    --out deploy/grafana/dashboards/game-my-game
```

`--game` is the game's tag, `--set` the set to write for it and `--out` a directory
of your choice, which is not one of this repository. What comes out is that set with
the game fixed: there is no *Game* selector, the uids end in the name of the game
instead of the set's, and the menu of dashboards lists this folder alone, so it can
stand next to the other sets. `--currency` and `--map-url` apply as usual.

Give the directory a provider of its own, like those in
[`provider.yml`](../deploy/grafana/provisioning/dashboards/provider.yml), with the
directory as its `path` and a `folder` and `folderUid` for the game. Write one set for
a game: a second one would have the same uids.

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

The Map dashboard puts thousands of series on one panel, and Flux is slow at handling
that many small tables one by one. Its queries therefore read nothing but the moment of
the newest snapshot and make one row of every series before they do anything else.

Time series show one point per snapshot. Profit values are those of the *last finished
game year*, which is the number the game itself uses to judge a vehicle; the running
year restarts every 1 January and says little early in the year.

A new snapshot arrives with every autosave. At normal game speed a game year takes about
13 minutes, so with the default autosave every 10 minutes each game year is sampled once
or twice. For a finer history, and dashboards that follow the game within a minute,
switch on the bridge's [live snapshots](../README.md#live-snapshots).

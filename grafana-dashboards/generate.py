#!/usr/bin/env python3
"""Generate the Grafana dashboards in this directory.

    python grafana-dashboards/generate.py [--currency CZK]

Every dashboard is written once for each set, from the same definition:

* ``multi-company/`` has a *Company* variable, a company column in its tables
  and one chart line per company.
* ``single-company/`` is for a game with one company: no company variable,
  column or legend anywhere. If the game does have several companies their
  numbers are added up.
* ``multi-company-cz/`` and ``single-company-cz/`` are the same two in Czech;
  the texts are in ``czech.py``.
* ``single-company-cz-cargodist/`` is the Czech single-company set for a game
  whose cargo distribution is not manual: cargo then waits for one particular
  next station, and the dashboards that set lines against waiting cargo follow
  the game's link graph. It has one dashboard more, *Links*.

One more set can be written for a single game, for a Grafana folder of its
own::

    python grafana-dashboards/generate.py --game "My game" --set single-company --out DIR

It is the named set with the game fixed: no *Game* selector, and uids and a
tag of its own, so that it can stand next to the other sets.

Each dashboard is 24 x 22 grid units, which is one 1920x1080 screen.
Edit this file rather than the JSON, or the sets drift apart.

Money is stored in pounds, the way OpenTTD keeps it, and converted in the
queries: ``--currency`` picks one of the game's currencies, ``--rate`` and
``--unit`` describe any other. The choice is written into every dashboard,
including the hand-made ``multi-company/openttd-metrics.json``.
"""

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import czech

DS = {"type": "influxdb", "uid": "${datasource}"}

# Categorical colours, fixed per meaning across all dashboards.
BLUE, ORANGE, GREEN, YELLOW, PINK = "#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"
VIOLET = "#a352eb"
# Status colours: bad, warning, good.
RED, AMBER, OK = "#e5484d", "#f5a524", "#30a46c"
#: The "vehicle_type" tag and its name. A tram is a road vehicle to the game;
#: the bridge tells it apart by its model.
TYPE_LABELS = {"train": "Trains", "road": "Road vehicles", "tram": "Trams", "aircraft": "Aircraft",
               "ship": "Ships"}
TYPE_COLORS = {"Trains": BLUE, "Road vehicles": ORANGE, "Trams": VIOLET, "Aircraft": YELLOW, "Ships": PINK}

# OpenTTD's currencies (currency.cpp): pounds are multiplied by a fixed rate for
# display. code: (rate, symbol, whether the symbol follows the number).
CURRENCIES = {
    "GBP": (1, "£", False), "USD": (2, "$", False), "EUR": (2, "€", False), "JPY": (220, "¥", False),
    "CHF": (2, "CHF", False), "CZK": (41, "Kč", True), "DKK": (11, "kr", True), "HUF": (378, "Ft", True),
    "ISK": (130, "Kr", True), "NOK": (12, "Kr", True), "PLN": (6, "zł", True), "RON": (5, "Lei", True),
    "SEK": (13, "Kr", True), "TRY": (3, "TL", True), "BRL": (4, "R$", False), "KRW": (1850, "₩", False),
    "ZAR": (13, "R", False), "GEL": (3, "GEL", True), "IRR": (4901, "Rls", True), "RUB": (80, "rub", True),
    "MXN": (24, "$", False), "NTD": (40, "NTD", False), "CNY": (8, "¥", False), "HKD": (10, "HKD", False),
    "INR": (90, "₹", False), "IDR": (19, "Rp", False), "MYR": (5, "RM", False), "UAH": (50, "₴", True),
    "VND": (35000, "₫", True),
}
DEFAULT_CURRENCY = "CZK"

#: Set by :func:`set_currency`: the Grafana unit of money, what one pound is
#: multiplied by, and how a zero amount is written.
MONEY, RATE, NO_MONEY = "currencyGBP", 1, "£0"


def set_currency(code=DEFAULT_CURRENCY, rate=None, unit=None):
    """Choose the currency every dashboard shows money in."""
    global MONEY, RATE, NO_MONEY
    code = code.upper()
    if code in CURRENCIES:
        known_rate, symbol, after = CURRENCIES[code]
    elif rate is None or unit is None:
        raise SystemExit(f"Unknown currency {code}: use one of {', '.join(sorted(CURRENCIES))}, "
                         "or give both --rate and --unit.")
    else:
        known_rate, symbol, after = rate, code, True
    RATE = known_rate if rate is None else rate
    # Grafana's custom units: "count:" puts the symbol after the scaled number
    # (1.2M Kč), "currency:" before it (£1.2M).
    MONEY = unit or (f"count:{symbol}" if after else f"currency:{symbol}")
    NO_MONEY = f"0 {symbol}" if after else f"{symbol}0"

TYPE = ' and r.vehicle_type =~ /^(${type:regex})$/'
CARGO = ' and r.cargo =~ /^(${cargo:regex})$/'
ICARGO = ' and r.cargo =~ /^(${icargo:regex})$/'
VCARGO = ' and r.cargo =~ /^(${vcargo:regex})$/'
ITYPE = ' and r.industry_type =~ /^(${itype:regex})$/'

RANGE = 'from(bucket: "openttd")\n  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n'
SNAPSHOT = (
    "// Every point of one savegame shares its timestamp; this is the newest one.\n"
    'snapshot = (from(bucket: "openttd")\n'
    "  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n"
    '  |> filter(fn: (r) => r._measurement == "openttd_savegame" and r._field == "vehicles" and r.game == "${game}")\n'
    "  |> last()\n"
    "  |> findRecord(fn: (key) => true, idx: 0))._time\n\n"
)
#: The games that reported anything lately. Asking for the values of the
#: "game" tag instead would also list games whose data has been deleted, for
#: as long as InfluxDB keeps them in its index.
GAMES = ('from(bucket: "openttd")\n  |> range(start: -30d)\n'
         '  |> filter(fn: (r) => r._measurement == "openttd_game" and r._field == "game_date")\n'
         '  |> last()\n  |> group()\n  |> distinct(column: "game")')
WINDOW = "  |> aggregateWindow(every: v.windowPeriod, fn: last, createEmpty: false)\n"
ONE_ROW = ('  |> map(fn: (r) => ({r with k: "all"}))\n'
           '  |> pivot(rowKey: ["k"], columnKey: ["_field"], valueColumn: "_value")\n')

ECON, FLEET, GAME, SAVE = "openttd_company_economy", "openttd_company_fleet", "openttd_game", "openttd_savegame"
VEH, LINE, EXP = "openttd_vehicle", "openttd_line", "openttd_company_expenses"
#: The legs of a line, from one stop to the next, and the straight pieces of
#: the way its vehicles take, each with both ends on the map.
LEG, PATH = "openttd_line_leg", "openttd_line_path"
STATION_CARGO, COMPANY_CARGO = "openttd_station_cargo", "openttd_company_cargo"
#: What the game offers to pay more for, the vehicle models a company runs and
#: what it has built on the map.
SUBSIDY, ENGINE, INFRA = "openttd_subsidy", "openttd_engine", "openttd_infrastructure"
#: The game's cargo distribution: a link carries one cargo from a station to
#: the next one a vehicle stops at, and a hop of a line is such a pair of
#: stations in its orders, so the hops of a line are the links it serves.
CARGO_LINK, HOP = "openttd_link", "openttd_line_hop"
#: What a line can carry of each cargo: what a link several lines travel is split by.
LINE_CARGO = "openttd_line_cargo"
#: The fields that hold money, per measurement.
MONEY_FIELDS = {
    ECON: ["balance", "loan", "income", "value_last_quarter", "value_prev_quarter"],
    VEH: ["profit_this_year", "profit_last_year", "value"],
    LINE: ["profit_this_year", "profit_last_year", "value", "worst_vehicle_profit"],
    LEG: ["profit_this_year", "profit_last_year"],
    PATH: ["profit_this_year", "profit_last_year"],
    EXP: ["this_year", "last_year"],
    ENGINE: ["profit_this_year", "profit_last_year", "value"],
    INFRA: ["monthly_cost"],
}
#: A vehicle younger than this many days has not had a full year to earn
#: anything (savegame.VEHICLE_PROFIT_MIN_AGE).
VEHICLE_YOUNG = 730
TOWN, IND, ACC = "openttd_town_cargo", "openttd_industry_cargo", "openttd_town_acceptance"
#: What a station can consist of: the word in the "facilities" tag and its name.
FACILITIES = (("train", "Train station"), ("lorry", "Lorry station"), ("bus", "Bus stop"),
              ("tram", "Tram stop"), ("airport", "Airport"), ("dock", "Harbour"))
#: What a company builds, as the bridge writes it in the "kind" and "type" tags,
#: and its name. A kind that has no types of its own is its own type.
BUILT = (("rail", "Rail"), ("road", "Roads"), ("tram", "Tram track"), ("signals", "Signals"),
         ("canals", "Canals"), ("stations", "Station tiles"), ("airports", "Airports"),
         ("Railway", "Railway"), ("Electrified railway", "Electrified railway"), ("Monorail", "Monorail"),
         ("Maglev", "Maglev"), ("Road", "Road"), ("Tramway", "Tramway"))

# A station lists what it has as "train+bus". Rows written before the bridge
# reported that have no such tag; they pass as long as no type is chosen.
STATION_TYPE = '(if exists r.facilities then r.facilities else "") =~ /(^|\\+)(${stype:regex})(\\+|$)/'

#: The sets of dashboards: (directory, single company, language, for a game
#: with cargo distribution).
VARIANTS = (("multi-company", False, "en", False), ("single-company", True, "en", False),
            ("multi-company-cz", False, "cs", False), ("single-company-cz", True, "cs", False),
            ("multi-company-cargodist", False, "en", True), ("single-company-cargodist", True, "en", True),
            ("multi-company-cz-cargodist", False, "cs", True), ("single-company-cz-cargodist", True, "cs", True))
#: The texts of every language but English: language -> module with ``TEXT``
#: (what the dashboards say), ``CARGO`` and ``INDUSTRIES`` (what the game calls things).
LANGUAGES = {"cs": czech}
#: Set by :func:`build_all`; :func:`L` and the query helpers read it.
LANG = "en"
#: English texts that were asked for and have no translation, per language.
MISSING: dict[str, set] = {}
#: Translations that were used, to find the ones nothing asks for any more.
USED: dict[str, set] = {}


def L(text: str) -> str:
    """``text`` in the language of the dashboard being built. Everything a
    dashboard says goes through here exactly once, on its way into the JSON
    or into a query; the code itself only handles the English text."""
    if LANG == "en" or not text:
        return text
    USED.setdefault(LANG, set()).add(text)
    translated = LANGUAGES[LANG].TEXT.get(text)
    if translated is None:
        MISSING.setdefault(LANG, set()).add(text)
        return text
    return translated


def quoted(text: str) -> str:
    """A Flux string literal, or record key, with the translation of ``text``."""
    return json.dumps(L(text), ensure_ascii=False)


def flux_dict(pairs: dict) -> str:
    return "[" + ", ".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}"
                           for k, v in pairs.items()) + "]"


def cargo_of(expr: str = "r.cargo") -> str:
    """Flux for the name of a cargo as the dashboard shows it."""
    return expr if LANG == "en" else f"cargoName(v: {expr})"


def _lookup(name: str, pairs: dict) -> str:
    return f"{name}s = {flux_dict(pairs)}\n{name} = (v) => dict.get(dict: {name}s, key: v, default: v)\n"


def _facility_names() -> str:
    # "train+bus" -> "Train station, Bus stop". Every word is replaced once, and
    # no name contains a word that is replaced after it.
    expr = 'strings.replaceAll(v: v, t: "+", u: ", ")'
    for word, name in FACILITIES + (("none", "None"),):
        expr = f'strings.replaceAll(v: {expr}, t: "{word}", u: {quoted(name)})'
    return f'facilityNames = (v) => if exists v then {expr} else ""\n'


#: Functions a query may call; :func:`finish` writes the definition in front of
#: every query that does.
HELPERS = (
    ("transport(", lambda: _lookup("transport", {k: L(v) for k, v in TYPE_LABELS.items()})),
    ("cargoName(", lambda: _lookup("cargoName", LANGUAGES[LANG].CARGO)),
    ("industryName(", lambda: _lookup("industryName", LANGUAGES[LANG].INDUSTRIES)),
    ("facilityNames(", _facility_names),
    ("builtName(", lambda: _lookup("builtName", {k: L(v) for k, v in BUILT})),
)


def finish(query: str) -> str:
    """Put the imports of a query first, once each, followed by the helper
    functions the query calls."""
    imports, body = [], []
    for line in query.split("\n"):
        if line.startswith('import "'):
            if line not in imports:
                imports.append(line)
        else:
            body.append(line)
    text = "\n".join(body).lstrip("\n")
    helpers = "".join(define() for call, define in HELPERS if call in text)
    for package in ("dict", "strings"):
        line = f'import "{package}"'
        if f"{package}." in helpers + text and line not in imports:
            imports.append(line)
    head = "\n".join(imports) + "\n\n" if imports else ""
    return head + (helpers + "\n" if helpers else "") + text


def localize(measurement: str) -> str:
    """Flux that puts what a measurement calls things into the dashboard's
    language: cargo names, and industries, which are "<town> <type>"."""
    if LANG == "en":
        return ""
    columns = []
    if measurement in (VEH, LINE, LEG, PATH, STATION_CARGO, COMPANY_CARGO, IND, ACC, SUBSIDY, CARGO_LINK):
        columns.append("cargo: cargoName(v: r.cargo)")
    if measurement == IND:
        # A bridge that writes English names calls an industry "<town> <type>";
        # one set to this language has named it already.
        columns.append('industry: if r.industry == r.industry_type then industryName(v: r.industry_type) else '
                       'if strings.hasSuffix(v: r.industry, suffix: " " + r.industry_type) then '
                       'industryName(v: r.industry_type) + " " '
                       '+ strings.trimSuffix(v: r.industry, suffix: " " + r.industry_type) else r.industry')
    if measurement == ACC:
        columns.append("acceptor: industryName(v: r.acceptor)")
    return "  |> map(fn: (r) => ({r with " + ", ".join(columns) + "}))\n" if columns else ""


#: Set by :func:`build_all`; the dashboard functions below read it.
SINGLE = False
#: Set by :func:`build_all`: whether the set is for a game whose cargo
#: distribution is not manual, where cargo waits for one particular next station.
CARGODIST = False


#: Set by ``--game``: the one game the set is for, instead of a *Game* selector.
ONE_GAME = None
#: Grafana takes no uid longer than this.
UID_LENGTH = 40
#: Set with ``ONE_GAME``: the length of the longest name a dashboard has.
LONGEST_NAME = 0


def game_slug(room: int = 0) -> str:
    """The game of ``--game`` as it is written into the tag and, cut to
    ``room`` characters, into uids. A cut name gets a few digits that tell it
    from another that starts the same."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", ONE_GAME) if not unicodedata.combining(c))
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-") or "game"
    if room and len(slug) > room:
        slug = slug[:room - 5].rstrip("-") + "-" + hashlib.sha1(ONE_GAME.encode()).hexdigest()[:4]
    return slug


def variant_suffix() -> str:
    """What sets the uid of a dashboard apart from the same one in another set."""
    if ONE_GAME is not None:
        # What the longest name of a dashboard leaves of a uid.
        return "-" + game_slug(UID_LENGTH - 1 - LONGEST_NAME)
    return ("-single" if SINGLE else "") + ("" if LANG == "en" else f"-{LANG}") + ("-cd" if CARGODIST else "")


def link_to(dashboard: str, variable: str) -> list[dict]:
    """A data link from a name to another dashboard of the same set, filtered by that name."""
    return [{"title": L("Show details"), "targetBlank": False,
             "url": f"/d/{dashboard}{variant_suffix()}?var-{variable}=${{__value.text:percentencode}}"
                    "&var-game=${game:percentencode}&${__url_time_range}"}]


def link(dashboard: str, variable: str) -> list[dict]:
    """The property that makes a column a link to another dashboard."""
    return [{"id": "links", "value": link_to(dashboard, variable)}]


def t(several: str, single: str) -> str:
    """Pick the wording for the current variant."""
    return single if SINGLE else several


def company_filter() -> str:
    return "" if SINGLE else ' and r.company_name =~ /^(${company:regex})$/'


def in_currency(fields, money):
    """Flux that converts the ``money`` fields among ``fields`` (all, if empty) from pounds."""
    convert = [f for f in money if not fields or f in fields]
    if RATE == 1 or not convert:
        return ""
    value = f"r._value * {RATE}"
    if fields and len(convert) < len(fields) or not fields:
        value = "if " + " or ".join(f'r._field == "{f}"' for f in convert) + f" then {value} else r._value"
    return f"  |> map(fn: (r) => ({{r with _value: {value}}}))\n"


def source(measurement, fields, extra="", company=True, where="", convert=True, rng=RANGE):
    """Flux up to and including the filter on measurement, game, fields and company.
    Money comes out in the chosen currency. ``rng`` is where the rows are read from.

    ``extra`` is added to that filter and may only compare tags every row has.
    ``where`` is a condition for a filter of its own, for tags that older rows
    lack: the storage cannot evaluate it, so it must not hold up the first filter."""
    cond = f'r._measurement == "{measurement}" and r.game == "${{game}}"'
    if fields:
        cond += " and (" + " or ".join(f'r._field == "{f}"' for f in fields) + ")"
    return (rng + f"  |> filter(fn: (r) => {cond}{company_filter() if company else ''}{extra})\n"
            + (f"  |> filter(fn: (r) => {where})\n" if where else "")
            + (in_currency(fields, MONEY_FIELDS.get(measurement, [])) if convert else ""))


def latest(measurement, fields, extra="", imports="", company=True, where=""):
    """Rows of the newest snapshot, in one table, named in the dashboard's language."""
    return (imports + SNAPSHOT + source(measurement, fields, extra, company, where)
            + "  |> filter(fn: (r) => r._time == snapshot)\n  |> group()\n" + localize(measurement))


def pivoted(measurement, fields, keys, extra="", company=True, where=""):
    """The newest snapshot with one row per ``keys`` and one column per field."""
    return (latest(measurement, fields, extra, company=company, where=where)
            + f'  |> pivot(rowKey: {json.dumps(keys)}, columnKey: ["_field"], valueColumn: "_value")\n')


def wide(column):
    """One table with a column per value of ``column``, so series are named after it."""
    translate = (f"  |> map(fn: (r) => ({{r with cargo: {cargo_of()}}}))\n"
                 if column == "cargo" and LANG != "en" else "")
    return (translate
            + f'  |> group()\n  |> pivot(rowKey: ["_time"], columnKey: ["{column}"], valueColumn: "_value")\n'
            '  |> sort(columns: ["_time"])\n')


def by_company(label, fn="sum"):
    """Finish a per-company time series: a line per company, or one line called ``label``."""
    if not SINGLE:
        return wide("company_name")
    return (f'  |> group(columns: ["_time"])\n  |> {fn}()\n  |> group()\n'
            f'  |> map(fn: (r) => ({{_time: r._time, {quoted(label)}: r._value}}))\n'
            '  |> sort(columns: ["_time"])\n')


def named(label):
    """Finish a single time series under a readable name."""
    return f"  |> map(fn: (r) => ({{_time: r._time, {quoted(label)}: r._value}}))\n"


def width(n):
    return [{"id": "custom.width", "value": n}]


def gauge(steps, lo=0, hi=100):
    return [{"id": "min", "value": lo}, {"id": "max", "value": hi}, {"id": "custom.width", "value": 130},
            {"id": "thresholds", "value": {"mode": "absolute", "steps": steps}},
            {"id": "color", "value": {"mode": "thresholds"}},
            {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic", "valueDisplayMode": "text"}}]


def color_text(steps):
    return [{"id": "custom.cellOptions", "value": {"type": "color-text"}},
            {"id": "thresholds", "value": {"mode": "absolute", "steps": steps}}]


SIGN_STEPS = [{"color": RED, "value": None}, {"color": "text", "value": 0}]
PROFIT_BAR_STEPS = [{"color": RED, "value": None}, {"color": BLUE, "value": 0}]
RATING_STEPS = [{"color": RED, "value": None}, {"color": AMBER, "value": 38}, {"color": OK, "value": 50}]
COLOR_TEXT = color_text(SIGN_STEPS)


class Dashboard:
    """Collects panels and renders the dashboard JSON."""

    def __init__(self, name, title, description, variables=(), refresh="1m", time_from="now-6h"):
        self.name, self.title, self.description = name, title, description
        self.variables = list(variables)
        self.refresh, self.time_from = refresh, time_from
        self.panels = []

    def add(self, kind, title, x, y, w, h, query, description="", **extra):
        p = {"id": len(self.panels) + 1, "type": kind, "title": L(title), "description": L(description),
             "gridPos": {"x": x, "y": y, "w": w, "h": h}, "datasource": DS,
             "targets": [{"refId": "A", "datasource": DS, "query": finish(query)}]}
        p.update(extra)
        self.panels.append(p)
        return p

    def stat(self, title, x, query, description="", unit="none", text_field=None, thresholds=None,
             decimals=None, no_value=None, w=3, mappings=None, sparkline=False, time_from=None, color="text"):
        mappings = [{**m, "options": {value: {**shown, "text": L(shown["text"])}
                                      for value, shown in m["options"].items()}} for m in mappings or []]
        defaults = {
            "unit": L(unit) if unit.startswith("suffix:") else unit, "mappings": mappings,
            "color": {"mode": "thresholds" if thresholds else "fixed", "fixedColor": color},
            "thresholds": {"mode": "absolute", "steps": thresholds or [{"color": color, "value": None}]},
        }
        if decimals is not None:
            defaults["decimals"] = decimals
        if no_value is not None:
            # A number, with or without the currency, reads the same in every language.
            defaults["noValue"] = no_value if no_value == NO_MONEY or not re.search(r"[^\W\d]{2}", no_value) \
                else L(no_value)
        extra = {"timeFrom": time_from, "hideTimeOverride": True} if time_from else {}
        return self.add("stat", title, x, 0, w, 3, query, description, **extra,
                        fieldConfig={"defaults": defaults, "overrides": []},
                        options={"reduceOptions": {"calcs": ["lastNotNull"],
                                                   "fields": f"/^{text_field}$/" if text_field else "", "values": False},
                                 "colorMode": "value" if thresholds else "none",
                                 "graphMode": "area" if sparkline else "none",
                                 "justifyMode": "center", "textMode": "value", "orientation": "auto"})

    def snapshot_age(self, x=21):
        return self.stat(
            "Snapshot age", x,
            source(SAVE, ["vehicles"], company=False) + "  |> last()\n"
            "  |> map(fn: (r) => ({_time: r._time, _value: float(v: uint(v: now()) - uint(v: r._time)) / 1000000000.0}))\n",
            "Age of the savegame this dashboard shows. The bridge reads every autosave the server writes "
            "(every 10 minutes by default); the server does not save while it is paused.",
            unit="s", decimals=0, no_value="No snapshot",
            thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1800}, {"color": RED, "value": 7200}])

    def bars(self, title, x, y, w, h, query, description, x_field, unit="none", thresholds=None, colors=None,
             horizontal=True, legend=False, minimum=None, maximum=None, decimals=None):
        defaults = {"unit": unit,
                    "custom": {"fillOpacity": 85, "lineWidth": 0, "gradientMode": "none", "axisPlacement": "auto",
                               "axisBorderShow": False, "thresholdsStyle": {"mode": "off"}},
                    "color": {"mode": "thresholds" if thresholds else "fixed", "fixedColor": BLUE},
                    "thresholds": {"mode": "absolute", "steps": thresholds or [{"color": BLUE, "value": None}]}}
        for key, value in (("min", minimum), ("max", maximum), ("decimals", decimals)):
            if value is not None:
                defaults[key] = value
        return self.add("barchart", title, x, y, w, h, query, description,
                        fieldConfig={"defaults": defaults, "overrides": self._colors(colors)},
                        options={"orientation": "horizontal" if horizontal else "vertical", "xField": x_field,
                                 "barWidth": 0.82, "groupWidth": 0.75, "barRadius": 0.1, "showValue": "auto",
                                 "stacking": "none", "xTickLabelMaxLength": 34, "xTickLabelRotation": 0,
                                 "legend": {"showLegend": legend, "displayMode": "list", "placement": "bottom", "calcs": []},
                                 "tooltip": {"mode": "multi" if legend else "single", "sort": "none"}})

    def timeseries(self, title, x, y, w, h, query, description, unit="short", stacked=False, colors=None,
                   minimum=None, maximum=None, decimals=None, smooth=False, points=None, legend=True):
        """``smooth`` is for the densely sampled admin port data; savegame data is
        one point per snapshot and is drawn as steps with visible points."""
        if points is None:
            points = not smooth
        custom = {"drawStyle": "line", "lineWidth": 1 if stacked else 2, "fillOpacity": 60 if stacked else 0,
                  "lineInterpolation": "linear" if smooth else "stepAfter",
                  "showPoints": "auto" if points else "never", "pointSize": 5, "spanNulls": True,
                  "stacking": {"mode": "normal" if stacked else "none", "group": "A"},
                  "axisBorderShow": False, "axisPlacement": "auto"}
        defaults = {"unit": unit, "custom": custom, "color": {"mode": "palette-classic-by-name"}}
        for key, value in (("min", minimum), ("max", maximum), ("decimals", decimals)):
            if value is not None:
                defaults[key] = value
        return self.add("timeseries", title, x, y, w, h, query, description,
                        fieldConfig={"defaults": defaults, "overrides": self._colors(colors)},
                        options={"tooltip": {"mode": "multi", "sort": "desc"},
                                 "legend": {"displayMode": "list", "placement": "bottom", "showLegend": legend,
                                            "calcs": []}})

    def company_series(self, title, x, y, w, h, query, description, label, **options):
        """A chart with a line per company, or a single unlabelled line."""
        if SINGLE:
            options.setdefault("colors", {label: BLUE})
            options["legend"] = False
        return self.timeseries(title, x, y, w, h, query, description, **options)

    def table(self, title, x, y, w, h, query, description, columns, **extra):
        """columns: (source column, header, unit or None, extra override properties)."""
        if SINGLE:
            columns = [c for c in columns if c[0] != "company_name"]
        columns = [(c, L(header), unit, props) for c, header, unit, props in columns]
        overrides = []
        for _, header, unit, props in columns:
            properties = ([{"id": "unit", "value": unit}] if unit else []) + list(props or [])
            if properties:
                overrides.append({"matcher": {"id": "byName", "options": header}, "properties": properties})
        return self.add("table", title, x, y, w, h, query, description, **extra,
                        fieldConfig={"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"},
                                                             "filterable": True}}, "overrides": overrides},
                        options={"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
                        transformations=[{"id": "organize", "options": {
                            "excludeByName": {}, "includeByName": {c: True for c, _, _, _ in columns},
                            "indexByName": {c: i for i, (c, _, _, _) in enumerate(columns)},
                            "renameByName": {c: header for c, header, _, _ in columns}}}])

    def worldmap(self, title, x, y, w, h, description, layers, overrides, fit=False):
        """A map of the game world. ``layers``: dicts with ``kind`` ("markers",
        "heatmap" or "lines"), ``name``, ``query`` and the layer's ``config``,
        bottom first. ``overrides``: (field name, properties) for what the layers show.

        The rows of a "lines" layer are drawn from ``LINE_ENDS`` to each other.
        Grafana has no layer for that: one transformation gives every such row
        a line as its place, and the markers layer strokes what is no point.
        It tells nothing about a line under the pointer, though.

        ``fit`` shows the part of the world the rows are in instead of all of it."""
        hidden = {"id": "custom.hideFrom", "value": {"tooltip": True, "viz": False, "legend": False}}
        point = {"mode": "coords", "latitude": "lat", "longitude": "lon"}
        start, end = ({"mode": "coords", "longitude": lon, "latitude": lat}
                      for lon, lat in (LINE_ENDS[:2], LINE_ENDS[2:]))
        panel = self.add(
            "geomap", title, x, y, w, h, layers[0]["query"], description,
            fieldConfig={
                "defaults": {"custom": {"hideFrom": {"tooltip": False, "viz": False, "legend": False}},
                             "color": {"mode": "thresholds"}, "decimals": 0, "mappings": [],
                             "thresholds": {"mode": "absolute", "steps": [{"color": BLUE, "value": None}]}},
                "overrides": [{"matcher": {"id": "byName", "options": name}, "properties": properties}
                              for name, properties in list(overrides)
                              + [(name, [hidden]) for name in ("lon", "lat") + LINE_ENDS]]},
            options={
                # The picture is the whole world of the web map; see worldmap.py.
                # "zoom" is how close the fit may go. Left out, Grafana fills in its
                # default of 1 and the fit shows the whole world. "padding" is in percent.
                "view": {"id": "fit", "allLayers": True, "padding": 30, "zoom": 7, "maxZoom": 9, "noRepeat": True} if fit
                else {"id": "coords", "lat": 0, "lon": 0, "zoom": 2.25, "maxZoom": 9, "allLayers": True,
                      "noRepeat": True},
                "controls": {"showZoom": True, "mouseWheelZoom": True, "showAttribution": False,
                             "showScale": False, "showMeasure": False, "showDebug": False},
                "basemap": {"type": "xyz", "name": L("Game map"), "noRepeat": True, "config": {
                    "url": MAP_URL + "/${game:percentencode}/{z}/{x}/{y}.png?v=${mapversion}",
                    "attribution": "OpenTTD", "minZoom": 0, "maxZoom": MAP_ZOOM}},
                "layers": [{"type": "heatmap" if layer["kind"] == "heatmap" else "markers",
                            "name": L(layer["name"]), "tooltip": layer["kind"] == "markers",
                            "filterData": {"id": "byRefId", "options": chr(65 + i)},
                            "location": {"mode": "auto"} if layer["kind"] == "lines" else point,
                            "config": layer["config"]} for i, layer in enumerate(layers)],
                "tooltip": {"mode": "details"}})
        if any(layer["kind"] == "lines" for layer in layers):
            # Leaves the rows of the other layers alone: they have no such columns.
            panel["transformations"] = [{"id": "spatial", "options": {
                "action": "modify", "source": start, "modify": {"op": "lineBuilder", "target": end}}}]
        panel["targets"] = [{"refId": chr(65 + i), "datasource": DS, "query": finish(layer["query"])}
                            for i, layer in enumerate(layers)]
        return panel

    @staticmethod
    def _colors(colors):
        return [{"matcher": {"id": "byName", "options": L(name)},
                 "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]}
                for name, color in (colors or {}).items()]

    def build(self):
        tags = 'schema.tagValues(bucket: "openttd", tag: "%s"%s)'

        def query_variable(name, label, query, multi=True, names=None):
            """``names`` translates the values: the variable then shows the
            translation and still holds the value the data has."""
            query = 'import "influxdata/influxdb/schema"\n' + query
            variable = {"name": name, "label": L(label), "type": "query", "datasource": DS, "hide": 0,
                        "includeAll": multi, "multi": multi, "options": [], "refresh": 2, "sort": 1}
            if names and LANG != "en":
                query = ('import "dict"\n' + query.replace("\n", f"\n\nnames = {flux_dict(names)}\n\n", 1)
                         + "\n  |> map(fn: (r) => ({_value: dict.get(dict: names, key: r._value, default: r._value)"
                           ' + "|" + r._value}))')
                variable["regex"] = r"/^(?<text>.*)\|(?<value>.*)$/"
            variable.update(definition=query, query=query, current={})
            if multi:
                variable.update(allValue=".*", current={"selected": True, "text": ["All"], "value": ["$__all"]})
            return variable

        def tag_variable(name, label, measurement, tag, names=None):
            return query_variable(name, label, tags % (
                tag, f', predicate: (r) => r._measurement == "{measurement}" and r.game == "${{game}}"'),
                names=names)

        def custom_variable(name, label, choices, multi, chosen=None):
            """``chosen`` are the values a multiple choice starts with, instead of all."""
            choices = [(L(text), value) for text, value in choices]
            options = [{"selected": False, "text": text, "value": value} for text, value in choices]
            variable = {"name": name, "label": L(label), "type": "custom", "hide": 0, "multi": multi,
                        "includeAll": multi, "query": ",".join(f"{text} : {value}" for text, value in choices)}
            if multi and chosen:
                for option in options:
                    option["selected"] = option["value"] in chosen
                picked = [o for o in options if o["selected"]]
                variable.update(allValue=".*", options=[{"selected": False, "text": "All", "value": "$__all"}] + options,
                                current={"selected": True, "text": [o["text"] for o in picked],
                                         "value": [o["value"] for o in picked]})
            elif multi:
                variable.update(allValue=".*", current={"selected": True, "text": ["All"], "value": ["$__all"]},
                                options=[{"selected": True, "text": "All", "value": "$__all"}] + options)
            else:
                options[0]["selected"] = True
                variable.update(current=dict(options[0]), options=options)
            return variable

        def text_variable(name, label):
            return {"name": name, "label": L(label), "type": "textbox", "hide": 0, "query": "",
                    "current": {"selected": False, "text": "", "value": ""},
                    "options": [{"selected": True, "text": "", "value": ""}]}

        def one_of(name, label, measurement, field, tag):
            """One of the values ``tag`` has in the newest snapshot. Asking for
            the values of the tag instead would also offer what is long gone."""
            return query_variable(name, label, NEWEST_TIME + source(measurement, [field], rng=NEWEST)
                                  + f'  |> group()\n  |> distinct(column: "{tag}")\n', multi=False)

        names = LANGUAGES[LANG] if LANG != "en" else None
        cargo_names, industry_names = (names.CARGO, names.INDUSTRIES) if names else (None, None)
        known = {
            "type": lambda: custom_variable("type", "Vehicle type",
                                            [(label, value) for value, label in TYPE_LABELS.items()], True),
            "cargo": lambda: tag_variable("cargo", "Cargo", STATION_CARGO, "cargo", cargo_names),
            "stype": lambda: custom_variable("stype", "Station type",
                                             [(label, word) for word, label in FACILITIES], True),
            "station": lambda: text_variable("station", "Station or town contains"),
            "stop": lambda: text_variable("stop", "Station name contains"),
            "line": lambda: text_variable("line", "Line name contains"),
            "vcargo": lambda: tag_variable("vcargo", "Cargo", VEH, "cargo", cargo_names),
            "vehicle": lambda: text_variable("vehicle", "Vehicle or line contains"),
            "icargo": lambda: tag_variable("icargo", "Industry cargo", IND, "cargo", cargo_names),
            "itype": lambda: tag_variable("itype", "Industry type", IND, "industry_type", industry_names),
            "acargo": lambda: tag_variable("acargo", "Cargo", ACC, "cargo", cargo_names),
            "kind": lambda: custom_variable("kind", "Accepted by",
                                            [("Houses", "houses"), ("Industries", "industry")], True),
            "minpop": lambda: custom_variable("minpop", "Population", [("Any", "0")] + [
                (f"{n:,}".replace(",", " ") + " or more", str(n)) for n in (500, 1000, 2000, 5000)], False),
            "town": lambda: text_variable("town", "Town name contains"),
            "ago": lambda: custom_variable("ago", "Compare with", [
                ("1 year ago", "1"), ("2 years ago", "2"), ("5 years ago", "5"), ("10 years ago", "10")], False),
            "oneline": lambda: one_of("oneline", "Line", LINE, "vehicles", "line"),
            "onestation": lambda: one_of("onestation", "Station", "openttd_station", "waiting", "station"),
            # The links of the cargo distribution take the place of the routes:
            # both at once are more lines than a map can show.
            "layer": lambda: custom_variable(
                "layer", "Layers", [(label, value) for value, label in LAYERS + LINK_LAYERS * CARGODIST], True,
                chosen=("stations", "waiting", "links" if CARGODIST else "routes", "vehicles")),
            "towncargo": lambda: custom_variable("towncargo", "Towns by",
                                                 [("Passengers", "Passengers"), ("Mail", "Mail")], False),
            "vehby": lambda: custom_variable("vehby", "Vehicles by", [
                ("Profit last year", "profit"), ("Reliability", "reliability"), ("Life left", "age")], False),
            # Changes with every savegame, so that the browser fetches the new picture of the map.
            "mapversion": lambda: {
                **query_variable("mapversion", "Map version", MAP_VERSION, multi=False), "hide": 2},
        }
        variables = [
            {"name": "datasource", "label": L("Data source"), "type": "datasource", "query": "influxdb",
             "current": {}, "hide": 0, "includeAll": False, "multi": False, "options": [], "refresh": 1},
            # Sorted without regard to case: a dashboard opens on the first game,
            # and "default" then comes before a game with a capital letter.
            {**query_variable("game", "Game", GAMES, multi=False), "sort": 5} if ONE_GAME is None else
            # A set for one game: every query still reads ${game}, which is always this one.
            {"name": "game", "label": L("Game"), "type": "constant", "query": ONE_GAME, "hide": 2,
             "skipUrlSync": True, "current": {"selected": True, "text": ONE_GAME, "value": ONE_GAME},
             "options": [{"selected": True, "text": ONE_GAME, "value": ONE_GAME}]},
        ]
        if not SINGLE and "nocompany" not in self.variables:
            variables.append(query_variable(
                "company", "Company", tags % ("company_name", ', predicate: (r) => r.game == "${game}"')))
        variables += [known[name]() for name in self.variables if name != "nocompany"]

        suffix = variant_suffix()
        tag = ("openttd" + ("-single-company" if SINGLE else "") + ("" if LANG == "en" else f"-{LANG}")
               + ("-cargodist" if CARGODIST else ""))
        if ONE_GAME is not None:
            tag = "openttd-game-" + game_slug()   # the menu of dashboards lists this set alone
        return {
            "uid": self.name + suffix, "title": L(self.title), "tags": [tag],
            "description": L(self.description),
            "schemaVersion": 39, "version": 1, "editable": True, "graphTooltip": 1,
            "refresh": self.refresh, "time": {"from": self.time_from, "to": "now"}, "timezone": "browser",
            "timepicker": {"refresh_intervals": ["15s", "30s", "1m", "5m", "15m"]},
            "annotations": {"list": []},
            # The other dashboards of the same set, top right: a menu, as a
            # row of this many would push the panels off the screen.
            "links": [{"type": "dashboards", "title": L("Dashboards"), "tags": [tag], "asDropdown": True,
                       "includeVars": True, "keepTime": True, "targetBlank": False, "icon": "external link"}],
            "templating": {"list": variables},
            "panels": self.panels,
        }


# =============================================================================
# Shared admin port queries
# =============================================================================

def econ_series(field, label, fn="sum"):
    return source(ECON, [field]) + WINDOW + by_company(label, fn)


def econ_total(field):
    return source(ECON, [field]) + "  |> last()\n  |> group()\n  |> sum()\n"


def fleet_total(field):
    return (source(FLEET, [field]) + WINDOW
            + '  |> group(columns: ["_time"])\n  |> sum()\n  |> group()\n  |> sort(columns: ["_time"])\n')


def game_series(field):
    return source(GAME, [field], company=False) + WINDOW + '  |> keep(columns: ["_time", "_value"])\n'


def game_date():
    """The in-game date as text, written the way the language does."""
    if LANG == "cs":
        months, text = "", 'string(v: r.game_day) + ". " + string(v: r.game_month) + ". " + string(v: r.game_year)'
    else:
        months = 'months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]\n\n'
        text = 'string(v: r.game_day) + " " + months[r.game_month - 1] + " " + string(v: r.game_year)'
    return (months + RANGE
            + '  |> filter(fn: (r) => r._measurement == "openttd_game" and r.game == "${game}"'
              ' and (r._field == "game_year" or r._field == "game_month" or r._field == "game_day"))\n'
              "  |> last()\n"
              '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
              f"  |> map(fn: (r) => ({{_time: r._time, date: {text}}}))\n")


GAME_SPEED = (
    RANGE
    + '  |> filter(fn: (r) => r._measurement == "openttd_game" and r.game == "${game}" and r._field == "game_date")\n'
      '  |> derivative(unit: 1m, nonNegative: true)\n  |> tail(n: 2)\n  |> mean()\n  |> keep(columns: ["_value"])\n'
)
PAUSED = [{"type": "value", "options": {"0": {"text": "Paused", "index": 0}}}]
SPEED_HELP = ("In-game days per real minute over the last two polls. Normal speed is about 27; "
              "0 means the game is paused (a dedicated server pauses while nobody is connected).")
DATA_AGE = (source(GAME, ["game_date"], company=False) + "  |> last()\n"
            "  |> map(fn: (r) => ({_time: r._time, _value: float(v: uint(v: now()) - uint(v: r._time)) / 1000000000.0}))\n")
DATA_AGE_STEPS = [{"color": OK, "value": None}, {"color": AMBER, "value": 60}, {"color": RED, "value": 180}]


# =============================================================================
# Overview: the server and its companies right now (admin port only)
# =============================================================================

def overview():
    d = Dashboard("openttd-overview", "OpenTTD Overview",
                  "Single-screen overview of an OpenTTD server, sized for a 1920x1080 display.",
                  refresh="15s", time_from="now-3h")
    several = t(", summed over the selected companies", "")

    d.stat("Game date", 0, game_date(), "Current in-game date.", text_field="date", time_from="3m", color=BLUE)
    d.stat("Game speed", 3, GAME_SPEED, SPEED_HELP, unit="suffix: d/min", decimals=0, time_from="3m",
           mappings=PAUSED, color=BLUE)
    d.stat("Players online", 6, game_series("clients"), "Connected clients, including spectators.",
           sparkline=True, color=BLUE)
    if SINGLE:
        d.stat("Company value", 9, econ_series("value_last_quarter", "Company value"),
               "Company value at the end of the last finished quarter.", unit=MONEY, sparkline=True, color=BLUE)
    else:
        d.stat("Companies", 9, game_series("companies"), "Companies in the game.", sparkline=True, color=BLUE)
    d.stat("Vehicles", 12, fleet_total("total_vehicles"), "All vehicles" + t(" of the selected companies.", "."),
           sparkline=True, color=BLUE)
    d.stat("Stations", 15, fleet_total("total_stations"), "All stations" + t(" of the selected companies.", "."),
           sparkline=True, color=BLUE)
    d.stat("Cargo last quarter", 18,
           source(ECON, ["cargo_last_quarter"]) + WINDOW
           + '  |> group(columns: ["_time"])\n  |> sum()\n  |> group()\n  |> sort(columns: ["_time"])\n',
           f"Cargo units delivered in the last finished quarter{several}. "
           "The admin port caps a company at 65,535.", unit="short", sparkline=True, color=BLUE)
    d.stat("Data age", 21, DATA_AGE,
           "Time since the bridge last wrote a point. It polls every 15 s by default; "
           "a growing value means the bridge or the game server is down.",
           unit="s", decimals=0, time_from="6h", no_value="> 6 h", thresholds=DATA_AGE_STEPS)

    def chart(title, x, y, w, h, field, description, **options):
        d.company_series(title, x, y, w, h, econ_series(field, title), description, title, **options)

    chart("Bank balance", 0, 3, 8, 7, "balance", "Money in the bank.", unit=MONEY, smooth=True)
    chart("Company value", 8, 3, 8, 7, "value_last_quarter",
          "Company value at the end of the last finished quarter.", unit=MONEY, points=False)
    chart("Profit this year", 16, 3, 8, 7, "income",
          "Income minus expenses since 1 January of the current game year; resets every year.",
          unit=MONEY, smooth=True)
    chart("Loan", 0, 10, 6, 6, "loan", "Current loan.", unit=MONEY, points=False, minimum=0)
    chart("Cargo delivered per quarter", 6, 10, 6, 6, "cargo_last_quarter",
          "Cargo units delivered in the last finished quarter (capped at 65,535 by the admin port).",
          points=False, minimum=0)
    d.company_series("Performance rating", 12, 10, 6, 6,
                     econ_series("performance_last_quarter", "Performance rating", "mean"),
                     "Performance rating of the last finished quarter, 0 to 1000.", "Performance rating",
                     unit="none", points=False, minimum=0, maximum=1000)
    title = t("Vehicles per company", "Vehicles")
    d.company_series(title, 18, 10, 6, 6, source(FLEET, ["total_vehicles"]) + WINDOW + by_company(title),
                     "Total number of vehicles.", title, unit="none", smooth=True, minimum=0)

    if SINGLE:
        d.timeseries("Players online", 0, 16, 6, 6,
                     source(GAME, ["clients"], company=False) + WINDOW + named("Players online"),
                     "Connected clients, including spectators.", unit="none", points=False, minimum=0,
                     decimals=0, colors={"Players online": BLUE}, legend=False)
        d.timeseries("Cargo this quarter", 6, 16, 6, 6,
                     source(ECON, ["cargo_this_quarter"]) + WINDOW + by_company("Cargo this quarter"),
                     "Cargo units delivered so far in the running quarter; it starts again at zero every "
                     "three game months.", smooth=True, minimum=0, colors={"Cargo this quarter": BLUE},
                     legend=False)
    else:
        columns = [
            ("company_name", "Company", None, None), ("players_online", "Online", "none", width(76)),
            ("balance", "Balance", MONEY, None), ("loan", "Loan", MONEY, None),
            ("income", "Profit (year)", MONEY, None), ("value_last_quarter", "Value", MONEY, None),
            ("performance_last_quarter", "Rating", "none",
             [{"id": "min", "value": 0}, {"id": "max", "value": 1000}, {"id": "custom.width", "value": 130},
              {"id": "color", "value": {"mode": "fixed", "fixedColor": BLUE}},
              {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic", "valueDisplayMode": "text"}}]),
            ("cargo_last_quarter", "Cargo (qtr)", "short", None),
            ("total_vehicles", "Vehicles", "none", width(76)), ("total_stations", "Stations", "none", width(76)),
        ]
        measurements = " or ".join(f'r._measurement == "{m}"' for m in (ECON, FLEET, "openttd_company_players"))
        fields = " or ".join(f'r._field == "{c}"' for c, _, _, _ in columns[1:])
        d.table("Companies now", 0, 16, 12, 6,
                RANGE + f'  |> filter(fn: (r) => ({measurements}) and r.game == "${{game}}" and ({fields})'
                        f"{company_filter()})\n"
                + in_currency([c for c, _, _, _ in columns[1:]], MONEY_FIELDS[ECON])
                + "  |> last()\n  |> group()\n"
                '  |> pivot(rowKey: ["company_name"], columnKey: ["_field"], valueColumn: "_value")\n'
                '  |> sort(columns: ["value_last_quarter"], desc: true)\n',
                "Latest values per company, sorted by company value. Shows the last 3 minutes regardless "
                "of the time range.", columns, timeFrom="3m", hideTimeOverride=True)

    def by_type(title, x, pairs, description):
        colors = dict(zip((label for _, label in pairs), (BLUE, ORANGE, GREEN, VIOLET, YELLOW, PINK)))
        names = flux_dict({field: L(label) for field, label in pairs})
        d.timeseries(title, x, 16, 6, 6,
                     f'import "dict"\n\nnames = {names}\n\n'
                     + source(FLEET, [field for field, _ in pairs]) + WINDOW
                     + '  |> group(columns: ["_time", "_field"])\n  |> sum()\n  |> group()\n'
                       "  |> map(fn: (r) => ({_time: r._time, kind: dict.get(dict: names, key: r._field, default: r._field), _value: r._value}))\n"
                     + wide("kind"),
                     description, unit="none", stacked=True, smooth=True, minimum=0, colors=colors)

    by_type("Vehicles by type", 12,
            [("trains", "Trains"), ("lorries", "Lorries"), ("buses", "Buses"), ("trams", "Trams"),
             ("planes", "Aircraft"), ("ships", "Ships")],
            "Vehicles" + t(" of the selected companies", "") + ", stacked by type. The game counts a tram "
            "as a bus or a lorry; which are trams comes from the newest savegame.")
    by_type("Stations by type", 18,
            [("train_stations", "Train stations"), ("lorry_stations", "Lorry stations"),
             ("bus_stops", "Bus stops"), ("tram_stops", "Tram stops"), ("airports", "Airports"),
             ("harbours", "Harbours")],
            "Stations" + t(" of the selected companies", "") + ", stacked by facility. A station with "
            "several facilities counts once for each. A stop on tram track alone is a tram stop.")
    return d


# =============================================================================
# Lines: which lines lose money
# =============================================================================

def lines():
    d = Dashboard(
        "openttd-lines", "OpenTTD Lines",
        "Which lines make money and which lose it. A line is a vehicle group, or for ungrouped vehicles the "
        "route they share. Needs the savegame reader (OTTD_SAVE_DIR).", ["type", "line"])
    chosen = TYPE + ' and r.line =~ /(?i)${line:regex}/'
    profit = latest(LINE, ["profit_last_year"], chosen)

    d.stat("Lines", 0, latest(LINE, ["vehicles"], chosen) + "  |> count()\n",
           "Lines with at least one vehicle.", no_value="0")
    d.stat("Losing lines", 3, profit + "  |> filter(fn: (r) => r._value < 0)\n  |> count()\n",
           "Lines whose vehicles together lost money in the last finished game year.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("Lost on them", 6, profit + "  |> filter(fn: (r) => r._value < 0)\n  |> sum()\n",
           "Sum of last year's losses over the losing lines.", unit=MONEY, no_value=NO_MONEY,
           thresholds=[{"color": RED, "value": None}, {"color": OK, "value": 0}])
    d.stat("Profit last year", 9, profit + "  |> sum()\n",
           "Vehicle profit of all lines in the last finished game year (income minus running costs; "
           "purchases, construction and loan interest are not part of it).", unit=MONEY, thresholds=SIGN_STEPS)
    d.stat("Losing vehicles", 12,
           latest(VEH, ["profit_last_year"], chosen) + "  |> filter(fn: (r) => r._value < 0)\n  |> count()\n",
           "Vehicles that lost money in the last finished game year.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Worst line", 15,
           profit + '  |> sort(columns: ["_value"])\n  |> limit(n: 1)\n  |> keep(columns: ["line"])\n',
           "The line with the lowest profit last year.", text_field="line")
    d.stat("Best line", 18,
           profit + '  |> sort(columns: ["_value"], desc: true)\n  |> limit(n: 1)\n  |> keep(columns: ["line"])\n',
           "The line with the highest profit last year.", text_field="line")
    d.snapshot_age()

    d.bars("Lowest profit last year", 0, 3, 9, 10,
           profit + '  |> sort(columns: ["_value"])\n  |> limit(n: 12)\n'
           f'  |> map(fn: (r) => ({{line: r.line, {quoted("Profit last year")}: r._value}}))\n',
           "The 12 lines that earned the least in the last finished game year. Red bars lost money.",
           "line", unit=MONEY, thresholds=PROFIT_BAR_STEPS)
    d.table(
        "Lines", 9, 3, 15, 10,
        pivoted(LINE, ["vehicles", "profit_last_year", "profit_this_year", "value", "vehicles_losing",
                       "worst_vehicle_profit", "capacity", "stations"],
                ["company_name", "vehicle_type", "line", "cargo"], chosen)
        + "  |> map(fn: (r) => ({r with\n"
          "      vehicle_type: transport(v: r.vehicle_type),\n"
          "      per_vehicle: r.profit_last_year / r.vehicles,\n"
          "      roi: if r.value > 0 then float(v: r.profit_last_year) / float(v: r.value) else 0.0,\n"
          "  }))\n"
          '  |> sort(columns: ["profit_last_year"])\n',
        "All lines, worst first. Return is last year's profit divided by what the vehicles are worth now. "
        "\"This year\" restarts every 1 January, so early in a year it says little.",
        [("line", "Line", None, link("openttd-line", "oneline")), ("vehicle_type", "Type", None, width(110)),
         ("cargo", "Cargo", None, width(100)), ("vehicles", "Veh.", "none", width(60)),
         ("profit_last_year", "Profit last year", MONEY, COLOR_TEXT),
         ("profit_this_year", "This year", MONEY, COLOR_TEXT), ("per_vehicle", "Per vehicle", MONEY, COLOR_TEXT),
         ("roi", "Return", "percentunit", COLOR_TEXT + width(80)),
         ("vehicles_losing", "Losing veh.", "none", width(95)),
         ("worst_vehicle_profit", "Worst vehicle", MONEY, COLOR_TEXT),
         ("value", "Fleet value", MONEY, None), ("company_name", "Company", None, None)])

    d.timeseries(
        "Yearly profit of the six worst lines", 0, 13, 9, 9,
        SNAPSHOT
        + "worst = " + source(LINE, ["profit_last_year"], chosen).replace("\n", "\n  ", 2).rstrip()
        + "\n    |> filter(fn: (r) => r._time == snapshot)\n    |> group()\n"
          '    |> sort(columns: ["_value"])\n    |> limit(n: 6)\n'
          '    |> findColumn(fn: (key) => true, column: "line")\n\n'
        + source(LINE, ["profit_last_year"], chosen)
        + "  |> filter(fn: (r) => contains(value: r.line, set: worst))\n" + WINDOW
        + '  |> group(columns: ["_time", "line"])\n  |> sum()\n' + wide("line"),
        "Profit of the last finished year at each snapshot, for the six lines that are worst now. "
        "A line that stays below zero is a real loss maker, one dip is usually a bad year.", unit=MONEY)
    d.table(
        "Vehicles", 9, 13, 15, 9,
        pivoted(VEH, ["profit_last_year", "profit_this_year", "age_days", "reliability", "value", "capacity"],
                ["company_name", "vehicle_type", "vehicle", "line", "route", "cargo"], chosen)
        + "  |> map(fn: (r) => ({r with age: float(v: r.age_days) / 365.25}))\n"
          '  |> sort(columns: ["profit_last_year"])\n',
        "Every vehicle, worst first. A vehicle younger than two years is not judged by the game yet.",
        [("vehicle", "Vehicle", None, link("openttd-fleet", "vehicle")),
         ("line", "Line", None, link("openttd-line", "oneline")), ("route", "Route", None, None),
         ("cargo", "Cargo", None, width(100)), ("profit_last_year", "Profit last year", MONEY, COLOR_TEXT),
         ("profit_this_year", "This year", MONEY, COLOR_TEXT),
         ("age", "Age (years)", "none", width(95) + [{"id": "decimals", "value": 1}]),
         ("reliability", "Reliability", "percent", width(90)), ("capacity", "Capacity", "none", width(80)),
         ("value", "Value", MONEY, None)])
    return d


# =============================================================================
# Stations: where cargo piles up
# =============================================================================

def stations():
    d = Dashboard(
        "openttd-stations", "OpenTTD Stations",
        "Where passengers and cargo pile up and which stations are served badly. The filters apply to every "
        "panel: the cargo, what the station consists of (choose Airport to see only stations with an airport) "
        "and a part of the name of the station or of its town. Needs the savegame reader (OTTD_SAVE_DIR).",
        ["cargo", "stype", "station"])
    chosen = (STATION_TYPE + ' and (r.station =~ /(?i)${station:regex}/'
              ' or (if exists r.town then r.town else "") =~ /(?i)${station:regex}/)')

    def now(fields, extra=""):
        return latest(STATION_CARGO, fields, extra + CARGO, where=chosen)

    def history():
        return source(STATION_CARGO, ["waiting"], CARGO, where=chosen)

    waiting, rating = now(["waiting"]), now(["rating"])
    per_station = '  |> group(columns: ["company_name", "station"])\n  |> sum()\n  |> group()\n'
    place = 'place: r.station + " · " + r.cargo'

    d.stat("Stations", 0, waiting + '  |> group(columns: ["company_name", "station"])\n  |> count()\n  |> group()\n  |> count()\n',
           "Stations of the selected type that handle the selected cargo.", no_value="0")
    d.stat("Waiting now", 3, waiting + "  |> sum()\n",
           "Units of the selected cargo waiting at the selected stations.", unit="short", no_value="0")
    if CARGODIST:
        d.stat("Without a route", 6, now(["unrouted"]) + "  |> sum()\n",
               "Units of the selected cargo that wait for any station: the game has planned no way for "
               "them, and the next vehicle of any line takes them.", unit="short", no_value="0")
    else:
        d.stat("Passengers waiting", 6, now(["waiting"], ' and r.cargo == "Passengers"') + "  |> sum()\n",
               "Passengers waiting at the selected stations. Zero when the Cargo filter excludes passengers.",
               unit="short", no_value="0")
    d.stat("Fullest station", 9,
           waiting + per_station + '  |> sort(columns: ["_value"], desc: true)\n  |> limit(n: 1)\n'
           '  |> keep(columns: ["station"])\n',
           "The selected station with the most of the selected cargo waiting.", text_field="station")
    d.stat("Average rating", 12, rating + "  |> mean()\n",
           "Mean rating over the selected stations for the selected cargo. The share of produced cargo a "
           "station receives grows with its rating.", unit="percent", decimals=0, thresholds=RATING_STEPS)
    d.stat("Poor ratings", 15, rating + "  |> filter(fn: (r) => r._value < 38)\n  |> count()\n",
           "Station cargoes rated below 38 %, which the game calls poor or worse.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Worst served", 18,
           rating + '  |> sort(columns: ["_value"])\n  |> limit(n: 1)\n'
           f'  |> map(fn: (r) => ({{{place}}}))\n',
           "The station cargo with the lowest rating.", text_field="place")
    d.snapshot_age()

    d.bars("Most cargo waiting", 0, 3, 9, 10,
           waiting + '  |> sort(columns: ["_value"], desc: true)\n  |> limit(n: 12)\n'
           + f'  |> map(fn: (r) => ({{{place}, {quoted("Waiting")}: r._value}}))\n',
           "The 12 largest piles. A pile that keeps growing needs more or bigger vehicles.",
           "place", unit="short", minimum=0)
    # With cargo distribution the table also says what of the pile changes
    # vehicles here and what the game has planned no way for.
    routes = [("transfer", "Transfer", "short", width(85)), ("unrouted", "No route", "short", width(90))]
    tight = CARGODIST and not SINGLE
    d.table(
        "Stations and cargo", 9, 3, 15, 10,
        pivoted(STATION_CARGO, ["waiting", "rating", "days_since_pickup"] + [c[0] for c in routes] * CARGODIST,
                ["company_name", "station", "facilities", "town", "cargo"], CARGO, where=chosen)
        + "  |> map(fn: (r) => ({r with facilities: facilityNames(v: r.facilities)}))\n"
          '  |> sort(columns: ["waiting"], desc: true)\n',
        "Every cargo a station handles: how much waits, how the station is rated for it and how long ago a "
        "vehicle last loaded it. Type lists what the station consists of."
        + (" Of what waits, Transfer came from another station and changes vehicles here, and No route "
           "waits for any station: the game has planned no way for it." if CARGODIST else ""),
        [("station", "Station", None, link("openttd-station", "onestation")),
         ("facilities", "Type", None, width(150 if tight else 190)),
         ("town", "Town", None, width(105 if tight else 120)), ("cargo", "Cargo", None, width(100 if tight else 110)),
         ("waiting", "Waiting", "short", width(85))] + routes * CARGODIST
        + [("rating", "Rating", "percent", gauge(RATING_STEPS) + (width(130) if tight else [])),
         ("days_since_pickup", "Days since pickup", "none", width(150 if CARGODIST else 140) + color_text(
             [{"color": "text", "value": None}, {"color": AMBER, "value": 30}, {"color": RED, "value": 90}])),
         ("company_name", "Company", None, width(120) if tight else None)])

    d.timeseries(
        "Waiting at the six fullest stations", 0, 13, 9, 9,
        SNAPSHOT
        + "fullest = " + history().replace("\n", "\n  ").rstrip()
        + "\n    |> filter(fn: (r) => r._time == snapshot)\n"
          '    |> group(columns: ["station"])\n    |> sum()\n    |> group()\n'
          '    |> sort(columns: ["_value"], desc: true)\n    |> limit(n: 6)\n'
          '    |> findColumn(fn: (key) => true, column: "station")\n\n'
        + history()
        + "  |> filter(fn: (r) => contains(value: r.station, set: fullest))\n" + WINDOW
        + '  |> group(columns: ["_time", "station"])\n  |> sum()\n' + wide("station"),
        "The selected cargo waiting at each snapshot, for the six selected stations that are fullest now.",
        unit="short", minimum=0)
    d.bars("Lowest ratings", 9, 13, 7, 9,
           rating + '  |> sort(columns: ["_value"])\n  |> limit(n: 12)\n'
           + f'  |> map(fn: (r) => ({{{place}, {quoted("Rating")}: r._value}}))\n',
           "The 12 worst rated station cargoes. Ratings fall when vehicles come rarely, load slowly or are old.",
           "place", unit="percent", thresholds=RATING_STEPS, minimum=0, maximum=100)
    d.timeseries(
        "Waiting by cargo", 16, 13, 8, 9,
        history() + WINDOW + '  |> group(columns: ["_time", "cargo"])\n  |> sum()\n' + wide("cargo"),
        "Cargo waiting at the selected stations at each snapshot, stacked by cargo type.",
        unit="short", stacked=True, minimum=0)
    return d


# =============================================================================
# Finances: where the money comes from and goes
# =============================================================================

def finances():
    d = Dashboard(
        "openttd-finances", "OpenTTD Finances",
        t("The yearly finance window of the selected companies", "The yearly finance window")
        + ": revenue and running costs per transport type, and what the rest was spent on. "
          "Needs the savegame reader (OTTD_SAVE_DIR).")
    revenue = " and r.category =~ /_revenue$/"
    running = " and r.category =~ /_running$/"
    operating = " and r.category =~ /_revenue$|_running$|^property$/"
    not_revenue = " and r.category !~ /_revenue$/"
    negate = "  |> map(fn: (r) => ({_value: -r._value}))\n"
    cost_names = 'import "dict"\n\nnames = ' + flux_dict({key: L(name) for key, name in (
        ("construction", "Construction"), ("new_vehicles", "New vehicles"), ("train_running", "Running trains"),
        ("road_running", "Running road vehicles"), ("aircraft_running", "Running aircraft"),
        ("ship_running", "Running ships"), ("property", "Property upkeep"),
        ("loan_interest", "Loan interest"), ("other", "Other"))}) + "\n\n"
    transport_of = 'transport(v: strings.split(v: r.category, t: "_")[0])'

    d.stat("Revenue", 0, latest(EXP, ["last_year"], revenue) + "  |> sum()\n" + negate,
           "Income from delivered cargo in the last finished game year.", unit=MONEY)
    d.stat("Running costs", 3, latest(EXP, ["last_year"], running) + "  |> sum()\n",
           "Vehicle running costs in the last finished game year.", unit=MONEY)
    d.stat("Property upkeep", 6, latest(EXP, ["last_year"], ' and r.category == "property"') + "  |> sum()\n",
           "Station and infrastructure maintenance in the last finished game year.", unit=MONEY)
    d.stat("Operating profit", 9, latest(EXP, ["last_year"], operating) + "  |> sum()\n" + negate,
           "Revenue minus running costs and property upkeep, last finished game year.", unit=MONEY,
           thresholds=SIGN_STEPS)
    d.stat(
        "Operating margin", 12,
        latest(EXP, ["last_year"], operating)
        + "  |> reduce(\n"
          "      identity: {revenue: 0, costs: 0},\n"
          "      fn: (r, accumulator) => ({\n"
          "          revenue: if r.category =~ /_revenue$/ then accumulator.revenue - r._value else accumulator.revenue,\n"
          "          costs: if r.category =~ /_revenue$/ then accumulator.costs else accumulator.costs + r._value,\n"
          "      }),\n"
          "  )\n"
          "  |> map(fn: (r) => ({_value: if r.revenue > 0 then float(v: r.revenue - r.costs) / float(v: r.revenue) else 0.0}))\n",
        "Operating profit as a share of revenue.", unit="percentunit", decimals=0,
        thresholds=[{"color": RED, "value": None}, {"color": AMBER, "value": 0}, {"color": "text", "value": 0.2}])
    d.stat("Invested", 15,
           latest(EXP, ["last_year"], ' and (r.category == "construction" or r.category == "new_vehicles")')
           + "  |> sum()\n",
           "Construction and new vehicles bought in the last finished game year.", unit=MONEY)
    d.stat("Loan interest", 18, latest(EXP, ["last_year"], ' and r.category == "loan_interest"') + "  |> sum()\n",
           "Interest paid in the last finished game year.", unit=MONEY)
    d.snapshot_age()

    d.bars("Revenue and running costs last year", 0, 3, 8, 10,
           latest(EXP, ["last_year"], " and r.category =~ /_(revenue|running)$/")
           + "  |> map(fn: (r) => ({\n"
             f"      transport: {transport_of},\n"
             f'      kind: if r.category =~ /_revenue$/ then {quoted("Revenue")} else {quoted("Running costs")},\n'
             "      _value: if r.category =~ /_revenue$/ then -r._value else r._value,\n"
             "  }))\n"
             '  |> group(columns: ["transport", "kind"])\n  |> sum()\n  |> group()\n'
             '  |> pivot(rowKey: ["transport"], columnKey: ["kind"], valueColumn: "_value")\n',
           "What each transport type earned and what its vehicles cost to run in the last finished game year. "
           "A type whose costs reach its revenue does not pay for itself.",
           "transport", unit=MONEY, horizontal=False, legend=True,
           colors={"Revenue": BLUE, "Running costs": ORANGE}, minimum=0)
    d.bars("Spending last year", 8, 3, 8, 10,
           latest(EXP, ["last_year"], not_revenue, cost_names)
           + '  |> group(columns: ["category"])\n  |> sum()\n  |> group()\n'
             "  |> filter(fn: (r) => r._value != 0)\n"
             '  |> sort(columns: ["_value"], desc: true)\n'
             "  |> map(fn: (r) => ({category: dict.get(dict: names, key: r.category, default: r.category), "
             f"{quoted('Spent')}: r._value}}))\n",
           "Where the money went in the last finished game year, largest first.",
           "category", unit=MONEY)
    d.bars("Cargo delivered last quarter", 16, 3, 8, 10,
           latest(COMPANY_CARGO, ["delivered_last_quarter"])
           + '  |> group(columns: ["cargo"])\n  |> sum()\n  |> group()\n'
             '  |> sort(columns: ["_value"], desc: true)\n'
             f'  |> map(fn: (r) => ({{cargo: r.cargo, {quoted("Delivered")}: r._value}}))\n',
           "Units of each cargo delivered in the last finished quarter.", "cargo", unit="short", minimum=0)

    def per_transport(extra):
        return (source(EXP, ["last_year"], extra) + WINDOW
                + f"  |> map(fn: (r) => ({{_time: r._time, transport: {transport_of}, _value: -r._value}}))\n"
                  '  |> group(columns: ["_time", "transport"])\n  |> sum()\n' + wide("transport"))

    d.timeseries("Revenue per year by transport type", 0, 13, 8, 9, per_transport(revenue),
                 "Revenue of the last finished game year at each snapshot, stacked by transport type.",
                 unit=MONEY, stacked=True, colors=TYPE_COLORS, minimum=0)
    d.timeseries("Profit per year by transport type", 8, 13, 8, 9,
                 per_transport(" and r.category =~ /_(revenue|running)$/"),
                 "Revenue minus running costs of the last finished game year, per transport type. Below zero "
                 "the type costs more to run than it earns.", unit=MONEY, colors=TYPE_COLORS)
    d.timeseries(
        "Spending per year", 16, 13, 8, 9,
        cost_names + source(EXP, ["last_year"], not_revenue) + WINDOW
        + '  |> map(fn: (r) => ({_time: r._time, category: dict.get(dict: names, key: r.category, default: r.category), _value: r._value}))\n'
          '  |> group(columns: ["_time", "category"])\n  |> sum()\n' + wide("category"),
        "Spending of the last finished game year at each snapshot, stacked by category.",
        unit=MONEY, stacked=True)
    return d


# =============================================================================
# Fleet: age, reliability and use of the vehicles
# =============================================================================

def fleet():
    d = Dashboard(
        "openttd-fleet", "OpenTTD Fleet",
        "Age, reliability and use of every vehicle: what needs replacing and what runs empty. "
        "Needs the savegame reader (OTTD_SAVE_DIR).", ["type", "vcargo", "vehicle"])
    keys = ["company_name", "vehicle_type", "vehicle", "line", "cargo"]
    chosen = (TYPE + VCARGO
              + ' and (r.vehicle =~ /(?i)${vehicle:regex}/ or r.line =~ /(?i)${vehicle:regex}/)')

    d.stat("Vehicles", 0, latest(VEH, ["value"], chosen) + "  |> count()\n", "Vehicles in the snapshot.", no_value="0")
    d.stat("Average age", 3,
           latest(VEH, ["age_days"], chosen) + "  |> mean()\n  |> map(fn: (r) => ({_value: r._value / 365.25}))\n",
           "Mean vehicle age.", unit="suffix: yr", decimals=1)
    d.stat("Past their lifespan", 6,
           pivoted(VEH, ["age_days", "max_age_days"], keys, chosen)
           + '  |> filter(fn: (r) => r.age_days >= r.max_age_days)\n  |> count(column: "age_days")\n',
           "Vehicles older than their design life. Their reliability keeps falling until they are replaced.",
           no_value="0", thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Average reliability", 9, latest(VEH, ["reliability"], chosen) + "  |> mean()\n",
           "Mean reliability at the moment of the snapshot. It drops between services.", unit="percent",
           decimals=0,
           thresholds=[{"color": RED, "value": None}, {"color": AMBER, "value": 50}, {"color": "text", "value": 70}])
    d.stat("Stopped", 12, latest(VEH, ["stopped"], chosen) + "  |> filter(fn: (r) => r._value > 0)\n  |> count()\n",
           "Vehicles stopped by the player, in a depot or on the line.", no_value="0",
           thresholds=[{"color": "text", "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Crashed", 15, latest(VEH, ["crashed"], chosen) + "  |> filter(fn: (r) => r._value > 0)\n  |> count()\n",
           "Wrecks still on the map.", no_value="0",
           thresholds=[{"color": "text", "value": None}, {"color": RED, "value": 1}])
    d.stat("Load now", 18,
           latest(VEH, ["load", "capacity"], chosen)
           + '  |> group(columns: ["_field"])\n  |> sum()\n  |> group()\n' + ONE_ROW
           + "  |> map(fn: (r) => ({_value: if r.capacity > 0 then float(v: r.load) / float(v: r.capacity) else 0.0}))\n",
           "Share of the total capacity that was loaded at the moment of the snapshot.",
           unit="percentunit", decimals=0)
    d.snapshot_age()

    d.bars("Least life left", 0, 3, 9, 10,
           pivoted(VEH, ["age_days", "max_age_days"], keys, chosen)
           + "  |> map(fn: (r) => ({vehicle: r.vehicle, left: float(v: r.max_age_days - r.age_days) / 365.25}))\n"
             '  |> sort(columns: ["left"])\n  |> limit(n: 12)\n'
             f'  |> map(fn: (r) => ({{vehicle: r.vehicle, {quoted("Years left")}: r.left}}))\n',
           "The 12 vehicles closest to the end of their design life. Below zero they are overdue for "
           "replacement.", "vehicle", unit="none", decimals=1,
           thresholds=[{"color": RED, "value": None}, {"color": AMBER, "value": 0}, {"color": BLUE, "value": 2}])
    d.table(
        "Vehicles", 9, 3, 15, 10,
        pivoted(VEH, ["age_days", "max_age_days", "reliability", "breakdowns", "load", "capacity", "value",
                      "stopped", "crashed", "profit_last_year"], keys, chosen)
        + "  |> map(fn: (r) => ({r with\n"
          "      age: float(v: r.age_days) / 365.25,\n"
          "      left: float(v: r.max_age_days - r.age_days) / 365.25,\n"
          "      loaded: if r.capacity > 0 then float(v: r.load) / float(v: r.capacity) else 0.0,\n"
          f"      state: if r.crashed > 0 then {quoted('Crashed')} else if r.stopped > 0 then {quoted('Stopped')}"
          f" else {quoted('Running')},\n"
          "  }))\n"
          '  |> sort(columns: ["left"])\n',
        "Every vehicle, the one closest to replacement first. Load is the share of capacity in use at the "
        "moment of the snapshot.",
        [("vehicle", "Vehicle", None, None), ("line", "Line", None, None), ("cargo", "Cargo", None, width(100)),
         ("age", "Age (years)", "none", width(95) + [{"id": "decimals", "value": 1}]),
         ("left", "Years left", "none", width(90) + [{"id": "decimals", "value": 1}] + color_text(
             [{"color": RED, "value": None}, {"color": AMBER, "value": 0}, {"color": "text", "value": 2}])),
         ("reliability", "Reliability", "percent",
          gauge([{"color": RED, "value": None}, {"color": AMBER, "value": 50}, {"color": OK, "value": 70}])),
         ("breakdowns", "Breakdowns", "none", width(100)), ("loaded", "Load", "percentunit", width(70)),
         ("profit_last_year", "Profit last year", MONEY, COLOR_TEXT), ("value", "Value", MONEY, None),
         ("state", "State", None, width(85))])

    def by_type(title, x, field, fn, description, **options):
        d.timeseries(
            title, x, 13, 8, 9,
            source(VEH, [field], chosen) + WINDOW
            + f'  |> group(columns: ["_time", "vehicle_type"])\n  |> {fn}()\n  |> group()\n'
              "  |> map(fn: (r) => ({_time: r._time, transport: transport(v: r.vehicle_type), _value: r._value}))\n"
            + wide("transport"),
            description, colors=TYPE_COLORS, minimum=0, **options)

    by_type("Average reliability by type", 0, "reliability", "mean",
            "Mean reliability of each vehicle type at every snapshot. A falling trend means the fleet is "
            "ageing or serviced too rarely.", unit="percent", maximum=100, decimals=0)
    by_type("Fleet value by type", 8, "value", "sum",
            "What the vehicles are worth at every snapshot, stacked by type. Value falls as vehicles age and "
            "rises with purchases.", unit=MONEY, stacked=True)
    by_type("Vehicles by type", 16, "value", "count",
            "Number of vehicles at every snapshot, stacked by type.", unit="none", stacked=True)
    return d


# =============================================================================
# Opportunities: towns and industries nobody serves yet
# =============================================================================

def opportunities():
    d = Dashboard(
        "openttd-opportunities", "OpenTTD Opportunities",
        "Where to build next: towns and industries that produce a lot and have little or none of it carried "
        "away. Counts cover the last twelve game months. Needs the savegame reader (OTTD_SAVE_DIR).",
        ["nocompany", "icargo", "itype", "town"])
    year = ["produced_year", "transported_year"]
    named_like = ' and r.town =~ /(?i)${town:regex}/'
    towns = pivoted(TOWN, year, ["town", "town_id"], ' and r.cargo == "Passengers"' + named_like, company=False)
    # An industry is called after its town, so the name filter finds it too.
    industries = pivoted(IND, year, ["industry", "industry_id", "industry_type", "cargo"],
                         ICARGO + ITYPE + ' and r.industry =~ /(?i)${town:regex}/', company=False)
    served_of = ("  |> reduce(\n      identity: {served: 0, total: 0},\n"
                 "      fn: (r, accumulator) => ({\n"
                 "          served: if r.transported_year > 0 then accumulator.served + 1 else accumulator.served,\n"
                 "          total: accumulator.total + 1,\n      }),\n  )\n"
                 f"  |> map(fn: (r) => ({{text: string(v: r.served) + {quoted(' of ')} + string(v: r.total)}}))\n")
    share = ("  |> reduce(\n      identity: {produced: 0, transported: 0},\n"
             "      fn: (r, accumulator) => ({\n"
             "          produced: accumulator.produced + r.produced_year,\n"
             "          transported: accumulator.transported + r.transported_year,\n      }),\n  )\n"
             "  |> map(fn: (r) => ({_value: if r.produced > 0 then float(v: r.transported) / float(v: r.produced) else 0.0}))\n")
    left = ("  |> filter(fn: (r) => r.transported_year > 0)\n"
            "  |> map(fn: (r) => ({r with _value: r.produced_year - r.transported_year}))\n")
    untouched = "  |> filter(fn: (r) => r.transported_year == 0)\n"
    top = '  |> sort(columns: ["{}"], desc: true)\n  |> limit(n: {})\n'
    place = 'place: r.industry + " · " + r.cargo'
    share_bar = gauge([{"color": BLUE, "value": None}], 0, 1)

    d.stat("Towns served", 0, towns + served_of,
           "Towns from which at least one passenger was carried in the last twelve months, of all towns.",
           text_field="text")
    d.stat("Passengers carried", 3, towns + share,
           "Share of all passengers generated on the map that was carried, last twelve months.",
           unit="percentunit", decimals=0)
    d.stat("Left behind in towns", 6, towns + left + "  |> sum()\n",
           "Passengers generated in towns you already serve that nobody carried, last twelve months.",
           unit="short", no_value="0")
    d.stat("Industries served", 9,
           industries + '  |> group(columns: ["industry_id"])\n'
           "  |> reduce(identity: {transported_year: 0}, fn: (r, accumulator) => ({transported_year: accumulator.transported_year + r.transported_year}))\n"
           "  |> group()\n" + served_of,
           "Producing industries from which some cargo was carried in the last twelve months, of all "
           "producing industries.", text_field="text")
    d.stat("Industry cargo carried", 12, industries + share,
           "Share of all cargo produced by industries on the map that was carried, last twelve months.",
           unit="percentunit", decimals=0)
    d.stat("Left behind at industries", 15, industries + left + "  |> sum()\n",
           "Cargo produced at industries you already serve that nobody carried, last twelve months.",
           unit="short", no_value="0")
    d.stat("Largest untouched town", 18,
           towns + untouched + top.format("produced_year", 1) + '  |> keep(columns: ["town"])\n',
           "The town that generates the most passengers and has none carried.", text_field="town")
    d.snapshot_age()

    d.bars("Largest towns without service", 0, 3, 6, 10,
           towns + untouched + top.format("produced_year", 12)
           + f'  |> map(fn: (r) => ({{town: r.town, {quoted("Passengers per year")}: r.produced_year}}))\n',
           "Towns nobody carries passengers from, by passengers generated in the last twelve months.",
           "town", unit="short", minimum=0)
    d.bars("Most passengers left behind", 6, 3, 6, 10,
           towns + left + top.format("_value", 12)
           + f'  |> map(fn: (r) => ({{town: r.town, {quoted("Left behind per year")}: r._value}}))\n',
           "Towns you already serve, by passengers that were generated but not carried. "
           "More stops or more vehicles here pay off without new track.",
           "town", unit="short", minimum=0)
    d.table(
        "Towns", 12, 3, 12, 10,
        latest(TOWN, year, ' and (r.cargo == "Passengers" or r.cargo == "Mail")' + named_like, company=False)
        + '  |> map(fn: (r) => ({town: r.town, town_id: r.town_id, key: r.cargo + "_" + r._field, _value: r._value}))\n'
          '  |> pivot(rowKey: ["town", "town_id"], columnKey: ["key"], valueColumn: "_value")\n'
          "  |> map(fn: (r) => ({r with\n"
          "      share: if r.Passengers_produced_year > 0 then float(v: r.Passengers_transported_year) / float(v: r.Passengers_produced_year) else 0.0,\n"
          "      left: r.Passengers_produced_year - r.Passengers_transported_year,\n"
          "      mail_share: if exists r.Mail_produced_year and r.Mail_produced_year > 0 then float(v: r.Mail_transported_year) / float(v: r.Mail_produced_year) else 0.0,\n"
          "  }))\n"
          '  |> sort(columns: ["Passengers_produced_year"], desc: true)\n',
        "Every town, largest first, with the passengers and mail it generated in the last twelve months and "
        "the share that was carried.",
        [("town", "Town", None, None), ("Passengers_produced_year", "Passengers / year", "short", width(140)),
         ("Passengers_transported_year", "Carried", "short", width(90)),
         ("share", "Share", "percentunit", share_bar), ("left", "Left behind", "short", width(110)),
         ("Mail_produced_year", "Mail / year", "short", width(100)),
         ("mail_share", "Mail share", "percentunit", width(100))])

    d.bars("Largest industries without service", 0, 13, 6, 9,
           industries + untouched + top.format("produced_year", 12)
           + "  |> map(fn: (r) => ({" + place + f", {quoted('Produced per year')}: r.produced_year}}))\n",
           "Industries nobody carries anything from, by cargo produced in the last twelve months.",
           "place", unit="short", minimum=0)
    d.bars("Most cargo left behind", 6, 13, 6, 9,
           industries + left + top.format("_value", 12)
           + "  |> map(fn: (r) => ({" + place + f", {quoted('Left behind per year')}: r._value}}))\n",
           "Industries you already serve, by cargo that was produced but not carried. A low share also "
           "holds back the station rating, and with it the production.",
           "place", unit="short", minimum=0)
    d.table(
        "Industries", 12, 13, 12, 9,
        industries
        + "  |> map(fn: (r) => ({r with\n"
          "      share: if r.produced_year > 0 then float(v: r.transported_year) / float(v: r.produced_year) else 0.0,\n"
          "      left: r.produced_year - r.transported_year,\n  }))\n"
          '  |> sort(columns: ["produced_year"], desc: true)\n',
        "Every industry that produced something in the last twelve months, largest first.",
        [("industry", "Industry", None, None), ("cargo", "Cargo", None, width(110)),
         ("produced_year", "Produced / year", "short", width(130)),
         ("transported_year", "Carried", "short", width(90)), ("share", "Share", "percentunit", share_bar),
         ("left", "Left behind", "short", width(110))])
    return d


# =============================================================================
# Cargo: what is produced, carried, waiting and delivered
# =============================================================================

def cargo():
    d = Dashboard(
        "openttd-cargo", "OpenTTD Cargo",
        "One view per cargo type: what the map produces, how much of it is carried, what waits at stations, "
        "what the fleet can hold and what was delivered. Needs the savegame reader (OTTD_SAVE_DIR).")
    delivered = latest(COMPANY_CARGO, ["delivered_last_quarter"])
    by_cargo = '  |> group(columns: ["cargo"])\n  |> sum()\n  |> group()\n'
    produced_filter = (
        '  |> filter(fn: (r) => (r._measurement == "openttd_town_cargo" or r._measurement == "openttd_industry_cargo")'
        ' and r.game == "${game}" and (r._field == "produced_year" or r._field == "transported_year"))\n')
    on_map = SNAPSHOT + RANGE + produced_filter + "  |> filter(fn: (r) => r._time == snapshot)\n"
    carried = "if r.produced_year > 0 then float(v: r.transported_year) / float(v: r.produced_year) else 0.0"
    share_bar = gauge([{"color": BLUE, "value": None}], 0, 1)

    d.stat("Delivered last quarter", 0, delivered + "  |> sum()\n",
           "Units of all cargo delivered in the last finished quarter.", unit="short", no_value="0")
    d.stat("Cargo types delivered", 3, delivered + by_cargo + "  |> count()\n",
           "Different cargo types delivered in the last finished quarter.", no_value="0")
    d.stat("Most delivered", 6,
           delivered + by_cargo + '  |> sort(columns: ["_value"], desc: true)\n  |> limit(n: 1)\n'
           '  |> keep(columns: ["cargo"])\n',
           "The cargo with the most units delivered in the last finished quarter.", text_field="cargo")
    d.stat("Waiting at stations", 9, latest(STATION_CARGO, ["waiting"]) + "  |> sum()\n",
           "Units of all cargo waiting at stations.", unit="short", no_value="0")
    d.stat("Fleet capacity", 12, latest(VEH, ["capacity"]) + "  |> sum()\n",
           "Total capacity of all vehicles.", unit="short", no_value="0")
    d.stat("Produced on the map", 15,
           on_map + '  |> filter(fn: (r) => r._field == "produced_year")\n  |> group()\n  |> sum()\n',
           "Everything towns and industries produced in the last twelve months.", unit="short")
    d.stat("Share carried", 18,
           on_map + '  |> group(columns: ["_field"])\n  |> sum()\n  |> group()\n' + ONE_ROW
           + f"  |> map(fn: (r) => ({{_value: {carried}}}))\n",
           "Share of the map's production that was carried away, last twelve months"
           + t(", all companies.", "."), unit="percentunit", decimals=0)
    d.snapshot_age()

    d.bars("Delivered last quarter", 0, 3, 7, 10,
           delivered + by_cargo + '  |> sort(columns: ["_value"], desc: true)\n'
           f'  |> map(fn: (r) => ({{cargo: r.cargo, {quoted("Delivered")}: r._value}}))\n',
           "Units of each cargo delivered in the last finished quarter.", "cargo", unit="short", minimum=0)
    d.timeseries(
        "Delivered per quarter", 7, 3, 9, 10,
        source(COMPANY_CARGO, ["delivered_last_quarter"]) + WINDOW
        + '  |> group(columns: ["_time", "cargo"])\n  |> sum()\n' + wide("cargo"),
        "Units delivered in the last finished quarter at each snapshot, stacked by cargo.",
        unit="short", stacked=True, minimum=0)
    d.bars("Share of production carried", 16, 3, 8, 10,
           on_map + '  |> group(columns: ["cargo", "_field"])\n  |> sum()\n  |> group()\n'
           '  |> pivot(rowKey: ["cargo"], columnKey: ["_field"], valueColumn: "_value")\n'
           f'  |> map(fn: (r) => ({{cargo: {cargo_of()}, {quoted("Carried")}: {carried}}}))\n'
           f'  |> sort(columns: [{quoted("Carried")}], desc: true)\n',
           "How much of what the whole map produced was carried away in the last twelve months, per cargo. "
           "A short bar is a market nobody has taken yet.", "cargo", unit="percentunit", minimum=0, maximum=1)

    d.bars("Fleet capacity by cargo", 0, 13, 6, 9,
           latest(VEH, ["capacity"], ' and r.cargo != "None"') + by_cargo
           + '  |> sort(columns: ["_value"], desc: true)\n'
             f'  |> map(fn: (r) => ({{cargo: r.cargo, {quoted("Capacity")}: r._value}}))\n',
           "Capacity of all vehicles, by the cargo they are fitted for.", "cargo", unit="short", minimum=0)
    d.timeseries(
        "Share of production carried over time", 6, 13, 6, 9,
        RANGE + produced_filter
        + '  |> group(columns: ["_time", "cargo", "_field"])\n  |> sum()\n'
          '  |> group(columns: ["_time", "cargo"])\n'
          '  |> pivot(rowKey: ["_time", "cargo"], columnKey: ["_field"], valueColumn: "_value")\n'
          f"  |> map(fn: (r) => ({{_time: r._time, cargo: r.cargo, _value: {carried}}}))\n"
        + wide("cargo"),
        "Share of the map's production of each cargo that was carried, at each snapshot.",
        unit="percentunit", minimum=0, maximum=1)
    mine = "" if SINGLE else " |> mine()"
    d.table(
        "Cargo", 12, 13, 12, 9,
        SNAPSHOT
        + 'pick = (m, f) => from(bucket: "openttd")\n'
          "    |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n"
          '    |> filter(fn: (r) => r._measurement == m and r._field == f and r.game == "${game}")\n'
          "    |> filter(fn: (r) => r._time == snapshot)\n"
        + ("" if SINGLE else
           "mine = (tables=<-) => tables |> filter(fn: (r) => r.company_name =~ /^(${company:regex})$/)\n")
        + 'total = (tables=<-, name) => tables\n    |> group(columns: ["cargo"])\n    |> sum()\n'
          "    |> map(fn: (r) => ({cargo: r.cargo, metric: name, _value: r._value}))\n\n"
          "union(tables: [\n"
          f'    pick(m: "openttd_company_cargo", f: "delivered_last_quarter"){mine} |> total(name: "delivered"),\n'
          f'    pick(m: "openttd_station_cargo", f: "waiting"){mine} |> total(name: "waiting"),\n'
          f'    pick(m: "openttd_vehicle", f: "capacity"){mine} |> total(name: "capacity"),\n'
          '    pick(m: "openttd_town_cargo", f: "produced_year") |> total(name: "produced"),\n'
          '    pick(m: "openttd_industry_cargo", f: "produced_year") |> total(name: "produced"),\n'
          '    pick(m: "openttd_town_cargo", f: "transported_year") |> total(name: "carried"),\n'
          '    pick(m: "openttd_industry_cargo", f: "transported_year") |> total(name: "carried"),\n'
          "])\n"
          '  |> filter(fn: (r) => r.cargo != "None")\n'
          '  |> group(columns: ["cargo", "metric"])\n  |> sum()\n  |> group()\n'
          '  |> pivot(rowKey: ["cargo"], columnKey: ["metric"], valueColumn: "_value")\n'
          "  |> map(fn: (r) => ({r with share: if exists r.produced and r.produced > 0 then float(v: r.carried) / float(v: r.produced) else 0.0}))\n"
          '  |> sort(columns: ["produced"], desc: true)\n'
        + ("" if LANG == "en" else f"  |> map(fn: (r) => ({{r with cargo: {cargo_of()}}}))\n"),
        "Per cargo: what the map produced and how much of it was carried in the last twelve months, what "
        "waits at stations now, what the fleet can hold and what was delivered in the last finished quarter.",
        [("cargo", "Cargo", None, None), ("produced", "Produced / year", "short", width(130)),
         ("carried", "Carried", "short", width(90)), ("share", "Share", "percentunit", share_bar),
         ("waiting", "Waiting", "short", width(90)), ("capacity", "Fleet capacity", "short", width(120)),
         ("delivered", "Delivered / qtr", "short", width(120))])
    return d


# =============================================================================
# Company: how the company develops from quarter to quarter
# =============================================================================

def company():
    d = Dashboard(
        "openttd-company", "OpenTTD Company",
        "How the company develops from quarter to quarter: value, rating, cargo, cash and yearly result."
        + t(" With several companies selected, money and cargo are summed and each chart shows one line "
            "per company.", ""),
        refresh="15s")
    growth = "if {prev} != 0 then float(v: {last} - {prev}) / float(v: {prev}) else 0.0"

    def pair(last, prev, expr, fn="sum"):
        """Compare a quarter with the one before."""
        return (source(ECON, [last, prev]) + f'  |> last()\n  |> group(columns: ["_field"])\n  |> {fn}()\n'
                "  |> group()\n" + ONE_ROW
                + f"  |> map(fn: (r) => ({{_value: {expr.format(last='r.' + last, prev='r.' + prev)}}}))\n")

    d.stat("Company value", 0, econ_total("value_last_quarter"),
           "Company value at the end of the last finished quarter.", unit=MONEY)
    d.stat("Value growth", 3, pair("value_last_quarter", "value_prev_quarter", growth),
           "Change of the company value between the last two finished quarters.",
           unit="percentunit", decimals=1, thresholds=SIGN_STEPS)
    d.stat("Performance rating", 6,
           source(ECON, ["performance_last_quarter"]) + "  |> last()\n  |> group()\n  |> mean()\n",
           "Performance rating of the last finished quarter, 0 to 1000."
           + t(" The average if several companies are selected.", ""), decimals=0,
           thresholds=[{"color": RED, "value": None}, {"color": AMBER, "value": 400}, {"color": OK, "value": 700}])
    d.stat("Rating change", 9,
           pair("performance_last_quarter", "performance_prev_quarter", "{last} - {prev}", "mean"),
           "Points gained or lost between the last two finished quarters.", decimals=0, thresholds=SIGN_STEPS)
    d.stat("Cargo last quarter", 12, econ_total("cargo_last_quarter"),
           "Cargo units delivered in the last finished quarter (the admin port caps a company at 65,535).",
           unit="short")
    d.stat("Cargo growth", 15, pair("cargo_last_quarter", "cargo_prev_quarter", growth),
           "Change of delivered cargo between the last two finished quarters.",
           unit="percentunit", decimals=1, thresholds=SIGN_STEPS)
    d.stat("Net cash", 18,
           source(ECON, ["balance", "loan"]) + '  |> last()\n  |> group(columns: ["_field"])\n  |> sum()\n'
           "  |> group()\n" + ONE_ROW + "  |> map(fn: (r) => ({_value: r.balance - r.loan}))\n",
           "Money in the bank minus the loan.", unit=MONEY, thresholds=SIGN_STEPS)
    d.stat("Profit this year", 21, econ_total("income"),
           "Income minus expenses since 1 January of the current game year.", unit=MONEY, thresholds=SIGN_STEPS)

    d.company_series("Company value", 0, 3, 8, 10, econ_series("value_last_quarter", "Company value"),
                     "Company value at the end of each finished quarter.", "Company value",
                     unit=MONEY, points=False)
    d.company_series(
        "Net cash", 8, 3, 8, 10,
        source(ECON, ["balance", "loan"]) + WINDOW
        + '  |> group(columns: ["company_name"])\n'
          '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
          "  |> map(fn: (r) => ({_time: r._time, company_name: r.company_name, _value: r.balance - r.loan}))\n"
        + by_company("Net cash"),
        "Money in the bank minus the loan. Below zero the company lives on credit.", "Net cash",
        unit=MONEY, smooth=True)
    d.company_series("Performance rating", 16, 3, 8, 10,
                     econ_series("performance_last_quarter", "Performance rating", "mean"),
                     "Performance rating of each finished quarter, 0 to 1000.", "Performance rating",
                     unit="none", points=False, minimum=0, maximum=1000)

    d.company_series(
        "Net result per year", 0, 13, 8, 9,
        source(EXP, ["last_year"]) + WINDOW
        + '  |> group(columns: ["_time", "company_name"])\n  |> sum()\n'
          "  |> map(fn: (r) => ({_time: r._time, company_name: r.company_name, _value: -r._value}))\n"
        + by_company("Net result"),
        "Revenue minus all spending of the last finished game year, at each savegame snapshot. Unlike "
        "vehicle profit this includes purchases, construction and loan interest. Needs the savegame reader.",
        "Net result", unit=MONEY)
    d.company_series("Cargo delivered per quarter", 8, 13, 8, 9,
                     econ_series("cargo_last_quarter", "Cargo delivered"),
                     "Cargo units delivered in each finished quarter (capped at 65,535 by the admin port).",
                     "Cargo delivered", unit="short", points=False, minimum=0)
    d.bars("Lowest local authority ratings", 16, 13, 8, 9,
           latest("openttd_town_rating", ["rating"])
           + '  |> sort(columns: ["_value"])\n  |> limit(n: 10)\n'
             f'  |> map(fn: (r) => ({{town: r.town, {quoted("Rating")}: r._value}}))\n',
           "The ten towns that like the company least, on the game's scale from -1000 to 1000. At -200 or "
           "below (red) the local authority refuses new stations. Needs the savegame reader.",
           "town", unit="none", minimum=-1000, maximum=1000,
           thresholds=[{"color": RED, "value": None}, {"color": AMBER, "value": -199}, {"color": BLUE, "value": 200}])
    return d


# =============================================================================
# Server: is the game running, who plays, how big is it
# =============================================================================

def server():
    d = Dashboard(
        "openttd-server", "OpenTTD Server",
        "The server itself: game clock and speed, who is online, how long people played, and the size of "
        "the savegame.", ["nocompany"], refresh="15s")

    d.stat("Game date", 0, game_date(), "Current in-game date.", text_field="date")
    d.stat("Game speed", 3, GAME_SPEED, SPEED_HELP, unit="suffix: d/min", decimals=0, time_from="3m",
           mappings=PAUSED)
    d.stat("Online now", 6, game_series("clients"), "Connected clients, including spectators.", sparkline=True)
    d.stat("Play time", 9,
           source(GAME, ["clients"], company=False)
           + "  |> elapsed(unit: 1s)\n  |> filter(fn: (r) => r._value > 0 and r.elapsed < 120)\n"
             '  |> sum(column: "elapsed")\n  |> map(fn: (r) => ({_value: r.elapsed}))\n',
           "Time with at least one client connected, within the selected time range.", unit="dtdurations",
           no_value="0")
    d.stat("Game time passed", 12,
           source(GAME, ["game_date"], company=False)
           + "  |> spread()\n  |> map(fn: (r) => ({_value: float(v: r._value) / 365.25}))\n",
           "In-game years that passed within the selected time range.", unit="suffix: yr", decimals=1)
    d.stat("Bridge data age", 15, DATA_AGE,
           "Time since the bridge last heard from the admin port. A growing value means the bridge or the "
           "game server is down.", unit="s", decimals=0, no_value="No data", thresholds=DATA_AGE_STEPS)
    d.snapshot_age(18)
    d.stat("Savegame size", 21,
           source(SAVE, ["file_size"], company=False) + '  |> last()\n  |> keep(columns: ["_time", "_value"])\n',
           "Size of the newest savegame on disk.", unit="decbytes", decimals=1, no_value="No snapshot")

    d.timeseries(
        "Players and spectators", 0, 3, 8, 10,
        source(GAME, ["players", "spectators"], company=False) + WINDOW
        + f'  |> map(fn: (r) => ({{_time: r._time, kind: if r._field == "players" then {quoted("Playing")}'
          f' else {quoted("Watching")}, _value: r._value}}))\n'
        + wide("kind"),
        "Connected clients: those in a company and those only watching.", unit="none", stacked=True,
        points=False, colors={"Playing": BLUE, "Watching": ORANGE}, minimum=0, decimals=0)
    d.timeseries(
        "Game speed", 8, 3, 8, 10,
        source(GAME, ["game_date"], company=False)
        + "  |> derivative(unit: 1m, nonNegative: true)\n"
          "  |> aggregateWindow(every: v.windowPeriod, fn: mean, createEmpty: false)\n" + named("Days per minute"),
        "In-game days per real minute. About 27 at normal speed, 0 while paused, lower when the server "
        "cannot keep up.", unit="none", minimum=0, smooth=True, colors={"Days per minute": BLUE}, legend=False)
    d.timeseries(
        "Game year", 16, 3, 8, 10,
        source(GAME, ["game_date"], company=False) + WINDOW
        + f'  |> map(fn: (r) => ({{_time: r._time, {quoted("Year")}: float(v: r._value) / 365.2425}}))\n',
        "The in-game date over real time. Flat stretches are pauses.", unit="none", decimals=1, smooth=True,
        colors={"Year": BLUE}, legend=False)

    # One company needs no "players per company" chart; the other three share the row.
    w = 8 if SINGLE else 6
    x = 0
    if not SINGLE:
        d.timeseries(
            "Players per company", 0, 13, 6, 9,
            source("openttd_company_players", ["players_online"], company=False) + WINDOW + wide("company_name"),
            "Connected clients playing as each company.", unit="none", points=False, minimum=0, decimals=0)
        x = 6
    d.timeseries(
        "Vehicles, lines and stations", x, 13, w, 9,
        source(SAVE, ["vehicles", "lines", "stations"], company=False) + WINDOW
        + f'  |> map(fn: (r) => ({{_time: r._time, kind: if r._field == "vehicles" then {quoted("Vehicles")}'
          f' else if r._field == "lines" then {quoted("Lines")} else {quoted("Stations")}, _value: r._value}}))\n'
        + wide("kind"),
        "What the savegame holds at each snapshot.", unit="none", minimum=0,
        colors={"Vehicles": BLUE, "Lines": ORANGE, "Stations": GREEN})
    d.timeseries(
        "Savegame size", x + w, 13, w, 9,
        source(SAVE, ["file_size"], company=False) + WINDOW + named("Size"),
        "Size of each savegame the bridge read. It grows with the network.", unit="decbytes", minimum=0,
        colors={"Size": BLUE}, legend=False)
    d.timeseries(
        "Time to read a savegame", x + 2 * w, 13, w, 9,
        source(SAVE, ["parse_ms"], company=False) + WINDOW + named("Read time"),
        "How long the bridge needed to decompress and read each savegame.", unit="ms", minimum=0,
        colors={"Read time": BLUE}, legend=False)
    return d


# =============================================================================
# Acceptance: which town takes which cargo
# =============================================================================

def acceptance():
    d = Dashboard(
        "openttd-acceptance", "OpenTTD Acceptance",
        "Which town accepts which cargo, through its houses or through an industry that belongs to it, and "
        "how much was delivered there. Houses are read from the map in the savegame. Needs the savegame "
        "reader (OTTD_SAVE_DIR, and OTTD_NEWGRF_DIR when the game uses a house NewGRF).",
        ["nocompany", "acargo", "kind", "minpop", "town"])
    fields = ["acceptance", "count", "delivered_last_month", "delivered_year", "population"]
    keys = ["town", "town_id", "cargo", "kind", "acceptor"]
    # One row per town, cargo and acceptor that really takes the cargo.
    base = (pivoted(ACC, fields, keys,
                    " and r.cargo =~ /^(${acargo:regex})$/ and r.kind =~ /^(${kind:regex})$/"
                    " and r.town =~ /(?i)${town:regex}/", company=False)
            + "  |> filter(fn: (r) => r.acceptance >= 8 and r.population >= ${minpop})\n")
    # One row per town, with everything delivered to it.
    per_town = ('  |> group(columns: ["town", "town_id", "population"])\n'
                "  |> reduce(identity: {delivered: 0}, fn: (r, accumulator) => "
                "({delivered: accumulator.delivered + r.delivered_year}))\n  |> group()\n")
    rule = ("Counted are towns where a bus or lorry stop on the best spot gets at least 8/8 of the cargo "
            "from houses, and towns with an industry that takes it.")

    d.stat("Towns accepting", 0, base + '  |> unique(column: "town_id")\n  |> count(column: "acceptance")\n',
           "Towns that accept at least one of the selected cargoes. " + rule, no_value="0")
    d.stat("Industries accepting", 3,
           base + '  |> filter(fn: (r) => r.kind == "industry")\n  |> group(columns: ["town_id", "acceptor"])\n'
           '  |> max(column: "count")\n  |> group()\n  |> sum(column: "count")\n',
           "Industries that take one of the selected cargoes.", no_value="0")
    d.stat("People in these towns", 6,
           base + '  |> unique(column: "town_id")\n  |> sum(column: "population")\n',
           "Population of the towns listed below.", unit="short", no_value="0")
    d.stat("Delivered last month", 9, base + '  |> sum(column: "delivered_last_month")\n',
           "Units of the selected cargoes delivered to the listed towns and their industries in the last "
           "finished month, by all companies.", unit="short", no_value="0")
    d.stat("Already delivered to", 12,
           base + per_town
           + "  |> reduce(\n      identity: {served: 0, total: 0},\n"
             "      fn: (r, accumulator) => ({\n"
             "          served: if r.delivered > 0 then accumulator.served + 1 else accumulator.served,\n"
             "          total: accumulator.total + 1,\n      }),\n  )\n"
             f"  |> map(fn: (r) => ({{text: string(v: r.served) + {quoted(' of ')} + string(v: r.total)}}))\n",
           "Listed towns that received one of the selected cargoes in the last twelve months.",
           text_field="text")
    d.stat("Largest without delivery", 15,
           base + per_town + "  |> filter(fn: (r) => r.delivered == 0)\n"
           '  |> sort(columns: ["population"], desc: true)\n  |> limit(n: 1)\n  |> keep(columns: ["town"])\n',
           "The largest listed town that received none of the selected cargoes in the last twelve months.",
           text_field="town", no_value="None")
    d.stat("Most delivered to", 18,
           base + per_town + "  |> filter(fn: (r) => r.delivered > 0)\n"
           '  |> sort(columns: ["delivered"], desc: true)\n  |> limit(n: 1)\n  |> keep(columns: ["town"])\n',
           "The listed town that received the most of the selected cargoes in the last twelve months.",
           text_field="town", no_value="None")
    d.snapshot_age()

    d.add("table", "What each town accepts", 0, 3, 14, 19,
          base
          + "  |> map(fn: (r) => ({town: r.town, town_id: r.town_id, population: r.population, cargo: r.cargo,\n"
            '      text: if r.kind == "houses" then string(v: r.acceptance) + "/8"\n'
            '          else (if r.count > 1 then string(v: r.count) + "× " else "") + r.acceptor}))\n'
            '  |> group(columns: ["town", "town_id", "population", "cargo"])\n'
            "  |> reduce(identity: {text: \"\"}, fn: (r, accumulator) => ({text: if accumulator.text == \"\" "
            'then r.text else accumulator.text + ", " + r.text}))\n'
            "  |> group()\n"
            '  |> pivot(rowKey: ["town", "town_id", "population"], columnKey: ["cargo"], valueColumn: "text")\n'
            '  |> sort(columns: ["population"], desc: true)\n',
          "Every town that accepts one of the selected cargoes, largest first, with a column per cargo. "
          "A number such as 14/8 is what the houses give a bus or lorry stop on the best spot of the town: "
          "8/8 is the least a station needs, and the more there is, the less the exact spot matters. "
          "A name is an industry of the town that takes the cargo. Empty means not accepted.",
          fieldConfig={"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"},
                                               "filterable": True}},
                       "overrides": [
                           {"matcher": {"id": "byName", "options": L("Town")}, "properties": width(170)},
                           {"matcher": {"id": "byName", "options": L("Population")},
                            "properties": [{"id": "unit", "value": "locale"}] + width(105)}]},
          options={"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
          transformations=[{"id": "organize", "options": {
              "excludeByName": {"town_id": True}, "includeByName": {},
              "indexByName": {"town": 0, "population": 1},
              "renameByName": {"town": L("Town"), "population": L("Population")}}}])

    d.bars("Towns accepting each cargo", 14, 3, 10, 7,
           base + '  |> group(columns: ["cargo", "kind"])\n  |> unique(column: "town_id")\n'
           '  |> count(column: "acceptance")\n  |> group()\n'
           '  |> pivot(rowKey: ["cargo"], columnKey: ["kind"], valueColumn: "acceptance")\n'
           "  |> map(fn: (r) => ({cargo: r.cargo,\n"
           f"      {quoted('Houses')}: if exists r.houses then r.houses else 0,\n"
           f"      {quoted('Industries')}: if exists r.industry then r.industry else 0}}))\n"
           f"  |> sort(columns: [{quoted('Houses')}, {quoted('Industries')}], desc: true)\n",
           "Number of listed towns that accept each cargo through their houses, and through an industry.",
           "cargo", minimum=0, legend=True, colors={"Houses": BLUE, "Industries": ORANGE})
    d.table(
        "Deliveries", 14, 10, 10, 12,
        base + '  |> sort(columns: ["delivered_year", "population"], desc: true)\n',
        "Every accepting town and cargo with what was delivered there by all companies, most delivered "
        "first. A zero is a place that accepts the cargo and gets none.",
        [("town", "Town", None, None), ("cargo", "Cargo", None, width(105)),
         ("acceptor", "Accepted by", None, width(125)),
         ("delivered_last_month", "Last month", "short", width(100)),
         ("delivered_year", "Last 12 months", "short", width(125)),
         ("population", "Population", "locale", width(100))])
    return d


# =============================================================================
# Map: where on the map the problems are
# =============================================================================

#: Where Grafana serves the picture of the map that the bridge draws into
#: OTTD_MAP_DIR; ``--map-url`` changes it.
MAP_URL = "/public/maps/openttd"
#: The deepest zoom level the bridge draws (worldmap.MAX_ZOOM).
MAP_ZOOM = 4
#: What the map can show: the value of the Layers variable and its name.
LAYERS = (("stations", "Stations"), ("waiting", "Waiting heat map"), ("towns", "Towns"),
          ("industries", "Industries"), ("routes", "Line routes"), ("vehicles", "Vehicles"),
          ("traffic", "Traffic heat map"))
#: The layer only a game with cargo distribution has.
LINK_LAYERS = (("links", "Cargo links"),)
#: The columns that place a row: a point, or both ends of a line.
POINT = ("lon", "lat")
LINE_ENDS = ("from_lon", "from_lat", "to_lon", "to_lat")
MAP_VERSION = ('from(bucket: "openttd")\n  |> range(start: -30d)\n'
               '  |> filter(fn: (r) => r._measurement == "openttd_savegame" and r._field == "vehicles"'
               ' and r.game == "${game}")\n  |> last()\n'
               "  |> map(fn: (r) => ({_value: string(v: uint(v: r._time) / uint(v: 1000000000))}))")
#: The newest snapshot, or a moment when there was no game if the time range has none.
NEWEST_TIME = SNAPSHOT + "newest = if exists snapshot then snapshot else time(v: 0)\n\n"
#: Reads the newest snapshot and nothing else, after ``NEWEST_TIME``.
NEWEST = ('from(bucket: "openttd")\n'
          "  |> range(start: newest, stop: time(v: uint(v: newest) + uint(v: 1000000000)))\n")
#: Makes one row of every series, with a column per field, and one table of
#: them all. A measurement of the map has thousands of series, and Flux is
#: slow at handling that many small tables one by one: anything that looks at
#: the rows has to come after this.
ONE_TABLE = '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n  |> group()\n'
SHARE_STEPS = [{"color": RED, "value": None}, {"color": AMBER, "value": 0.0001}, {"color": OK, "value": 0.5}]
STATE_STEPS = [{"color": RED, "value": None}, {"color": AMBER, "value": 1}, {"color": OK, "value": 2}]


def on_layer(layer):
    """Flux that lets rows through only while that layer of the map is switched on."""
    return f'  |> filter(fn: (r) => "{layer}" =~ /^(${{layer:regex}})$/)\n' if layer else ""


def as_floats(fields, money=()):
    """Flux that makes floats of the columns ``fields``, as a position is a
    fraction and the rest is compared with fractions, and converts the
    ``money`` among them from pounds. A column no row has stays empty."""
    columns = [f"{field}: float(v: r.{field})" + (f" * {float(RATE)}" if field in money and RATE != 1 else "")
               for field in fields]
    return f"  |> map(fn: (r) => ({{r with {', '.join(columns)}}}))\n" if columns else ""


def placed(measurement, fields, layer=None, extra="", company=True, where="", at=POINT):
    """The newest snapshot as points on the map: a row per series with a
    column per field, of what the bridge gave the position ``at``."""
    return (NEWEST_TIME + source(measurement, list(fields) + list(at), extra, company, convert=False, rng=NEWEST)
            + ONE_TABLE + on_layer(layer)
            + f"  |> filter(fn: (r) => {' and '.join([f'exists r.{column}' for column in at] + [where] * bool(where))})\n"
            + localize(measurement) + as_floats(fields, MONEY_FIELDS.get(measurement, [])))


def gathered(keys, sums, least=(), most=()):
    """Flux that folds the rows of one place into one: ``sums`` are added up,
    the lowest of ``least`` and the highest of ``most`` kept, cargoes listed."""
    sums, least, most = list(sums), list(least), list(most)
    start = [f"{c}: 0.0" for c in sums + most] + [f"{c}: 1000000.0" for c in least]
    step = ([f"{c}: accumulator.{c} + r.{c}" for c in sums]
            + [f"{c}: if r.{c} < accumulator.{c} then r.{c} else accumulator.{c}" for c in least]
            + [f"{c}: if r.{c} > accumulator.{c} then r.{c} else accumulator.{c}" for c in most])
    return (f"  |> group(columns: {json.dumps(keys)})\n"
            "  |> reduce(\n"
            f'      identity: {{{", ".join(start)}, lon: 0.0, lat: 0.0, cargo: ""}},\n'
            "      fn: (r, accumulator) => ({\n"
            + "".join(f"          {line},\n" for line in step)
            + "          lon: r.lon,\n          lat: r.lat,\n"
              '          cargo: if accumulator.cargo == "" then r.cargo else accumulator.cargo + ", " + r.cargo,\n'
              "      }),\n  )\n  |> group()\n")


def station_points(layer=None, extra=CARGO, where=STATION_TYPE):
    """The stations of the newest snapshot as points: what waits there, the
    worst rating and the longest wait for a pickup among the chosen cargo."""
    return (placed(STATION_CARGO, ["waiting", "rating", "days_since_pickup"], layer, extra, where=where)
            + gathered(["company_name", "station", "facilities", "town"],
                       ["waiting"], least=["rating"], most=["days_since_pickup"]))


def vehicle_points(layer=None, extra=TYPE, by='"${vehby}"'):
    """The vehicles of the newest snapshot as points, judged by what the Flux
    ``by`` says: "profit", "reliability", or anything else for the life left.

    0 needs attention, 1 is worth watching, 2 is fine. A vehicle in its first
    two years has not had a full year to earn anything yet."""
    state = (f'if {by} == "profit" then (if r.profit_last_year >= 0.0 then 2.0'
             f" else if r.age_days < {VEHICLE_YOUNG}.0 then 1.0 else 0.0)"
             f' else if {by} == "reliability" then (if r.reliability < 50.0 then 0.0'
             " else if r.reliability < 70.0 then 1.0 else 2.0)"
             " else (if r.age_days >= r.max_age_days then 0.0"
             " else if r.max_age_days - r.age_days < 730.0 then 1.0 else 2.0)")
    return (placed(VEH, ["profit_last_year", "reliability", "age_days", "max_age_days", "load", "capacity",
                         "broken_down", "stopped", "crashed"], layer, extra)
            + "  |> map(fn: (r) => ({r with\n"
              f"      state: {state},\n"
              "      left: (r.max_age_days - r.age_days) / 365.25,\n"
              f"      now: if r.crashed > 0.0 then {quoted('Crashed')}"
              f" else if exists r.broken_down and r.broken_down > 0.0 then {quoted('Broken down')}"
              f" else if r.stopped > 0.0 then {quoted('Stopped')} else {quoted('Running')},\n"
              "  }))\n")


def line_state(zero, young):
    """Flux that judges a line as a whole and by its oldest vehicle, as the stars are."""
    return (f"  |> map(fn: (r) => ({{r with state: if r.profit_last_year >= {zero} then"
            f" (if r.vehicles_losing > {zero} then 1.0 else 2.0)"
            f" else if r.oldest_vehicle_days < {young} then 1.0 else 0.0}}))\n")


#: What a line is judged by.
JUDGED = ["profit_last_year", "vehicles_losing", "oldest_vehicle_days"]


def route_lines(layer=None, extra=TYPE, only=""):
    """The way every line takes, in straight pieces: a line has dozens of
    them, each a series of its own. The numbers stay whole, as nothing here
    shows them. ``only`` is a condition for the lines to draw."""
    return (NEWEST_TIME + source(PATH, JUDGED + list(LINE_ENDS), extra, convert=False, rng=NEWEST)
            + ONE_TABLE + on_layer(layer)
            + f"  |> filter(fn: (r) => {' and '.join([f'exists r.{column}' for column in LINE_ENDS] + [only] * bool(only))})\n"
            + line_state(0, VEHICLE_YOUNG))


def route_legs(layer=None, extra=TYPE, only=""):
    """Every leg of a line, at the middle of its way. ``only`` is a condition for the lines to show."""
    return (placed(LEG, JUDGED + ["vehicles"], layer, extra, where=only)
            + line_state("0.0", f"{VEHICLE_YOUNG}.0"))


def shown(pairs, at=POINT):
    """Flux that names the columns the way the map's tooltip shows them."""
    return ("  |> map(fn: (r) => ({" + ", ".join(f"{quoted(name)}: {expr}" for name, expr in pairs)
            + "".join(f", {column}: r.{column}" for column in at) + "}))\n")


def marker(symbol, size_field, color_field, smallest, largest, opacity=0.85, stroke=1):
    """How a layer of the map draws its rows."""
    size = {"fixed": smallest, "min": smallest, "max": largest}
    if size_field:
        size["field"] = L(size_field)
    return {"showLegend": False, "style": {
        "color": {"field": L(color_field), "fixed": BLUE}, "opacity": opacity, "size": size,
        "lineWidth": stroke,
        "symbol": {"fixed": f"img/icons/marker/{symbol}.svg", "mode": "fixed"},
        "symbolAlign": {"horizontal": "center", "vertical": "center"},
        "rotation": {"fixed": 0, "min": -360, "max": 360, "mode": "mod"},
        "textConfig": {"fontSize": 12, "offsetX": 0, "offsetY": 0, "textAlign": "center",
                       "textBaseline": "middle"}}}


def heat(field, radius):
    return {"weight": {"field": L(field), "fixed": 1, "min": 0, "max": 1}, "radius": radius, "blur": 18}


def state_names():
    """The value mapping that names the three states of a vehicle or line."""
    return [{"type": "value", "options": {
        str(value): {"text": L(text), "color": color, "index": value}
        for value, (text, color) in enumerate((("Needs attention", RED), ("Worth watching", AMBER), ("Fine", OK)))}}]


def routes_layer(layer=None, extra=TYPE, only=""):
    """The layer of a map that draws the routes of the lines."""
    # Only the circle strokes a line; its width is all of the marker that shows.
    return {"kind": "lines", "name": "Line routes", "config": marker("circle", None, "State", 5, 5, 1, stroke=3),
            "query": route_lines(layer, extra, only) + shown([("Line", "r.line"), ("State", "r.state")], LINE_ENDS)}


def legs_layer(layer=None, extra=TYPE, only=""):
    """The layer that tells about a route: Grafana says nothing about a line
    under the pointer, the dot on every leg does."""
    return {"kind": "markers", "name": "Lines", "config": marker("circle", None, "State", 5, 5, 1),
            "query": route_legs(layer, extra, only)
                     + shown([("Line", "r.line"), ("From", "r.origin"), ("To", "r.destination"),
                              ("Type", "transport(v: r.vehicle_type)"), ("Cargo", "r.cargo"),
                              ("Vehicles", "r.vehicles"), ("State", "r.state"),
                              ("Profit last year", "r.profit_last_year")])}


def stations_layer(layer=None, extra=CARGO, where=STATION_TYPE):
    return {"kind": "markers", "name": "Stations", "config": marker("circle", "Waiting", "Rating", 5, 24),
            "query": station_points(layer, extra, where)
                     + shown([("Station", "r.station"), ("Type", "facilityNames(v: r.facilities)"),
                              ("Town", "r.town"), ("Cargo", "r.cargo"), ("Waiting", "r.waiting"),
                              ("Rating", "r.rating"), ("Days since pickup", "r.days_since_pickup")])}


def vehicles_layer(layer=None, extra=TYPE, by='"${vehby}"'):
    return {"kind": "markers", "name": "Vehicles", "config": marker("star", None, "State", 7, 7, 1),
            "query": vehicle_points(layer, extra, by)
                     + shown([("Vehicle", "r.vehicle"), ("Line", "r.line"), ("Cargo", "r.cargo"),
                              ("State", "r.state"), ("Profit last year", "r.profit_last_year"),
                              ("Reliability", "r.reliability"), ("Years left", "r.left"), ("Now", "r.now")])}


def link_lines(layer=None, extra=CARGO, only=""):
    """The links of the cargo distribution as lines from station to station,
    one for both directions and all cargo: the fullest of them colours it."""
    ends = ", ".join(f"{column}: r.{column}" for column in LINE_ENDS)
    return (NEWEST_TIME + link_rows(extra, only, at=LINE_ENDS) + on_layer(layer)
            + "  |> map(fn: (r) => ({r with pair: if r.origin < r.destination then"
              ' r.origin + "|" + r.destination else r.destination + "|" + r.origin}))\n'
            + folded(["pair"], {"load": 0.0, **{column: "0.0" for column in LINE_ENDS}},
                     {"load": "if r.load > accumulator.load then r.load else accumulator.load",
                      **{column: f"r.{column}" for column in LINE_ENDS}})
            + f"  |> map(fn: (r) => ({{{quoted('Load')}: r.load, {ends}}}))\n")


def link_dots(layer=None, extra=CARGO, only=""):
    """Every link at a third of its way, where the bridge puts the dot that
    tells about it: all its cargo in one row, with the load of the fullest."""
    return (NEWEST_TIME + link_rows(extra, only, at=POINT) + on_layer(layer) + in_language()
            + folded(["company_name", "origin", "destination"],
                     {"load": 0.0, "waiting": 0, "lon": 0.0, "lat": 0.0, "cargo": '""'},
                     {"load": "if r.load > accumulator.load then r.load else accumulator.load",
                      "waiting": "accumulator.waiting + r.waiting", "lon": "r.lon", "lat": "r.lat",
                      "cargo": 'if accumulator.cargo == "" then r.cargo else accumulator.cargo + ", " + r.cargo'}))


def link_layers(layer=None, extra=CARGO, only=""):
    """The two layers of a map that show the links: the lines, and the dots that tell about them."""
    return [
        {"kind": "lines", "name": "Cargo links", "config": marker("circle", None, "Load", 5, 5, 1, stroke=3),
         "query": link_lines(layer, extra, only)},
        {"kind": "markers", "name": "Links", "config": marker("circle", None, "Load", 5, 5, 1),
         "query": link_dots(layer, extra, only)
                  + shown([("From", "r.origin"), ("To", "r.destination"), ("Cargo", "r.cargo"),
                           ("Load", "r.load"), ("Waiting", "float(v: r.waiting)")])}]


def map_fields():
    """How the columns the layers of a map show are drawn and written, by name."""
    def unit(name):
        return {"id": "unit", "value": name}

    def by_steps(steps):
        return [{"id": "color", "value": {"mode": "thresholds"}},
                {"id": "thresholds", "value": {"mode": "absolute", "steps": steps}}]

    def scheme(name):
        return [{"id": "color", "value": {"mode": name}}, {"id": "min", "value": 0}]

    return [
        (L("Rating"), [unit("percent"), {"id": "min", "value": 0}, {"id": "max", "value": 100}]
         + by_steps(RATING_STEPS)),
        (L("Waiting"), [unit("short")] + scheme("continuous-YlRd")),
        (L("Vehicles"), scheme("continuous-BlPu") + [{"id": "max", "value": 1}]),
        (L("Share"), [unit("percentunit"), {"id": "min", "value": 0}, {"id": "max", "value": 1}]
         + by_steps(SHARE_STEPS)),
        (L("State"), [{"id": "mappings", "value": state_names()}] + by_steps(STATE_STEPS)),
        # The load of a link, which only a game with cargo distribution shows.
        *([(L("Load"), [unit("percentunit"), {"id": "min", "value": 0}] + by_steps(LOAD_STEPS))] * CARGODIST),
        (L("Profit last year"), [unit(MONEY)]), (L("Reliability"), [unit("percent")]),
        (L("Years left"), [{"id": "decimals", "value": 1}]),
        (L("Produced per year"), [unit("short")]), (L("Generated per year"), [unit("short")]),
        (L("Carried"), [unit("short")]), (L("Population"), [unit("short")]),
        (L("Line"), link("openttd-line", "oneline")),
        (L("Station"), link("openttd-station", "onestation")), (L("Town"), link("openttd-opportunities", "town")),
        (L("Industry"), link("openttd-opportunities", "town")), (L("Vehicle"), link("openttd-fleet", "vehicle"))]


def world_map():
    d = Dashboard(
        "openttd-map", "OpenTTD Map",
        "Where on the map the problems are: full and badly rated stations, towns and industries nobody "
        "carries anything from, and vehicles that lose money, break down or are worn out. Shows the newest "
        "savegame. Needs the savegame reader with a map directory (OTTD_SAVE_DIR and OTTD_MAP_DIR).",
        ["layer", "cargo", "stype", "type", "vehby", "towncargo", "icargo", "mapversion"])
    year = ["produced_year", "transported_year"]
    vehicle_keys = ["company_name", "vehicle_type", "vehicle", "line", "cargo"]

    # --- what each layer shows -------------------------------------------------
    def town_points(layer=None):
        # The position and what a town generates come from one measurement,
        # the population, where the bridge knows it, from another: a town has
        # a row of each, which are folded into one.
        wanted = " or ".join(f'r._field == "{f}"' for f in year + ["lon", "lat"])
        columns = year + ["population", "lon", "lat"]
        return (NEWEST_TIME + NEWEST
                + f'  |> filter(fn: (r) => r.game == "${{game}}" and ((r._measurement == "{TOWN}"'
                  f' and r.cargo == "${{towncargo}}" and ({wanted}))'
                  ' or (r._measurement == "openttd_town" and r._field == "population")))\n'
                + ONE_TABLE + on_layer(layer) + as_floats(year + ["population"])
                + '  |> group(columns: ["town", "town_id"])\n'
                  "  |> reduce(\n"
                  f'      identity: {{{", ".join(f"{c}: 0.0" for c in columns)}, placed: false}},\n'
                  "      fn: (r, accumulator) => ({\n"
                + "".join(f"          {c}: if exists r.{c} then r.{c} else accumulator.{c},\n" for c in columns)
                + "          placed: accumulator.placed or exists r.lon,\n"
                  "      }),\n  )\n  |> group()\n"
                  "  |> filter(fn: (r) => r.placed)\n"
                  "  |> map(fn: (r) => ({r with share: if r.produced_year > 0.0 then"
                  " r.transported_year / r.produced_year else 0.0}))\n")

    def industry_points(layer=None):
        return (placed(IND, year, layer, ICARGO, company=False)
                + gathered(["industry", "industry_id"], year)
                + "  |> map(fn: (r) => ({r with share: if r.produced_year > 0.0 then "
                  "r.transported_year / r.produced_year else 0.0}))\n")

    # --- the numbers above the map --------------------------------------------
    d.stat("Poor ratings", 0,
           station_points() + '  |> filter(fn: (r) => r.rating < 38.0)\n  |> count(column: "rating")\n',
           "Stations whose worst rating for the selected cargo is below 38 %, which the game calls poor "
           "or worse.", no_value="0", thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Waiting now", 3, latest(STATION_CARGO, ["waiting"], CARGO, where=STATION_TYPE) + "  |> sum()\n",
           "Units of the selected cargo waiting at the selected stations.", unit="short", no_value="0")
    d.stat("Towns without service", 6,
           town_points() + '  |> filter(fn: (r) => r.transported_year == 0.0)\n'
                           '  |> count(column: "produced_year")\n',
           "Towns that generated the cargo chosen under Towns by in the last twelve months and had none "
           "of it carried.", no_value="0")
    d.stat("Industries without service", 9,
           industry_points() + '  |> filter(fn: (r) => r.transported_year == 0.0)\n'
                               '  |> count(column: "produced_year")\n',
           "Industries that produced the selected cargo in the last twelve months and had none of it "
           "carried.", no_value="0")
    d.stat("Vehicles losing money", 12,
           pivoted(VEH, ["profit_last_year", "age_days"], vehicle_keys, TYPE)
           + f"  |> filter(fn: (r) => r.profit_last_year < 0 and r.age_days >= {VEHICLE_YOUNG})\n"
             '  |> count(column: "age_days")\n',
           "Vehicles at least two years old that made a loss in the last finished game year.",
           no_value="0", thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("Past their lifespan", 15,
           pivoted(VEH, ["age_days", "max_age_days"], vehicle_keys, TYPE)
           + '  |> filter(fn: (r) => r.age_days >= r.max_age_days)\n  |> count(column: "age_days")\n',
           "Vehicles older than their design life. Their reliability keeps falling until they are replaced.",
           no_value="0", thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Broken down now", 18,
           latest(VEH, ["broken_down"], TYPE) + "  |> filter(fn: (r) => r._value > 0)\n  |> count()\n",
           "Vehicles standing still with a breakdown at the moment of the snapshot.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.snapshot_age()

    # --- the map ------------------------------------------------------------
    layers = [
        {"kind": "heatmap", "name": "Waiting heat map", "config": heat("Waiting", 14),
         "query": placed(STATION_CARGO, ["waiting"], "waiting", CARGO, where=STATION_TYPE)
                  + shown([("Waiting", "r.waiting")])},
        {"kind": "heatmap", "name": "Traffic heat map", "config": heat("Vehicles", 9),
         "query": placed(VEH, ["capacity"], "traffic", TYPE) + shown([("Vehicles", "1.0")])},
        routes_layer("routes"), legs_layer("routes"), *(link_layers("links") if CARGODIST else []),
        {"kind": "markers", "name": "Industries", "config": marker("triangle", "Produced per year", "Share", 5, 16),
         "query": industry_points("industries")
                  + shown([("Industry", "r.industry"), ("Cargo", "r.cargo"),
                             ("Produced per year", "r.produced_year"), ("Carried", "r.transported_year"),
                             ("Share", "r.share")])},
        {"kind": "markers", "name": "Towns", "config": marker("square", "Generated per year", "Share", 5, 20),
         "query": town_points("towns")
                  + shown([("Town", "r.town"), ("Population", "r.population"),
                             ("Generated per year", "r.produced_year"), ("Carried", "r.transported_year"),
                             ("Share", "r.share")])},
        stations_layer("stations"), vehicles_layer("vehicles"),
    ]

    d.worldmap(
        "Map", 0, 3, 16, 19,
        "The game map as the newest savegame has it, with the layers chosen above. Circles are stations: "
        "the larger, the more is waiting; the colour is the worst rating. Squares are towns and triangles "
        "industries: the larger, the more they produce; red ones have nothing carried away, amber ones "
        "less than half. Stars are vehicles, coloured by what Vehicles by says. Lines are the routes: along "
        "the rails and roads from each stop of a line to the next, straight for ships and aircraft. Red "
        "ones lost money last year, amber ones have a losing vehicle or are too new to judge. "
        + ("Cargo links are the links of the game's cargo distribution, straight from a station to the "
           "next one a vehicle stops at, coloured like the game's own link graph: red ones have more to "
           "carry than fits, amber ones are nearly full. The dot a third of the way along tells about the "
           "link that starts at the nearer station. " if CARGODIST else "")
        + "The heat maps show where cargo piles up and where vehicles crowd. Point at anything for its "
          "numbers, at the dot on a route for the line; scroll to zoom.",
        layers, map_fields())

    # --- the lists beside it ------------------------------------------------
    d.table(
        "Stations to look at", 16, 3, 8, 7,
        station_points() + '  |> sort(columns: ["waiting"], desc: true)\n',
        "The selected stations, fullest first, with their worst rating for the selected cargo. "
        "Click a name for the station's details.",
        [("station", "Station", None, link("openttd-station", "onestation")),
         ("waiting", "Waiting", "short", width(85)), ("rating", "Rating", "percent", gauge(RATING_STEPS))])
    untouched = "  |> filter(fn: (r) => r.transported_year == 0.0)\n"
    d.table(
        "Nothing carried away", 16, 10, 8, 6,
        NEWEST_TIME
        + "towns = " + town_points().removeprefix(NEWEST_TIME).replace("\n", "\n  ").rstrip() + "\n  " + untouched
        + f"    |> map(fn: (r) => ({{name: r.town, cargo: {cargo_of(chr(34) + '${towncargo}' + chr(34))}, "
          "produced_year: r.produced_year}))\n\n"
        + "industries = " + industry_points().removeprefix(NEWEST_TIME).replace("\n", "\n  ").rstrip() + "\n  "
        + untouched
        + "    |> map(fn: (r) => ({name: r.industry, cargo: r.cargo, produced_year: r.produced_year}))\n\n"
          "union(tables: [towns, industries])\n  |> group()\n"
          '  |> sort(columns: ["produced_year"], desc: true)\n  |> limit(n: 200)\n',
        "Towns and industries that produced something in the last twelve months and had none of it "
        "carried, largest first. Towns count the cargo chosen under Towns by.",
        [("name", "Place", None, link("openttd-opportunities", "town")), ("cargo", "Cargo", None, width(110)),
         ("produced_year", "Per year", "short", width(90))])
    d.table(
        "Vehicles to look at", 16, 16, 8, 6,
        vehicle_points() + "  |> filter(fn: (r) => r.state < 2.0)\n"
                           '  |> sort(columns: ["state", "profit_last_year"])\n',
        "Vehicles that need attention or are worth watching by what Vehicles by says: a loss last year, "
        "low reliability or little life left.",
        [("vehicle", "Vehicle", None, link("openttd-fleet", "vehicle")),
         ("line", "Line", None, link("openttd-line", "oneline")),
         ("profit_last_year", "Profit last year", MONEY, COLOR_TEXT + width(120)),
         ("state", "State", None, width(125) + [{"id": "mappings", "value": state_names()},
                                                {"id": "custom.cellOptions", "value": {"type": "color-text"}}])])
    return d


# =============================================================================
# Capacity: where a line needs more vehicles and where it has too many
# =============================================================================

def let(name, flux):
    """Flux that gives the stream ``flux`` a name, for the rest of the query to build on."""
    return f"{name} = " + flux.rstrip("\n").replace("\n", "\n  ") + "\n\n"


def newest(measurement, fields, extra="", company=True):
    """One table of the newest snapshot, after ``NEWEST_TIME``: a row per
    series and a column per field, in the numbers the bridge wrote."""
    return source(measurement, fields, extra, company, convert=False, rng=NEWEST) + ONE_TABLE


def folded(keys, identity, step):
    """Flux that makes one row of the rows that share ``keys``: ``identity`` is
    where a column starts and ``step`` what a row makes of it, both by column."""
    return (f"  |> group(columns: {json.dumps(keys)})\n"
            "  |> reduce(\n"
            f"      identity: {{{', '.join(f'{c}: {v}' for c, v in identity.items())}}},\n"
            "      fn: (r, accumulator) => ({\n"
            + "".join(f"          {c}: {v},\n" for c, v in step.items())
            + "      }),\n  )\n  |> group()\n")


def summed(*columns):
    """The ``step`` of :func:`folded` that adds a column up."""
    return {c: f"accumulator.{c} + r.{c}" for c in columns}


def whichever(*columns):
    """The ``step`` of :func:`folded` for rows of two kinds: a column keeps
    the value of the row that has it."""
    return {c: f"if exists r.{c} then r.{c} else accumulator.{c}" for c in columns}


#: How a line stands: the number the queries give it, what it is called and its colour.
VERDICTS = (("Far behind", RED), ("More vehicles", AMBER), ("Fine", OK), ("Could spare some", BLUE))
#: A line is behind when this many loads of its whole fleet wait at its stops,
#: or when one of them is rated below what the game calls mediocre, and far
#: behind from this many loads.
BEHIND_LOADS, BEHIND_RATING, FAR_BEHIND_LOADS = 1.0, 38, 5.0
#: It could spare a vehicle when hardly anything waits, its stops are rated
#: good and the vehicles were mostly empty when the game was saved.
SPARE_LOADS, SPARE_RATING, SPARE_USE = 0.1, 62, 0.3


def line_loads(chosen):
    """Flux that defines ``carried``, a row for every stop of a line and cargo
    the line carries with what waits there, and ``loads``, a row per line and
    cargo: its vehicles and what waits for them at all its stops together.

    A line is tied to its stops by its legs and to the cargo by its vehicles,
    so a line that carries two cargoes has two rows. A pile at a stop that
    several lines call at is split between them by what their vehicles hold."""
    line = ["company_name", "line", "cargo"]
    called = "legs |> map(fn: (r) => ({{company_name: r.company_name, line: r.line, station: r.{}}}))"
    return (
        NEWEST_TIME
        + let("fleet", newest(VEH, ["capacity", "load"], chosen)
              + folded(["company_name", "vehicle_type"] + line[1:], {"vehicles": 0, "capacity": 0, "load": 0},
                       {"vehicles": "accumulator.vehicles + 1", **summed("capacity", "load")})
              + "  |> filter(fn: (r) => r.capacity > 0)\n")
        + let("legs", newest(LEG, ["vehicles"], chosen))
        + let("calls", f"union(tables: [\n    {called.format('origin')},\n    {called.format('destination')},\n])\n"
              '  |> group(columns: ["company_name", "line", "station"])\n  |> limit(n: 1)\n  |> group()\n')
        # A station is known by its name alone: an oil rig belongs to no company.
        + let("piles", newest(STATION_CARGO, ["waiting", "rating", "days_since_pickup"], company=False)
              + '  |> keep(columns: ["station", "cargo", "waiting", "rating", "days_since_pickup"])\n')
        + let("stops", 'join(tables: {stop: join(tables: {call: calls, pile: piles}, on: ["station"]), fleet: fleet},'
                       f" on: {json.dumps(line)})\n")
        # Lines that share a stop share its pile, by what their vehicles hold.
        + let("serving", 'stops\n  |> group(columns: ["station", "cargo"])\n  |> sum(column: "capacity")\n'
                         '  |> group()\n  |> rename(columns: {capacity: "serving"})\n')
        + let("carried", 'join(tables: {stop: stops, all: serving}, on: ["station", "cargo"])\n'
                         "  |> map(fn: (r) => ({r with share: float(v: r.waiting) * float(v: r.capacity)"
                         " / float(v: r.serving)}))\n")
        + let("waits", "carried\n" + folded(
            line, {"waiting": 0.0, "rating": 1000},
            {"waiting": "accumulator.waiting + r.share",
             "rating": "if r.rating < accumulator.rating then r.rating else accumulator.rating"}))
        + let("loads", "union(tables: [fleet, waits])\n" + folded(
            line, {"vehicle_type": '""', "vehicles": 0, "capacity": 0, "load": 0, "waiting": 0.0, "rating": -1},
            whichever("vehicle_type", "vehicles", "capacity", "load", "waiting", "rating"))
              + "  |> filter(fn: (r) => r.vehicles > 0)\n"
                "  |> map(fn: (r) => ({r with\n"
                "      fills: r.waiting / float(v: r.capacity),\n"
                "      use: float(v: r.load) / float(v: r.capacity),\n"
                f"      cargo: {cargo_of()},\n"
                "  }))\n"
                "  |> map(fn: (r) => ({r with\n"
                f"      verdict: if r.fills >= {FAR_BEHIND_LOADS} then 0\n"
                f"          else if r.fills >= {BEHIND_LOADS} or (r.rating >= 0 and r.rating < {BEHIND_RATING}) then 1\n"
                f"          else if r.vehicles > 1 and r.fills < {SPARE_LOADS} and r.use < {SPARE_USE}"
                f" and r.rating >= {SPARE_RATING} then 3 else 2,\n"
                '      place: r.line + " · " + r.cargo,\n'
                "  }))\n"))


#: What a link is coloured by: the larger of what it carried and what the game
#: plans to send over it, as a share of what its vehicles could have carried.
LOAD_STEPS = [{"color": OK, "value": None}, {"color": AMBER, "value": 0.8}, {"color": RED, "value": 1}]
#: From this load on a link has more to carry than fits, and from this one little room is left.
OVERLOADED, NEARLY_FULL = 1.0, 0.8
LINK_FIELDS = ["capacity", "usage", "planned", "waiting", "travel_days", "linked"]


def in_language():
    """Flux that puts the cargo of rows read with :func:`newest` into the dashboard's language."""
    return "" if LANG == "en" else f"  |> map(fn: (r) => ({{r with cargo: {cargo_of()}}}))\n"


def link_rows(extra="", only="", company=True, at=()):
    """The links the game has in the newest snapshot, after ``NEWEST_TIME``: a
    row each, with ``load``, what the game's link graph overlay colours it by,
    and ``full``, the share of its capacity that was used. ``only`` is a
    condition on the stations at its ends, ``at`` the columns that place it on
    the map."""
    placed_at = "".join(f" and exists r.{column}" for column in at)
    return (newest(CARGO_LINK, LINK_FIELDS + list(at), extra, company)
            + f"  |> filter(fn: (r) => r.linked == 1{placed_at}{' and (' + only + ')' if only else ''})\n"
            + "  |> map(fn: (r) => ({r with busiest: if r.planned > r.usage then r.planned else r.usage}))\n"
              "  |> map(fn: (r) => ({r with\n"
              "      load: if r.capacity > 0 then float(v: r.busiest) / float(v: r.capacity) else 0.0,\n"
              "      full: if r.capacity > 0 then float(v: r.usage) / float(v: r.capacity) else 0.0,\n"
              "  }))\n")


def line_links(chosen):
    """What :func:`line_loads` is for a game with cargo distribution, where
    cargo waits for one particular next station. Flux that defines ``carried``,
    a row for every link a line serves with what waits for it, and ``loads``,
    a row per line and cargo.

    A line is tied to the links by its hops and to the cargo by its vehicles.
    What waits for a link several lines serve is split between them by what
    their vehicles hold, and so is the cargo at their stops that waits for
    any station."""
    line = ["company_name", "line", "cargo"]
    lowest = "if r.rating < accumulator.rating then r.rating else accumulator.rating"
    numbers = {"vehicle_type": '""', "vehicles": 0, "capacity": 0, "load": 0, "routed": 0.0, "room": 0,
               "usage": 0, "planned": 0, "busy": 0.0, "loose": 0.0, "rating": -1}
    return (
        NEWEST_TIME
        + let("fleet", newest(VEH, ["capacity", "load"], chosen)
              + folded(["company_name", "vehicle_type"] + line[1:], {"vehicles": 0, "capacity": 0, "load": 0},
                       {"vehicles": "accumulator.vehicles + 1", **summed("capacity", "load")})
              + "  |> filter(fn: (r) => r.capacity > 0)\n")
        + let("hops", newest(HOP, ["vehicles"], chosen)
              + '  |> keep(columns: ["company_name", "line", "origin", "destination"])\n')
        # A link is known by its stations and cargo alone, whoever owns them.
        + let("links", link_rows(company=False)
              + '  |> keep(columns: ["origin", "destination", "cargo", "capacity", "usage", "planned", "waiting",'
                ' "load"])\n'
                '  |> rename(columns: {capacity: "room", waiting: "queued", load: "busy"})\n')
        + let("served", 'join(tables: {hop: join(tables: {hop: hops, fleet: fleet}, on: ["company_name", "line"]),'
                        ' link: links}, on: ["origin", "destination", "cargo"])\n')
        + let("sharing", 'served\n  |> group(columns: ["origin", "destination", "cargo"])\n'
                         '  |> sum(column: "capacity")\n  |> group()\n  |> rename(columns: {capacity: "serving"})\n')
        + let("carried", 'join(tables: {link: served, all: sharing}, on: ["origin", "destination", "cargo"])\n'
                         "  |> map(fn: (r) => ({r with share: float(v: r.queued) * float(v: r.capacity)"
                         " / float(v: r.serving)}))\n")
        # What waits for any station is taken by whichever line comes first.
        + let("calls", 'hops\n  |> group(columns: ["company_name", "line", "origin"])\n  |> limit(n: 1)\n'
                       "  |> group()\n"
                       "  |> map(fn: (r) => ({company_name: r.company_name, line: r.line, station: r.origin}))\n")
        + let("piles", newest(STATION_CARGO, ["unrouted", "rating"], company=False)
              + '  |> keep(columns: ["station", "cargo", "unrouted", "rating"])\n')
        + let("stops", 'join(tables: {stop: join(tables: {call: calls, pile: piles}, on: ["station"]), fleet: fleet},'
                       f" on: {json.dumps(line)})\n")
        + let("calling", 'stops\n  |> group(columns: ["station", "cargo"])\n  |> sum(column: "capacity")\n'
                         '  |> group()\n  |> rename(columns: {capacity: "serving"})\n')
        + let("spread", 'join(tables: {stop: stops, all: calling}, on: ["station", "cargo"])\n'
                        "  |> map(fn: (r) => ({r with share: float(v: r.unrouted) * float(v: r.capacity)"
                        " / float(v: r.serving)}))\n")
        + let("routed", "carried\n" + folded(
            line, {"routed": 0.0, "room": 0, "usage": 0, "planned": 0, "busy": 0.0},
            {"routed": "accumulator.routed + r.share", **summed("room", "usage", "planned"),
             "busy": "if r.busy > accumulator.busy then r.busy else accumulator.busy"}))
        + let("unrouted", "spread\n" + folded(
            line, {"loose": 0.0, "rating": 1000}, {"loose": "accumulator.loose + r.share", "rating": lowest}))
        + let("loads", "union(tables: [fleet, routed, unrouted])\n" + folded(line, numbers, whichever(*numbers))
              + "  |> filter(fn: (r) => r.vehicles > 0)\n"
                "  |> map(fn: (r) => ({r with\n"
                "      waiting: r.routed + r.loose,\n"
                "      fills: (r.routed + r.loose) / float(v: r.capacity),\n"
                # What the game measured on the links over months says more
                # than the one moment of the snapshot.
                "      use: if r.room > 0 then float(v: r.usage) / float(v: r.room)"
                " else float(v: r.load) / float(v: r.capacity),\n"
                "      plan: if r.room > 0 then float(v: r.planned) / float(v: r.room) else 0.0,\n"
                f"      cargo: {cargo_of()},\n"
                "  }))\n"
                "  |> map(fn: (r) => ({r with\n"
                f"      verdict: if r.fills >= {FAR_BEHIND_LOADS} then 0\n"
                f"          else if r.fills >= {BEHIND_LOADS} or (r.rating >= 0 and r.rating < {BEHIND_RATING}) then 1\n"
                f"          else if r.vehicles > 1 and r.fills < {SPARE_LOADS} and r.use < {SPARE_USE}"
                f" and r.rating >= {SPARE_RATING} then 3 else 2,\n"
                '      place: r.line + " · " + r.cargo,\n'
                "  }))\n"))


def capacity():
    if CARGODIST:
        return capacity_of_links()
    d = Dashboard(
        "openttd-capacity", "OpenTTD Capacity",
        "Where a line needs more vehicles and where it has more than it fills. Every line is set against "
        "what waits at its stops: the cargo it carries, how the stops are rated for it and how full its "
        "vehicles were when the game was saved. Needs the savegame reader with a map (OTTD_SAVE_DIR and "
        "OTTD_MAP_DIR), as the stops of a line come with its route.", ["type", "line"])
    chosen = TYPE + ' and r.line =~ /(?i)${line:regex}/'
    loads = line_loads(chosen)
    verdicts = [{"type": "value", "options": {
        str(value): {"text": L(text), "color": color, "index": value}
        for value, (text, color) in enumerate(VERDICTS)}}]
    no_rating = [{"type": "value", "options": {"-1": {"text": "–", "index": 0}}}]
    top = '  |> sort(columns: ["{}"], desc: {})\n  |> limit(n: {})\n'

    d.stat("Lines and cargoes", 0, loads + 'loads\n  |> count(column: "vehicles")\n',
           "Lines with vehicles that carry something, counted once for every cargo they carry.", no_value="0")
    d.stat("Far behind", 3,
           loads + 'loads\n  |> filter(fn: (r) => r.verdict == 0)\n  |> count(column: "vehicles")\n',
           f"Lines with {FAR_BEHIND_LOADS:.0f} or more loads of their whole fleet waiting at their stops.",
           no_value="0", thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("Too few vehicles", 6,
           loads + 'loads\n  |> filter(fn: (r) => r.verdict == 1)\n  |> count(column: "vehicles")\n',
           f"Lines with at least a whole fleet's load waiting at their stops, or with a stop rated below "
           f"{BEHIND_RATING} % for their cargo.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Could spare some", 9,
           loads + 'loads\n  |> filter(fn: (r) => r.verdict == 3)\n  |> count(column: "vehicles")\n',
           f"Lines with several vehicles, less than {SPARE_LOADS * 100:.0f} % of a fleet's load waiting, every "
           f"stop rated {SPARE_RATING} % or better and vehicles less than {SPARE_USE * 100:.0f} % full when the "
           "game was saved.",
           no_value="0", thresholds=[{"color": "text", "value": None}, {"color": BLUE, "value": 1}])
    d.stat("In use", 12,
           loads + "loads\n" + folded([], {"load": 0, "capacity": 0}, summed("load", "capacity"))
           + "  |> map(fn: (r) => ({_value: if r.capacity > 0 then float(v: r.load) / float(v: r.capacity) else 0.0}))\n",
           "Share of that capacity that was loaded when the game was saved. Vehicles that carry cargo one "
           "way and return empty cannot get much above half.", unit="percentunit", decimals=0)
    d.stat("Furthest behind", 15,
           loads + "loads\n" + top.format("fills", "true", 1) + '  |> keep(columns: ["place"])\n',
           "The line with the most cargo waiting at its stops for what its vehicles hold.", text_field="place")
    d.stat("Emptiest", 18,
           loads + "loads\n  |> filter(fn: (r) => r.vehicles > 1)\n" + top.format("use", "false", 1)
           + '  |> keep(columns: ["place"])\n',
           "The line with several vehicles that were the emptiest when the game was saved.", text_field="place")
    d.snapshot_age()

    d.bars("Most waiting for what the line holds", 0, 3, 7, 10,
           loads + "loads\n" + top.format("fills", "true", 12)
           + f'  |> map(fn: (r) => ({{place: r.place, {quoted("Fleet loads waiting")}: r.fills}}))\n',
           "The 12 lines with the most cargo at their stops, counted in loads of all their vehicles "
           "together: at 2 the whole fleet would have to load twice to clear what waits now.",
           "place", decimals=1, minimum=0,
           thresholds=[{"color": BLUE, "value": None}, {"color": AMBER, "value": BEHIND_LOADS},
                       {"color": RED, "value": FAR_BEHIND_LOADS}])
    d.table(
        "Lines and what waits for them", 7, 3, 17, 10,
        loads + "loads\n  |> map(fn: (r) => ({r with vehicle_type: transport(v: r.vehicle_type)}))\n"
        '  |> sort(columns: ["fills"], desc: true)\n  |> sort(columns: ["verdict"])\n',
        "Every line and cargo, the ones that need vehicles first. Waiting adds up the line's cargo at "
        "all its stops; a pile at a stop several lines call at is split between them by what their "
        "vehicles hold. Fleet loads is that pile in loads of all the line's vehicles together, and "
        "Lowest rating the worst among its stops.",
        [("line", "Line", None, link("openttd-line", "oneline")), ("vehicle_type", "Type", None, width(105)),
         ("cargo", "Cargo", None, width(95)), ("vehicles", "Veh.", "none", width(55)),
         ("capacity", "Capacity", "short", width(95)),
         ("use", "In use", "percentunit", width(85) + [{"id": "decimals", "value": 0}]),
         ("waiting", "Waiting", "short", width(85)),
         ("fills", "Fleet loads", "none", width(150) + [{"id": "decimals", "value": 1}] + color_text(
             [{"color": "text", "value": None}, {"color": AMBER, "value": BEHIND_LOADS},
              {"color": RED, "value": FAR_BEHIND_LOADS}])),
         ("rating", "Lowest rating", "percent",
          gauge(RATING_STEPS) + [{"id": "mappings", "value": no_rating}] + width(165)),
         ("verdict", "Verdict", None, width(150) + [{"id": "mappings", "value": verdicts},
                                                    {"id": "custom.cellOptions", "value": {"type": "color-text"}}]),
         ("company_name", "Company", None, None)])

    d.bars("Emptiest vehicles", 0, 13, 7, 9,
           loads + "loads\n  |> filter(fn: (r) => r.vehicles > 1)\n" + top.format("use", "false", 12)
           + f'  |> map(fn: (r) => ({{place: r.place, {quoted("In use")}: r.use}}))\n',
           "The 12 lines with several vehicles whose vehicles were the emptiest when the game was saved. "
           "One snapshot can catch a line at a bad moment: look at it again after the next save.",
           "place", unit="percentunit", decimals=0, minimum=0)
    d.table(
        "Stops of these lines", 7, 13, 12, 9,
        loads + "carried\n"
        f"  |> map(fn: (r) => ({{r with cargo: {cargo_of()}}}))\n"
        '  |> sort(columns: ["waiting"], desc: true)\n',
        "What waits at each stop of each line, of the cargo the line carries, the largest piles first. "
        "For this line is the part of the pile that falls to the line when other lines call there too.",
        [("station", "Station", None, link("openttd-station", "onestation")),
         ("line", "Line", None, link("openttd-line", "oneline")),
         ("cargo", "Cargo", None, width(95)), ("waiting", "Waiting", "short", width(80)),
         ("share", "For this line", "short", width(125)),
         ("rating", "Rating", "percent", gauge(RATING_STEPS)),
         ("days_since_pickup", "Days since pickup", "none", width(145))])
    d.timeseries(
        "Capacity in use", 19, 13, 5, 9,
        source(LINE, ["load", "capacity"], chosen) + WINDOW
        + '  |> group(columns: ["_time", "vehicle_type", "_field"])\n  |> sum()\n  |> group()\n'
          '  |> pivot(rowKey: ["_time", "vehicle_type"], columnKey: ["_field"], valueColumn: "_value")\n'
          "  |> map(fn: (r) => ({_time: r._time, vehicle_type: transport(v: r.vehicle_type),\n"
          "      _value: if r.capacity > 0 then float(v: r.load) / float(v: r.capacity) else 0.0}))\n"
        + wide("vehicle_type"),
        "Share of the capacity of the selected lines that was loaded at each snapshot, by vehicle type.",
        unit="percentunit", colors=TYPE_COLORS, minimum=0, maximum=1)
    return d


def capacity_of_links():
    """The Capacity dashboard of a game with cargo distribution."""
    d = Dashboard(
        "openttd-capacity", "OpenTTD Capacity",
        "Where a line needs more vehicles and where it has more than it fills, for a game with cargo "
        "distribution. Cargo there waits for one particular next station, so every line is set against "
        "what waits for the links it serves: from each of its stops to the next. How full its vehicles "
        "travel is what the game measured on those links over the last months. Needs the savegame reader "
        "(OTTD_SAVE_DIR).", ["type", "line"])
    chosen = TYPE + ' and r.line =~ /(?i)${line:regex}/'
    loads = line_links(chosen)
    verdicts = [{"type": "value", "options": {
        str(value): {"text": L(text), "color": color, "index": value}
        for value, (text, color) in enumerate(VERDICTS)}}]
    no_rating = [{"type": "value", "options": {"-1": {"text": "–", "index": 0}}}]
    top = '  |> sort(columns: ["{}"], desc: {})\n  |> limit(n: {})\n'

    d.stat("Lines and cargoes", 0, loads + 'loads\n  |> count(column: "vehicles")\n',
           "Lines with vehicles that carry something, counted once for every cargo they carry.", no_value="0")
    d.stat("Far behind", 3,
           loads + 'loads\n  |> filter(fn: (r) => r.verdict == 0)\n  |> count(column: "vehicles")\n',
           f"Lines with {FAR_BEHIND_LOADS:.0f} or more loads of their whole fleet waiting for their links.",
           no_value="0", thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("Too few vehicles", 6,
           loads + 'loads\n  |> filter(fn: (r) => r.verdict == 1)\n  |> count(column: "vehicles")\n',
           f"Lines with at least a whole fleet's load waiting for their links, or with a stop rated below "
           f"{BEHIND_RATING} % for their cargo.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Could spare some", 9,
           loads + 'loads\n  |> filter(fn: (r) => r.verdict == 3)\n  |> count(column: "vehicles")\n',
           f"Lines with several vehicles, less than {SPARE_LOADS * 100:.0f} % of a fleet's load waiting, every "
           f"stop rated {SPARE_RATING} % or better and less than {SPARE_USE * 100:.0f} % of the capacity of "
           "their links used over the last months.",
           no_value="0", thresholds=[{"color": "text", "value": None}, {"color": BLUE, "value": 1}])
    d.stat("In use", 12,
           loads + "loads\n" + folded([], {"usage": 0, "room": 0}, summed("usage", "room"))
           + "  |> map(fn: (r) => ({_value: if r.room > 0 then float(v: r.usage) / float(v: r.room) else 0.0}))\n",
           "Share of the capacity of the links of these lines that was used over the last months, as the "
           "game's link graph has it. Vehicles that carry cargo one way and return empty cannot get much "
           "above half.", unit="percentunit", decimals=0)
    d.stat("Furthest behind", 15,
           loads + "loads\n" + top.format("fills", "true", 1) + '  |> keep(columns: ["place"])\n',
           "The line with the most cargo waiting for its links for what its vehicles hold.", text_field="place")
    d.stat("Emptiest", 18,
           loads + "loads\n  |> filter(fn: (r) => r.vehicles > 1)\n" + top.format("use", "false", 1)
           + '  |> keep(columns: ["place"])\n',
           "The line with several vehicles that used the least of the capacity of its links.",
           text_field="place")
    d.snapshot_age()

    d.bars("Most waiting for what the line holds", 0, 3, 7, 10,
           loads + "loads\n" + top.format("fills", "true", 12)
           + f'  |> map(fn: (r) => ({{place: r.place, {quoted("Fleet loads waiting")}: r.fills}}))\n',
           "The 12 lines with the most cargo waiting for their links, counted in loads of all their "
           "vehicles together: at 2 the whole fleet would have to load twice to clear what waits now.",
           "place", decimals=1, minimum=0,
           thresholds=[{"color": BLUE, "value": None}, {"color": AMBER, "value": BEHIND_LOADS},
                       {"color": RED, "value": FAR_BEHIND_LOADS}])
    d.table(
        "Lines and what waits for them", 7, 3, 17, 10,
        loads + 'loads\n  |> sort(columns: ["fills"], desc: true)\n  |> sort(columns: ["verdict"])\n',
        "Every line and cargo, the ones that need vehicles first. Waiting adds up what waits for the "
        "links of the line, from each stop to the next, and its part of the cargo at its stops that "
        "waits for any station; No route is that part. What several lines could take is split between "
        "them by what their vehicles hold. Fleet loads is all of it in loads of the line's vehicles "
        "together. In use is what the game measured on the links over the last months, and Planned what "
        "the game plans to send over them, both as a share of their capacity: above 100 % the game "
        "hands the line more than it can carry.",
        [("line", "Line", None, link("openttd-line", "oneline")),
         ("cargo", "Cargo", None, width(95)), ("vehicles", "Veh.", "none", width(65)),
         ("capacity", "Capacity", "short", width(90)),
         ("use", "In use", "percentunit", width(80) + [{"id": "decimals", "value": 0}]),
         ("plan", "Planned", "percentunit", width(95) + [{"id": "decimals", "value": 0}] + color_text(
             [{"color": "text", "value": None}, {"color": AMBER, "value": OVERLOADED}])),
         ("waiting", "Waiting", "short", width(85)), ("loose", "No route", "short", width(95)),
         ("fills", "Fleet loads", "none", width(150) + [{"id": "decimals", "value": 1}] + color_text(
             [{"color": "text", "value": None}, {"color": AMBER, "value": BEHIND_LOADS},
              {"color": RED, "value": FAR_BEHIND_LOADS}])),
         ("rating", "Lowest rating", "percent",
          gauge(RATING_STEPS) + [{"id": "mappings", "value": no_rating}] + width(t(155, 160))),
         ("verdict", "Verdict", None, width(t(130, 150)) + [
             {"id": "mappings", "value": verdicts}, {"id": "custom.cellOptions", "value": {"type": "color-text"}}]),
         ("company_name", "Company", None, width(115))])

    d.bars("Emptiest links", 0, 13, 7, 9,
           loads + "loads\n  |> filter(fn: (r) => r.vehicles > 1)\n" + top.format("use", "false", 12)
           + f'  |> map(fn: (r) => ({{place: r.place, {quoted("In use")}: r.use}}))\n',
           "The 12 lines with several vehicles that used the least of the capacity of their links over "
           "the last months. A link several lines serve counts for each of them.",
           "place", unit="percentunit", decimals=0, minimum=0)
    d.table(
        "Links of these lines", 7, 13, 12, 9,
        loads + "carried\n" + in_language()
        + '  |> sort(columns: ["queued"], desc: true)\n',
        "Every link of each line, from a stop to the next, with what waits for it at the first of the "
        "two, the largest piles first. For this line is the part that falls to the line when other lines "
        "serve the link too. Load is the larger of what the link carried and what the game plans to "
        "send over it, as a share of its capacity: the colour the game's own link graph gives it.",
        [("origin", "From", None, link("openttd-station", "onestation")),
         ("destination", "To", None, link("openttd-station", "onestation")),
         ("line", "Line", None, link("openttd-line", "oneline")),
         ("cargo", "Cargo", None, width(95)), ("queued", "Waiting", "short", width(80)),
         ("share", "For this line", "short", width(135)),
         ("busy", "Load", "percentunit", gauge(LOAD_STEPS, 0, 2) + [{"id": "decimals", "value": 0}])])
    d.timeseries(
        "Capacity in use", 19, 13, 5, 9,
        source(LINE, ["load", "capacity"], chosen) + WINDOW
        + '  |> group(columns: ["_time", "vehicle_type", "_field"])\n  |> sum()\n  |> group()\n'
          '  |> pivot(rowKey: ["_time", "vehicle_type"], columnKey: ["_field"], valueColumn: "_value")\n'
          "  |> map(fn: (r) => ({_time: r._time, vehicle_type: transport(v: r.vehicle_type),\n"
          "      _value: if r.capacity > 0 then float(v: r.load) / float(v: r.capacity) else 0.0}))\n"
        + wide("vehicle_type"),
        "Share of the capacity of the selected lines that was loaded at each snapshot, by vehicle type.",
        unit="percentunit", colors=TYPE_COLORS, minimum=0, maximum=1)
    return d


# =============================================================================
# Line and Station: one of them in detail
# =============================================================================

def after_newest(definitions, query):
    """``query``, which reads the newest snapshot, with ``definitions`` it
    builds on put where they can use that snapshot too."""
    assert query.startswith(NEWEST_TIME)
    return NEWEST_TIME + definitions + query.removeprefix(NEWEST_TIME)


def with_before(layer, definitions):
    """A layer of a map whose query builds on ``definitions``."""
    return {**layer, "query": after_newest(definitions, layer["query"])}


def ends_of(legs, one="origin", other="destination"):
    """Flux for the names at both ends of the rows of the stream ``legs``, as a list."""
    return ("union(tables: [\n"
            f"    {legs} |> map(fn: (r) => ({{_value: r.{one}}})),\n"
            f"    {legs} |> map(fn: (r) => ({{_value: r.{other}}})),\n"
            '])\n  |> findColumn(fn: (key) => true, column: "_value")\n')


def line_detail():
    d = Dashboard(
        "openttd-line", "OpenTTD Line",
        "One line in detail: what it earns, how full its vehicles are, where it goes and what waits at its "
        "stops. Choose the line above, or click a line on another dashboard. Needs the savegame reader "
        "with a map (OTTD_SAVE_DIR and OTTD_MAP_DIR) for the route and the stops.", ["oneline", "mapversion"])
    one = " and r.line == ${oneline:doublequote}"
    keys = ["company_name", "vehicle_type", "line", "cargo"]
    now = pivoted(LINE, ["vehicles", "profit_last_year", "capacity", "load"], keys, one)
    stops = let("legs", newest(LEG, ["vehicles"], one)) + let("stops", ends_of("legs"))

    def total(field):
        return latest(LINE, [field], one) + "  |> sum()\n"

    d.stat("Carries", 0,
           now + f'  |> map(fn: (r) => ({{text: transport(v: r.vehicle_type) + " · " + r.cargo}}))\n  |> limit(n: 1)\n',
           "What kind of vehicles the line has and what they carry.", text_field="text")
    d.stat("Vehicles", 3, total("vehicles"), "Vehicles on the line.", no_value="0")
    d.stat("Profit last year", 6, total("profit_last_year"),
           "Profit of its vehicles in the last finished game year: income minus running costs.",
           unit=MONEY, thresholds=SIGN_STEPS)
    d.stat("This year", 9, total("profit_this_year"),
           "Profit of its vehicles in the running game year. It restarts every 1 January.",
           unit=MONEY, thresholds=SIGN_STEPS)
    d.stat("Per vehicle", 12,
           now + "  |> map(fn: (r) => ({_value: float(v: r.profit_last_year) / float(v: r.vehicles)}))\n  |> mean()\n",
           "Last year's profit divided by the number of vehicles.", unit=MONEY, thresholds=SIGN_STEPS)
    d.stat("In use", 15,
           now + "  |> map(fn: (r) => ({_value: if r.capacity > 0 then float(v: r.load) / float(v: r.capacity)"
                 " else 0.0}))\n  |> mean()\n",
           "Share of the capacity of its vehicles that was loaded when the game was saved.",
           unit="percentunit", decimals=0)
    d.stat("Stops", 18, total("stations"), "Different stations in the orders of its vehicles.", no_value="0")
    d.snapshot_age()

    d.timeseries(
        "Profit", 0, 3, 6, 10,
        source(LINE, ["profit_last_year", "profit_this_year"], one) + WINDOW
        + '  |> group(columns: ["_time", "_field"])\n  |> sum()\n  |> group()\n'
          '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
          f'  |> map(fn: (r) => ({{_time: r._time, {quoted("Last finished year")}: r.profit_last_year, '
          f'{quoted("Running year")}: r.profit_this_year}}))\n  |> sort(columns: ["_time"])\n',
        "Profit of the line at each snapshot. The last finished year changes once a game year; the running "
        "year climbs from 1 January and starts again.", unit=MONEY,
        colors={"Last finished year": BLUE, "Running year": ORANGE})
    d.worldmap(
        "Route", 6, 3, 8, 10,
        "Where the line goes, along the rails and roads, or straight for ships and aircraft. Circles are "
        "its stops: the larger, the more is waiting there; the colour is the worst rating. Stars are its "
        "vehicles: red ones lost money last year. Point at anything for its numbers.",
        [routes_layer(None, one), legs_layer(None, one),
         with_before(stations_layer(None, "", "contains(value: r.station, set: stops)"), stops),
         vehicles_layer(None, one, '"profit"')],
        map_fields(), fit=True)
    d.table(
        "Vehicles", 14, 3, 10, 10,
        pivoted(VEH, ["profit_last_year", "profit_this_year", "age_days", "reliability", "load", "capacity"],
                ["company_name", "vehicle_type", "vehicle", "line", "route", "cargo"], one)
        + "  |> map(fn: (r) => ({r with\n"
          "      age: float(v: r.age_days) / 365.25,\n"
          "      use: if r.capacity > 0 then float(v: r.load) / float(v: r.capacity) else 0.0,\n"
          "  }))\n"
          '  |> sort(columns: ["profit_last_year"])\n',
        "The vehicles of the line, the one that earned the least first. A vehicle younger than two years "
        "has not had a full year to earn anything yet.",
        [("vehicle", "Vehicle", None, link("openttd-fleet", "vehicle")),
         ("profit_last_year", "Profit last year", MONEY, COLOR_TEXT),
         ("profit_this_year", "This year", MONEY, COLOR_TEXT),
         ("age", "Age (years)", "none", width(110) + [{"id": "decimals", "value": 1}]),
         ("reliability", "Reliability", "percent", width(115)),
         ("use", "In use", "percentunit", width(90) + [{"id": "decimals", "value": 0}])])

    d.timeseries(
        "Capacity in use", 0, 13, 6, 9,
        source(LINE, ["load", "capacity"], one) + WINDOW
        + '  |> group(columns: ["_time", "_field"])\n  |> sum()\n  |> group()\n'
          '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
          f'  |> map(fn: (r) => ({{_time: r._time, {quoted("In use")}: if r.capacity > 0 then'
          " float(v: r.load) / float(v: r.capacity) else 0.0}))\n"
          '  |> sort(columns: ["_time"])\n',
        "Share of the capacity of its vehicles that was loaded at each snapshot. One snapshot can catch the "
        "line at a bad moment; the run of them shows how full it travels.",
        unit="percentunit", minimum=0, maximum=1, colors={"In use": BLUE}, legend=False)
    if CARGODIST:
        line_waiting_by_link(d, one)
        return d
    d.timeseries(
        "Waiting at its stops", 6, 13, 8, 9,
        NEWEST_TIME + stops
        + let("cargoes", newest(VEH, ["capacity"], one)
              + '  |> findColumn(fn: (key) => true, column: "cargo")\n')
        + source(STATION_CARGO, ["waiting"], company=False)
        + "  |> filter(fn: (r) => contains(value: r.station, set: stops)"
          " and contains(value: r.cargo, set: cargoes))\n" + WINDOW
        + '  |> group(columns: ["_time", "station"])\n  |> sum()\n' + wide("station"),
        "What waits at each of its stops at each snapshot, of the cargo the line carries. A pile that "
        "keeps growing needs more or bigger vehicles.", unit="short", minimum=0)
    d.table(
        "Stops", 14, 13, 10, 9,
        line_loads(one) + "carried\n"
        f"  |> map(fn: (r) => ({{r with cargo: {cargo_of()}}}))\n"
        '  |> sort(columns: ["waiting"], desc: true)\n',
        "What waits at each stop, of the cargo the line carries, and how the stop is rated for it. For "
        "this line is the part of the pile that falls to the line when other lines call there too.",
        [("station", "Station", None, link("openttd-station", "onestation")),
         ("cargo", "Cargo", None, width(95)), ("waiting", "Waiting", "short", width(80)),
         ("share", "For this line", "short", width(125)),
         ("rating", "Rating", "percent", gauge(RATING_STEPS)),
         ("days_since_pickup", "Days since pickup", "none", width(145))])
    return d


def line_waiting_by_link(d, one):
    """The lower right of the Line dashboard for a game with cargo
    distribution: what waits for the links of the line, not at its stops."""
    # The table of links needs the room: the chart beside it gives some up.
    d.panels[-1]["gridPos"]["w"] = 5
    d.timeseries(
        "Waiting for its links", 5, 13, 7, 9,
        NEWEST_TIME
        + let("hops", newest(HOP, ["vehicles"], one)
              + '  |> map(fn: (r) => ({_value: r.origin + " → " + r.destination}))\n'
                '  |> findColumn(fn: (key) => true, column: "_value")\n')
        + let("cargoes", newest(VEH, ["capacity"], one)
              + '  |> findColumn(fn: (key) => true, column: "cargo")\n')
        + source(CARGO_LINK, ["waiting"], company=False)
        + '  |> filter(fn: (r) => contains(value: r.origin + " → " + r.destination, set: hops)'
          " and contains(value: r.cargo, set: cargoes))\n" + WINDOW
        + '  |> group(columns: ["_time", "origin"])\n  |> sum()\n' + wide("origin"),
        "What waits at each of its stops for the next stop of the line at each snapshot, of the cargo the "
        "line carries. Cargo that waits there for another line is not counted. A pile that keeps growing "
        "needs more or bigger vehicles.", unit="short", minimum=0)
    d.table(
        "Links", 12, 13, 12, 9,
        line_links(one) + "carried\n" + in_language()
        + '  |> sort(columns: ["queued"], desc: true)\n',
        "Every link of the line, from a stop to the next: what waits for it, and what its vehicles could "
        "carry, did carry and are planned to carry in a month, as the game's link graph has it. Load is "
        "the larger of carried and planned as a share of the capacity. Other lines that serve the same "
        "link are in these numbers too.",
        [("origin", "From", None, link("openttd-station", "onestation")),
         ("destination", "To", None, link("openttd-station", "onestation")),
         ("cargo", "Cargo", None, width(95)), ("queued", "Waiting", "short", width(80)),
         ("room", "Capacity", "short", width(100)), ("usage", "Carried", "short", width(115)),
         ("planned", "Planned", "short", width(95)),
         ("busy", "Load", "percentunit", width(100) + [{"id": "decimals", "value": 0}] + color_text(LOAD_STEPS))])


def station_detail():
    if CARGODIST:
        return station_with_links()
    d = Dashboard(
        "openttd-station", "OpenTTD Station",
        "One station in detail: what waits there, how it is rated for each cargo and which lines call "
        "there. Choose the station above, or click a station on another dashboard. Needs the savegame "
        "reader (OTTD_SAVE_DIR), with a map (OTTD_MAP_DIR) for the lines and the map.",
        ["onestation", "mapversion"])
    name = "${onestation:doublequote}"
    one = f" and r.station == {name}"
    here = f" and (r.origin == {name} or r.destination == {name})"
    calling = let("lines", newest(LEG, ["vehicles"], here) + '  |> findColumn(fn: (key) => true, column: "line")\n')

    def now(field):
        return latest(STATION_CARGO, [field], one)

    d.stat("Consists of", 0,
           latest("openttd_station", ["waiting"], one)
           + "  |> map(fn: (r) => ({text: facilityNames(v: r.facilities)}))\n",
           "What the station has: a train station, a lorry station, a bus stop, an airport, a harbour.",
           text_field="text")
    d.stat("Town", 3, latest("openttd_station", ["waiting"], one) + '  |> keep(columns: ["town"])\n',
           "The town the station belongs to.", text_field="town")
    d.stat("Waiting now", 6, now("waiting") + "  |> sum()\n",
           "Units of all cargo waiting at the station.", unit="short", no_value="0")
    d.stat("Cargo types", 9, now("waiting") + "  |> count()\n",
           "Cargoes the station has a rating for: the ones a vehicle has loaded here.", no_value="0")
    d.stat("Lowest rating", 12, now("rating") + "  |> min()\n",
           "The worst of its ratings. The share of produced cargo a station receives grows with its rating.",
           unit="percent", decimals=0, thresholds=RATING_STEPS)
    d.stat("Without pickup", 15, now("days_since_pickup") + "  |> max()\n",
           "Days since a vehicle last loaded the cargo that has waited the longest.", unit="suffix: d",
           no_value="0", thresholds=[{"color": "text", "value": None}, {"color": AMBER, "value": 30},
                                     {"color": RED, "value": 90}])
    d.stat("Lines calling", 18,
           NEWEST_TIME + newest(LEG, ["vehicles"], here)
           + '  |> distinct(column: "line")\n  |> count()\n',
           "Lines that have the station in their orders.", no_value="0")
    d.snapshot_age()

    def history(field):
        return (source(STATION_CARGO, [field], one) + WINDOW
                + '  |> group(columns: ["_time", "cargo"])\n  |> max()\n' + wide("cargo"))

    d.timeseries("Waiting by cargo", 0, 3, 8, 10, history("waiting"),
                 "What waits at the station at each snapshot, stacked by cargo. A pile that keeps growing "
                 "needs more or bigger vehicles.", unit="short", stacked=True, minimum=0)
    d.timeseries("Rating by cargo", 8, 3, 8, 10, history("rating"),
                 "How the station is rated for each cargo at each snapshot. Ratings fall when vehicles come "
                 "rarely, load slowly or are old, and below 50 % the station receives less of what is produced.",
                 unit="percent", minimum=0, maximum=100)
    d.table(
        "Cargo now", 16, 3, 8, 10,
        pivoted(STATION_CARGO, ["waiting", "rating", "days_since_pickup"],
                ["company_name", "station", "cargo"], one)
        + '  |> sort(columns: ["waiting"], desc: true)\n',
        "Every cargo the station handles: how much waits, how the station is rated for it and how long "
        "ago a vehicle last loaded it.",
        [("cargo", "Cargo", None, None), ("waiting", "Waiting", "short", width(85)),
         ("rating", "Rating", "percent", gauge(RATING_STEPS)),
         ("days_since_pickup", "Days since pickup", "none", width(140) + color_text(
             [{"color": "text", "value": None}, {"color": AMBER, "value": 30}, {"color": RED, "value": 90}]))])

    d.table(
        "Lines that call here", 0, 13, 10, 9,
        NEWEST_TIME + newest(LEG, ["vehicles", "profit_last_year"], here)
        + f"  |> map(fn: (r) => ({{r with other: if r.origin == {name} then r.destination else r.origin}}))\n"
        + folded(["company_name", "vehicle_type", "line", "cargo"], {"vehicles": 0, "profit": 0, "to": '""'},
                 {"vehicles": "r.vehicles", "profit": "r.profit_last_year",
                  "to": 'if accumulator.to == "" then r.other else accumulator.to + ", " + r.other'})
        + "  |> map(fn: (r) => ({r with\n"
          "      vehicle_type: transport(v: r.vehicle_type),\n"
          f"      cargo: {cargo_of()},\n"
          f"      profit: r.profit * {RATE},\n"
          "  }))\n"
          '  |> sort(columns: ["profit"])\n',
        "The lines that have the station in their orders, the one that earned the least first, and "
        "where their vehicles go from here. Click a line for its details.",
        [("line", "Line", None, link("openttd-line", "oneline")), ("vehicle_type", "Type", None, width(110)),
         ("cargo", "Cargo", None, width(95)), ("vehicles", "Veh.", "none", width(55)),
         ("profit", "Profit last year", MONEY, COLOR_TEXT + width(125)),
         ("to", "Next stops", None, None)])
    reach = "contains(value: r.line, set: lines)"
    d.worldmap(
        "Where its lines go", 10, 13, 8, 9,
        "The routes of the lines that call at the station, and the station itself as a circle: the larger, "
        "the more is waiting there; the colour is its worst rating. Red routes lost money last year. "
        "Point at the dot on a route for the line.",
        [with_before(routes_layer(None, "", reach), calling),
         with_before(legs_layer(None, "", reach), calling),
         stations_layer(None, one, "")],
        map_fields(), fit=True)
    d.bars("Days since the last pickup", 18, 13, 6, 9,
           now("days_since_pickup") + '  |> sort(columns: ["_value"], desc: true)\n'
           + f'  |> map(fn: (r) => ({{cargo: r.cargo, {quoted("Days since pickup")}: r._value}}))\n',
           "How long ago a vehicle last loaded each cargo. The longer, the lower the rating.",
           "cargo", minimum=0,
           thresholds=[{"color": BLUE, "value": None}, {"color": AMBER, "value": 30}, {"color": RED, "value": 90}])
    return d


def station_with_links():
    """The Station dashboard of a game with cargo distribution."""
    d = Dashboard(
        "openttd-station", "OpenTTD Station",
        "One station in detail, for a game with cargo distribution: what waits there and for which next "
        "station, how it is rated for each cargo and which lines call there. Choose the station above, "
        "or click a station on another dashboard. Needs the savegame reader (OTTD_SAVE_DIR), with a map "
        "(OTTD_MAP_DIR) for the map.", ["onestation", "mapversion"])
    name = "${onestation:doublequote}"
    one = f" and r.station == {name}"
    here = f" and (r.origin == {name} or r.destination == {name})"
    calling = let("lines", newest(LEG, ["vehicles"], here) + '  |> findColumn(fn: (key) => true, column: "line")\n')

    def now(field):
        return latest(STATION_CARGO, [field], one)

    d.stat("Consists of", 0,
           latest("openttd_station", ["waiting"], one)
           + "  |> map(fn: (r) => ({text: facilityNames(v: r.facilities)}))\n",
           "What the station has: a train station, a lorry station, a bus stop, an airport, a harbour.",
           text_field="text")
    d.stat("Town", 3, latest("openttd_station", ["waiting"], one) + '  |> keep(columns: ["town"])\n',
           "The town the station belongs to.", text_field="town")
    d.stat("Waiting now", 6, now("waiting") + "  |> sum()\n",
           "Units of all cargo waiting at the station.", unit="short", no_value="0")
    d.stat("Without a route", 9, now("unrouted") + "  |> sum()\n",
           "Units that wait for any station: the game has planned no way for them, and the next vehicle "
           "of any line takes them.", unit="short", no_value="0")
    d.stat("Lowest rating", 12, now("rating") + "  |> min()\n",
           "The worst of its ratings. The share of produced cargo a station receives grows with its rating.",
           unit="percent", decimals=0, thresholds=RATING_STEPS)
    d.stat("Without pickup", 15, now("days_since_pickup") + "  |> max()\n",
           "Days since a vehicle last loaded the cargo that has waited the longest.", unit="suffix: d",
           no_value="0", thresholds=[{"color": "text", "value": None}, {"color": AMBER, "value": 30},
                                     {"color": RED, "value": 90}])
    d.stat("Lines calling", 18,
           NEWEST_TIME + newest(HOP, ["vehicles"], here)
           + '  |> distinct(column: "line")\n  |> count()\n',
           "Lines that have the station in their orders.", no_value="0")
    d.snapshot_age()

    def history(field):
        return (source(STATION_CARGO, [field], one) + WINDOW
                + '  |> group(columns: ["_time", "cargo"])\n  |> max()\n' + wide("cargo"))

    d.timeseries("Waiting by cargo", 0, 3, 7, 10, history("waiting"),
                 "What waits at the station at each snapshot, stacked by cargo. A pile that keeps growing "
                 "needs more or bigger vehicles.", unit="short", stacked=True, minimum=0)
    d.timeseries("Rating by cargo", 7, 3, 7, 10, history("rating"),
                 "How the station is rated for each cargo at each snapshot. Ratings fall when vehicles come "
                 "rarely, load slowly or are old, and below 50 % the station receives less of what is produced.",
                 unit="percent", minimum=0, maximum=100)
    d.table(
        "Cargo now", 14, 3, 10, 10,
        pivoted(STATION_CARGO, ["waiting", "unrouted", "transfer", "supply", "rating", "days_since_pickup"],
                ["company_name", "station", "cargo"], one)
        + '  |> sort(columns: ["waiting"], desc: true)\n',
        "Every cargo the station handles. Of what waits, Transfer came from another station and changes "
        "vehicles here, and No route waits for any station. Per month is what arrives here to be carried "
        "away, as the game's link graph counts it, and Since pickup the days since a vehicle last loaded "
        "the cargo.",
        [("cargo", "Cargo", None, None), ("waiting", "Waiting", "short", width(80)),
         ("transfer", "Transfer", "short", width(95)), ("unrouted", "No route", "short", width(100)),
         ("supply", "Per month", "short", width(110)),
         ("rating", "Rating", "percent", width(105) + color_text(RATING_STEPS)),
         ("days_since_pickup", "Since pickup", "none", width(120) + color_text(
             [{"color": "text", "value": None}, {"color": AMBER, "value": 30}, {"color": RED, "value": 90}]))])

    d.table(
        "Lines that call here", 0, 13, 8, 9,
        NEWEST_TIME + newest(HOP, ["vehicles"], f" and r.origin == {name}")
        + folded(["company_name", "vehicle_type", "line", "cargo"], {"vehicles": 0, "to": '""'},
                 {"vehicles": "r.vehicles",
                  "to": 'if accumulator.to == "" then r.destination else accumulator.to + ", " + r.destination'})
        + "  |> map(fn: (r) => ({r with\n"
          "      vehicle_type: transport(v: r.vehicle_type),\n"
          f"      cargo: {cargo_of()},\n"
          "  }))\n"
          '  |> sort(columns: ["line"])\n',
        "The lines that have the station in their orders and where their vehicles go from here. A line "
        "with several cargoes is Mixed. Click a line for its details.",
        [("line", "Line", None, link("openttd-line", "oneline")), ("vehicle_type", "Type", None, width(110)),
         ("cargo", "Cargo", None, width(95)), ("vehicles", "Veh.", "none", width(65)),
         ("to", "Next stops", None, None)])
    d.table(
        "Where its cargo goes", 8, 13, 10, 9,
        NEWEST_TIME + link_rows(f" and r.origin == {name}", company=False) + in_language()
        + '  |> sort(columns: ["waiting"], desc: true)\n',
        "The links that lead from the station, one for each cargo and next station: what waits for it, "
        "and what its vehicles could carry, did carry and are planned to carry in a month, as the game's "
        "link graph has it. Load is the larger of carried and planned as a share of the capacity.",
        [("destination", "To", None, link("openttd-station", "onestation")),
         ("cargo", "Cargo", None, width(95)), ("waiting", "Waiting", "short", width(80)),
         ("capacity", "Capacity", "short", width(100)), ("usage", "Carried", "short", width(115)),
         ("planned", "Planned", "short", width(95)),
         ("load", "Load", "percentunit", width(100) + [{"id": "decimals", "value": 0}] + color_text(LOAD_STEPS))])
    reach = "contains(value: r.line, set: lines)"
    d.worldmap(
        "Where its lines go", 18, 13, 6, 9,
        "The routes of the lines that call at the station, and the station itself as a circle: the larger, "
        "the more is waiting there; the colour is its worst rating. Red routes lost money last year. "
        "Point at the dot on a route for the line.",
        [with_before(routes_layer(None, "", reach), calling),
         with_before(legs_layer(None, "", reach), calling),
         stations_layer(None, one, "")],
        map_fields(), fit=True)
    return d


# =============================================================================
# Changes: the newest savegame against an earlier one
# =============================================================================

#: The savegame to compare the newest one with, after ``NEWEST_TIME``: the last
#: one that is at least the chosen number of game years older, or the oldest
#: there is. It is looked for by the game's date, as the game stands still
#: while it is paused, and further back than the dashboard's time range.
EARLIER = (
    'saves = from(bucket: "openttd")\n'
    "  |> range(start: -90d)\n"
    '  |> filter(fn: (r) => r._measurement == "openttd_savegame" and r._field == "game_date" and r.game == "${game}")\n'
    "  |> filter(fn: (r) => r._time <= newest)\n\n"
    "today = (saves |> last() |> findRecord(fn: (key) => true, idx: 0))._value\n"
    "earlier = (saves\n"
    "  |> filter(fn: (r) => r._value <= today - ${ago} * 365)\n"
    "  |> last()\n"
    "  |> findRecord(fn: (key) => true, idx: 0))._time\n"
    "oldest = (saves |> first() |> findRecord(fn: (key) => true, idx: 0))._time\n"
    "before = if exists earlier then earlier else if exists oldest then oldest else time(v: 0)\n\n"
)


def moment(name):
    """Where :func:`source` reads from to get one savegame: the one at the Flux time ``name``."""
    return ('from(bucket: "openttd")\n'
            f"  |> range(start: {name}, stop: time(v: uint(v: {name}) + uint(v: 1000000000)))\n")


def compared(measurement, fields, keys, extra="", company=True):
    """Flux that sets the newest savegame against the earlier one: a row per
    ``keys`` with every field twice, as ``<field>_now`` and ``<field>_then``,
    and ``is_now`` and ``was`` saying in which of the two the row exists."""
    def at(name):
        return (source(measurement, fields, extra, company, convert=False, rng=moment(name)) + ONE_TABLE
                ).rstrip("\n").replace("\n", "\n    ")

    identity = {"is_now": "false", "was": "false"}
    step = {"is_now": "accumulator.is_now or r._time == newest", "was": "accumulator.was or r._time == before"}
    for field in fields:
        identity.update({f"{field}_now": 0, f"{field}_then": 0})
        step[f"{field}_now"] = f"if r._time == newest and exists r.{field} then r.{field} else accumulator.{field}_now"
        step[f"{field}_then"] = f"if r._time == before and exists r.{field} then r.{field} else accumulator.{field}_then"
    return (NEWEST_TIME + EARLIER + f"union(tables: [\n    {at('before')},\n    {at('newest')},\n])\n"
            + folded(keys, identity, step))


def changes():
    d = Dashboard(
        "openttd-changes", "OpenTTD Changes",
        "What changed: the newest savegame against one from a number of game years ago. Which lines earn "
        "less than they did, where ratings fell and piles grew, which industries produce more or less or "
        "are gone, and which towns grew. If the history does not reach that far back, the oldest savegame "
        "there is stands in. Needs the savegame reader (OTTD_SAVE_DIR).", ["ago"])
    line_keys = ["company_name", "vehicle_type", "line", "cargo"]
    lines_ = (compared(LINE, ["profit_last_year", "vehicles"], line_keys)
              + f"  |> map(fn: (r) => ({{r with\n"
                f"      profit_now: r.profit_last_year_now * {RATE},\n"
                f"      profit_then: r.profit_last_year_then * {RATE},\n"
                f"      change: (r.profit_last_year_now - r.profit_last_year_then) * {RATE},\n"
                f"      cargo: {cargo_of()},\n"
                "  }))\n")
    both = "  |> filter(fn: (r) => r.is_now and r.was)\n"
    piles = (compared(STATION_CARGO, ["waiting", "rating"], ["company_name", "station", "cargo"]) + both
             + "  |> map(fn: (r) => ({r with\n"
               f'      place: r.station + " · " + {cargo_of()},\n'
               "      rating: r.rating_now - r.rating_then,\n"
               "      waiting: r.waiting_now - r.waiting_then,\n"
               "  }))\n")
    industries = (compared(IND, ["produced_year"], ["industry", "industry_id", "industry_type", "cargo"],
                           company=False)
                  + localize(IND)
                  + "  |> map(fn: (r) => ({r with\n"
                    "      change: if r.produced_year_then > 0 then float(v: r.produced_year_now"
                    " - r.produced_year_then) / float(v: r.produced_year_then) else 0.0,\n"
                    f"      what: if not r.is_now then {quoted('Gone')} else if not r.was then {quoted('New')}"
                    ' else "",\n'
                    "  }))\n")
    towns = (compared("openttd_town", ["population"], ["town", "town_id"], company=False) + both
             + "  |> map(fn: (r) => ({r with change: r.population_now - r.population_then}))\n")
    top = '  |> sort(columns: ["{}"], desc: {})\n  |> limit(n: 12)\n'

    def counts(field):
        """How the number of something in the savegame changed."""
        return (compared(SAVE, [field], ["game"], company=False)
                + f"  |> map(fn: (r) => ({{_value: r.{field}_now - r.{field}_then}}))\n")

    d.stat("Compared over", 0,
           NEWEST_TIME + EARLIER + "saves\n  |> filter(fn: (r) => r._time == before)\n"
           "  |> map(fn: (r) => ({_value: float(v: today - r._value) / 365.25}))\n",
           "Game time between the two savegames that are compared. It is at least what Compare with "
           "says, unless the history is shorter than that.", unit="suffix: yr", decimals=1,
           no_value="No snapshot")
    d.stat("Line profit", 3, lines_ + '  |> sum(column: "change")\n',
           "How the profit of all lines in the last finished year changed between the two savegames.",
           unit=MONEY, thresholds=SIGN_STEPS, no_value=NO_MONEY)
    d.stat("Turned to loss", 6,
           lines_ + both + "  |> filter(fn: (r) => r.profit_then >= 0 and r.profit_now < 0)\n"
                           '  |> count(column: "change")\n',
           "Lines that made a profit then and make a loss now.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("Vehicles", 9, counts("vehicles"), "How the number of vehicles changed.", no_value="0")
    d.stat("Ratings that fell", 12,
           piles + '  |> filter(fn: (r) => r.rating <= -10)\n  |> count(column: "rating")\n',
           "Station cargoes rated at least 10 points lower than then.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Industries gone", 15,
           industries + '  |> filter(fn: (r) => not r.is_now)\n  |> group(columns: ["industry_id"])\n'
                        '  |> limit(n: 1)\n  |> group()\n  |> count(column: "industry")\n',
           "Industries that produced something then and nothing in the last twelve months now: they "
           "closed, or stand idle.", no_value="0",
           thresholds=[{"color": "text", "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Population", 18,
           towns + folded([], {"new": 0, "old": 0}, {"new": "accumulator.new + r.population_now",
                                                      "old": "accumulator.old + r.population_then"})
           + "  |> map(fn: (r) => ({_value: if r.old > 0 then float(v: r.new - r.old) / float(v: r.old) else 0.0}))\n",
           "How the population of all towns together changed.", unit="percentunit", decimals=1)
    d.snapshot_age()

    def bar(title, x, y, h, rows, label, column, name, desc, unit, help, **options):
        return d.bars(title, x, y, 6, h,
                      rows + top.format(column, desc)
                      + f"  |> map(fn: (r) => ({{{label}: r.{label}, {quoted(name)}: r.{column}}}))\n",
                      help, label, unit=unit, **options)

    judged = lines_ + both
    bar("Largest profit drops", 0, 3, 10, judged + "  |> filter(fn: (r) => r.change < 0)\n", "line", "change",
        "Change", "false", MONEY,
        "The 12 lines whose profit of the last finished year fell the most between the two savegames.",
        thresholds=PROFIT_BAR_STEPS)
    bar("Largest profit gains", 6, 3, 10, judged + "  |> filter(fn: (r) => r.change > 0)\n", "line", "change",
        "Change", "true", MONEY,
        "The 12 lines whose profit of the last finished year rose the most between the two savegames.",
        thresholds=PROFIT_BAR_STEPS)
    d.table(
        "Lines then and now", 12, 3, 12, 10,
        lines_ + "  |> map(fn: (r) => ({r with\n"
                 f"      what: if not r.is_now then {quoted('Gone')} else if not r.was then {quoted('New')}"
                 ' else "",\n'
                 "  }))\n"
                 '  |> sort(columns: ["change"])\n',
        "Every line in either savegame, the one that lost the most profit first. A line that was renamed "
        "shows as one that is gone and one that is new.",
        [("line", "Line", None, link("openttd-line", "oneline")),
         ("cargo", "Cargo", None, width(95)), ("vehicles_then", "Veh. then", "none", width(105)),
         ("vehicles_now", "Veh. now", "none", width(95)),
         ("profit_then", "Profit then", MONEY, COLOR_TEXT + width(115)),
         ("profit_now", "Profit now", MONEY, COLOR_TEXT + width(115)),
         ("change", "Change", MONEY, COLOR_TEXT + width(115)), ("what", "Status", None, width(85)),
         ("company_name", "Company", None, None)])

    bar("Ratings that fell most", 0, 13, 9, piles + "  |> filter(fn: (r) => r.rating < 0)\n", "place", "rating",
        "Rating change", "false", "none",
        "The 12 station cargoes whose rating fell the most, in percentage points.",
        thresholds=[{"color": RED, "value": None}])
    bar("Piles that grew most", 6, 13, 9, piles + "  |> filter(fn: (r) => r.waiting > 0)\n", "place", "waiting",
        "More waiting", "true", "short",
        "The 12 station cargoes of which the most more waits now than then.", minimum=0)
    d.table(
        "Industries that changed", 12, 13, 8, 9,
        industries + "  |> filter(fn: (r) => r.what != \"\" or r.change >= 0.25 or r.change <= -0.25)\n"
                     '  |> sort(columns: ["change"])\n',
        "Industries whose production over twelve months changed by a quarter or more, and those that "
        "are gone (closed, or idle for a year) or new. The largest drop first.",
        [("industry", "Industry", None, None), ("cargo", "Cargo", None, width(85)),
         ("produced_year_then", "Then", "short", width(75)), ("produced_year_now", "Now", "short", width(65)),
         ("change", "Change", "percentunit", COLOR_TEXT + width(85) + [{"id": "decimals", "value": 0}]),
         ("what", "Status", None, width(85))])
    d.table(
        "Towns", 20, 13, 4, 9,
        towns + '  |> sort(columns: ["change"], desc: true)\n',
        "Every town with its population now and how it changed, the one that grew the most first.",
        [("town", "Town", None, link("openttd-opportunities", "town") + width(110)),
         ("population_now", "Population", "short", width(95)),
         ("change", "Change", "short", COLOR_TEXT + width(80))])
    return d


# =============================================================================
# Growth: towns and industries over time
# =============================================================================

def over_range(measurement, field, extra=""):
    """Flux, after ``SNAPSHOT``, with a row for everything the newest snapshot
    has: the ``first`` and the ``last`` value of ``field`` within the time
    range and the ``change`` between them."""
    return (source(measurement, [field], extra, company=False, convert=False)
            + "  |> reduce(\n"
              "      identity: {first: 0, last: 0, seen: 0, at: time(v: 0)},\n"
              "      fn: (r, accumulator) => ({\n"
              "          first: if accumulator.seen == 0 then r._value else accumulator.first,\n"
              "          last: r._value,\n"
              "          seen: accumulator.seen + 1,\n"
              "          at: r._time,\n"
              "      }),\n  )\n  |> group()\n"
              "  |> filter(fn: (r) => r.at == snapshot)\n"
              "  |> map(fn: (r) => ({r with change: r.last - r.first}))\n")


def growth():
    d = Dashboard(
        "openttd-growth", "OpenTTD Towns and Industries",
        "How the towns and industries of the map develop over the selected time range: which towns grow, "
        "what the industries produce and how that changes. Changes are counted from the first savegame "
        "in the time range to the newest. Needs the savegame reader (OTTD_SAVE_DIR).",
        ["nocompany", "icargo", "itype", "town"])
    named_like = ' and r.town =~ /(?i)${town:regex}/'
    made_by = ICARGO + ITYPE + ' and r.industry =~ /(?i)${town:regex}/'
    people = SNAPSHOT + over_range("openttd_town", "population", named_like)
    made = SNAPSHOT + over_range(IND, "produced_year", made_by) + localize(IND)
    totals = {"first": "accumulator.first + r.first", "last": "accumulator.last + r.last"}
    grown = (folded([], {"first": 0, "last": 0}, totals)
             + "  |> map(fn: (r) => ({_value: if r.first > 0 then float(v: r.last - r.first) / float(v: r.first)"
               " else 0.0}))\n")
    top = '  |> sort(columns: ["{}"], desc: {})\n  |> limit(n: {})\n'
    place = 'place: r.industry + " · " + r.cargo'

    def largest(measurement, field, extra, column, company=False):
        """Flux for the history of the six that are the largest now."""
        rows = source(measurement, [field], extra, company=company, convert=False)
        return (SNAPSHOT + "largest = " + rows.replace("\n", "\n  ").rstrip()
                + "\n    |> filter(fn: (r) => r._time == snapshot)\n    |> group()\n"
                  '    |> sort(columns: ["_value"], desc: true)\n    |> limit(n: 6)\n'
                  f'    |> findColumn(fn: (key) => true, column: "{column}")\n\n'
                + rows + f"  |> filter(fn: (r) => contains(value: r.{column}, set: largest))\n" + WINDOW)

    d.stat("Population", 0, people + '  |> sum(column: "last")\n',
           "People living in the selected towns.", unit="short", no_value="0")
    d.stat("Population growth", 3, people + grown,
           "How the population of the selected towns changed over the time range.",
           unit="percentunit", decimals=1, thresholds=SIGN_STEPS)
    d.stat("Towns growing", 6,
           people + "  |> reduce(\n      identity: {growing: 0, total: 0},\n"
                    "      fn: (r, accumulator) => ({\n"
                    "          growing: if r.change > 0 then accumulator.growing + 1 else accumulator.growing,\n"
                    "          total: accumulator.total + 1,\n      }),\n  )\n"
           f"  |> map(fn: (r) => ({{text: string(v: r.growing) + {quoted(' of ')} + string(v: r.total)}}))\n",
           "Selected towns with more people now than at the start of the time range, of all selected towns.",
           text_field="text")
    d.stat("Fastest growing", 9, people + top.format("change", "true", 1) + '  |> keep(columns: ["town"])\n',
           "The selected town that gained the most people over the time range.", text_field="town")
    d.stat("Produced per year", 12, made + '  |> sum(column: "last")\n',
           "What the selected industries produced in the last twelve months.", unit="short", no_value="0")
    d.stat("Production change", 15, made + grown,
           "How the yearly production of the selected industries changed over the time range.",
           unit="percentunit", decimals=1, thresholds=SIGN_STEPS)
    d.stat("Industries producing", 18,
           made + '  |> group(columns: ["industry_id"])\n  |> limit(n: 1)\n  |> group()\n'
                  '  |> count(column: "industry")\n',
           "Selected industries that produced something in the last twelve months.", no_value="0")
    d.snapshot_age()

    d.timeseries(
        "Population of the six largest towns", 0, 3, 8, 10,
        largest("openttd_town", "population", named_like, "town")
        + '  |> group(columns: ["_time", "town"])\n  |> max()\n' + wide("town"),
        "People in the six largest of the selected towns at each snapshot. A town grows faster when "
        "more of its stations are served, and a city twice as fast as a town.", unit="short")
    d.bars("Towns that grew most", 8, 3, 7, 10,
           people + top.format("change", "true", 12)
           + f'  |> map(fn: (r) => ({{town: r.town, {quoted("New inhabitants")}: r.change}}))\n',
           "The 12 selected towns that gained the most people over the time range.",
           "town", unit="short", thresholds=PROFIT_BAR_STEPS)
    d.table(
        "Towns", 15, 3, 9, 10,
        people + "  |> map(fn: (r) => ({r with growth: if r.first > 0 then float(v: r.change) / float(v: r.first)"
                 " else 0.0}))\n"
                 '  |> sort(columns: ["last"], desc: true)\n',
        "Every selected town, largest first, with the people it gained or lost over the time range.",
        [("town", "Town", None, link("openttd-opportunities", "town")),
         ("last", "Population", "short", width(100)), ("change", "Change", "short", COLOR_TEXT + width(90)),
         ("growth", "Growth", "percentunit", COLOR_TEXT + width(85) + [{"id": "decimals", "value": 1}])])

    d.timeseries(
        "Production by cargo", 0, 13, 8, 9,
        source(IND, ["produced_year"], made_by, company=False, convert=False) + WINDOW
        + '  |> group(columns: ["_time", "cargo"])\n  |> sum()\n' + wide("cargo"),
        "What the selected industries produced in the twelve months before each snapshot, stacked by cargo.",
        unit="short", stacked=True, minimum=0)
    d.bars("Largest changes in production", 8, 13, 7, 9,
           SNAPSHOT
           + let("changed", over_range(IND, "produced_year", made_by) + localize(IND)
                 + "  |> filter(fn: (r) => r.change != 0)\n"
                   "  |> map(fn: (r) => ({" + place + ", change: r.change}))\n")
           + "union(tables: [\n"
             '    changed |> sort(columns: ["change"]) |> limit(n: 6),\n'
             '    changed |> sort(columns: ["change"], desc: true) |> limit(n: 6),\n'
             "])\n"
             # With fewer than twelve that changed, some are in both halves.
             '  |> group(columns: ["place"])\n  |> limit(n: 1)\n  |> group()\n'
             '  |> sort(columns: ["change"])\n'
           + f'  |> map(fn: (r) => ({{place: r.place, {quoted("Change per year")}: r.change}}))\n',
           "The selected industries whose yearly production changed the most over the time range, the six "
           "largest drops and the six largest gains.", "place", unit="short", thresholds=PROFIT_BAR_STEPS)
    d.table(
        "Industries", 15, 13, 9, 9,
        made + "  |> map(fn: (r) => ({r with growth: if r.first > 0 then float(v: r.change) / float(v: r.first)"
               " else 0.0}))\n"
               '  |> sort(columns: ["last"], desc: true)\n',
        "Every selected industry that produced something in the last twelve months, largest first, with "
        "how its yearly production changed over the time range.",
        [("industry", "Industry", None, None), ("cargo", "Cargo", None, width(100)),
         ("last", "Produced / year", "short", width(140)), ("change", "Change", "short", COLOR_TEXT + width(90)),
         ("growth", "Growth", "percentunit", COLOR_TEXT + width(85) + [{"id": "decimals", "value": 0}])])
    return d


# =============================================================================
# Subsidies: what the game offers to pay more for
# =============================================================================

OFFERED, AWARDED = ' and r.state == "offered"', ' and r.state == "awarded"'
#: The number the queries give the state of a subsidy, its name and colour.
SUBSIDY_STATES = (("Offered", BLUE), ("Awarded", GREEN))


def subsidy_offers():
    """Flux for the subsidies on offer in the newest snapshot, a row each, with
    the number of stations in the town at either end.

    An offer without a station at an end must stay, and so must all of them
    when there is no station at all: the ends that do have stations are added
    to the offers as rows of their own, and each offer folded with its ends."""
    end = ("offers |> map(fn: (r) => ({{cargo: r.cargo, origin: r.origin, destination: r.destination, "
           'town: r.{0}_town, end: "{0}"}}))')
    found = 'if exists r.end and r.end == "{0}" then r.stations else accumulator.at_{0}'
    return (
        NEWEST_TIME
        + let("offers", newest(SUBSIDY, ["months_left", "distance"], OFFERED, company=False))
        + let("stations", newest("openttd_station", ["waiting"])
              + '  |> group(columns: ["town"])\n  |> count(column: "waiting")\n  |> group()\n'
                '  |> rename(columns: {waiting: "stations"})\n')
        + let("ends", f"union(tables: [\n    {end.format('origin')},\n    {end.format('destination')},\n])\n")
        + 'union(tables: [offers, join(tables: {end: ends, at: stations}, on: ["town"])])\n'
        + folded(["cargo", "origin", "destination"],
                 {"months_left": 0, "distance": 0, "at_origin": 0, "at_destination": 0},
                 {**whichever("months_left", "distance"),
                  "at_origin": found.format("origin"), "at_destination": found.format("destination")})
        + f"  |> map(fn: (r) => ({{r with cargo: {cargo_of()}}}))\n")


def subsidy_places(at):
    """The subsidies of the newest snapshot on the map, at the columns ``at``."""
    return (NEWEST_TIME
            + source(SUBSIDY, ["months_left", "distance"] + list(at), company=False, convert=False, rng=NEWEST)
            + ONE_TABLE
            + f"  |> filter(fn: (r) => {' and '.join(f'exists r.{column}' for column in at)})\n"
            + "  |> map(fn: (r) => ({r with\n"
              '      kind: if r.state == "awarded" then 1.0 else 0.0,\n'
              f"      cargo: {cargo_of()},\n"
              "  }))\n")


def subsidies():
    d = Dashboard(
        "openttd-subsidies", "OpenTTD Subsidies",
        "The subsidies of the game: what is on offer and for how long, whether there are stations at both "
        "ends already, and what has been awarded. A subsidy goes to the first company that carries the "
        "cargo from the one place to the other, and its deliveries between the two then pay more for as "
        "long as the subsidy runs. Needs the savegame reader (OTTD_SAVE_DIR), with a map (OTTD_MAP_DIR) "
        "for the map and the distances.", ["mapversion"])
    offers = subsidy_offers()
    awards = (NEWEST_TIME + newest(SUBSIDY, ["months_left"], AWARDED)
              + f"  |> map(fn: (r) => ({{r with cargo: {cargo_of()}}}))\n")
    count = '  |> count(column: "months_left")\n'
    plain = {"color": "text", "value": None}
    to_place = link("openttd-opportunities", "town")
    states = [{"type": "value", "options": {
        str(value): {"text": L(text), "color": color, "index": value}
        for value, (text, color) in enumerate(SUBSIDY_STATES)}}]

    d.stat("Offered", 0, offers + count,
           "Subsidies nobody has won yet. The first company to carry the cargo between the two places wins.",
           no_value="0")
    d.stat("Awarded", 3, awards + count, "Subsidies that have been won and still run.", no_value="0",
           thresholds=[plain, {"color": OK, "value": 1}])
    d.stat("Lapsing soon", 6, offers + "  |> filter(fn: (r) => r.months_left <= 2)\n" + count,
           "Offers that are withdrawn within two months if nobody wins them.", no_value="0",
           thresholds=[plain, {"color": AMBER, "value": 1}])
    d.stat("Shortest offer", 9,
           offers + '  |> filter(fn: (r) => r.distance > 0)\n  |> min(column: "distance")\n'
                    "  |> map(fn: (r) => ({_value: r.distance}))\n",
           "Tiles between the two places of the offer that is the shortest way, east-west plus north-south.",
           unit="suffix: tiles", no_value="–")
    d.stat("Both ends served", 12,
           offers + "  |> filter(fn: (r) => r.at_origin > 0 and r.at_destination > 0)\n" + count,
           "Offers between two places that both have a station in their town already: a line between "
           "those stations may be all it takes.", no_value="0", thresholds=[plain, {"color": OK, "value": 1}])
    d.stat("Awards end in", 15,
           awards + '  |> min(column: "months_left")\n  |> map(fn: (r) => ({_value: r.months_left}))\n',
           "Months until the first of the awarded subsidies ends.", unit="suffix: mo", no_value="–")
    d.stat("Pays", 18,
           NEWEST_TIME + newest(SUBSIDY, ["multiplier"], company=False)
           + '  |> max(column: "multiplier")\n  |> map(fn: (r) => ({_value: r.multiplier}))\n',
           "How many times the usual payment a delivery under a subsidy earns. It is a setting of the game.",
           unit="suffix:×", decimals=1, no_value="–")
    d.snapshot_age()

    d.table(
        "Offers", 0, 3, 14, 10, offers + '  |> sort(columns: ["months_left"])\n',
        "What is on offer, the one that lapses first at the top. Stations at origin and at destination count "
        "the stations in the town at that end, or in the town an industry belongs to: with stations at "
        "both ends the subsidy may only need a line between them. Click a place for what it produces.",
        [("cargo", "Cargo", None, width(110)), ("origin", "From", None, to_place),
         ("destination", "To", None, to_place), ("distance", "Distance", "none", width(115)),
         ("months_left", "Months left", "none", width(130) + color_text(
             [{"color": RED, "value": None}, {"color": AMBER, "value": 3}, {"color": "text", "value": 5}])),
         ("at_origin", "Stations at origin", "none", width(165) + color_text([plain, {"color": OK, "value": 1}])),
         ("at_destination", "Stations at destination", "none",
          width(190) + color_text([plain, {"color": OK, "value": 1}]))])
    d.worldmap(
        "Subsidies on the map", 14, 3, 10, 10,
        "A line from where each subsidy starts to where it ends: blue while it is on offer, green once "
        "awarded. Circles are the stations: the larger, the more is waiting there; the colour is the "
        "worst rating. Point at the dot in the middle of a line for the subsidy.",
        [stations_layer(None, "", ""),
         {"kind": "lines", "name": "Subsidy routes", "config": marker("circle", None, "Subsidy", 5, 5, 1, stroke=3),
          "query": subsidy_places(LINE_ENDS) + shown([("Subsidy", "r.kind")], LINE_ENDS)},
         {"kind": "markers", "name": "Subsidies", "config": marker("circle", None, "Subsidy", 6, 6, 1),
          "query": subsidy_places(POINT)
                   + shown([("Cargo", "r.cargo"), ("From", "r.origin"), ("To", "r.destination"),
                            ("Subsidy", "r.kind"), ("Months left", "r.months_left"),
                            ("Distance", "r.distance")])}],
        map_fields() + [(L("Subsidy"), [
            {"id": "mappings", "value": states}, {"id": "color", "value": {"mode": "thresholds"}},
            {"id": "thresholds", "value": {"mode": "absolute", "steps": [
                {"color": BLUE, "value": None}, {"color": GREEN, "value": 1}]}}])], fit=True)

    d.table(
        "Awarded subsidies", 0, 13, 9, 9, awards + '  |> sort(columns: ["months_left"])\n',
        t("The subsidies that run, the one that ends first at the top, and the company that won each.",
          "The subsidies that run, the one that ends first at the top."),
        [("cargo", "Cargo", None, width(110)), ("origin", "From", None, to_place),
         ("destination", "To", None, to_place), ("months_left", "Months left", "none", width(130)),
         ("company_name", "Company", None, None)])
    d.table(
        "Stations at the ends of the offers", 9, 13, 9, 9,
        NEWEST_TIME + let("offers", newest(SUBSIDY, ["months_left"], OFFERED, company=False))
        + let("towns", ends_of("offers", "origin_town", "destination_town"))
        + newest("openttd_station", ["waiting"])
        + "  |> filter(fn: (r) => contains(value: r.town, set: towns))\n"
          "  |> map(fn: (r) => ({r with facilities: facilityNames(v: r.facilities)}))\n"
          '  |> sort(columns: ["town", "station"])\n',
        "The stations in the towns the offers start or end in: the ones a new line could use. Click a "
        "station for its details.",
        [("town", "Town", None, to_place), ("station", "Station", None, link("openttd-station", "onestation")),
         ("facilities", "Type", None, None), ("waiting", "Waiting", "short", width(85)),
         ("company_name", "Company", None, None)])
    d.timeseries(
        "Offered and awarded", 18, 13, 6, 9,
        source(SUBSIDY, ["months_left"], company=False) + WINDOW
        + '  |> group(columns: ["_time", "state"])\n  |> count()\n'
          f'  |> map(fn: (r) => ({{r with state: if r.state == "awarded" then {quoted("Awarded")}'
          f' else {quoted("Offered")}}}))\n' + wide("state"),
        "How many subsidies were on offer and how many ran at each snapshot.",
        unit="none", decimals=0, minimum=0, colors=dict(SUBSIDY_STATES))
    return d


# =============================================================================
# Vehicle models: what each model earns and how it ages
# =============================================================================

#: How far a model is through its life: the number the bridge writes, its name and colour.
PHASES = (("New", BLUE), ("At its best", OK), ("Past its best", AMBER))
RELIABILITY_STEPS = [{"color": RED, "value": None}, {"color": AMBER, "value": 50}, {"color": OK, "value": 70}]


def models():
    d = Dashboard(
        "openttd-models", "OpenTTD Vehicle Models",
        "The vehicle models in use: what each earns per vehicle, how reliable its vehicles are and how "
        "far the model is through its life. A vehicle is as reliable as its model is when it is "
        "serviced, so the vehicles of a model past its best break down more every year. Needs the "
        "savegame reader (OTTD_SAVE_DIR); models of a vehicle NewGRF are named when the bridge can read "
        "the NewGRF (OTTD_NEWGRF_DIR).", ["type"])
    rate = float(RATE)
    rows = (NEWEST_TIME
            + newest(ENGINE, ["vehicles", "profit_last_year", "profit_this_year", "capacity", "reliability",
                              "age_days", "max_age_days", "model_reliability", "phase",
                              "available"], TYPE)
            + "  |> map(fn: (r) => ({r with\n"
              f"      profit: float(v: r.profit_last_year) * {rate},\n"
              f"      each: float(v: r.profit_last_year) * {rate} / float(v: r.vehicles),\n"
              "      holds: float(v: r.capacity) / float(v: r.vehicles),\n"
              "      age: float(v: r.age_days) / 365.25,\n"
              "  }))\n")
    count = '  |> count(column: "vehicles")\n'
    plain = {"color": "text", "value": None}
    top = '  |> sort(columns: ["{}"], desc: {})\n  |> limit(n: {})\n'
    phases = [{"type": "value", "options": {
        str(value): {"text": L(text), "color": color, "index": value}
        for value, (text, color) in enumerate(PHASES)}}]
    sold = [{"type": "value", "options": {"1": {"text": L("Yes"), "index": 0},
                                          "0": {"text": L("No"), "color": RED, "index": 1}}}]
    as_text = {"id": "custom.cellOptions", "value": {"type": "color-text"}}

    d.stat("Models in use", 0, rows + count, "Different vehicle models that have at least one vehicle.",
           no_value="0")
    d.stat("Vehicles", 3, rows + '  |> sum(column: "vehicles")\n', "Vehicles of these models.", no_value="0")
    d.stat("Best earner", 6, rows + top.format("each", "true", 1) + '  |> keep(columns: ["model"])\n',
           "The model whose vehicles earned the most each in the last finished game year.", text_field="model")
    d.stat("Worst earner", 9, rows + top.format("each", "false", 1) + '  |> keep(columns: ["model"])\n',
           "The model whose vehicles earned the least each in the last finished game year.", text_field="model")
    d.stat("Past their best", 12, rows + "  |> filter(fn: (r) => r.phase == 2)\n" + count,
           "Models whose reliability falls from year to year. Their vehicles come out of every service "
           "less reliable than before.", no_value="0", thresholds=[plain, {"color": AMBER, "value": 1}])
    d.stat("No longer sold", 15, rows + "  |> filter(fn: (r) => r.available == 0)\n" + count,
           "Models in use that cannot be bought any more: their vehicles cannot be replaced like for like.",
           no_value="0", thresholds=[plain, {"color": RED, "value": 1}])
    d.stat("Least reliable", 18,
           rows + top.format("reliability", "false", 1) + '  |> keep(columns: ["model"])\n',
           "The model whose vehicles had the lowest reliability on average when the game was saved.",
           text_field="model")
    d.snapshot_age()

    d.bars("Profit per vehicle", 0, 3, 8, 10,
           rows + top.format("each", "true", 15)
           + f'  |> map(fn: (r) => ({{model: r.model, {quoted("Per vehicle")}: r.each}}))\n',
           "Last year's profit of each model divided by the number of its vehicles, for the 15 models that "
           "earn the most. Vehicles bought during the year pull a model down.",
           "model", unit=MONEY, thresholds=PROFIT_BAR_STEPS)
    d.table(
        "Models", 8, 3, 16, 10, rows + '  |> sort(columns: ["each"])\n',
        "Every model in use, the one that earns the least per vehicle first. Capacity and Age are the "
        "average of its vehicles, Reliability what they had when the game was saved and Bought now what a "
        "new or freshly serviced vehicle of the model gets. A model is new while its reliability still "
        "rises, then at its best for some years, and past its best once it falls.",
        [("model", "Model", None, None), ("vehicles", "Veh.", "none", width(65)),
         ("profit", "Profit last year", MONEY, COLOR_TEXT + width(125)),
         ("each", "Per vehicle", MONEY, COLOR_TEXT + width(110)),
         ("holds", "Capacity", "none", width(95) + [{"id": "decimals", "value": 0}]),
         ("age", "Age (years)", "none", width(110) + [{"id": "decimals", "value": 1}]),
         ("reliability", "Reliability", "percent", gauge(RELIABILITY_STEPS) + width(140)),
         ("model_reliability", "Bought now", "percent", width(120)),
         ("phase", "Model is", None, width(115) + [{"id": "mappings", "value": phases}, as_text]),
         ("available", "On sale", None, width(95) + [{"id": "mappings", "value": sold}, as_text]),
         ("company_name", "Company", None, width(130))])

    d.timeseries(
        "Vehicles by model", 0, 13, 8, 9,
        source(ENGINE, ["vehicles"], TYPE) + WINDOW
        + '  |> group(columns: ["_time", "model"])\n  |> sum()\n' + wide("model"),
        "How many vehicles of each model there were at each snapshot, stacked: how the fleet shifts from "
        "one model to another.", unit="none", stacked=True, minimum=0, decimals=0)
    d.bars("Least reliable models", 8, 13, 6, 9,
           rows + top.format("reliability", "false", 12)
           + f'  |> map(fn: (r) => ({{model: r.model, {quoted("Reliability")}: r.reliability}}))\n',
           "The 12 models whose vehicles were the least reliable on average when the game was saved. "
           "Below 50 % a vehicle breaks down often.",
           "model", unit="percent", minimum=0, maximum=100, thresholds=RELIABILITY_STEPS)
    d.table(
        "Vehicles to replace", 14, 13, 10, 9,
        NEWEST_TIME
        + let("old", newest(ENGINE, ["phase", "available"], TYPE)
              + "  |> filter(fn: (r) => r.phase == 2 or r.available == 0)\n")
        + let("unsold", 'old\n  |> filter(fn: (r) => r.available == 0)\n'
                        '  |> findColumn(fn: (key) => true, column: "model")\n')
        + let("ageing", 'old\n  |> findColumn(fn: (key) => true, column: "model")\n')
        + newest(VEH, ["model", "age_days", "max_age_days", "reliability", "profit_last_year"], TYPE)
        + "  |> filter(fn: (r) => r.age_days >= r.max_age_days"
          " or (exists r.model and contains(value: r.model, set: ageing)))\n"
          "  |> map(fn: (r) => ({r with\n"
          "      left: float(v: r.max_age_days - r.age_days) / 365.25,\n"
          f"      profit: float(v: r.profit_last_year) * {rate},\n"
          f"      why: if r.age_days >= r.max_age_days then {quoted('Worn out')}"
          f" else if contains(value: r.model, set: unsold) then {quoted('Model not sold')}"
          f" else {quoted('Model past its best')},\n"
          "  }))\n"
          '  |> sort(columns: ["left"])\n',
        "Vehicles past the age their model is built for, and vehicles of a model that is past its best "
        "or no longer sold, the one with the least life left first. Click a vehicle to find it in the fleet.",
        [("vehicle", "Vehicle", None, link("openttd-fleet", "vehicle")), ("model", "Model", None, None),
         ("why", "Reason", None, width(130)),
         ("left", "Years left", "none", width(90) + [{"id": "decimals", "value": 1}] + color_text(
             [{"color": RED, "value": None}, {"color": AMBER, "value": 0}, {"color": "text", "value": 2}])),
         ("reliability", "Reliability", "percent", width(110)),
         ("profit", "Profit last year", MONEY, COLOR_TEXT + width(130))])
    return d


# =============================================================================
# Infrastructure: what has been built and what it costs to keep
# =============================================================================

def infrastructure():
    d = Dashboard(
        "openttd-infrastructure", "OpenTTD Infrastructure",
        t("What the companies have built: rail by type, roads, signals, canals, station tiles and airports, ",
          "What the company has built: rail by type, roads, signals, canals, station tiles and airports, ")
        + "counted the way the game's infrastructure window counts them, and how that grew over the selected "
          "time range. The monthly upkeep is what the game charges for it; it stays at zero while the "
          "game's infrastructure maintenance setting is off. Needs the savegame reader (OTTD_SAVE_DIR).")
    track = ' and (r.kind == "rail" or r.kind == "road" or r.kind == "tram")'

    def now(extra):
        return latest(INFRA, ["pieces"], extra) + "  |> sum()\n"

    def history(extra):
        return (source(INFRA, ["pieces"], extra) + WINDOW
                + '  |> group(columns: ["_time", "type"])\n  |> sum()\n'
                  "  |> map(fn: (r) => ({r with type: builtName(v: r.type)}))\n" + wide("type"))

    # A row for everything built now: its pieces at the start of the time range
    # and now, and what it costs a month.
    rows = (SNAPSHOT + source(INFRA, ["pieces", "monthly_cost"], convert=False)
            + '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
              "  |> reduce(\n"
              "      identity: {first: 0, pieces: 0, cost: 0, seen: 0, at: time(v: 0)},\n"
              "      fn: (r, accumulator) => ({\n"
              "          first: if accumulator.seen == 0 then r.pieces else accumulator.first,\n"
              "          pieces: r.pieces,\n"
              "          cost: if exists r.monthly_cost then r.monthly_cost else 0,\n"
              "          seen: accumulator.seen + 1,\n"
              "          at: r._time,\n"
              "      }),\n  )\n  |> group()\n"
              "  |> filter(fn: (r) => r.at == snapshot)\n"
              "  |> map(fn: (r) => ({r with\n"
              "      change: r.pieces - r.first,\n"
              f"      cost: float(v: r.cost) * {float(RATE)},\n"
              "      what: builtName(v: r.type),\n"
              "      kind: builtName(v: r.kind),\n"
              "  }))\n")

    d.stat("Rail", 0, now(' and r.kind == "rail"'),
           "Pieces of rail of all types. A tile holds one or two pieces of plain track; points, crossings, "
           "bridges and tunnels count for more, as in the game.", unit="short", no_value="0")
    d.stat("Electrified", 3,
           latest(INFRA, ["pieces"], ' and r.kind == "rail"')
           + folded([], {"wired": 0, "every": 0},
                    {"wired": 'accumulator.wired + (if r.type == "Railway" then 0 else r._value)',
                     "every": "accumulator.every + r._value"})
           + "  |> map(fn: (r) => ({_value: if r.every > 0 then float(v: r.wired) / float(v: r.every) else 0.0}))\n",
           "Share of the rail that is not plain railway: electrified railway, monorail and maglev.",
           unit="percentunit", decimals=0)
    d.stat("Roads", 6, now(' and (r.kind == "road" or r.kind == "tram")'),
           t("Pieces of road and tram track the companies own. The roads of the towns belong to nobody.",
             "Pieces of road and tram track the company owns. The roads of the towns are not its own."),
           unit="short", no_value="0")
    d.stat("Signals", 9, now(' and r.kind == "signals"'), "Signals on the rail.", unit="short", no_value="0")
    d.stat("Station tiles", 12, now(' and r.kind == "stations"'),
           "Tiles of train stations, road stops, docks and waypoints. Airports are counted apart.",
           unit="short", no_value="0")
    d.stat("Airports", 15, now(' and r.kind == "airports"'), "Airports and heliports.", no_value="0")
    d.stat("Monthly upkeep", 18, latest(INFRA, ["monthly_cost"]) + "  |> sum()\n",
           "What the game charges a month for all of it. Zero while the game's infrastructure maintenance "
           "setting is off; rail and road types of a NewGRF are left out, as their price is not known.",
           unit=MONEY, no_value=NO_MONEY)
    d.snapshot_age()

    d.timeseries("Track by type", 0, 3, 8, 10, history(track),
                 "Pieces of rail, road and tram track at each snapshot, stacked by type.",
                 unit="short", stacked=True, minimum=0)
    d.timeseries("Signals, station tiles and canals", 8, 3, 8, 10,
                 history(' and (r.kind == "signals" or r.kind == "stations" or r.kind == "canals")'),
                 "What else stands on the map at each snapshot. Canals count the tiles of canals, locks "
                 "and ship depots.", unit="short", minimum=0)
    d.table(
        "Built now", 16, 3, 8, 10, rows + '  |> sort(columns: ["pieces"], desc: true)\n',
        "Everything in the infrastructure window, the largest first: how much there is, how much of it "
        "was added within the time range and what it costs a month.",
        [("what", "What", None, None), ("pieces", "Pieces", "short", width(80)),
         ("change", "Added", "short", width(80) + color_text(
             [{"color": RED, "value": None}, {"color": "text", "value": 0}, {"color": OK, "value": 1}])),
         ("cost", "Monthly upkeep", MONEY, width(150)), ("company_name", "Company", None, None)])

    d.bars("Added in the time range", 0, 13, 9, 9,
           rows + '  |> filter(fn: (r) => r.change != 0)\n  |> sort(columns: ["change"], desc: true)\n'
           + f'  |> map(fn: (r) => ({{what: r.what, {quoted("Added")}: r.change}}))\n',
           "How much more of each there is now than at the start of the time range. Less than before "
           "shows as a bar to the left: something was removed.",
           "what", unit="short", thresholds=PROFIT_BAR_STEPS)
    d.timeseries(
        "Rail per train", 9, 13, 9, 9,
        let("rail", source(INFRA, ["pieces"], ' and r.kind == "rail"') + WINDOW
            + '  |> group(columns: ["_time"])\n  |> sum()\n  |> group()\n'
              "  |> map(fn: (r) => ({_time: r._time, pieces: r._value}))\n")
        + let("trains", source(LINE, ["vehicles"], ' and r.vehicle_type == "train"') + WINDOW
              + '  |> group(columns: ["_time"])\n  |> sum()\n  |> group()\n'
                "  |> map(fn: (r) => ({_time: r._time, trains: r._value}))\n")
        + 'join(tables: {rail: rail, trains: trains}, on: ["_time"])\n'
          "  |> filter(fn: (r) => r.trains > 0)\n"
          f'  |> map(fn: (r) => ({{_time: r._time, {quoted("Rail per train")}:'
          " float(v: r.pieces) / float(v: r.trains)}))\n"
          '  |> sort(columns: ["_time"])\n',
        "Pieces of rail for every train at each snapshot. It falls when trains are added to the rail "
        "there is, and rises when rail is built that few trains use yet.",
        unit="short", minimum=0, colors={"Rail per train": BLUE}, legend=False)
    d.timeseries(
        "Monthly upkeep by kind", 18, 13, 6, 9,
        source(INFRA, ["monthly_cost"]) + WINDOW
        + '  |> group(columns: ["_time", "kind"])\n  |> sum()\n'
          "  |> map(fn: (r) => ({r with kind: builtName(v: r.kind)}))\n" + wide("kind"),
        "What the game charges a month for each kind of infrastructure at each snapshot, stacked. "
        "Flat at zero while the game's infrastructure maintenance setting is off.",
        unit=MONEY, stacked=True, minimum=0)
    return d


# =============================================================================
# Links: the game's cargo distribution, link by link
# =============================================================================

#: How the game can hand cargo out (DistributionType), by its number.
DISTRIBUTIONS = ("Manual", "Asymmetric", "Symmetric")


def links():
    d = Dashboard(
        "openttd-links", "OpenTTD Links",
        "The links of the game's cargo distribution: one cargo from a station to the next one a vehicle "
        "stops at. For every link the game adds up what its vehicles could carry and what they did carry, "
        "and plans how much to send over it; the game's own link graph shows the same numbers. The "
        "filters choose the cargo and the stations at either end. Needs the savegame reader "
        "(OTTD_SAVE_DIR), with a map (OTTD_MAP_DIR) for the map.", ["cargo", "stop", "mapversion"])
    ends = "r.origin =~ /(?i)${stop:regex}/ or r.destination =~ /(?i)${stop:regex}/"
    here = "r.station =~ /(?i)${stop:regex}/"
    rows = NEWEST_TIME + link_rows(CARGO, ends)
    kinds = [f"distribution_{kind}" for kind in ("pax", "mail", "armoured", "default")]
    name = " else ".join(f"if v == {number} then {quoted(text)}" for number, text in enumerate(DISTRIBUTIONS))

    d.stat("Links", 0, rows + '  |> count(column: "capacity")\n',
           "Links between the selected stations for the selected cargo. There and back are two links.",
           no_value="0")
    d.stat("Overloaded", 3,
           rows + f'  |> filter(fn: (r) => r.load >= {OVERLOADED})\n  |> count(column: "capacity")\n',
           "Links that carried, or are planned to carry, all their vehicles can hold or more. The game "
           "hands out all the cargo there is, whether it fits or not: what does not fit waits.",
           no_value="0", thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("Nearly full", 6,
           rows + f"  |> filter(fn: (r) => r.load >= {NEARLY_FULL} and r.load < {OVERLOADED})\n"
                  '  |> count(column: "capacity")\n',
           f"Links loaded to {NEARLY_FULL * 100:.0f} % or more, with a little room left.", no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": AMBER, "value": 1}])
    d.stat("Carrying nothing", 9,
           rows + '  |> filter(fn: (r) => r.usage == 0)\n  |> count(column: "capacity")\n',
           "Links whose vehicles carried nothing over the last months. Vehicles that bring cargo one way "
           "return over such a link.", no_value="0")
    d.stat("Capacity in use", 12,
           rows + folded([], {"usage": 0, "capacity": 0}, summed("usage", "capacity"))
           + "  |> map(fn: (r) => ({_value: if r.capacity > 0 then float(v: r.usage) / float(v: r.capacity)"
             " else 0.0}))\n",
           "What the selected links carried, as a share of what their vehicles could have carried.",
           unit="percentunit", decimals=0)
    d.stat("Without a route", 15,
           latest(STATION_CARGO, ["unrouted"], CARGO, where=here) + "  |> sum()\n",
           "Units of the selected cargo that wait at the selected stations for any station: the game has "
           "planned no way for them, and the next vehicle of any line takes them.", unit="short", no_value="0")
    d.stat("Distribution", 18,
           f"kind = (v) => {name} else {quoted('Unknown')}\n\n"
           + source(SAVE, kinds, company=False) + "  |> last()\n  |> group()\n"
           '  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
           "  |> map(fn: (r) => ({text: if r.distribution_pax == r.distribution_mail"
           " and r.distribution_pax == r.distribution_armoured and r.distribution_pax == r.distribution_default"
           f" then kind(v: r.distribution_pax) else {quoted('Mixed')}}}))\n",
           "How the game hands cargo out among destinations (the Cargo distribution settings): manually, "
           "asymmetrically or symmetrically. Mixed when passengers, mail, valuables and the other cargo "
           "are not all set alike. With manual distribution the game plans nothing and no cargo waits for "
           "a particular station.", text_field="text", no_value="Unknown")
    d.snapshot_age()

    d.bars("Most loaded links", 0, 3, 7, 10,
           rows + in_language() + '  |> sort(columns: ["load"], desc: true)\n  |> limit(n: 12)\n'
           + '  |> map(fn: (r) => ({place: r.origin + " → " + r.destination + " · " + r.cargo, '
           + f'{quoted("Load")}: r.load}}))\n',
           "The 12 links with the most to carry for what their vehicles hold: the larger of what they "
           "carried and what the game plans to send, as a share of their capacity. Above 100 % cargo is "
           "left waiting.", "place", unit="percentunit", decimals=0, minimum=0, thresholds=LOAD_STEPS)
    d.table(
        "Links", 7, 3, 17, 10,
        rows + in_language() + '  |> sort(columns: ["load"], desc: true)\n',
        "Every link, the most loaded first. Capacity is what the vehicles that travelled the link could "
        "have carried in a month, Carried what they did carry and Planned what the game plans to send "
        "over it; Load is the larger of the last two as a share of the capacity, which is what the "
        "game's link graph colours the link by. Waiting is what waits at the first station for exactly "
        "this link, and Days how long the vehicles take.",
        [("origin", "From", None, link("openttd-station", "onestation")),
         ("destination", "To", None, link("openttd-station", "onestation")),
         ("cargo", "Cargo", None, width(100)), ("capacity", "Capacity", "short", width(95)),
         ("usage", "Carried", "short", width(115)), ("planned", "Planned", "short", width(90)),
         ("load", "Load", "percentunit", gauge(LOAD_STEPS, 0, 2) + [{"id": "decimals", "value": 0}]),
         ("waiting", "Waiting", "short", width(90)), ("travel_days", "Days", "none", width(70)),
         ("company_name", "Company", None, None)])

    d.worldmap(
        "Links on the map", 0, 13, 10, 9,
        "The selected links, straight from station to station and coloured like the game's own link "
        "graph: red ones have more to carry than fits, amber ones are nearly full. A line stands for "
        "both directions and takes the colour of the fuller one; the dot a third of the way along tells "
        "about the link that starts at the nearer station. Circles are the stations: the larger, the "
        "more is waiting.",
        link_layers(None, CARGO, ends) + [stations_layer(None, CARGO, here)], map_fields(), fit=True)
    d.table(
        "Waiting without a route", 10, 13, 7, 9,
        pivoted(STATION_CARGO, ["unrouted", "waiting", "rating"], ["company_name", "station", "cargo"],
                CARGO, where=here)
        + '  |> filter(fn: (r) => r.unrouted > 0)\n  |> sort(columns: ["unrouted"], desc: true)\n',
        "Cargo that waits for any station, the largest piles first: the game has planned no way for it, "
        "because the station has no link for the cargo yet or the plan is not finished. The next "
        "vehicle of any line takes it. Waiting is all of that cargo at the station.",
        [("station", "Station", None, link("openttd-station", "onestation")),
         ("cargo", "Cargo", None, width(95)), ("unrouted", "No route", "short", width(100)),
         ("waiting", "Waiting", "short", width(80)),
         ("rating", "Rating", "percent", width(105) + color_text(RATING_STEPS))])
    names = {"capacity": "Capacity", "usage": "Carried", "planned": "Planned"}
    d.timeseries(
        "Carried and planned against capacity", 17, 13, 7, 9,
        source(CARGO_LINK, list(names), CARGO, where=ends)
        # Added up before anything else: there is a series for every link.
        + '  |> group(columns: ["_time", "_field", "_start", "_stop"])\n  |> sum()\n'
          '  |> group(columns: ["_field", "_start", "_stop"])\n' + WINDOW
        + '  |> group()\n  |> pivot(rowKey: ["_time"], columnKey: ["_field"], valueColumn: "_value")\n'
        + "  |> map(fn: (r) => ({_time: r._time, "
        + ", ".join(f"{quoted(label)}: r.{field}" for field, label in names.items()) + "}))\n"
          '  |> sort(columns: ["_time"])\n',
        "What the selected links could carry in a month, what they carried and what the game plans to "
        "send over them, added up at each snapshot.", unit="short", minimum=0,
        colors={"Capacity": BLUE, "Carried": GREEN, "Planned": ORANGE})
    return d


# =============================================================================
# Advice: what the network needs, as tools/network_report.py says it
# =============================================================================

#: The load a line should end up with, where the game's overlay turns amber, and
#: the load of its busiest link below which it has vehicles to spare.
TARGET_LOAD, SPARE_LOAD = 0.8, 0.5
#: Two stations need other vehicles, not more, when one cargo is loaded this
#: much between them and another this little, with this much room.
REFIT_OVER, REFIT_IDLE, REFIT_ROOM = 1.2, 0.4, 100
#: A queue: this much waits for a link, and this many months of its capacity.
BACKLOG_WAITING, BACKLOG_MONTHS = 500, 6
#: Cargo is left behind: this much waits, more than this many months of what the
#: link carried, while its vehicles used less than this share of their room.
LEFT_WAITING, LEFT_MONTHS, LEFT_USE = 200, 2, 0.6
#: Nothing picked a cargo up for this many days although this much waits.
FORGOTTEN_DAYS, FORGOTTEN_WAITING = 20, 100


def line_shares(chosen):
    """Flux that defines ``links``, the links of the newest snapshot, ``shares``,
    a row per line and cargo with its part of the links it travels, and
    ``spare``, a row per line that could do with fewer vehicles.

    A link belongs to the lines that have its two stations one after the other
    in their orders and room for its cargo; where several do, its numbers are
    split by how much of the cargo their vehicles hold."""
    line = ["company_name", "vehicle_type", "line", "cargo"]
    numbers = {"vehicles": 0, "fleet": 0, "cap": 0.0, "use": 0.0, "plan": 0.0, "wait": 0.0, "miss": 0.0,
               "worst": 0.0}
    larger = "if r.busy > accumulator.{0} then r.busy else accumulator.{0}"
    return (
        'import "math"\n' + NEWEST_TIME
        + let("holds", newest(LINE_CARGO, ["capacity", "vehicles", "fleet"], chosen + CARGO)
              + f"  |> keep(columns: {json.dumps(line + ['capacity', 'vehicles', 'fleet'])})\n"
                "  |> filter(fn: (r) => r.capacity > 0)\n")
        + let("hops", newest(HOP, ["vehicles"], chosen)
              + '  |> keep(columns: ["company_name", "line", "origin", "destination"])\n')
        # A link is known by its stations and cargo alone, whoever owns them.
        + let("links", link_rows(CARGO, company=False)
              + '  |> keep(columns: ["origin", "destination", "cargo", "capacity", "usage", "planned", "waiting",'
                ' "travel_days", "busiest", "load", "full"])\n'
                '  |> rename(columns: {capacity: "room", waiting: "queued", load: "busy"})\n')
        + let("served", 'join(tables: {hop: join(tables: {hop: hops, hold: holds}, on: ["company_name", "line"]),'
                        ' link: links}, on: ["origin", "destination", "cargo"])\n')
        + let("sharing", 'served\n  |> group(columns: ["origin", "destination", "cargo"])\n'
                         '  |> sum(column: "capacity")\n  |> group()\n  |> rename(columns: {capacity: "serving"})\n')
        + let("parts", 'join(tables: {link: served, all: sharing}, on: ["origin", "destination", "cargo"])\n'
                       "  |> map(fn: (r) => ({r with part: float(v: r.capacity) / float(v: r.serving)}))\n"
                       "  |> map(fn: (r) => ({r with\n"
                       "      cap: float(v: r.room) * r.part,\n"
                       "      use: float(v: r.usage) * r.part,\n"
                       "      plan: float(v: r.planned) * r.part,\n"
                       "      wait: float(v: r.queued) * r.part,\n"
                       "      miss: if r.busiest > r.room then float(v: r.busiest - r.room) * r.part else 0.0,\n"
                       "  }))\n")
        + let("shares", "parts\n" + folded(
            line, numbers, {"vehicles": "r.vehicles", "fleet": "r.fleet",
                            **summed("cap", "use", "plan", "wait", "miss"), "worst": larger.format("worst")})
              + "  |> map(fn: (r) => ({r with busiest: if r.plan > r.use then r.plan else r.use}))\n"
                "  |> map(fn: (r) => ({r with load: if r.cap > 0.0 then r.busiest / r.cap else 0.0}))\n"
                "  |> map(fn: (r) => ({r with\n"
                f"      more: int(v: math.ceil(x: float(v: r.vehicles) * r.load / {TARGET_LOAD})) - r.vehicles,\n"
                f"      cargo: {cargo_of()},\n"
                "  }))\n"
                "  |> map(fn: (r) => ({r with more: if r.more > 0 then r.more else 0}))\n")
        + let("spare", "parts\n" + folded(
            line[:3], {"fleet": 0, "cap": 0.0, "use": 0.0, "plan": 0.0, "wait": 0.0, "peak": 0.0},
            {"fleet": "r.fleet", **summed("cap", "use", "plan", "wait"), "peak": larger.format("peak")})
              + f"  |> filter(fn: (r) => r.fleet > 1 and r.peak < {SPARE_LOAD})\n"
                f"  |> map(fn: (r) => ({{r with keep: int(v: math.ceil(x: float(v: r.fleet) * r.peak / {TARGET_LOAD}))}}))\n"
                "  |> map(fn: (r) => ({r with keep: if r.keep < 1 then 1 else r.keep}))\n"
                "  |> map(fn: (r) => ({r with free: r.fleet - r.keep}))\n"
                "  |> filter(fn: (r) => r.free > 0)\n"))


def advice():
    d = Dashboard(
        "openttd-advice", "OpenTTD Advice",
        "What the network needs, for a game with cargo distribution: which lines to strengthen, where "
        "other vehicles would do more than further ones, which lines to thin out and what to look at in "
        "the game. Everything is worked out from the game's own link graph, a month of traffic: a link "
        "is one cargo from a station to the next one its vehicles stop at, and it belongs to the lines "
        "that travel it and have room for its cargo. The estimates are linear: add vehicles in steps and "
        "look again a month or two of game time later. Needs the savegame reader (OTTD_SAVE_DIR) of "
        "bridge 2.12 or newer.", ["type", "cargo", "line"])
    chosen = TYPE + ' and r.line =~ /(?i)${line:regex}/'
    shares = line_shares(chosen)
    short = f"shares\n  |> filter(fn: (r) => r.miss >= 1.0)\n"
    over = f"links\n  |> filter(fn: (r) => r.busy >= {REFIT_OVER})\n"
    idle = f"links\n  |> filter(fn: (r) => r.room >= {REFIT_ROOM} and r.busy < {REFIT_IDLE})\n"
    one = ('  |> group(columns: ["origin", "destination"])\n  |> sort(columns: ["{0}"], desc: true)\n'
           "  |> limit(n: 1)\n  |> group()\n")
    refit = shares + (
        'percent = (v) => " " + string(v: int(v: v * 100.0)) + " %"\n\n'
        + let("over", over + "  |> map(fn: (r) => ({r with excess: r.busiest - r.room}))\n" + one.format("excess")
            + "  |> map(fn: (r) => ({origin: r.origin, destination: r.destination, excess: r.excess,"
              f" over: {cargo_of()} + percent(v: r.busy)}}))\n")
        + let("idle", idle + "  |> map(fn: (r) => ({r with unused: r.room - r.busiest}))\n" + one.format("unused")
              + "  |> map(fn: (r) => ({origin: r.origin, destination: r.destination, unused: r.unused,"
                f" idle: {cargo_of()} + percent(v: r.busy)}}))\n")
        + 'join(tables: {over: over, idle: idle}, on: ["origin", "destination"])\n')
    long = f"r.queued >= {BACKLOG_WAITING} and r.queued >= {BACKLOG_MONTHS} * r.room"
    behind = f"r.queued >= {LEFT_WAITING} and r.queued > {LEFT_MONTHS} * r.usage and r.full < {LEFT_USE}"
    backlog = shares + f"links\n  |> filter(fn: (r) => {long})\n"
    left = shares + f"links\n  |> filter(fn: (r) => {behind})\n"
    queues = shares + f"links\n  |> filter(fn: (r) => {long} or {behind})\n"
    count = '  |> count(column: "{}")\n'
    alarm = [{"color": OK, "value": None}, {"color": AMBER, "value": 1}]

    d.stat("Missing per month", 0, shares + short + '  |> sum(column: "miss")\n',
           "What the game plans to send over the links of the selected lines beyond what their vehicles "
           "can carry, in a month, all cargoes together.", unit="short", decimals=0, no_value="0",
           thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("To strengthen", 3, shares + short + count.format("miss"),
           "Lines with links that have more to carry than fits, counted once for every cargo they carry.",
           no_value="0", thresholds=alarm)
    d.stat("To thin out", 6, shares + "spare\n" + count.format("fleet"),
           f"Lines with several vehicles whose busiest link is loaded under {SPARE_LOAD * 100:.0f} %.",
           no_value="0", thresholds=[{"color": "text", "value": None}, {"color": BLUE, "value": 1}])
    d.stat("Other vehicles", 9, refit + count.format("excess"),
           "Pairs of stations between which one cargo has more to carry than fits while the vehicles "
           "have plenty of room for another.", no_value="0", thresholds=alarm)
    d.stat("Overloaded links", 12,
           shares + f"links\n  |> filter(fn: (r) => r.busy > {OVERLOADED})\n" + count.format("room"),
           "Links that carried, or are planned to carry, more than their vehicles can hold.",
           no_value="0", thresholds=[{"color": OK, "value": None}, {"color": RED, "value": 1}])
    d.stat("Long queues", 15, backlog + count.format("room"),
           f"Links with {BACKLOG_WAITING} or more waiting for them, {BACKLOG_MONTHS} months of their "
           "capacity or more.", no_value="0", thresholds=alarm)
    d.stat("Cargo left behind", 18, left + count.format("room"),
           f"Links with {LEFT_WAITING} or more waiting for them, more than {LEFT_MONTHS} months of what "
           f"they carried, although their vehicles used under {LEFT_USE * 100:.0f} % of their room.",
           no_value="0", thresholds=alarm)
    d.snapshot_age()

    whole = [{"id": "decimals", "value": 0}]
    d.table(
        "Strengthen", 0, 3, 15, 10,
        shares + short + '  |> sort(columns: ["miss"], desc: true)\n',
        "Lines by the capacity they miss in a month, one row for every cargo: the mail vans of a train "
        "are judged apart from its coaches. Capacity, Planned and Waiting are the line's part of the "
        "links it travels. Load is the larger of planned and carried as a share of the capacity over "
        f"all its links, Worst the same on its worst link. More veh. is how many vehicles like those "
        f"that carry the cargo would bring the load down to {TARGET_LOAD * 100:.0f} %: several times the "
        "fleet means the line has outgrown its vehicles and needs longer trains or another kind of "
        "transport. Two rows of one line are not added up; take the larger.",
        [("line", "Line", None, link("openttd-line", "oneline")),
         ("cargo", "Cargo", None, width(95)), ("vehicles", "Veh.", "none", width(65)),
         ("cap", "Capacity", "none", width(95) + whole), ("plan", "Planned", "none", width(95) + whole),
         ("miss", "Missing", "none", width(95) + whole), ("wait", "Waiting", "none", width(90) + whole),
         ("load", "Load", "percentunit", width(105) + whole + color_text(LOAD_STEPS)),
         ("worst", "Worst", "percentunit", width(100) + whole + color_text(LOAD_STEPS)),
         ("more", "More veh.", "none", width(110)),
         ("company_name", "Company", None, width(115))])
    d.table(
        "Thin out", 15, 3, 9, 10,
        shares + 'spare\n  |> sort(columns: ["peak"])\n  |> sort(columns: ["free"], desc: true)\n',
        f"Lines with several vehicles whose busiest link, of any cargo, is loaded under "
        f"{SPARE_LOAD * 100:.0f} %, those with the most vehicles to spare first. Keep is how many vehicles "
        f"still leave that link at {TARGET_LOAD * 100:.0f} %. Look at the line before taking vehicles "
        "away: one that is full one way and empty the other is not listed, but one whose links are new "
        "may be.",
        [("line", "Line", None, link("openttd-line", "oneline")),
         ("fleet", "Veh.", "none", width(65)), ("keep", "Keep", "none", width(75)),
         ("peak", "Busiest", "percentunit", width(90) + whole)]
        # With a column for the company there is no room for this one.
        + [("cap", "Capacity", "none", width(90) + whole)] * SINGLE
        + [("use", "Carried", "none", width(115) + whole), ("company_name", "Company", None, width(115))])

    ends = [("origin", "From", None, link("openttd-station", "onestation")),
            ("destination", "To", None, link("openttd-station", "onestation"))]
    d.table(
        "Queues", 0, 13, 9, 9,
        queues + in_language()
        + "  |> map(fn: (r) => ({r with months: float(v: r.queued) / float(v: if r.room > 0 then r.room else 1)}))\n"
          '  |> sort(columns: ["months"], desc: true)\n',
        "The long queues and the cargo left behind, by how many months of the link's capacity wait for "
        "it. A link can be only a little over its capacity and still have years of cargo waiting, which "
        f"the monthly numbers do not show. Where In use is under {LEFT_USE * 100:.0f} %, the vehicles "
        "travel part-empty past the queue: look at the orders of the lines that travel the link, for a "
        "stop without loading, a leg that is travelled rarely or a conditional order. Where it is full, "
        "the link needs more capacity.",
        ends + [("cargo", "Cargo", None, width(95)),
                ("full", "In use", "percentunit", width(85) + whole + color_text(
                    [{"color": AMBER, "value": None}, {"color": "text", "value": LEFT_USE}])),
                ("queued", "Waiting", "none", width(90)), ("months", "Months", "none", width(90) + whole)])
    d.table(
        "Other vehicles instead of more", 9, 13, 8, 9,
        refit + '  |> sort(columns: ["excess"], desc: true)\n',
        f"Two stations between which one cargo is loaded to {REFIT_OVER * 100:.0f} % or more while "
        f"another, with room for {REFIT_ROOM} or more, stays under {REFIT_IDLE * 100:.0f} %. The room is "
        "there, for the wrong cargo: swapping wagons or vehicles helps before adding any. Each cargo is "
        "shown with its load: the larger of planned and carried as a share of the capacity.",
        ends + [("over", "Overloaded cargo", None, None), ("idle", "Idle cargo", None, None)])
    d.table(
        "Not picked up", 17, 13, 7, 9,
        pivoted(STATION_CARGO, ["days_since_pickup", "waiting", "rating"], ["company_name", "station", "cargo"],
                CARGO)
        + f"  |> filter(fn: (r) => r.days_since_pickup >= {FORGOTTEN_DAYS} and r.waiting >= {FORGOTTEN_WAITING})\n"
          '  |> sort(columns: ["days_since_pickup"], desc: true)\n',
        f"Cargo nothing picked up for {FORGOTTEN_DAYS} days or more, with {FORGOTTEN_WAITING} or more "
        "waiting, the longest first. No line stops there any more, or the vehicles that do arrive with "
        "no room left.",
        [("station", "Station", None, link("openttd-station", "onestation")),
         ("cargo", "Cargo", None, width(95)), ("days_since_pickup", "Days", "none", width(75)),
         ("waiting", "Waiting", "none", width(90)),
         ("rating", "Rating", "percent", width(115) + color_text(RATING_STEPS))])
    return d


DASHBOARDS = (overview, world_map, lines, stations, finances, fleet, opportunities, cargo, acceptance,
              company, server, capacity, line_detail, station_detail, changes, growth,
              subsidies, models, infrastructure)


def build_all(out: Path, single: bool, lang: str = "en", cargodist: bool = False) -> list[str]:
    """Write every dashboard of one variant into ``out``."""
    global SINGLE, LANG, CARGODIST
    SINGLE, LANG, CARGODIST = single, lang, cargodist
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for make in DASHBOARDS + (links, advice) * cargodist:
        dashboard = make()
        height = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in dashboard.panels)
        assert height == 22, f"{dashboard.name}: {height} grid units, expected 22"
        path = out / f"{dashboard.name}.json"
        path.write_text(json.dumps(dashboard.build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(f"{out.name}/{path.name}: {len(dashboard.panels)} panels")
    SINGLE, LANG, CARGODIST = False, "en", False
    return written


MONEY_UNIT = re.compile(r'"(currency[A-Z]{3}|currency:[^"]*|count:[^"]*)"')
CONVERSION = "  // money in the dashboard's currency"


def convert_handmade(path: Path) -> str:
    """Apply the currency to a dashboard that is not generated: its money units,
    and one marked line in every query that reads the company economy."""
    def query(match):
        lines = [line for line in json.loads(match.group(1)).split("\n") if not line.endswith(CONVERSION)]
        convert = in_currency([], MONEY_FIELDS[ECON]).rstrip("\n")
        filters = [i for i, line in enumerate(lines) if line.lstrip().startswith("|> filter(")]
        if convert and filters and ECON in "\n".join(lines):
            lines.insert(filters[-1] + 1, convert + CONVERSION)
        return '"query": ' + json.dumps("\n".join(lines), ensure_ascii=False)

    text = path.read_text(encoding="utf-8")
    text = MONEY_UNIT.sub(lambda m: json.dumps(MONEY, ensure_ascii=False), text)
    text = re.sub(r'"query":\s*("(?:[^"\\]|\\.)*")', query, text)
    json.loads(text)
    path.write_text(text, encoding="utf-8")
    return f"{path.name}: currency applied"


def main() -> None:
    global MAP_URL
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--currency", default=DEFAULT_CURRENCY, metavar="CODE",
                        help=f"currency to show money in (default {DEFAULT_CURRENCY}): "
                             + ", ".join(sorted(CURRENCIES)))
    parser.add_argument("--rate", type=int, help="units of the currency per pound, instead of the game's rate")
    parser.add_argument("--unit", help='Grafana unit for money, instead of the default for the currency; '
                                       'for example "currency:financial:Kč:suffix" for unabbreviated amounts')
    parser.add_argument("--map-url", default=MAP_URL, metavar="URL",
                        help="where Grafana serves the map the bridge draws into OTTD_MAP_DIR "
                             f"(default {MAP_URL})")
    parser.add_argument("--game", metavar="NAME",
                        help="write one set for this game alone, without the Game selector, for a Grafana "
                             "folder of its own: the value of its game tag. Needs --set and --out")
    parser.add_argument("--set", choices=[folder for folder, *_ in VARIANTS], dest="variant",
                        help="with --game: the set to write")
    parser.add_argument("--out", type=Path, metavar="DIR", help="with --game: the directory to write into")
    args = parser.parse_args()
    set_currency(args.currency, args.rate, args.unit)
    MAP_URL = args.map_url.rstrip("/")
    root = Path(__file__).resolve().parent
    print(f"Money in {args.currency.upper()}: pounds x {RATE}, Grafana unit {MONEY}")
    if args.game is not None:
        global ONE_GAME
        if not args.game.strip() or not args.variant or not args.out:
            parser.error("--game needs a name, --set and --out")
        if re.search(r'["\\\n]', args.game):
            parser.error("--game cannot hold a quote, a backslash or a line break")
        global LONGEST_NAME
        LONGEST_NAME = max(len(make().name) for make in DASHBOARDS + (links, advice))
        ONE_GAME = args.game.strip()
        single, lang, cargodist = next(rest for folder, *rest in VARIANTS if folder == args.variant)
        for line in build_all(args.out, single, lang, cargodist):
            print(line)
        if MISSING.get(lang):
            raise SystemExit(f"No {lang} text for:\n" + "\n".join(f"  {t!r}" for t in sorted(MISSING[lang])))
        return
    for folder, single, lang, cargodist in VARIANTS:
        for line in build_all(root / folder, single, lang, cargodist):
            print(line)
    print(convert_handmade(root / VARIANTS[0][0] / "openttd-metrics.json"))
    for lang, module in LANGUAGES.items():
        if MISSING.get(lang):
            raise SystemExit(f"No {lang} text for:\n" + "\n".join(f"  {t!r}" for t in sorted(MISSING[lang])))
        unused = sorted(set(module.TEXT) - USED.get(lang, set()))
        if unused:
            raise SystemExit(f"{lang} texts nothing uses:\n" + "\n".join(f"  {t!r}" for t in unused))


if __name__ == "__main__":
    main()

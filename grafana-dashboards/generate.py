#!/usr/bin/env python3
"""Generate the Grafana dashboards in this directory.

    python grafana-dashboards/generate.py [--currency CZK]

Every dashboard is written four times from the same definition:

* ``multi-company/`` has a *Company* variable, a company column in its tables
  and one chart line per company.
* ``single-company/`` is for a game with one company: no company variable,
  column or legend anywhere. If the game does have several companies their
  numbers are added up.
* ``multi-company-cz/`` and ``single-company-cz/`` are the same two in Czech;
  the texts are in ``czech.py``.

Each dashboard is 24 x 22 grid units, which is one 1920x1080 screen.
Edit this file rather than the JSON, or the sets drift apart.

Money is stored in pounds, the way OpenTTD keeps it, and converted in the
queries: ``--currency`` picks one of the game's currencies, ``--rate`` and
``--unit`` describe any other. The choice is written into every dashboard,
including the hand-made ``multi-company/openttd-metrics.json``.
"""

import argparse
import json
import re
from pathlib import Path

import czech

DS = {"type": "influxdb", "uid": "${datasource}"}

# Categorical colours, fixed per meaning across all dashboards.
BLUE, ORANGE, GREEN, YELLOW, PINK = "#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"
# Status colours: bad, warning, good.
RED, AMBER, OK = "#e5484d", "#f5a524", "#30a46c"
TYPE_LABELS = {"train": "Trains", "road": "Road vehicles", "aircraft": "Aircraft", "ship": "Ships"}
TYPE_COLORS = {"Trains": BLUE, "Road vehicles": ORANGE, "Aircraft": YELLOW, "Ships": PINK}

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
#: The fields that hold money, per measurement.
MONEY_FIELDS = {
    ECON: ["balance", "loan", "income", "value_last_quarter", "value_prev_quarter"],
    VEH: ["profit_this_year", "profit_last_year", "value"],
    LINE: ["profit_this_year", "profit_last_year", "value", "worst_vehicle_profit"],
    LEG: ["profit_this_year", "profit_last_year"],
    PATH: ["profit_this_year", "profit_last_year"],
    EXP: ["this_year", "last_year"],
}
#: A vehicle younger than this many days has not had a full year to earn
#: anything (savegame.VEHICLE_PROFIT_MIN_AGE).
VEHICLE_YOUNG = 730
TOWN, IND, ACC = "openttd_town_cargo", "openttd_industry_cargo", "openttd_town_acceptance"
#: What a station can consist of: the word in the "facilities" tag and its name.
FACILITIES = (("train", "Train station"), ("lorry", "Lorry station"), ("bus", "Bus stop"),
              ("airport", "Airport"), ("dock", "Harbour"))

# A station lists what it has as "train+bus". Rows written before the bridge
# reported that have no such tag; they pass as long as no type is chosen.
STATION_TYPE = '(if exists r.facilities then r.facilities else "") =~ /(^|\\+)(${stype:regex})(\\+|$)/'

#: The sets of dashboards: (directory, single company, language).
VARIANTS = (("multi-company", False, "en"), ("single-company", True, "en"),
            ("multi-company-cz", False, "cs"), ("single-company-cz", True, "cs"))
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
    if measurement in (VEH, LINE, LEG, PATH, STATION_CARGO, COMPANY_CARGO, IND, ACC):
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


def variant_suffix() -> str:
    """What sets the uid of a dashboard apart from the same one in another set."""
    return ("-single" if SINGLE else "") + ("" if LANG == "en" else f"-{LANG}")


def link_to(dashboard: str, variable: str) -> list[dict]:
    """A data link from a name to another dashboard of the same set, filtered by that name."""
    return [{"title": L("Show details"), "targetBlank": False,
             "url": f"/d/{dashboard}{variant_suffix()}?var-{variable}=${{__value.text:percentencode}}"
                    "&var-game=${game}&${__url_time_range}"}]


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

    def worldmap(self, title, x, y, w, h, description, layers, overrides):
        """A map of the game world. ``layers``: dicts with ``kind`` ("markers",
        "heatmap" or "lines"), ``name``, ``query`` and the layer's ``config``,
        bottom first. ``overrides``: (field name, properties) for what the layers show.

        The rows of a "lines" layer are drawn from ``LINE_ENDS`` to each other.
        Grafana has no layer for that: one transformation gives every such row
        a line as its place, and the markers layer strokes what is no point.
        It tells nothing about a line under the pointer, though."""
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
                "view": {"id": "coords", "lat": 0, "lon": 0, "zoom": 2.25, "maxZoom": 9, "allLayers": True,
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

        names = LANGUAGES[LANG] if LANG != "en" else None
        cargo_names, industry_names = (names.CARGO, names.INDUSTRIES) if names else (None, None)
        known = {
            "type": lambda: custom_variable("type", "Vehicle type",
                                            [(label, value) for value, label in TYPE_LABELS.items()], True),
            "cargo": lambda: tag_variable("cargo", "Cargo", STATION_CARGO, "cargo", cargo_names),
            "stype": lambda: custom_variable("stype", "Station type",
                                             [(label, word) for word, label in FACILITIES], True),
            "station": lambda: text_variable("station", "Station or town contains"),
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
            "layer": lambda: custom_variable("layer", "Layers", [(label, value) for value, label in LAYERS],
                                             True, chosen=("stations", "waiting", "routes", "vehicles")),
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
            query_variable("game", "Game", GAMES, multi=False),
        ]
        if not SINGLE and "nocompany" not in self.variables:
            variables.append(query_variable(
                "company", "Company", tags % ("company_name", ', predicate: (r) => r.game == "${game}"')))
        variables += [known[name]() for name in self.variables if name != "nocompany"]

        suffix = variant_suffix()
        tag = "openttd" + ("-single-company" if SINGLE else "") + ("" if LANG == "en" else f"-{LANG}")
        return {
            "uid": self.name + suffix, "title": L(self.title), "tags": [tag],
            "description": L(self.description),
            "schemaVersion": 39, "version": 1, "editable": True, "graphTooltip": 1,
            "refresh": self.refresh, "time": {"from": self.time_from, "to": "now"}, "timezone": "browser",
            "timepicker": {"refresh_intervals": ["15s", "30s", "1m", "5m", "15m"]},
            "annotations": {"list": []},
            # The other dashboards of the same set, top right.
            "links": [{"type": "dashboards", "title": "OpenTTD", "tags": [tag], "asDropdown": False,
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
        colors = dict(zip((label for _, label in pairs), (BLUE, ORANGE, GREEN, YELLOW, PINK)))
        names = flux_dict({field: L(label) for field, label in pairs})
        d.timeseries(title, x, 16, 6, 6,
                     f'import "dict"\n\nnames = {names}\n\n'
                     + source(FLEET, [field for field, _ in pairs]) + WINDOW
                     + '  |> group(columns: ["_time", "_field"])\n  |> sum()\n  |> group()\n'
                       "  |> map(fn: (r) => ({_time: r._time, kind: dict.get(dict: names, key: r._field, default: r._field), _value: r._value}))\n"
                     + wide("kind"),
                     description, unit="none", stacked=True, smooth=True, minimum=0, colors=colors)

    by_type("Vehicles by type", 12,
            [("trains", "Trains"), ("lorries", "Lorries"), ("buses", "Buses"), ("planes", "Aircraft"),
             ("ships", "Ships")],
            "Vehicles" + t(" of the selected companies", "") + ", stacked by type.")
    by_type("Stations by type", 18,
            [("train_stations", "Train stations"), ("lorry_stations", "Lorry stations"),
             ("bus_stops", "Bus stops"), ("airports", "Airports"), ("harbours", "Harbours")],
            "Stations" + t(" of the selected companies", "") + ", stacked by facility. A station with "
            "several facilities counts once for each.")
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
        [("line", "Line", None, None), ("vehicle_type", "Type", None, width(110)),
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
        [("vehicle", "Vehicle", None, None), ("line", "Line", None, None), ("route", "Route", None, None),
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
    d.table(
        "Stations and cargo", 9, 3, 15, 10,
        pivoted(STATION_CARGO, ["waiting", "rating", "days_since_pickup"],
                ["company_name", "station", "facilities", "town", "cargo"], CARGO, where=chosen)
        + "  |> map(fn: (r) => ({r with facilities: facilityNames(v: r.facilities)}))\n"
          '  |> sort(columns: ["waiting"], desc: true)\n',
        "Every cargo a station handles: how much waits, how the station is rated for it and how long ago a "
        "vehicle last loaded it. Type lists what the station consists of.",
        [("station", "Station", None, None), ("facilities", "Type", None, width(190)),
         ("town", "Town", None, width(120)), ("cargo", "Cargo", None, width(110)),
         ("waiting", "Waiting", "short", width(85)), ("rating", "Rating", "percent", gauge(RATING_STEPS)),
         ("days_since_pickup", "Days since pickup", "none", width(140) + color_text(
             [{"color": "text", "value": None}, {"color": AMBER, "value": 30}, {"color": RED, "value": 90}])),
         ("company_name", "Company", None, None)])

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
    def station_points(layer=None):
        return (placed(STATION_CARGO, ["waiting", "rating", "days_since_pickup"], layer, CARGO,
                       where=STATION_TYPE)
                + gathered(["company_name", "station", "facilities", "town"],
                           ["waiting"], least=["rating"], most=["days_since_pickup"]))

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

    def vehicle_points(layer=None):
        # 0 needs attention, 1 is worth watching, 2 is fine. A vehicle in its
        # first two years has not had a full year to earn anything yet.
        state = ('if "${vehby}" == "profit" then (if r.profit_last_year >= 0.0 then 2.0'
                 f" else if r.age_days < {VEHICLE_YOUNG}.0 then 1.0 else 0.0)"
                 ' else if "${vehby}" == "reliability" then (if r.reliability < 50.0 then 0.0'
                 " else if r.reliability < 70.0 then 1.0 else 2.0)"
                 " else (if r.age_days >= r.max_age_days then 0.0"
                 " else if r.max_age_days - r.age_days < 730.0 then 1.0 else 2.0)")
        return (placed(VEH, ["profit_last_year", "reliability", "age_days", "max_age_days", "load", "capacity",
                             "broken_down", "stopped", "crashed"], layer, TYPE)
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

    judged = ["profit_last_year", "vehicles_losing", "oldest_vehicle_days"]

    def route_lines(layer=None):
        """The way every line takes, in straight pieces: a line has dozens of
        them, each a series of its own. The numbers stay whole, as nothing
        here shows them."""
        return (NEWEST_TIME + source(PATH, judged + list(LINE_ENDS), TYPE, convert=False, rng=NEWEST)
                + ONE_TABLE + on_layer(layer)
                + f"  |> filter(fn: (r) => {' and '.join(f'exists r.{column}' for column in LINE_ENDS)})\n"
                + line_state(0, VEHICLE_YOUNG))

    def route_legs(layer=None):
        """Every leg of a line, at the middle of its way."""
        return (placed(LEG, judged + ["vehicles"], layer, TYPE)
                + line_state("0.0", f"{VEHICLE_YOUNG}.0"))

    def columns(pairs, at=POINT):
        """Flux that names the columns the way the map's tooltip shows them."""
        return ("  |> map(fn: (r) => ({" + ", ".join(f"{quoted(name)}: {expr}" for name, expr in pairs)
                + "".join(f", {column}: r.{column}" for column in at) + "}))\n")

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
    def marker(symbol, size_field, color_field, smallest, largest, opacity=0.85, stroke=1):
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

    layers = [
        {"kind": "heatmap", "name": "Waiting heat map", "config": heat("Waiting", 14),
         "query": placed(STATION_CARGO, ["waiting"], "waiting", CARGO, where=STATION_TYPE)
                  + columns([("Waiting", "r.waiting")])},
        {"kind": "heatmap", "name": "Traffic heat map", "config": heat("Vehicles", 9),
         "query": placed(VEH, ["capacity"], "traffic", TYPE) + columns([("Vehicles", "1.0")])},
        # Only the circle strokes a line; its width is all of the marker that shows.
        {"kind": "lines", "name": "Line routes", "config": marker("circle", None, "State", 5, 5, 1, stroke=3),
         "query": route_lines("routes") + columns([("Line", "r.line"), ("State", "r.state")], LINE_ENDS)},
        # Grafana says nothing about a line under the pointer: the dot on every leg does.
        {"kind": "markers", "name": "Lines", "config": marker("circle", None, "State", 5, 5, 1),
         "query": route_legs("routes")
                  + columns([("Line", "r.line"), ("From", "r.origin"), ("To", "r.destination"),
                             ("Type", "transport(v: r.vehicle_type)"), ("Cargo", "r.cargo"),
                             ("Vehicles", "r.vehicles"), ("State", "r.state"),
                             ("Profit last year", "r.profit_last_year")])},
        {"kind": "markers", "name": "Industries", "config": marker("triangle", "Produced per year", "Share", 5, 16),
         "query": industry_points("industries")
                  + columns([("Industry", "r.industry"), ("Cargo", "r.cargo"),
                             ("Produced per year", "r.produced_year"), ("Carried", "r.transported_year"),
                             ("Share", "r.share")])},
        {"kind": "markers", "name": "Towns", "config": marker("square", "Generated per year", "Share", 5, 20),
         "query": town_points("towns")
                  + columns([("Town", "r.town"), ("Population", "r.population"),
                             ("Generated per year", "r.produced_year"), ("Carried", "r.transported_year"),
                             ("Share", "r.share")])},
        {"kind": "markers", "name": "Stations", "config": marker("circle", "Waiting", "Rating", 5, 24),
         "query": station_points("stations")
                  + columns([("Station", "r.station"), ("Type", "facilityNames(v: r.facilities)"),
                             ("Town", "r.town"), ("Cargo", "r.cargo"), ("Waiting", "r.waiting"),
                             ("Rating", "r.rating"), ("Days since pickup", "r.days_since_pickup")])},
        {"kind": "markers", "name": "Vehicles", "config": marker("star", None, "State", 7, 7, 1),
         "query": vehicle_points("vehicles")
                  + columns([("Vehicle", "r.vehicle"), ("Line", "r.line"), ("Cargo", "r.cargo"),
                             ("State", "r.state"), ("Profit last year", "r.profit_last_year"),
                             ("Reliability", "r.reliability"), ("Years left", "r.left"), ("Now", "r.now")])},
    ]

    def unit(name):
        return {"id": "unit", "value": name}

    def by_steps(steps):
        return [{"id": "color", "value": {"mode": "thresholds"}},
                {"id": "thresholds", "value": {"mode": "absolute", "steps": steps}}]

    def scheme(name):
        return [{"id": "color", "value": {"mode": name}}, {"id": "min", "value": 0}]

    def link(dashboard, variable):
        return [{"id": "links", "value": link_to(dashboard, variable)}]

    states = [{"type": "value", "options": {
        str(value): {"text": L(text), "color": color, "index": value}
        for value, (text, color) in enumerate((("Needs attention", RED), ("Worth watching", AMBER), ("Fine", OK)))}}]
    d.worldmap(
        "Map", 0, 3, 16, 19,
        "The game map as the newest savegame has it, with the layers chosen above. Circles are stations: "
        "the larger, the more is waiting; the colour is the worst rating. Squares are towns and triangles "
        "industries: the larger, the more they produce; red ones have nothing carried away, amber ones "
        "less than half. Stars are vehicles, coloured by what Vehicles by says. Lines are the routes: along "
        "the rails and roads from each stop of a line to the next, straight for ships and aircraft. Red "
        "ones lost money last year, amber ones have a losing vehicle or are too new to judge. The heat "
        "maps show where cargo piles up and where vehicles crowd. Point at anything for its numbers, at "
        "the dot on a route for the line; scroll to zoom.",
        layers,
        [(L("Rating"), [unit("percent"), {"id": "min", "value": 0}, {"id": "max", "value": 100}]
          + by_steps(RATING_STEPS)),
         (L("Waiting"), [unit("short")] + scheme("continuous-YlRd")),
         (L("Vehicles"), scheme("continuous-BlPu") + [{"id": "max", "value": 1}]),
         (L("Share"), [unit("percentunit"), {"id": "min", "value": 0}, {"id": "max", "value": 1}]
          + by_steps(SHARE_STEPS)),
         (L("State"), [{"id": "mappings", "value": states}] + by_steps(STATE_STEPS)),
         (L("Profit last year"), [unit(MONEY)]), (L("Reliability"), [unit("percent")]),
         (L("Years left"), [{"id": "decimals", "value": 1}]),
         (L("Produced per year"), [unit("short")]), (L("Generated per year"), [unit("short")]),
         (L("Carried"), [unit("short")]), (L("Population"), [unit("short")]),
         (L("Line"), link("openttd-lines", "line")),
         (L("Station"), link("openttd-stations", "station")), (L("Town"), link("openttd-opportunities", "town")),
         (L("Industry"), link("openttd-opportunities", "town")), (L("Vehicle"), link("openttd-fleet", "vehicle"))])

    # --- the lists beside it ------------------------------------------------
    d.table(
        "Stations to look at", 16, 3, 8, 7,
        station_points() + '  |> sort(columns: ["waiting"], desc: true)\n',
        "The selected stations, fullest first, with their worst rating for the selected cargo. "
        "Click a name for the station's details.",
        [("station", "Station", None, link("openttd-stations", "station")),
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
        [("vehicle", "Vehicle", None, link("openttd-fleet", "vehicle")), ("line", "Line", None, None),
         ("profit_last_year", "Profit last year", MONEY, COLOR_TEXT + width(120)),
         ("state", "State", None, width(125) + [{"id": "mappings", "value": states},
                                                {"id": "custom.cellOptions", "value": {"type": "color-text"}}])])
    return d


DASHBOARDS = (overview, world_map, lines, stations, finances, fleet, opportunities, cargo, acceptance,
              company, server)


def build_all(out: Path, single: bool, lang: str = "en") -> list[str]:
    """Write every dashboard of one variant into ``out``."""
    global SINGLE, LANG
    SINGLE, LANG = single, lang
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for make in DASHBOARDS:
        dashboard = make()
        height = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in dashboard.panels)
        assert height == 22, f"{dashboard.name}: {height} grid units, expected 22"
        path = out / f"{dashboard.name}.json"
        path.write_text(json.dumps(dashboard.build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        written.append(f"{out.name}/{path.name}: {len(dashboard.panels)} panels")
    SINGLE, LANG = False, "en"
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
    args = parser.parse_args()
    set_currency(args.currency, args.rate, args.unit)
    MAP_URL = args.map_url.rstrip("/")
    root = Path(__file__).resolve().parent
    print(f"Money in {args.currency.upper()}: pounds x {RATE}, Grafana unit {MONEY}")
    for folder, single, lang in VARIANTS:
        for line in build_all(root / folder, single, lang):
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

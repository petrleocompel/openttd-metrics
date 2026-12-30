#!/usr/bin/env python3
"""Say what the transport network of a savegame needs: which lines to
strengthen, which to thin out and what to fix.

    python tools/network_report.py SAVE.sav [--newgrf DIR] [--language cs]
        [--rate 41 --unit Kč] [--top 25] [--company 0] [--cargo NAME]
        [--line NAME ...] [--station NAME ...]

The game has to play with cargo distribution: the report reads the game's own
link graph, the numbers its cargo flow overlay shows. A link is one cargo from
a station to the next one its vehicles stop at, and every number of a link is
per month: ``capacity`` is what the vehicles that travelled it could have
carried, ``carried`` what they did carry, ``planned`` what the game plans to
send over it and ``waiting`` what waits at its first station for exactly it.
``days`` is how long its vehicles take from the one station to the other.

A link belongs to the lines whose vehicles stop at its two stations one after
the other and can carry its cargo. Where several lines travel one link, its
numbers are split among them by how much of the cargo their vehicles hold.

``--line`` prints one line stop by stop instead of the report, and ``--station``
what waits at a station and the lines that stop there. Give the name as the
report writes it, cut short with … or not, or a part of it.
"""

from __future__ import annotations

import argparse
import collections
import dataclasses
import datetime
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import savegame  # noqa: E402

#: The load a line should end up with: the game's overlay turns amber above it.
TARGET = 0.8
#: A line whose busiest link stays below this load has vehicles to spare.
SPARE = 0.5
#: Cargo waits "for long" from this many months of what its link carries.
MONTHS_WAITING = 2
MODES = {0: "manual", 1: "asymmetric", 2: "symmetric"}
#: Owners from this number on are not companies: a station of an industry has one.
NO_COMPANY = 15
#: Cargo is a backlog from this many months of the capacity of its link.
MONTHS_BACKLOG = 6


def load(link) -> float:
    """How full a link is, as the game's overlay colours it."""
    return max(link.usage, link.planned) / max(link.capacity, 1)


def short(text: str, width: int) -> str:
    return text if len(text) <= width else text[:width - 1] + "…"


def holds(line, cargo: str) -> int:
    """How much of a cargo the vehicles of a line carry together."""
    return sum(v.capacities.get(cargo, 0) for v in line.vehicles)


def carrying(line, cargo: str) -> int:
    """How many vehicles of a line carry a cargo; all of them if none does."""
    return sum(1 for v in line.vehicles if v.capacities.get(cargo)) or len(line.vehicles)


class Report:
    def __init__(self, snap, top=25, company=None, rate=1.0, unit="£", out=None, cargo=None):
        self.snap, self.top, self.rate, self.unit = snap, top, rate, unit
        self.out = out or sys.stdout
        mine = (lambda x: True) if company is None else (lambda x: x.company == company)
        # An oil rig and other stations of industries belong to no company: anyone loads there.
        at = (lambda x: True) if company is None else (lambda x: x.company == company or x.company >= NO_COMPANY)
        wanted = (lambda c: True) if not cargo else (lambda c: c.lower() == cargo.lower())
        self.links = [l for l in snap.links if l.linked and at(l) and wanted(l.cargo)]
        self.gone = [l for l in snap.links if not l.linked and at(l) and wanted(l.cargo)]
        self.lines = [x for x in snap.lines if mine(x)]
        self.stations = [s for s in snap.stations if at(s)]
        if cargo:
            self.stations = [dataclasses.replace(s, cargo=[c for c in s.cargo if wanted(c.cargo)])
                             for s in self.stations]
        self.vehicles = [v for v in snap.vehicles if mine(v)]
        self.by_hop = collections.defaultdict(list)       # (origin, destination) -> lines
        for line in self.lines:
            for hop in set(line.hops):
                self.by_hop[hop].append(line)
        self.shares = self._shares()

    def say(self, text=""):
        print(text, file=self.out)

    # -- which line a link belongs to ------------------------------------------

    def carriers(self, link) -> list:
        """The lines that travel a link and can carry its cargo. If none can
        (their vehicles were refitted since), all that travel it."""
        lines = [x for x in self.by_hop[(link.origin, link.destination)] if x.vehicles]
        return [x for x in lines if holds(x, link.cargo)] or lines

    def _shares(self) -> dict:
        """(line, cargo) -> its part of the numbers of the links it travels."""
        out = {}
        for link in self.links:
            lines = self.carriers(link)
            total = sum(holds(x, link.cargo) or 1 for x in lines)
            for line in lines:
                part = (holds(line, link.cargo) or 1) / total
                p = out.setdefault((id(line), link.cargo), dict(
                    line=line, cargo=link.cargo, links=[], cap=0.0, use=0.0, plan=0.0, wait=0.0, miss=0.0,
                    shared=set()))
                p["links"].append(link)
                p["cap"] += link.capacity * part
                p["use"] += link.usage * part
                p["plan"] += link.planned * part
                p["wait"] += link.waiting * part
                p["miss"] += max(0, max(link.planned, link.usage) - link.capacity) * part
                p["shared"].update(x.name for x in lines if x is not line)
        return out

    def of_line(self, line) -> list:
        return [p for p in self.shares.values() if p["line"] is line]

    def peak(self, line):
        """The load of the busiest link of a line, ``None`` for a line without links."""
        return max((load(l) for p in self.of_line(line) for l in p["links"]), default=None)

    # -- how things are written -------------------------------------------------

    def money(self, pounds: float) -> str:
        value = pounds * self.rate
        for limit, letter in ((1e6, "M"), (1e3, "k")):
            if abs(value) >= limit:
                return f"{value / limit:.1f}{letter} {self.unit}"
        return f"{value:.0f} {self.unit}"

    def fleet(self, line, cargo: str = "") -> str:
        """``train 8× 2400 Passengers``: for one cargo, or for the one it carries most of."""
        if not line.vehicles:
            return f"{line.type} 0×"
        if not cargo:
            all_cargo = collections.Counter()
            for v in line.vehicles:
                all_cargo.update(v.capacities)
            cargo = all_cargo.most_common(1)[0][0] if all_cargo else "None"
        return f"{line.type} {carrying(line, cargo)}× {holds(line, cargo)} {cargo}"

    def profit(self, line) -> str:
        return self.money(sum(v.profit_last_year for v in line.vehicles))

    def with_others(self, p) -> str:
        return f"  [with: {', '.join(sorted(p['shared'])[:3])}]" if p["shared"] else ""

    def link_table(self, rows):
        self.say(f"{'cargo':10} {'from':24} {'to':24} {'cap':>6} {'carried':>7} {'plan':>6} {'wait':>6} "
                 f"{'days':>4}  lines")
        for l in rows[:self.top]:
            lines = "; ".join(f"{x.name} [{self.fleet(x, l.cargo)}]" for x in self.carriers(l)) or "none"
            self.say(f"{short(l.cargo, 10):10} {short(l.origin, 24):24} {short(l.destination, 24):24} "
                     f"{l.capacity:6} {l.usage:7} {l.planned:6} {l.waiting:6} {l.travel_days:4}  {lines}")

    # -- sections ---------------------------------------------------------------

    def summary(self) -> bool:
        snap = self.snap
        date = datetime.date.fromordinal(max(1, snap.game_days - 365))
        modes = ", ".join(f"{k} {MODES.get(v, v)}" for k, v in snap.distribution.items()) or "unknown"
        self.say(f"# Network report, game date {date.isoformat()}")
        self.say(f"cargo distribution: {modes}")
        if not self.links:
            self.say("\nNo links: the game hands all cargo out manually, or no vehicle has run yet. "
                     "This report needs cargo distribution.")
            return False
        waiting = sum(c.waiting for s in self.stations for c in s.cargo)
        unrouted = sum(c.unrouted for s in self.stations for c in s.cargo)
        self.say(f"lines {len(self.lines)}, vehicles {len(self.vehicles)}, stations {len(self.stations)}, "
                 f"links {len(self.links)}; waiting {waiting}, of it without a route {unrouted}")
        self.say("\n## Cargo (per month)")
        self.say(f"{'cargo':14} {'links':>5} {'capacity':>9} {'carried':>8} {'planned':>8} {'waiting':>8} "
                 f"{'over':>5} {'full':>5} {'idle':>5}")
        by = collections.defaultdict(list)
        for l in self.links:
            by[l.cargo].append(l)
        for cargo, ls in sorted(by.items(), key=lambda kv: -sum(l.capacity for l in kv[1])):
            self.say(f"{short(cargo, 14):14} {len(ls):5} {sum(l.capacity for l in ls):9} "
                     f"{sum(l.usage for l in ls):8} {sum(l.planned for l in ls):8} {sum(l.waiting for l in ls):8} "
                     f"{sum(l.planned > l.capacity for l in ls):5} "
                     f"{sum(l.usage >= 0.9 * l.capacity for l in ls if l.capacity):5} "
                     f"{sum(load(l) < 0.2 for l in ls if l.capacity >= 50):5}")
        self.say("over = planned above capacity, full = carried 90 % of capacity or more, "
                 "idle = load under 20 % on a link of 50+ capacity")
        return True

    def strengthen(self):
        rows = sorted((p for p in self.shares.values() if p["miss"] >= 1), key=lambda p: -p["miss"])
        self.say(f"\n## Strengthen: lines by the capacity they miss per month "
                 f"({len(rows)} line cargoes, {sum(p['miss'] for p in rows):.0f} missing in all)")
        self.say("load = max(planned, carried) / capacity over all links of the line; worst = the same on its "
                 "worst link; +veh = more of its vehicles that carry the cargo, for a load of 80 % over all its links")
        self.say(f"{'line':42} {'fleet':30} {'cap':>6} {'plan':>6} {'miss':>6} {'wait':>7} {'load':>5} {'worst':>5} "
                 f"{'+veh':>4} {'profit':>10}  worst link")
        for p in rows[:self.top]:
            line = p["line"]
            n = carrying(line, p["cargo"])
            factor = max(p["plan"], p["use"]) / max(p["cap"], 1)
            worst = max(p["links"], key=load)
            self.say(f"{short(line.name, 42):42} {short(self.fleet(line, p['cargo']), 30):30} {p['cap']:6.0f} "
                     f"{p['plan']:6.0f} {p['miss']:6.0f} {p['wait']:7.0f} {factor:5.1f} {load(worst):5.1f} "
                     f"{max(0, math.ceil(n * factor / TARGET) - n):4} {self.profit(line):>10}  "
                     f"{short(worst.origin, 22)} → {short(worst.destination, 22)} "
                     f"{worst.planned}/{worst.capacity}" + self.with_others(p))

    def overloaded(self):
        rows = sorted((l for l in self.links if max(l.planned, l.usage) > l.capacity),
                      key=lambda l: l.capacity - max(l.planned, l.usage))
        self.say(f"\n## The most overloaded links ({len(rows)} links above their capacity)")
        self.say("the link itself, whoever travels it: where one more vehicle of any of its lines helps most")
        self.link_table(rows)

    def thin(self):
        rows = []
        for line in self.lines:
            parts, n = self.of_line(line), len(line.vehicles)
            if n < 2 or not parts:
                continue
            peak = self.peak(line)
            keep = max(1, math.ceil(n * peak / TARGET))
            if peak < SPARE and keep < n:
                rows.append((n - keep, peak, keep, line, parts))
        rows.sort(key=lambda r: (-r[0], r[1]))
        self.say(f"\n## Thin out: lines whose busiest link is under {SPARE:.0%} ({len(rows)} lines)")
        self.say("peak = load of the line's busiest link, any cargo; keep = vehicles that leave that link at 80 %")
        self.say(f"{'line':42} {'fleet':30} {'cap':>6} {'carried':>7} {'plan':>6} {'wait':>6} {'peak':>5} "
                 f"{'keep':>4} {'profit':>10}")
        for _, peak, keep, line, parts in rows[:self.top]:
            total = {k: sum(p[k] for p in parts) for k in ("cap", "use", "plan", "wait")}
            shared = {"shared": set().union(*(p["shared"] for p in parts))}
            self.say(f"{short(line.name, 42):42} {short(self.fleet(line), 30):30} {total['cap']:6.0f} "
                     f"{total['use']:7.0f} {total['plan']:6.0f} {total['wait']:6.0f} {peak:5.2f} {keep:4} "
                     f"{self.profit(line):>10}" + self.with_others(shared))

    def losing(self):
        rows = []
        for line in self.lines:
            old = [v for v in line.vehicles if v.age_days >= 2 * 365]
            lost = sum(v.profit_last_year for v in old)
            if lost < 0:
                rows.append((lost, line))
        rows.sort(key=lambda r: r[0])
        self.say(f"\n## Losing money: lines whose vehicles of 2+ years lost money last year ({len(rows)} lines)")
        self.say("lost = by those vehicles alone; peak = load of the line's busiest link; carried = the most "
                 "of a link's capacity it did carry; - for a line without links")
        for lost, line in rows[:self.top]:
            peak = self.peak(line)
            carried = max((l.usage / max(l.capacity, 1) for p in self.of_line(line) for l in p["links"]),
                          default=None)
            self.say(f"{short(line.name, 42):42} {short(self.fleet(line), 30):30} lost {self.money(lost):>10}  "
                     f"peak {'-' if peak is None else f'{peak:.2f}'}  "
                     f"carried {'-' if carried is None else f'{carried:.2f}'}")

    def stuck(self):
        rows = [l for l in self.links if l.waiting >= 200 and l.waiting > MONTHS_WAITING * max(l.usage, 1)
                and l.usage < 0.6 * l.capacity]
        rows.sort(key=lambda l: -l.waiting)
        self.say(f"\n## Fix: cargo waits while the vehicles leave part-empty ({len(rows)} links)")
        self.say(f"over {MONTHS_WAITING} months of what the link carries wait for it, yet its vehicles were under "
                 "60 % full")
        self.link_table(rows)

    def backlog(self):
        rows = [l for l in self.links if l.waiting >= 500 and l.waiting >= MONTHS_BACKLOG * max(l.capacity, 1)]
        rows.sort(key=lambda l: -l.waiting / max(l.capacity, 1))
        self.say(f"\n## Backlog: links with {MONTHS_BACKLOG}+ months of their capacity waiting ({len(rows)} links)")
        self.say("a queue the monthly numbers do not show: a link can be only a little over its capacity and "
                 "still have years of cargo waiting")
        self.link_table(rows)

    def refit(self):
        by_hop = collections.defaultdict(list)
        for l in self.links:
            by_hop[(l.origin, l.destination)].append(l)
        rows = []
        for ls in by_hop.values():
            over = [l for l in ls if load(l) >= 1.2]
            idle = [l for l in ls if l.capacity >= 100 and load(l) < 0.4]
            if over and idle:
                rows.append((max(over, key=lambda l: max(l.planned, l.usage) - l.capacity),
                             max(idle, key=lambda l: l.capacity - max(l.planned, l.usage))))
        rows.sort(key=lambda r: r[0].capacity - max(r[0].planned, r[0].usage))
        self.say(f"\n## Refit: one cargo overloaded and another idle between the same two stations ({len(rows)})")
        self.say("capacity is there, for the wrong cargo: swap wagons or vehicles instead of adding")
        for over, idle in rows[:self.top]:
            lines = "; ".join(f"{x.name} [{self.fleet(x, idle.cargo)}]" for x in self.carriers(idle))
            self.say(f"{short(over.origin, 24):24} → {short(over.destination, 24):24} "
                     f"{over.cargo} {max(over.planned, over.usage)}/{over.capacity}, "
                     f"{idle.cargo} {max(idle.planned, idle.usage)}/{idle.capacity}  {lines}")

    def slow(self):
        back = {(l.cargo, l.destination, l.origin): l for l in self.links}
        rows = []
        for l in self.links:
            other = back.get((l.cargo, l.origin, l.destination))
            if other and l.travel_days >= 30 and l.travel_days >= 3 * max(other.travel_days, 1):
                rows.append((l, other))
        rows.sort(key=lambda r: -r[0].travel_days)
        self.say(f"\n## Fix: one way takes 3+ times longer than the way back ({len(rows)} links)")
        self.say("vehicles that queue, break down, wait for a full load or cannot find their way")
        for l, other in rows[:self.top]:
            lines = "; ".join(f"{x.name} [{self.fleet(x, l.cargo)}]" for x in self.carriers(l)) or "none"
            self.say(f"{short(l.cargo, 10):10} {short(l.origin, 24):24} → {short(l.destination, 24):24} "
                     f"{l.travel_days:4} days, back {other.travel_days:4}  {lines}")

    def starved(self):
        rows = [l for l in self.links if l.capacity >= 50 and l.planned > l.capacity
                and l.usage < 0.5 * l.capacity and l.waiting < max(l.usage, 1)]
        rows.sort(key=lambda l: l.capacity - l.planned)
        self.say(f"\n## Watch: planned above capacity, but little carried and little waiting ({len(rows)} links)")
        self.say("what the game plans to send here does not get this far")
        self.link_table(rows)

    def unrouted(self):
        rows = sorted(((c.unrouted, s, c) for s in self.stations for c in s.cargo if c.unrouted >= 100),
                      key=lambda r: -r[0])
        self.say(f"\n## Fix: cargo without a route ({len(rows)} station cargoes of 100+)")
        self.say("the game has no next station for it: the next vehicle of any line takes it")
        for n, s, c in rows[:self.top]:
            self.say(f"{short(s.name, 30):30} {short(c.cargo, 12):12} {n:6} of {c.waiting:6} waiting, "
                     f"rating {c.rating} %, {c.days_since_pickup} days since pickup")
        gone = sorted((l for l in self.gone if l.waiting >= 100), key=lambda l: -l.waiting)
        self.say(f"\n## Fix: cargo waits for a link that is gone ({len(gone)} of 100+)")
        for l in gone[:self.top]:
            self.say(f"{short(l.cargo, 10):10} {short(l.origin, 26):26} → {short(l.destination, 26):26} "
                     f"waiting {l.waiting}")

    def rarely_served(self):
        rows = sorted(((c.days_since_pickup, s, c) for s in self.stations for c in s.cargo
                       if c.days_since_pickup >= 20 and c.waiting >= 100), key=lambda r: (-r[0], -r[2].waiting))
        self.say(f"\n## Fix: nothing picked the cargo up for 20+ days ({len(rows)} station cargoes, 100+ waiting)")
        for days, s, c in rows[:self.top]:
            self.say(f"{short(s.name, 30):30} {short(c.cargo, 12):12} {days:4} days, waiting {c.waiting:6}, "
                     f"rating {c.rating} %")

    def fleet_care(self):
        vs = self.vehicles
        groups = (
            ("crashed", [v for v in vs if v.crashed]),
            ("stopped", [v for v in vs if v.stopped and not v.crashed]),
            ("past their lifespan", [v for v in vs if 0 < v.max_age_days < v.age_days and not v.crashed]),
            ("reliability under 40 %", [v for v in vs if v.reliability < 40 and not v.crashed]),
            ("without orders", [v for v in vs if not v.order_list]),
        )
        self.say("\n## Fleet care (vehicles by line)")
        for title, found in groups:
            names = collections.Counter(v.line or v.name for v in found)
            head = ", ".join(f"{name} ×{n}" if n > 1 else name for name, n in names.most_common(self.top))
            self.say(f"{title}: {len(found)}" + (f" — {head}" if found else ""))
        empty = [x.name for x in self.lines if not x.vehicles]
        if empty:
            self.say(f"lines without vehicles: {len(empty)} — {', '.join(empty[:self.top])}")

    def run(self):
        if not self.summary():
            return
        self.strengthen()
        self.overloaded()
        self.backlog()
        self.refit()
        self.thin()
        self.losing()
        self.stuck()
        self.slow()
        self.starved()
        self.unrouted()
        self.rarely_served()
        self.fleet_care()

    # -- one line, one station ---------------------------------------------------

    @staticmethod
    def named(things, wanted: str) -> list:
        """The things of that name; else those whose name has it in it, or
        starts as a name the report cut short with … does."""
        exact = [x for x in things if x.name == wanted]
        if exact:
            return exact
        if wanted.endswith("…"):
            return [x for x in things if x.name.startswith(wanted[:-1])]
        return [x for x in things if wanted.lower() in x.name.lower()]

    def station(self, wanted: str):
        found = self.named(self.stations, wanted)
        if not found:
            self.say(f"No station named like {wanted!r}.")
        for s in found:
            self.say(f"\n# {s.name}: {', '.join(s.facilities) or 'station'}" + (f", {s.town}" if s.town else ""))
            for c in sorted(s.cargo, key=lambda c: -c.waiting):
                self.say(f"{short(c.cargo, 12):12} waiting {c.waiting:6}, without a route {c.unrouted:6}, "
                         f"rating {c.rating:3} %, {c.days_since_pickup:4} days since pickup"
                         + ("" if c.supply is None else f", {c.supply} arrive per month"))
            lines = [x for x in self.lines if any(s.name in hop for hop in x.hops)]
            self.say(f"lines that stop here: {len(lines)}")
            for x in lines:
                peak = self.peak(x)
                self.say(f"  {x.name} [{self.fleet(x)}] peak {'-' if peak is None else f'{peak:.2f}'}")
            self.link_table(sorted((l for l in self.links if s.name in (l.origin, l.destination)),
                                   key=lambda l: (l.origin != s.name, -l.waiting)))

    def detail(self, wanted: str):
        found = self.named(self.lines, wanted)
        if not found:
            self.say(f"No line named like {wanted!r}.")
        links = collections.defaultdict(list)
        for l in self.links:
            links[(l.origin, l.destination)].append(l)
        for line in found:
            vs = line.vehicles
            capacities = collections.Counter()
            for v in vs:
                capacities.update(v.capacities)
            self.say(f"\n# {line.name}: {line.type}, {len(vs)} vehicle{'s' * (len(vs) != 1)}, "
                     + (", ".join(f"{n} {c}" for c, n in capacities.most_common()) or "no capacity"))
            if vs:
                self.say(f"loaded now {sum(v.load for v in vs)} of {sum(v.capacity for v in vs)}; "
                         f"profit last year {self.profit(line)}, this year "
                         f"{self.money(sum(v.profit_this_year for v in vs))}; "
                         f"age {min(v.age_days for v in vs) // 365}–{max(v.age_days for v in vs) // 365} years; "
                         f"models {', '.join(sorted({v.model for v in vs if v.model})) or 'unknown'}")
            self.say("its links in the order of its stops, with the other lines that carry the cargo over "
                     "them; 'no link' where its vehicles take nothing")
            self.say(f"{'cargo':10} {'from':24} {'to':24} {'cap':>6} {'carried':>7} {'plan':>6} {'wait':>6} "
                     f"{'days':>4}  also travelled by")
            for hop in line.hops:
                mine = [l for l in links.get(hop, ()) if line in self.carriers(l)]
                for l in mine:
                    others = ", ".join(x.name for x in self.carriers(l) if x is not line)
                    self.say(f"{short(l.cargo, 10):10} {short(l.origin, 24):24} {short(l.destination, 24):24} "
                             f"{l.capacity:6} {l.usage:7} {l.planned:6} {l.waiting:6} {l.travel_days:4}  {others}")
                if not mine:   # nothing its vehicles can carry travels this way: an empty way back
                    self.say(f"{'-':10} {short(hop[0], 24):24} {short(hop[1], 24):24}  no link")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save", help="the savegame, usually the newest autosave")
    ap.add_argument("--newgrf", help="directory with the game's NewGRFs: without it towns of a town-names "
                                     "NewGRF and vehicle models of a vehicle NewGRF have no names")
    ap.add_argument("--language", default="en", choices=sorted(savegame.LANGUAGES),
                    help="the language the game's own names are written in")
    ap.add_argument("--rate", type=float, default=1,
                    help="what one pound is in the game's currency: 41 for Czech koruna")
    ap.add_argument("--unit", default="£", help="what to write after an amount")
    ap.add_argument("--top", type=int, default=25, help="rows per section")
    ap.add_argument("--company", type=int, help="only this company, by its number in the game from 0")
    ap.add_argument("--cargo", help="only this cargo, by its English name: Passengers, Mail, Coal")
    ap.add_argument("--line", action="append", default=[], help="print this line stop by stop instead")
    ap.add_argument("--station", action="append", default=[],
                    help="print what waits at this station and the lines that stop there instead")
    args = ap.parse_args(argv)
    snap = savegame.parse_snapshot(args.save, savegame.NewGrfCache(args.newgrf), args.language)
    report = Report(snap, args.top, args.company, args.rate, args.unit, cargo=args.cargo)
    for name in args.line:
        report.detail(name)
    for name in args.station:
        report.station(name)
    if not args.line and not args.station:
        report.run()


if __name__ == "__main__":
    main()

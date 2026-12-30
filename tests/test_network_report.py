"""The network report: what it says about a small network built by hand."""

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import network_report as nr  # noqa: E402
import savegame as sg  # noqa: E402


def vehicle(line, capacities, profit=1000, age=1000, **more):
    cargo = max(capacities, key=capacities.get) if capacities else "None"
    values = dict(company=0, type="train", cargo=cargo, name="Train", unit=1, group="", line=line, route="",
                  profit_this_year=0, profit_last_year=profit, value=0, age_days=age, max_age_days=7000,
                  reliability=80, breakdowns=0, capacity=sum(capacities.values()), load=0, stopped=False,
                  crashed=False, build_year=1990, order_list=1, capacities=capacities)
    return sg.Vehicle(**{**values, **more})


def line(name, hops, vehicles):
    return sg.Line(company=0, type="train", name=name, vehicles=vehicles, hops=hops)


def link(cargo, origin, destination, capacity, usage, planned, waiting=0, days=10):
    return sg.Link(company=0, cargo=cargo, origin=origin, destination=destination, capacity=capacity,
                   usage=usage, planned=planned, waiting=waiting, travel_days=days)


def network():
    snap = sg.Snapshot(version=1, game_days=730000, distribution={"pax": 1})
    busy = line("Busy", [("A", "B"), ("B", "A")],
                [vehicle("Busy", {"Passengers": 100, "Mail": 20}) for _ in range(2)])
    post = line("Post", [("A", "B"), ("B", "A")], [vehicle("Post", {"Mail": 180}, profit=-500)])
    quiet = line("Quiet", [("C", "D"), ("D", "C")], [vehicle("Quiet", {"Passengers": 100}) for _ in range(4)])
    snap.lines = [busy, post, quiet]
    snap.vehicles = [v for x in snap.lines for v in x.vehicles]
    snap.links = [
        link("Passengers", "A", "B", 400, 400, 1000, waiting=3000),
        link("Passengers", "B", "A", 400, 300, 500),
        link("Mail", "A", "B", 440, 40, 44),
        link("Mail", "B", "A", 440, 44, 40, days=40),
        link("Passengers", "C", "D", 800, 100, 160),
        link("Passengers", "D", "C", 800, 60, 80, waiting=400),
    ]
    snap.stations = [sg.Station(company=0, name="A", cargo=[
        sg.StationCargo("Passengers", 3200, 40, 3, unrouted=200),
        sg.StationCargo("Mail", 150, 30, 25)])]
    return snap


def report(snap, **more):
    out = io.StringIO()
    return nr.Report(snap, out=out, **more), out


def section(text, title):
    start = text.index("## " + title)
    end = text.find("\n## ", start + 1)
    return text[start:end if end > 0 else None]


def test_a_link_is_split_by_what_each_line_holds_of_its_cargo():
    r, _ = report(network())
    busy, post, quiet = r.lines
    people = r.shares[(id(busy), "Passengers")]
    assert (people["cap"], people["plan"], people["miss"], people["wait"]) == (800, 1500, 700, 3000)
    assert (id(post), "Passengers") not in r.shares       # a mail train takes no passengers
    # Mail: 40 of the 220 the two lines hold is the Busy line's.
    assert round(r.shares[(id(busy), "Mail")]["cap"]) == 160
    assert round(r.shares[(id(post), "Mail")]["cap"]) == 720
    assert r.shares[(id(post), "Mail")]["shared"] == {"Busy"}
    assert r.peak(busy) == 2.5 and r.peak(quiet) == 0.2


def test_the_report_says_what_to_strengthen_thin_out_and_fix():
    r, out = report(network(), rate=41, unit="Kč")
    r.run()
    text = out.getvalue()
    assert "game date 1998-" in text and "pax asymmetric" in text

    strengthen = section(text, "Strengthen")
    assert "(1 line cargoes, 700 missing in all)" in strengthen
    row = [x for x in strengthen.splitlines() if x.startswith("Busy")][0].split()
    # capacity, planned, missing, waiting, load, worst, vehicles to add
    assert row[5:12] == ["800", "1500", "700", "3000", "1.9", "2.5", "3"]
    assert "A → B 1000/400" in strengthen

    assert "Passengers 1000/400, Mail 44/440" in section(text, "Refit")
    # The Post line is as empty, but has a single vehicle.
    assert [x.split()[0] for x in section(text, "Thin out").splitlines()[3:]] == ["Quiet"]
    assert " 0.20    1 " in section(text, "Thin out")
    assert "lost  -20.5k Kč  peak 0.10  carried 0.10" in section(text, "Losing money")
    assert "D " in section(text, "Fix: cargo waits while the vehicles leave part-empty")
    assert "Mail       B                        → A" in section(text, "Fix: one way takes")
    assert "200 of   3200 waiting" in section(text, "Fix: cargo without a route")
    assert "Mail           25 days" in section(text, "Fix: nothing picked the cargo up")
    assert "Backlog" in text and "A                        B" in section(text, "Backlog")


def test_one_company_only_and_a_game_without_links():
    snap = network()
    snap.lines[2].company = 1
    for v in snap.lines[2].vehicles:
        v.company = 1
    for l in snap.links[4:]:
        l.company = 1
    r, out = report(snap, company=1)
    assert [x.name for x in r.lines] == ["Quiet"] and len(r.links) == 2 and len(r.vehicles) == 4

    snap.links = []
    r, out = report(snap)
    r.run()
    assert "needs cargo distribution" in out.getvalue() and "Strengthen" not in out.getvalue()


def test_one_line_stop_by_stop():
    r, out = report(network())
    r.detail("pos")
    text = out.getvalue()
    assert "# Post: train, 1 vehicle, 180 Mail" in text
    assert "Passengers" not in text.split("also travelled by")[1]     # only what it can carry
    assert text.count("Busy") == 2
    r.detail("nothing like it")
    assert "No line named like" in out.getvalue()
    # A name as the report cuts it short.
    assert [x.name for x in r.named(r.lines, "Qui…")] == ["Quiet"] and not r.named(r.lines, "uie…")


def test_one_station_and_one_cargo():
    r, out = report(network())
    r.station("A")
    text = out.getvalue()
    assert "Passengers   waiting   3200, without a route    200, rating  40 %,    3 days since pickup" in text
    assert "lines that stop here: 2" in text and "Busy [train 2× 200 Passengers] peak 2.50" in text
    assert "Quiet" not in text

    r, out = report(network(), cargo="mail")
    assert {l.cargo for l in r.links} == {"Mail"} and [c.cargo for c in r.stations[0].cargo] == ["Mail"]
    assert r.peak(r.lines[0]) == 0.1


def test_a_station_of_no_company_stays_with_one_company():
    snap = network()
    snap.links[4].company = snap.links[5].company = 16      # an oil rig
    r, _ = report(snap, company=0)
    assert len(r.links) == 6 and r.peak(r.lines[2]) == 0.2

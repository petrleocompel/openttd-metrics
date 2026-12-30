---
name: network-advice
description: "Network advice from an OpenTTD savegame: which lines to strengthen, what to adjust, what to cut back. Use when the user asks what their network or lines need, or asks to look at the save."
---

# Network advice

Turn one savegame into actions for the player: which lines to strengthen, what to adjust, what to cut back, what to fix. `tools/network_report.py` supplies the numbers; its `--help` defines link, capacity, carried, planned and waiting, and every section of its report explains its own columns. This skill carries the judgement between those numbers and the advice.

Answer in the user's language.

## Steps

### 1. Collect the inputs

| Input | Flag |
| --- | --- |
| The savegame | positional |
| The game's NewGRF directory: town and vehicle names come from it | `--newgrf` |
| The language of the game's own names | `--language` |
| The game's currency: what one pound is in it, and its unit | `--rate`, `--unit` |

Take each from the first source that has it:

1. The user's message.
2. Your memory notes for this project: the deployment notes say where the game server keeps its autosaves and NewGRFs, how to reach them, and which language and currency the game plays in.
3. The user, asked once for everything still missing.

On the server, take the autosave with the newest modification time (the numbers in autosave names rotate) and the NewGRF directory. Copy them and change nothing there. The copies go into a scratch directory outside the repository: the repository is public and the save is the user's game.

Done when the save is on disk and each other input has a value.

### 2. Run the report

```sh
python tools/network_report.py SAVE --newgrf DIR --language LANG --rate RATE --unit UNIT --top 40 > SCRATCH/network-1.txt
```

It runs on a bare Python 3.11+ with nothing installed. Keep every report as its own file in the scratch directory: the next report of this conversation is compared against it.

- `No links` in the report: the game hands cargo out manually and this method has nothing to read. Tell the user so and stop.
- A warning ending in `which was not found`: a NewGRF is missing from the directory and names come out as numbers the user cannot recognise. Complete the directory and run again.

Done when the file holds the `Cargo` table and the command printed no warning.

### 3. State the balance

From the `Cargo` table, give every cargo that has links over its verdict:

- **Short as a whole**: planned exceeds capacity in sum. The network needs more capacity, wherever it is added.
- **Short in places**: capacity covers what is planned, yet links are over. The capacity sits on the wrong links, so moving it comes before buying.

A cargo with no link over is fine, unless several months of its capacity wait ([freight](#judging-a-line) hides a queue behind full loads).

The sections rank by absolute numbers, so passengers and mail fill them. A freight cargo that is short gets its own report: the same command with `--cargo NAME`.

With an earlier report in this conversation, say what moved: per cargo, and for every line the earlier advice named.

Done when every cargo of the table is short as a whole, short in places or fine.

### 4. Drill down

A row of a section names a line and its worst link. Which direction and which cargo carry the problem is in the line's own rows:

```sh
python tools/network_report.py SAVE … --line "First line" --line "Second line" … > SCRATCH/lines-1.txt
```

The candidates, all in one call:

- the first 15 rows of `Strengthen` and the first 10 of `Losing money`;
- every line of `Refit`, `Thin out`, `Fix: cargo waits while the vehicles leave part-empty` and `Fix: one way takes 3+ times longer`;
- every line a candidate shares links with (`[with: …]`).

A line that turns up only in the `also travelled by` column of that output gets a second call, and the drilling ends there.

- Two lines can carry one name. Both print, and their headings tell them apart by type and fleet.
- `no link` on a hop: the vehicles take no cargo over it, as on the empty way back of a freight line.

Done when every line the answer will name under Strengthen, Adjust or Cut back has its `--line` rows read.

### 5. Judge every candidate

Apply [Judging a line](#judging-a-line). A line takes two rows when two actions apply to it. Done when each candidate has a section of the answer and a concrete action, or is dropped; dropped lines stay out of the answer.

### 6. Answer

1. The balance: capacity, planned, carried, waiting and links over per cargo, then the verdict of step 3 in a sentence or two.
2. Four sections in this order: **Strengthen**, **Adjust** (refit, moves, orders, routes), **Cut back**, **Fix** (the `Fix` sections and `Fleet care`; a station stands in the first column where the report names one). Each is a table of about ten rows at most. The rows that matter most come first: by `miss` and `wait` where capacity is short, by vehicles freed and money lost where it is spare.

   | Line | Fleet | Why | Action |
   | --- | --- | --- | --- |
   | Northfield Loop | road 12× 480 passengers | load 4.9, worst link 7.0 (Northfield Woods → Northfield Centre), +57 | Replace the loop with a tram: 57 more buses is five times the fleet |
   | Harbour Post, Harbour Air | aircraft 2× 2000 mail; 2× 1100 passengers | mail at 20 % on legs where passengers are 5× over | Swap one mail aircraft for a passenger one |

   Write a line's name as the heading of its `--line` output does, which is how the game shows it. `Why` holds only the numbers that justify the action.
3. One or two lines of caveats, the [one month of history](#judging-a-line) among them.

The answer carries conclusions; the tool's output stays in the scratch files.

## Judging a line

Every number is one month of the game's link graph, and a new or just-changed link has little history behind it. Say so once and advise looking again after a month or two of game time.

`load`, `worst` and `peak` take the larger of planned and carried, so "over capacity" has three meanings. The `--line` rows tell which:

| Planned above `cap`, and | Means | Goes to |
| --- | --- | --- |
| carried near `cap` | The link is full | Strengthen |
| carried well under `cap`, much waiting | The vehicles leave part-empty | Adjust: orders |
| carried well under `cap`, little waiting (a `Watch` link) | The cargo does not arrive: a link before it is overloaded, or the plan is newer than the month of traffic | Nowhere; point at the link before it |

A line is **full** when it carries near its capacity, and **idle** when it is under half in every cargo and both directions with next to nothing waiting.

**Freight with full-load orders always looks full.** Judge a freight line by what waits for it, and by the station's rating where a `Fix` section prints one, in place of its load.

### Strengthen

- **`+veh` is linear** and counts vehicles like the line's own. At up to about twice the fleet, or a handful on a line of one or two vehicles, advise adding them. Past that the line has outgrown its vehicles: advise longer trains, bigger vehicles or another kind of transport (a loop of 12 buses that needs 40 more needs a tram or a train), and quote `+veh` as the proof.
- **Two rows for one line** are two cargoes on the same vehicles. Take the larger `+veh`; the two are never added. Where they differ widely, the mix of wagons is off as well.
- **Capacity is vehicle capacity times trips per month.** A link whose `cap` is a fraction of what the fleet holds has a long hop: `days` is how long it takes, and a big vehicle that makes it once in 50 days carries little. Advise more vehicles or a faster one, and tell the user why the capacity is so low.
- **`[with: …]` means shared links**: any of those lines can take the new vehicles, and each line's `+veh` covers only its own share of them. Choose by their `--line` rows: the line whose other links are full too puts all of the new capacity to work.
- **`Backlog` shows the queue the monthly numbers hide.** A link barely over its capacity with thousands waiting ranks with the links far over, and its line joins the candidates.

### Adjust

- **Refit beats adding**: capacity for the wrong cargo is already paid for. Settle a `Refit` row here, by refitting or swapping vehicles of the line with the idle cargo, before any vehicle is added on those links.
- **Moving beats buying**: an idle line beside a full one with the same kind of vehicle gives its spare vehicles to it. One row names both lines.
- **Cargo waits while the vehicles leave part-empty: the orders.** No loading at that stop, a leg travelled rarely, a conditional order. The report does not show orders: name the line and the leg, and tell the user what to check in the game's order list.
- **Losing money and full**: thinning would add to the overload. A line already under Strengthen stays there with its loss in `Why`; any other needs a cheaper vehicle or a longer haul.

### Cut back

- **`keep` is how many vehicles to leave**, taken from the line's busiest link in any cargo. Advise it for a line that is idle.
- **Losing money and idle: the first to cut.** The heading of `--line` also gives this year's profit: a line that has turned to profit drops out.
- **`Thin out` lists lines of two or more vehicles.** A one-vehicle line that loses money and is idle appears under `Losing money` alone, and the cut is the line itself.

### Fix

- **Nothing picked the cargo up for hundreds of days, or cargo without a route.** `--station NAME` prints what waits at the stop and the lines that stop there. No line: nothing serves the stop any more, so it gets a line or is removed. A line that is full: its vehicles arrive with no room, and the line goes to Strengthen.

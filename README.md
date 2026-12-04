# Undervisited Radar: Rank the Next Roblox Breakout

[![competition](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/zhumy0323-hue/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/zhumy0323-hue/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An offline program that reads a snapshot of Roblox game records and ranks
the new titles under 25,000 total visits most likely to pass 100,000 visits
within the following month.

[Competition page](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

## Run

```sh
python3 main.py
```

The program reads the snapshot from `/input/<id>.in` and writes its ranked
shortlist to `/output/<id>.out` as `{"ranked": ["g123", ...]}`. For local
testing it also accepts an input path (and optional output path) as
arguments: `python3 main.py examples/input/p01.in /tmp/p01.out`.

## How it ranks

A game can only reach 100k in 30 days if its daily visits are already
growing steadily and its current level is high enough for that growth to
compound to the gap. Each eligible game is judged on:

- **Sustained growth** — the log-linear slope of its 14 daily visit
  counts. A steady grower rises smoothly day after day (high R² of the
  log fit). A game carried by a single spike day is rejected when its
  recent-week slope is extreme or its last-3-days average dwarfs its
  last-7-days average. Flat or fading games are rejected too.
- **Projected reach** — the daily counts are extrapolated 30 days forward
  at the fitted growth rate (capped, so a noisy slope cannot explode the
  projection) from the recent level, and compared with the visits still
  needed to reach 100,000.
- **Staying power** — the share of visits that became favorites and the
  average session length nudge the projection up or down.
- **The week's mood** — the platform-wide drift (second-half vs
  first-half aggregate daily visits) tells a viral week from a quiet one.

Only games whose projected reach clears a bar are picked, and the bar is
partly relative to the strongest candidate that week, so a quiet week
yields a short list and a week with nothing convincing yields an empty
list — the only passing answer when nothing breaks out. In a strongly
rising week the list is topped up to 10 with the most promising very new
launches, which are lottery tickets: their history is too short to fit a
slope, so they are ranked on level and staying power alone.

## Verification

Tested locally against the kit's 13 public examples with the kit's own
checker: all 13 pass (ex1 scores 1.0000; the 12 practice snapshots score
0.45–1.00 at the 0.4 bar, including 1.0000 on all three nothing-broke-out
weeks). Two runs over every example produce byte-identical output, and a
run takes about 0.04 s per snapshot. A synthetic check confirms the
behaviour directly: a steady grower is picked, while a one-day spiker, a
flat game, and a game already over 25,000 visits are all left out.

Deterministic: Python 3 stdlib only, no network, no randomness, no clock
reads.

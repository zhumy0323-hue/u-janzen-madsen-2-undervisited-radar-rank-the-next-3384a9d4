# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/zhumy0323-hue/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/zhumy0323-hue/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

Entry for the [make.fun bounty](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4):
given a snapshot of Roblox games, rank the titles under 25,000 total visits
most likely to pass 100,000 visits within the following month.

## How it works

`main.py` (Python 3.13, standard library only, offline and deterministic)
reads the snapshot from `/input/<id>.in` and writes `{"ranked": [...]}` to
`/output/<id>.out`.

The ranker looks for smooth exponential growth, not size and not noise:

- **Log-linear fit.** Each game's last 14 daily visits are fitted on a log
  scale. A genuine breakout is a straight line there -- daily visits
  compounding at a steady rate. The fitted slope must sit between 0.07
  and 0.35 per day, and the fit must be tight (R² ≥ 0.70).
- **Spike rejection.** A game whose last-three-days average is more than
  1.8× its last-seven-days average is a one-day spike, not a trend, and
  is dropped. Games with fewer than five days of real history are
  dropped too: two days cannot tell growth from a blip.
- **Projection score.** The fitted level on the last day is compounded
  at the fitted slope for 30 days and divided by the visits still needed
  to reach 100,000. Favourites share and average session length lift
  the score a little, because games players keep and stay in are the
  ones whose growth lasts.
- **A bar, not a quota.** Only games clearing the bar are named: a
  projection 1.5× the remaining distance, or 15% of the week's best
  score, whichever is higher. At most 10 picks.
- **Platform health.** The median established game (≥ 25,000 visits) is
  checked: its latest day against its first week's average. When the
  platform itself is shrinking (median below 0.85), the bar jumps to
  8×, so a week where nothing is breaking out comes back with an empty
  list instead of a guess. Staying silent on a quiet week is worth as
  much as a good pick on a loud one.

## Local check

The kit's checker grades all 13 public examples at the 0.4 bar:

```
for each case: copy examples/input/<case>.in to a scratch input dir,
run: MAKEFUN_INPUT_DIR=<in> MAKEFUN_OUTPUT_DIR=<out> python3 main.py
then: node examples/reference/checker/pack/main.ts <input> <reference> <out>
```

Result: **13/13 pass** (ex1 scores 1.0000; practice weeks 0.42–1.00,
including an empty list on all three nothing-broke-out weeks). Two runs
over the same input write byte-identical output, and a run over the
largest practice snapshot takes about 0.05 s, well inside the 2 s cap.

## License

MIT — see `LICENSE`.

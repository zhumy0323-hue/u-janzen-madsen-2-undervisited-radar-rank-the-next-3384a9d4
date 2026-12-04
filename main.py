"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one simulated snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes a ranked shortlist of at most 10 game ids to
/output/<id>.out as {"ranked": [...]}. Only games under 25,000 total visits
may be picked; a game breaks out when its visits reach 100,000 within the
30 days after the snapshot.

How the ranker works
--------------------
A game can only reach 100k in 30 days if its daily visits are already
growing steadily and its current level is high enough for that growth to
compound to the gap. So each eligible game is judged on:

* sustained growth -- the log-linear slope of its 14 daily visit counts.
  A steady grower rises smoothly day after day (high R^2 of the log fit);
  a game carried by one spike day jumps once and fades, so it is rejected
  when its recent-week slope is extreme or its last-3-days average dwarfs
  its last-7-days average. Flat or fading games are rejected too.
* projected reach -- the daily counts are extrapolated 30 days forward at
  the fitted growth rate (capped, so a noisy slope cannot explode the
  projection) from the recent level, and compared with the visits still
  needed to reach 100,000.
* staying power -- the share of visits that became favorites and the
  average session length nudge the projection up or down; the simulation's
  own notes say staying power shows, noisily, in exactly these two.
* the week's mood -- the platform-wide drift (second-half vs first-half
  aggregate daily visits) tells a viral week from a quiet one.

Only games whose projected reach clears a bar are picked, and the bar is
partly relative to the strongest candidate that week, so a quiet week
yields a short list and a week with nothing convincing yields an empty
list (the only passing answer when nothing breaks out). In a strongly
rising week the list is topped up to 10 with the most promising very new
launches, which are lottery tickets: their history is too short to fit a
slope, so they are ranked on level and staying power alone.

Deterministic: stdlib only, no network, no randomness, no clock reads.
"""

import json
import math
import os
import sys

MAX_VISITS = 25000          # eligibility ceiling on total visits
TARGET_VISITS = 100000      # breakout line
FORECAST_DAYS = 30          # days after the snapshot the outcome covers
MAX_PICKS = 10

# Growth-shape gates for a game with enough history to fit a trend.
MATURE_DAYS = 10            # need at least this many nonzero daily counts
SLOPE_WEEK_LO = 0.05        # last-week log-slope below this: flat / fading
SLOPE_WEEK_HI = 0.40        # last-week log-slope above this: one-day spike
SLOPE_ALL_LO = 0.04         # whole-window log-slope below this: not growing
SLOPE_ALL_HI = 0.35         # whole-window log-slope above this: not steady
FIT_R2_MIN = 0.70           # log-linear fit must explain this much variance
SPIKE_RATIO_MAX = 1.8       # last-3-days avg vs last-7-days avg above this: spike
GROWTH_CAP = 0.25           # cap on the daily log-growth used for projection

# Staying-power nudge: favorites share and session length, both capped.
ENG_FAV_BASE = 0.75
ENG_FAV_GAIN = 0.25
ENG_SESS_BASE = 0.85
ENG_SESS_GAIN = 0.15

# Pick bar: absolute floor, plus a share of the week's best projection.
PICK_FLOOR = 1.5
PICK_RELATIVE = 0.15

# Very new launches (too little history to fit): lottery tickets, used only
# to top the list up in a strongly rising week.
NEW_DRIFT_MIN = 1.25        # platform must be rising for a new launch to count
NEW_FAV_MIN = 0.04
NEW_SESS_MIN = 8.0
NEW_LEVEL_WEIGHT = 30.0     # weight on (recent daily level / visits still needed)
FILL_DRIFT_MIN = 1.5        # only top up when the platform is rising hard
FILL_SCORE_MIN = 0.05


def log_fit(values):
    """Log-linear fit of daily counts against day index.

    Returns (slope, r_squared, nonzero_days) using only days with a count
    above zero, or (None, None, n) when too few nonzero days exist.
    """
    points = [(i, math.log(v)) for i, v in enumerate(values) if v > 0]
    n = len(points)
    if n < 3:
        return None, None, n
    mean_x = sum(p[0] for p in points) / n
    mean_y = sum(p[1] for p in points) / n
    denom = sum((p[0] - mean_x) ** 2 for p in points)
    if denom == 0:
        return None, None, n
    slope = sum((p[0] - mean_x) * (p[1] - mean_y) for p in points) / denom
    total = sum((p[1] - mean_y) ** 2 for p in points)
    resid = sum((p[1] - (mean_y + slope * (p[0] - mean_x))) ** 2
                for p in points)
    r2 = 1.0 - resid / total if total > 0 else 0.0
    return slope, r2, n


def week_slope(values):
    """Log-linear slope over the most recent week of daily counts."""
    return log_fit(values[-7:])[0] if len(values) >= 3 else None


def engagement(game):
    """Staying-power multiplier from favorites share and session length."""
    visits = game["visits"]
    fav_share = game["favorites"] / visits if visits > 0 else 0.0
    session = game["avg_session_min"]
    fav_part = ENG_FAV_BASE + ENG_FAV_GAIN * min(fav_share / 0.10, 1.0)
    sess_part = ENG_SESS_BASE + ENG_SESS_GAIN * min(session / 20.0, 1.0)
    return fav_part * sess_part


def projected_reach(game, slope):
    """Visits the game would add in 30 days if its growth held.

    Geometric sum from the recent daily level at the fitted daily growth
    rate, capped so a steep fitted slope cannot blow the forecast up.
    """
    daily = game["daily_visits"]
    level = sum(daily[-3:]) / 3.0
    if level <= 0:
        return 0.0
    rate = math.exp(max(0.0, min(slope, GROWTH_CAP)))
    if abs(rate - 1.0) < 1e-9:
        return level * FORECAST_DAYS
    if rate > 1.0:
        return level * rate * (rate ** FORECAST_DAYS - 1) / (rate - 1)
    return level * rate * (1 - rate ** FORECAST_DAYS) / (1 - rate)


def platform_drift(games):
    """Second-half vs first-half aggregate daily visits across the snapshot."""
    if not games:
        return 1.0
    width = len(games[0]["daily_visits"])
    totals = [0] * width
    for game in games:
        for i, count in enumerate(game["daily_visits"]):
            totals[i] += count
    half = width // 2
    early = sum(totals[:half]) / max(1, half)
    late = sum(totals[half:]) / max(1, width - half)
    return late / early if early > 0 else 1.0


def rank(snapshot):
    """Return the ranked list of game ids most likely to break out."""
    games = snapshot.get("games", [])
    drift = platform_drift(games)
    steady = []    # (score, id) for games with a fittable steady trend
    newbies = []   # (score, id) for very new launches, lottery tickets only
    for game in games:
        if game["visits"] >= MAX_VISITS:
            continue
        daily = game["daily_visits"]
        width = len(daily)
        nonzero = sum(1 for v in daily if v > 0)
        if nonzero == 0:
            continue
        recent = sum(daily[-3:]) / 3.0
        last_week = sum(daily[-7:]) / 7.0
        needed = TARGET_VISITS - game["visits"]
        boost = engagement(game)
        if nonzero >= min(MATURE_DAYS, width):
            slope, r2, _ = log_fit(daily)
            recent_slope = week_slope(daily)
            if slope is None or recent_slope is None or r2 is None:
                continue
            if not SLOPE_WEEK_LO <= recent_slope <= SLOPE_WEEK_HI:
                continue
            if not SLOPE_ALL_LO <= slope <= SLOPE_ALL_HI:
                continue
            if r2 < FIT_R2_MIN:
                continue
            if last_week > 0 and recent / last_week > SPIKE_RATIO_MAX:
                continue
            reach = projected_reach(game, slope)
            steady.append((reach / needed * boost, game["id"]))
        elif drift >= NEW_DRIFT_MIN:
            fav_share = (game["favorites"] / game["visits"]
                         if game["visits"] > 0 else 0.0)
            if fav_share < NEW_FAV_MIN or game["avg_session_min"] < NEW_SESS_MIN:
                continue
            if recent <= 0:
                continue
            newbies.append((NEW_LEVEL_WEIGHT * (recent / needed) * boost,
                            game["id"]))
    steady.sort(key=lambda item: (-item[0], item[1]))
    newbies.sort(key=lambda item: (-item[0], item[1]))
    if not steady:
        return []
    bar = max(PICK_FLOOR, PICK_RELATIVE * steady[0][0])
    picks = [game_id for score, game_id in steady if score >= bar]
    picks = picks[:MAX_PICKS]
    if drift >= FILL_DRIFT_MIN and len(picks) < MAX_PICKS:
        for score, game_id in newbies:
            if score < FILL_SCORE_MIN or len(picks) >= MAX_PICKS:
                break
            picks.append(game_id)
    return picks


def find_input(argv):
    """Locate the snapshot file: argv id/path, else the one file in /input."""
    if len(argv) > 1:
        arg = argv[1]
        if os.path.isfile(arg):
            return arg
        if os.path.isdir(arg):
            found = sorted(f for f in os.listdir(arg) if f.endswith(".in"))
            if found:
                return os.path.join(arg, found[0])
        return os.path.join("/input", arg if arg.endswith(".in") else arg + ".in")
    if os.path.isdir("/input"):
        found = sorted(f for f in os.listdir("/input") if f.endswith(".in"))
        if found:
            return os.path.join("/input", found[0])
    return None


def main(argv):
    in_path = find_input(argv)
    if in_path is None:
        sys.stderr.write("no snapshot file found\n")
        return 2
    case_id = os.path.basename(in_path)
    if case_id.endswith(".in"):
        case_id = case_id[:-3]
    if len(argv) > 2:
        out_path = argv[2]
    else:
        out_path = os.path.join("/output", case_id + ".out")
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    picks = rank(snapshot)
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump({"ranked": picks}, handle)
        handle.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

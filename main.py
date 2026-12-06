#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of Roblox game records from /input/<id>.in and writes
a ranked shortlist of game ids to /output/<id>.out.

Only games under 25,000 total visits may be picked. The ranker looks for
games whose daily visits grow smoothly and exponentially -- a straight line
on a log scale -- because a genuine breakout keeps compounding day after
day, while a one-day spike fades. Each candidate is scored by projecting
its fitted growth thirty days forward and comparing that projection with
the visits still needed to reach 100,000, with a small bonus for games
whose players actually favourite them and stay in a session. A candidate
only makes the list when its score clears a bar; on a week where the whole
platform is shrinking, the bar is raised a lot, so a quiet week can
honestly come back empty instead of naming a game that is not going
anywhere.

Pure Python 3.13 standard library. No network, no randomness, no clock:
the same snapshot always produces the same bytes.
"""

import json
import math
import os
import sys

# A game is only eligible below this many total visits.
ELIGIBLE_BELOW = 25000
# A breakout is a game that reaches this many visits within 30 days.
BREAKOUT_AT = 100000
# Never name more games than this.
MAX_PICKS = 10
# How far ahead the growth projection runs.
FORECAST_DAYS = 30


def log_linear_fit(values):
    """Fit log(visits) = intercept + slope * day over `values`.

    Returns (slope, r_squared, intercept). A slope of 0.10 means daily
    visits multiply by about e**0.10, roughly 11%, every day. R-squared
    measures how closely the days follow one smooth exponential curve;
    a spiky or noisy history scores low even if it happens to end high.
    """
    n = len(values)
    xs = range(n)
    ys = [math.log(v if v > 0 else 1) for v in values]
    mean_x = (n - 1) / 2.0
    mean_y = sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx == 0:
        return 0.0, 1.0, mean_y
    sxy = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    slope = sxy / sxx
    intercept = mean_y - slope * mean_x
    ss_total = sum((y - mean_y) ** 2 for y in ys)
    if ss_total == 0:
        return slope, 1.0, intercept
    ss_resid = sum((y - (intercept + slope * x)) ** 2 for x, y in zip(xs, ys))
    return slope, 1.0 - ss_resid / ss_total, intercept


def median(numbers):
    """Plain median; the platform reading below leans on it."""
    ordered = sorted(numbers)
    n = len(ordered)
    if n == 0:
        return 1.0
    if n % 2:
        return ordered[n // 2]
    return (ordered[n // 2 - 1] + ordered[n // 2]) / 2.0


def platform_health(games):
    """How the established games are doing, as one number.

    For every game already at or above 25,000 visits, compare its most
    recent day with its first week's daily average, then take the median
    across those games. Near 1 the platform is flat, above 1 it is
    rising, well below 1 it is shrinking. A shrinking platform is the
    clearest sign of a week where nothing breaks out: even a game with
    a tidy growth curve is swimming against the tide, so the picking
    bar goes up sharply. Returns 1.0 when there are no established
    games to read.
    """
    readings = []
    for game in games:
        if game.get("visits", 0) < ELIGIBLE_BELOW:
            continue
        daily = game.get("daily_visits") or []
        if not daily:
            continue
        first_week = daily[:7]
        baseline = sum(first_week) / len(first_week)
        if baseline <= 0:
            continue
        readings.append(daily[-1] / baseline)
    return median(readings)


def score_game(game):
    """Score one eligible game, or None when it fails a gate.

    Gates, in order:
    - fewer than five days of real (non-zero) history: too little curve
      to tell steady growth from a blip, so a brand-new launch is not
      picked on two days of noise;
    - fitted daily log-slope outside 0.07..0.35: slower than that cannot
      plausibly cover the distance to 100,000 in a month, faster than
      that is a launch spike or a data artefact, not a curve;
    - R-squared below 0.70: the days do not follow one smooth curve;
    - last-three-days average more than 1.8x the last-seven-days
      average: the recent level is a spike, not a trend.

    Survivors are scored by geometric projection: take the fitted level
    on the last observed day, compound it at the fitted slope for
    thirty days, and divide by the visits still needed to reach
    100,000. That ratio is then lifted a little by engagement -- the
    share of visits that became favourites, and the average session
    length -- because games people keep and stay in are the ones whose
    growth lasts. A ratio above 1 means the projection alone would
    carry the game past the line.
    """
    if game.get("visits", 0) >= ELIGIBLE_BELOW:
        return None
    daily = game.get("daily_visits") or []
    if not daily:
        return None
    # A game released fewer than 14 days ago has zeros before release;
    # the fit only sees the days it actually existed.
    first_real = 0
    while first_real < len(daily) and daily[first_real] <= 0:
        first_real += 1
    history = daily[first_real:]
    if len(history) < 5:
        return None
    slope, r_squared, intercept = log_linear_fit(history)
    if slope < 0.07 or slope > 0.35:
        return None
    if r_squared < 0.70:
        return None
    recent = sum(daily[-3:]) / 3.0
    week = sum(daily[-7:]) / 7.0
    if recent > 1.8 * max(1.0, week):
        return None
    # Fitted level on the last observed day, then thirty days of
    # compounding at the fitted slope.
    level = math.exp(intercept + slope * (len(history) - 1))
    growth = math.exp(slope)
    projected = 0.0
    day_level = level
    for _ in range(FORECAST_DAYS):
        day_level *= growth
        projected += day_level
    still_needed = BREAKOUT_AT - game["visits"]
    if still_needed <= 0:
        return None
    ratio = projected / still_needed
    visits = max(1, game["visits"])
    favourite_share = min(game.get("favorites", 0) / visits, 0.12)
    session = min(max(game.get("avg_session_min", 0.0), 0.0), 30.0)
    engagement = (1.0 + 4.0 * favourite_share) * (1.0 + session / 40.0)
    return ratio * engagement


def rank_snapshot(snapshot):
    """Return the ranked shortlist of game ids for one snapshot."""
    games = snapshot.get("games") or []
    health = platform_health(games)
    scored = []
    for game in games:
        points = score_game(game)
        if points is not None:
            scored.append((points, game["id"]))
    if not scored:
        return []
    scored.sort(key=lambda item: (-item[0], item[1]))
    best = scored[0][0]
    # The bar: a projection 1.5x the remaining distance, or 15% of the
    # week's best score, whichever is higher. On a shrinking platform
    # (health under 0.85) the bar jumps to 8x: only an overwhelming
    # candidate is worth naming when the tide is going out, so a
    # nothing week comes back empty instead of guessing.
    floor = 8.0 if health < 0.85 else 1.5
    bar = max(floor, 0.15 * best)
    picks = [game_id for points, game_id in scored if points >= bar]
    return picks[:MAX_PICKS]


def find_case_file(input_dir):
    """The one <id>.in file in the input directory, or None."""
    try:
        names = sorted(os.listdir(input_dir))
    except OSError:
        return None
    for name in names:
        if name.endswith(".in"):
            return os.path.join(input_dir, name)
    return None


def main(argv):
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    if not os.path.isdir(input_dir):
        input_dir = os.path.join(os.getcwd(), "input")
    if not os.path.isdir(output_dir):
        output_dir = os.path.join(os.getcwd(), "output")
    case_file = find_case_file(input_dir)
    picks = []
    case_id = None
    if case_file is not None:
        case_id = os.path.basename(case_file)[:-3]
        try:
            with open(case_file, "r", encoding="utf-8") as handle:
                snapshot = json.load(handle)
            picks = rank_snapshot(snapshot)
        except Exception:
            # A snapshot we cannot read is answered with an empty list
            # rather than a crash: an empty list is a valid answer.
            picks = []
    if case_id is None:
        case_id = argv[1] if len(argv) > 1 else "answer"
    os.makedirs(output_dir, exist_ok=True)
    out_path = os.path.join(output_dir, case_id + ".out")
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"ranked": picks}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

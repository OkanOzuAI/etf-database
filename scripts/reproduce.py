"""Computes an announced weekly decision again from the prices archived with it.

Usage:  python reproduce.py 2026-11-20

The prices of the decision (archive/data/<decision day>/) are used instead of data/clean,
and nothing in public/data is changed: the results are written to a temporary folder. The
script prints the announced weight and the computed weight of every fund and says whether
they are the same.

To use the exact code of that week instead of the current code, see docs/competition.md
("Reproducing a weekly allocation").
"""
import json
import sys
import tempfile
from pathlib import Path

import config

TOLERANCE = 0.011  # weights are announced with two decimals: a difference of 0.01 points is rounding


def main(decision_day):
    announced = json.loads((config.ROOT / "archive" / "announcements" / f"{decision_day}.json").read_text())

    # Read the archived prices and write the results to a temporary folder
    config.CLEAN_DIR = config.ROOT / "archive" / "data" / decision_day
    config.OUTPUT_DIR = Path(tempfile.mkdtemp())
    import decide  # imported here, after the folders are changed
    import portfolio

    portfolio.main()
    computed = json.loads((config.OUTPUT_DIR / "portfolio.json").read_text())
    assert computed["decision_day"] == decision_day, f"the archived prices give the decision day {computed['decision_day']}"

    version_1_1 = "hold_band" in announced
    if version_1_1:
        decide.main()
        rows = json.loads((config.OUTPUT_DIR / "decision.json").read_text())["rows"]
        result = {row["symbol"]: (row["target"], row["action"], row["weight"]) for row in rows}
    else:
        result = {item["symbol"]: (item["weight"], "", item["weight"]) for item in computed["holdings"]}

    weights = {row["symbol"]: row for row in announced["allocation"]}
    print(f"Decision of {decision_day}, version {announced['algorithm_version']}")
    print(f"{'fund':6s} {'announced':>10s} {'computed':>10s}  action")
    same = True
    for symbol, (target, action, weight) in result.items():
        row = weights.get(symbol, {"weight": 0.0, "action": "-" if version_1_1 else ""})
        match = abs(row["weight"] - weight) <= TOLERANCE and (not version_1_1 or row.get("action", "-") in (action, "-"))
        same &= match
        if row["weight"] > 0 or weight > 0:
            print(f"{symbol:6s} {row['weight']:9.2f}% {weight:9.2f}%  {action}{'' if match else '  <- different'}")
    print("RESULT:", "the same as announced" if same else "DIFFERENT from the announcement")
    return same


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1]) else 1)

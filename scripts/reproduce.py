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
        made = json.loads((config.OUTPUT_DIR / "decision.json").read_text())
        rows = {row["symbol"]: row for row in made["rows"]}
        cash = made["cash"]
    else:
        rows = {item["symbol"]: {"weight": item["weight"]} for item in computed["holdings"]}
        cash = computed["cash"]

    # Every fund of the universe is compared: a fund the announcement does not list had weight 0 (and action "-" or SELL)
    listed = {row["symbol"]: row for row in announced["allocation"]}
    print(f"Decision of {decision_day}, version {announced['algorithm_version']}")
    print(f"{'fund':6s} {'announced':>10s} {'computed':>10s}  {'action':6s}")
    same = True
    for symbol, row in rows.items():
        mine = listed.get(symbol, {"weight": 0.0})
        match = abs(mine["weight"] - row["weight"]) <= TOLERANCE
        if version_1_1 and symbol in listed:  # also the current weight, the target and the action
            match &= abs(mine["current"] - row["current"]) <= TOLERANCE and abs(mine["target"] - row["target"]) <= TOLERANCE
            match &= mine["action"].replace("HOLD", "KEEP") == row["action"]  # KEEP was called HOLD in version 1.1
        same &= match
        if mine["weight"] > 0 or row["weight"] > 0:
            print(f"{symbol:6s} {mine['weight']:9.2f}% {row['weight']:9.2f}%  {row.get('action', ''):6s}{'' if match else '  <- different'}")
    announced_cash = sum(announced["cash"].values())
    cash_match = abs(announced_cash - cash) <= TOLERANCE
    same &= cash_match
    print(f"{'cash':6s} {announced_cash:9.2f}% {cash:9.2f}%{'' if cash_match else '  <- different'}")
    print("RESULT:", "the same as announced" if same else "DIFFERENT from the announcement")
    return same


if __name__ == "__main__":
    sys.exit(0 if main(sys.argv[1]) else 1)

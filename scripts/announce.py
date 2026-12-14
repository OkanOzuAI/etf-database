"""Step 6 - Weekly announcements of the competition (Phase 5).

Every weekly decision is published on the site the day after its decision day, before its orders.
This script keeps a copy of each decision as it was first announced, in archive/announcements/:
one JSON file and one Markdown file per decision day. It also keeps the prices the decision
was made with, in archive/data/<decision day>/ (one CSV per instrument, in the format of
data/clean), so the decision can be computed again later (scripts/reproduce.py). A file that
exists is never written again, so an earlier announcement can never be changed by later data
or code.

python announce.py             archive the decision in public/data/portfolio.json (daily update)
python announce.py --backfill  archive the decisions already published, from the git history
"""
import json
import subprocess
import sys

import pandas as pd

import config

ARCHIVE_DIR = config.ROOT / "archive" / "announcements"
DATA_DIR = config.ROOT / "archive" / "data"
PORTFOLIO_FILE = "public/data/portfolio.json"
CASH = "CASH"


def order_day(decision_day):
    """The first weekday, ORDER_DELAY_DAYS after the decision or later: the day the orders are given.

    A Monday decision has its orders on Wednesday; the Friday decisions had them on Monday.
    """
    day = pd.Timestamp(decision_day) + pd.Timedelta(days=config.ORDER_DELAY_DAYS)
    return pd.offsets.BDay().rollforward(day).strftime("%Y-%m-%d")


def explain(portfolio, previous):
    """Short explanation of the signals and of the changes against the decision before."""
    holdings = portfolio["holdings"]
    rising = [item["symbol"] for item in holdings if item["uptrend"]]
    falling = [item["symbol"] for item in holdings if not item["uptrend"]]
    signals = (
        f"{len(rising)} of {len(holdings)} funds were in an uptrend (50-day average above the 200-day average): "
        f"{', '.join(rising)}. Not in an uptrend: {', '.join(falling) or 'none'}. "
        "Funds in an uptrend get a weight in proportion to 1 / volatility, at most "
        f"{portfolio['settings']['max_weight']:.0%} each, and each market keeps at least "
        f"{portfolio['settings']['min_market_weight']:.0%}."
    )

    changes = []
    for item in holdings:
        before = previous.get(item["symbol"], 0.0)
        now = item["weight"]
        if before == 0 and now > 0:
            reason = "its trend turned up" if item["uptrend"] else "held only to keep its market at the minimum"
            changes.append(f"{item['symbol']} added at {now:.2f}% ({reason})")
        elif before > 0 and now == 0:
            reason = " (its trend turned down)" if not item["uptrend"] else ""
            changes.append(f"{item['symbol']} removed, {before:.2f}% sold{reason}")
        elif abs(now - before) >= 1:
            changes.append(f"{item['symbol']} {before:.2f}% -> {now:.2f}%")
    return {"signals": signals, "changes": changes or ["No weight changed by 1 percentage point or more."]}


def decision_changes(decision):
    """The trades of a decision since version 1.1: what is bought, sold or kept, and why."""
    lines = []
    for row in decision["rows"]:
        move = f"{row['current']:.2f}% -> {row['weight']:.2f}% (target {row['target']:.2f}%)"
        if row["action"] == "SELL" and row["target"] == 0:
            lines.append(f"SELL {row['symbol']}: {move}, its trend ended")
        elif row["action"] in ("BUY", "SELL"):
            lines.append(f"{row['action']} {row['symbol']}: {move}")
        elif row["action"] == "KEEP":
            lines.append(f"KEEP {row['symbol']} at {row['current']:.2f}% (target {row['target']:.2f}%, {row['reason']})")
    return lines


def week_note(decision):
    """What kind of week this is: too late for trades, a check week, or a full decision."""
    if decision["late"]:
        return " This decision was not published before its order day, so it has no trades: the holdings stay as they are."
    if not decision["check_week"]:
        return ""
    if any(row["action"] in ("BUY", "SELL") for row in decision["rows"]):
        return " Check week: the trend of a held fund ended or a limit was broken, so the full decision is made this week."
    return " Check week: no held fund lost its uptrend and no limit is broken, so every fund is kept."


def announcement(portfolio, submitted_at, commit=None, decision=None):
    """Builds the announcement of the decision in portfolio.json (the format asked for in Phase 5).

    decision: the content of decision.json (since version 1.1). It adds the current weight, the target
    and the action (BUY, SELL or KEEP) of every fund; the announced weight is the weight after
    the trades. Without it (version 1.0) the announced weights are the targets.
    """
    history = {week["date"]: week["weights"] for week in portfolio["history"]}
    days = sorted(history)
    position = days.index(portfolio["decision_day"])
    previous = history[days[position - 1]] if position > 0 else {}

    if decision is not None:
        keys = ["symbol", "name", "type", "market", "currency", "current", "target", "action", "weight"]
        held = [{key: row[key] for key in keys} for row in decision["rows"] if row["weight"] > 0]
        explanation = explain(portfolio, previous)
        explanation["signals"] += (
            f" Keep rule: a fund closer than {decision['hold_band'] * 100:g} percentage points to its target is kept, not traded."
            + week_note(decision)
        )
        explanation["changes"] = decision_changes(decision)
        return {
            **announcement(portfolio, submitted_at, commit),
            "algorithm_version": decision["version"],
            "hold_band": decision["hold_band"],
            "allocation": held,
            "market_totals": decision["totals"],
            "cash": {"TRY": decision["cash"], "USD": 0.0},
            "total": round(sum(row["weight"] for row in held) + decision["cash"], 2),
            "explanation": explanation,
        }

    held = [item for item in portfolio["holdings"] if item["weight"] > 0]
    return {
        "developer": config.DEVELOPER,
        "submitted_at": submitted_at,  # when the decision was first published on the site (UTC)
        "published_on": config.SITE_URL,
        "commit": commit,              # git commit that published it (None if not known yet)
        "decision_day": portfolio["decision_day"],
        "data_until": portfolio["data_until"],  # last day with a price in each market
        "algorithm_version": portfolio["version"],
        "settings": portfolio["settings"],
        "effective_window": {
            "orders_on": order_day(portfolio["decision_day"]),
            "until": "the orders of the next weekly decision",
        },
        "report_currency": portfolio["report_currency"],
        "usdtry": portfolio["usdtry"],
        "allocation": [
            {key: item[key] for key in ["symbol", "name", "type", "market", "currency", "weight"]} for item in held
        ],
        "market_totals": {name: value for name, value in portfolio["totals"].items() if name != CASH},
        "cash": {"TRY": portfolio["cash"], "USD": 0.0},
        "total": round(sum(item["weight"] for item in held) + portfolio["cash"], 2),
        "explanation": explain(portfolio, previous),
    }


def to_markdown(item):
    """The announcement as a short Markdown page."""
    lines = [
        f"# Weekly announcement: decision of {item['decision_day']}",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Developer | {item['developer']} |",
        f"| Submission time (UTC) | {item['submitted_at']} (published on {item['published_on']}) |",
        f"| Published by commit | {item['commit'] or 'see the git history'} |",
        f"| Latest data | " + ", ".join(f"{market}: {day}" for market, day in item["data_until"].items()) + " |",
        f"| Algorithm version | {item['algorithm_version']} |",
        f"| Effective window | orders on {item['effective_window']['orders_on']}, held until {item['effective_window']['until']} |",
        f"| Reporting currency | {item['report_currency']} (USD/TRY {item['usdtry']}) |",
        "",
        "| Holding | Market or currency | Weight |",
        "|---|---|---:|",
    ]
    if "hold_band" in item:  # since version 1.1: also the current weight, the target and the action
        lines[-2:] = ["| Holding | Market or currency | Current | Target | Action | Weight |", "|---|---|---:|---:|---|---:|"]
        lines += [
            f"| {row['symbol']} ({row['name']}) | {row['market']} | {row['current']:.2f}% | {row['target']:.2f}% | {row['action']} | {row['weight']:.2f}% |"
            for row in item["allocation"]
        ]
        lines += [f"| Cash | {currency} | | | | {value:.2f}% |" for currency, value in item["cash"].items()]
        lines += [f"| **Total** | All holdings | | | | **{item['total']:.2f}%** |", ""]
    else:
        lines += [f"| {row['symbol']} ({row['name']}) | {row['market']} | {row['weight']:.2f}% |" for row in item["allocation"]]
        lines += [f"| Cash | {currency} | {value:.2f}% |" for currency, value in item["cash"].items()]
        lines += [f"| **Total** | All holdings | **{item['total']:.2f}%** |", ""]
    lines += ["Market totals: " + ", ".join(f"{market} {value:.2f}%" for market, value in item["market_totals"].items()), ""]
    lines += ["**Signals.** " + item["explanation"]["signals"], "", "**Changes against the previous decision:**", ""]
    lines += [f"- {change}" for change in item["explanation"]["changes"]]
    return "\n".join(lines) + "\n"


def save(item):
    """Writes the announcement if this decision day has none yet. Returns True if it was written."""
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    path = ARCHIVE_DIR / f"{item['decision_day']}.json"
    if path.exists():
        return False  # the original announcement stays as it is
    path.write_text(json.dumps(item, indent=2, ensure_ascii=False) + "\n")
    (ARCHIVE_DIR / f"{item['decision_day']}.md").write_text(to_markdown(item))
    return True


def save_data(decision_day, prices):
    """Keeps the prices of a decision: one CSV per instrument with the columns date and adj_close.

    prices is {name: price series}. Nothing is written if the folder of this day exists.
    """
    folder = DATA_DIR / decision_day
    if folder.exists():
        return
    folder.mkdir(parents=True)
    for name, price in prices.items():
        pd.DataFrame({"date": price.index.strftime("%Y-%m-%d"), "adj_close": price.to_numpy()}).to_csv(
            folder / f"{name}.csv", index=False
        )


def current_data():
    """The adjusted closing prices of every instrument and of the exchange rate, as downloaded now."""
    names = list(config.SYMBOLS) + [config.FX_NAME]
    return {name: pd.read_csv(config.CLEAN_DIR / f"{name}.csv", index_col="date", parse_dates=True)["adj_close"] for name in names}


def load_all():
    """All archived announcements, oldest first."""
    return [json.loads(path.read_text()) for path in sorted(ARCHIVE_DIR.glob("*.json"))]


def write_index():
    """Writes archive/announcements/README.md: one line per weekly announcement."""
    lines = [
        "# Weekly announcements",
        "",
        "Each file is the weekly decision as it was first published on the site. Files are never changed afterwards.",
        "",
        "| Decision day | Published (UTC) | Version | Türkiye | United States | Cash | Holdings |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for item in load_all():
        totals = item["market_totals"]
        lines.append(
            f"| [{item['decision_day']}]({item['decision_day']}.md) | {item['submitted_at']} | {item['algorithm_version']} "
            f"| {totals.get('Türkiye', 0):.2f}% | {totals.get('United States', 0):.2f}% | {item['cash']['TRY']:.2f}% "
            f"| {len(item['allocation'])} |"
        )
    (ARCHIVE_DIR / "README.md").write_text("\n".join(lines) + "\n")


def git(*arguments):
    """Runs a git command in the project folder and returns its output."""
    return subprocess.run(["git", *arguments], cwd=config.ROOT, capture_output=True, text=True, check=True).stdout


def data_from_git(commit, decision_day):
    """Prices of a published decision, from the files of the site at that commit.

    The site keeps the daily price (adjusted close, 6 decimals) of every instrument in
    public/data/<SYMBOL>.json. The exchange rate is not in these files; it is only used to
    report the rate of the decision day, not to decide, so it is taken from the current download.
    """
    prices = {}
    for symbol in config.SYMBOLS:
        rows = json.loads(git("show", f"{commit}:public/data/{symbol}.json"))["daily"]
        prices[symbol] = pd.Series({pd.Timestamp(row["date"]): row["price"] for row in rows})
    rate = current_data()[config.FX_NAME]
    prices[config.FX_NAME] = rate.loc[: pd.Timestamp(decision_day) + pd.Timedelta(days=1)]
    return prices


def backfill():
    """Archives every competition decision that was already published, from the git history.

    For every decision day the first commit whose portfolio.json has that decision is used:
    the decision exactly as it was first published, with the time of that commit, and the
    prices of that commit.
    """
    for line in git("log", "--reverse", "--format=%H %cI", "--", PORTFOLIO_FILE).split("\n"):
        if not line:
            continue
        commit, when = line.split()
        portfolio = json.loads(git("show", f"{commit}:{PORTFOLIO_FILE}"))
        if "decision_day" not in portfolio or portfolio["decision_day"] < config.COMPETITION_FIRST_DECISION:
            continue
        submitted = pd.Timestamp(when).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
        if save(announcement(portfolio, submitted, commit)):
            print(f"  archived the decision of {portfolio['decision_day']} (published {submitted}, commit {commit[:7]})")
        save_data(portfolio["decision_day"], data_from_git(commit, portfolio["decision_day"]))


def main():
    """Archives the decision in portfolio.json if it belongs to the competition and is new."""
    portfolio = json.loads((config.OUTPUT_DIR / "portfolio.json").read_text())
    decision = json.loads((config.OUTPUT_DIR / "decision.json").read_text())
    if decision["decision_day"] != portfolio["decision_day"] or decision["hold_band"] == 0:
        decision = None  # version 1.0: the announced weights are the targets
    if portfolio["decision_day"] >= config.COMPETITION_FIRST_DECISION and save(
        announcement(portfolio, portfolio["updated_at"], decision=decision)
    ):
        save_data(portfolio["decision_day"], current_data())
        print(f"  archived the decision of {portfolio['decision_day']} and its prices")
    write_index()


if __name__ == "__main__":
    if "--backfill" in sys.argv:
        backfill()
    main()

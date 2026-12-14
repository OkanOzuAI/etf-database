"""Step 5 - The weekly decision: BUY, SELL or KEEP for every fund.

portfolio.py (ALLOCATE) gives the target weight of every fund. This step compares the targets
with the weights the portfolio has now and decides for every fund whether it is traded to its
target or kept as it is (portfolio.trade_or_hold). The weights after these trades are the
weights that are announced.

The current weights come from the decisions announced before (archive/announcements/), simulated
with the same rules as the validation (simulate.py), and valued with the prices known on the
decision day. So they are the holdings that a reader of the weekly announcements would track.
The result is written to public/data/decision.json.
"""
import json

import pandas as pd

import announce
import backtest
import config
import live
import portfolio
import simulate

def current_weights(decision_day, announcements):
    """Weights of the portfolio on the decision day, from the announcements made before it.

    Only data published until the decision day is used. Before the first announcement the
    portfolio is all cash.
    """
    earlier = [item for item in announcements if item["decision_day"] < decision_day]
    if not earlier:
        weights = pd.Series(0.0, index=simulate.SYMBOLS)
        return weights, 1.0

    data = simulate.prepare(last_day=pd.Timestamp(decision_day))
    targets, holds = live.announced_weights(earlier)
    result = simulate.simulate(targets, data, holds=holds)

    # Shares held now, valued with the prices known on the decision day
    shares = result["held"].iloc[-1] / data["lira"].iloc[-1]
    known = shares * data["known"].loc[:decision_day].iloc[-1]
    cash = result["value"].iloc[-1] - result["held"].iloc[-1].sum()  # cash and money waiting for a purchase
    total = known.sum() + cash
    return known / total, cash / total


def main():
    """Makes the decision of the last decision day and writes decision.json."""
    result = json.loads((config.OUTPUT_DIR / "portfolio.json").read_text())
    day = result["decision_day"]
    band = config.HOLD_BAND if day >= config.HOLD_BAND_FROM else 0.0

    target = pd.Series({item["symbol"]: item["weight"] / 100 for item in result["holdings"]})[simulate.SYMBOLS]
    current, current_cash = current_weights(day, announce.load_all())
    reasons = portfolio.trade_reasons(target, current, band)
    trade = reasons != ""
    weights = portfolio.weights_after(target, current, trade)
    weights[portfolio.CASH] = max(0.0, 1 - weights.sum())

    # Weights in percent with two decimals that add up to exactly 100 (each market rounded first).
    # A kept fund is not traded, so its current weight is its announced weight.
    percent = portfolio.to_percent(weights)
    names = portfolio.actions(target, current, trade)
    reasons[names == "KEEP"] = f"closer than {band * 100:g} points"
    reasons[names == "-"] = ""
    uptrend = pd.Series({item["symbol"]: item["uptrend"] for item in result["holdings"]})
    reasons[(reasons == "new uptrend") & ~uptrend] = portfolio.MARKET_MINIMUM  # bought only for its market
    info = {item["symbol"]: item for item in result["holdings"]}
    rows = [
        {
            "symbol": symbol,
            "name": info[symbol]["name"],
            "type": info[symbol]["type"],
            "market": info[symbol]["market"],
            "currency": info[symbol]["currency"],
            "current": float(percent[symbol]) if not trade[symbol] else round(float(current[symbol] * 100), 2),
            "target": info[symbol]["weight"],
            "action": names[symbol],
            "reason": reasons[symbol],
            "weight": float(percent[symbol]),
            "uptrend": info[symbol]["uptrend"],
            "volatility": info[symbol]["volatility"],
        }
        for symbol in simulate.SYMBOLS
    ]
    totals = {name: round(sum(row["weight"] for row in rows if row["market"] == name), 2) for name in portfolio.MARKETS.unique()}

    backtest.write_json(
        config.OUTPUT_DIR / "decision.json",
        {
            "updated_at": result["updated_at"],
            "decision_day": day,
            "version": portfolio.version(day),
            "hold_band": band,
            "data_until": result["data_until"],
            "usdtry": result["usdtry"],
            "current_cash": round(float(current_cash * 100), 2),
            "rows": rows,
            "totals": totals,
            "cash": float(percent[portfolio.CASH]),
        },
    )
    counts = names.value_counts()
    print(f"  decision {day} (version {portfolio.version(day)}): " + ", ".join(f"{name} {counts.get(name, 0)}" for name in ["BUY", "SELL", "KEEP"]))


if __name__ == "__main__":
    main()

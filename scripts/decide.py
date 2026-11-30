"""Step 5 - The weekly decision: BUY, SELL or HOLD for every fund (version 1.1).

portfolio.py (ALLOCATE) gives the target weight of every fund. This step compares the targets
with the weights the portfolio has now and decides for every fund whether it is traded to its
target or held as it is (portfolio.trade_or_hold). The weights after these trades are the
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


def final_weights(target, current, trade):
    """Weights after this week's trades: the target for a traded fund, the current weight for a held one.

    If the funds that are held keep more than their targets, the money is not enough for every
    purchase; then all purchases are made smaller in the same proportion (as in the simulation).
    What is left over stays in cash.
    """
    weights = current.where(~trade, target)
    extra = weights.sum() - 1
    if extra > portfolio.TOLERANCE:
        buying = trade & (target > current)
        bought = (target - current)[buying].sum()
        weights[buying] = current[buying] + (target - current)[buying] * (1 - extra / bought)
    return weights


def to_percent(weights, current, trade):
    """Weights in percent with two decimals that add up to exactly 100.

    A held fund keeps its current weight, rounded on its own, so the announcement shows the
    same number for it in the columns Current and Weight. The few hundredths that are needed
    to reach 100 come from the traded funds (portfolio.round_to_total). If every fund is traded
    (version 1.0), the rounding of portfolio.to_percent is used.
    """
    if trade.all():
        return portfolio.to_percent(weights)
    points = weights * 10_000  # in hundredths of a percent
    held = (current[~trade] * 10_000).round()
    cash = round(points[portfolio.CASH])
    rest = 10_000 - held.sum() - cash
    traded = portfolio.round_to_total(points[simulate.SYMBOLS][trade], rest) if trade.any() else pd.Series(dtype=float)
    if not trade.any():
        cash = 10_000 - held.sum()  # everything is held: the cash takes the rounding
    result = pd.concat([held, traded, pd.Series({portfolio.CASH: cash})])
    return (result[points.index] / 100).round(2)


def main():
    """Makes the decision of the last decision day and writes decision.json."""
    result = json.loads((config.OUTPUT_DIR / "portfolio.json").read_text())
    day = result["decision_day"]
    band = config.HOLD_BAND if day >= config.HOLD_BAND_FROM else 0.0

    target = pd.Series({item["symbol"]: item["weight"] / 100 for item in result["holdings"]})[simulate.SYMBOLS]
    current, current_cash = current_weights(day, announce.load_all())
    trade = portfolio.trade_or_hold(target, current, band)
    weights = final_weights(target, current, trade)
    weights[portfolio.CASH] = max(0.0, 1 - weights.sum())

    percent = to_percent(weights, current, trade)
    names = portfolio.actions(target, current, trade)
    info = {item["symbol"]: item for item in result["holdings"]}
    rows = [
        {
            "symbol": symbol,
            "name": info[symbol]["name"],
            "type": info[symbol]["type"],
            "market": info[symbol]["market"],
            "currency": info[symbol]["currency"],
            "current": round(float(current[symbol] * 100), 2),
            "target": info[symbol]["weight"],
            "action": names[symbol],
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
    print(f"  decision {day} (version {portfolio.version(day)}): " + ", ".join(f"{name} {counts.get(name, 0)}" for name in ["BUY", "SELL", "HOLD"]))


if __name__ == "__main__":
    main()

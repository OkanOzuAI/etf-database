"""Step 7 - Results of the live competition (Phase 5).

The announced weekly decisions (archive/announcements/) are simulated with the same rules
and costs as the historical validation (simulate.py), from the first competition week on.
They are compared with:
- the two benchmarks (equal weights rebalanced weekly, and equal weights bought and held),
- the archived starting algorithm (version 1.0) run on the same new prices.
The result is written to public/data/live.json.
"""
import numpy as np
import pandas as pd

import announce
import backtest
import config
import portfolio
import simulate
import validation

STRATEGY = "Announced strategy"
ARCHIVED = "Archived starting algorithm (1.0)"
WEEKLY = "Equal weights, weekly"
HOLD = "Equal weights, buy and hold"


def announced_weights(announcements):
    """The announced weights as tables with one row per decision day.

    Returns (weights as fractions, holds): holds is True for a fund that was announced as
    KEEP (called HOLD in version 1.1), so the simulation does not trade it. Announcements of
    version 1.0 have neither: every fund is brought to its announced weight.
    """
    rows, holds = {}, {}
    for item in announcements:
        weights = dict.fromkeys(simulate.SYMBOLS, 0.0)
        held = dict.fromkeys(simulate.SYMBOLS, False)
        for holding in item["allocation"]:
            weights[holding["symbol"]] = holding["weight"] / 100
            held[holding["symbol"]] = holding.get("action") in ("HOLD", "KEEP")
        weights[portfolio.CASH] = sum(item["cash"].values()) / 100
        rows[pd.Timestamp(item["decision_day"])] = weights
        holds[pd.Timestamp(item["decision_day"])] = held
    return pd.DataFrame(rows).T, pd.DataFrame(holds).T


def weekly_returns(results, decision_days, data):
    """Return of every portfolio in every competition week.

    A week runs from the orders of one decision to the orders of the next one. Its return
    is measured between the last values known before these two order days.
    """
    orders = simulate.order_days(decision_days, data["own"])
    order_dates = sorted(data["own"].index[position] for position in orders)
    weeks = []
    for k, start in enumerate(order_dates):
        end = order_dates[k + 1] if k + 1 < len(order_dates) else None
        row = {"decision_day": decision_days[k].strftime("%Y-%m-%d"), "orders_on": start.strftime("%Y-%m-%d")}
        for name, result in results.items():
            value = result["value"]
            before = value.loc[: start - pd.Timedelta(days=1)]
            first = before.iloc[-1] if len(before) else config.INITIAL_CAPITAL  # before the first orders: all cash
            last = value.loc[: end - pd.Timedelta(days=1)].iloc[-1] if end is not None else value.iloc[-1]
            row[name] = round(float((last / first - 1) * 100), 2)
        last_day = value.loc[: end - pd.Timedelta(days=1)].index[-1] if end is not None else value.index[-1]
        row["until"] = last_day.strftime("%Y-%m-%d")  # the last day with a value in this week
        weeks.append(row)
    return weeks


def contributions(result, data):
    """Splits the gain of a portfolio into the Turkish funds, the US ETFs in dollars, the
    change of the USD/TRY rate and the costs (all in lira).

    On every day each holding earns: shares held the day before x change of its lira price.
    For a US ETF the lira price is dollar price x rate, so its change has two parts:
    change of the dollar price x the old rate, and the new dollar price x change of the rate.
    """
    days = result["value"].index
    own = data["own"].ffill().loc[days]
    rate = data["usdtry"].loc[days]
    lira = data["lira"].loc[days]
    shares = (result["held"] / lira).shift(1).fillna(0)  # shares held at the end of the day before

    us = simulate.MARKET == simulate.US
    turkey = (shares.loc[:, ~us] * lira.loc[:, ~us].diff()).sum().sum()
    us_price = (shares.loc[:, us] * own.loc[:, us].diff().mul(rate.shift(1), axis=0)).sum().sum()
    us_currency = (shares.loc[:, us] * own.loc[:, us].mul(rate.diff(), axis=0)).sum().sum()

    gain = result["value"].iloc[-1] - config.INITIAL_CAPITAL
    parts = {
        "Türkiye": round(float(turkey), 2),
        "United States, prices in dollars": round(float(us_price), 2),
        "United States, change of USD/TRY": round(float(us_currency), 2),
        "Costs": round(-float(result["costs"]), 2),
    }
    # Check: the parts add up to the gain (only rounding can differ)
    assert abs(sum(parts.values()) - gain) < 0.05, "the contributions do not add up to the gain"
    parts["Total gain"] = round(float(gain), 2)
    return parts


def trade_effects(announced, holds, data):
    """Did the trades of each decision help?

    For every announced decision the portfolio is compared with the same portfolio without the
    trades of that decision, from its order day until the day before the next order day, after
    costs. The first decision is left out: it is the first purchase, so there is nothing to
    compare it with. A decision without an order day in the data is left out too.
    """
    own = data["own"]
    order_dates = sorted(own.index[position] for position in simulate.order_days(announced.index, own))
    effects = []
    for k in range(1, len(order_dates)):
        order = order_dates[k]
        end = order_dates[k + 1] - pd.Timedelta(days=1) if k + 1 < len(order_dates) else own.index[-1]
        weights, kept = announced.iloc[: k + 1], holds.iloc[: k + 1].astype(bool)
        no_trades = kept.copy()
        no_trades.iloc[k] = True  # every fund is kept in this decision
        traded = simulate.simulate(weights, data, holds=kept)
        untraded = simulate.simulate(weights, data, holds=no_trades)

        before = traded["value"].loc[: order - pd.Timedelta(days=1)].iloc[-1]  # the same for both
        with_trades = traded["value"].loc[:end].iloc[-1] / before - 1
        without_trades = untraded["value"].loc[:end].iloc[-1] / before - 1

        # Size of every trade on the order day: the announced weight minus the weight held before it
        held = untraded["held"].loc[order] / untraded["value"].loc[order]
        points = ((announced.iloc[k][simulate.SYMBOLS] - held) * 100).where(~kept.iloc[k], 0).astype(float).round(2)
        points = points[points != 0].sort_values(ascending=False, kind="stable")
        effects.append({
            "decision_day": announced.index[k].strftime("%Y-%m-%d"),
            "orders_on": order.strftime("%Y-%m-%d"),
            "until": traded["value"].loc[:end].index[-1].strftime("%Y-%m-%d"),
            "trades": [{"symbol": symbol, "points": float(value)} for symbol, value in points.items()],
            "with_trades_pct": round(float(with_trades * 100), 2),
            "without_trades_pct": round(float(without_trades * 100), 2),
            "difference_points": round(float((with_trades - without_trades) * 100), 2),
        })
    return effects


def historical_weeks():
    """Weekly returns of the strategy and the weekly benchmark in the historical validation (percent)."""
    values = backtest.json.loads((config.OUTPUT_DIR / "validation.json").read_text())["whole_period_values"]
    weekly = {}
    for name, key in [(STRATEGY, "Strategy"), (WEEKLY, "Equal weights, weekly")]:
        series = pd.Series(values[key]).sort_index()
        weekly[name] = (series.pct_change().dropna() * 100).to_numpy()
    return weekly


def main():
    """Simulates the announced decisions and writes live.json."""
    announcements = announce.load_all()
    if not announcements:
        print("  no announcement yet")
        return

    data = simulate.prepare()
    announced, holds = announced_weights(announcements)
    days = announced.index

    # The archived starting algorithm: version 1.0 run on the same prices (target weights,
    # brought back to the target every Friday, no hold band). It and the benchmarks keep their
    # own schedule; only the announced strategy follows the new decision days of version 1.2.
    archived = validation.strategy_weights(portfolio.load_prices(), {}, weekday="W-FRI").loc[days[0]:]
    benchmark = validation.equal_weights(archived.index)
    results = {
        STRATEGY: simulate.simulate(announced, data, holds=holds),
        ARCHIVED: simulate.simulate(archived, data),
        WEEKLY: simulate.simulate(benchmark, data),
        HOLD: simulate.simulate(benchmark.iloc[:1], data),
    }

    weeks = weekly_returns(results, days, data)
    history = historical_weeks()
    live = np.array([week[STRATEGY] for week in weeks])
    reference = {
        name: {
            "weeks": int(len(values)),
            "mean_weekly_return_pct": round(float(values.mean()), 2),
            "std_weekly_return_pct": round(float(values.std()), 2),
            "lowest_weekly_return_pct": round(float(values.min()), 2),
            "highest_weekly_return_pct": round(float(values.max()), 2),
        }
        for name, values in history.items()
    }
    # Where each live week of the strategy lies among the historical weeks (0 = lowest, 100 = highest)
    for week, value in zip(weeks, live):
        week["historical_percentile"] = round(float((history[STRATEGY] < value).mean() * 100), 1)

    backtest.write_json(
        config.OUTPUT_DIR / "live.json",
        {
            "updated_at": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "first_decision": config.COMPETITION_FIRST_DECISION,
            "announcements": [
                {
                    "decision_day": item["decision_day"],
                    "submitted_at": item["submitted_at"],
                    "algorithm_version": item["algorithm_version"],
                    "market_totals": item["market_totals"],
                    "cash": item["cash"],
                    "holdings": len(item["allocation"]),
                    "changes": item["explanation"]["changes"],
                }
                for item in announcements
            ],
            "metrics": {name: simulate.metrics(result) for name, result in results.items()},
            "values": {
                name: {day.strftime("%Y-%m-%d"): round(float(value), 2) for day, value in result["value"].items()}
                for name, result in results.items()
            },
            "weeks": weeks,
            "trade_effects": trade_effects(announced, holds, data),
            "contributions": {name: contributions(results[name], data) for name in [STRATEGY, WEEKLY, HOLD]},
            "historical_reference": reference,
        },
    )

    for week in weeks:
        print(f"  week of {week['orders_on']}: " + ", ".join(f"{name} {week[name]:+.2f}%" for name in results))


if __name__ == "__main__":
    main()

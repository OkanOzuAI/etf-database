"""Step 5 - Historical validation against benchmarks (Phase 3).

1. Benchmarks: the strategy is compared with two simple portfolios of the same 20
   instruments: equal weights rebalanced every week, and equal weights bought once and
   then held. All three use the same capital, currency, prices and costs (simulate.py).
2. Rolling (walk-forward) validation: in every step a setting is chosen with the
   results of the last TRAIN_WEEKS weeks only, and then used for the next TEST_WEEKS
   weeks. Then the window moves forward by TEST_WEEKS weeks.
3. Parameter sensitivity: the strategy is run with other settings over the whole period.
The strategy is the current version (1.2) over the whole history: the weights of ALLOCATE with
the hold rule (config.HOLD_BAND), decided on Mondays, with a full decision every second week and
only a check in between. Versions 1.1 (every Friday) and 1.0 (every Friday, no hold band) are also
shown, for comparison. The benchmarks keep their own schedule: rebalanced every Friday, or never.
The results are written to public/data/validation.json.
"""
from contextlib import contextmanager

import numpy as np
import pandas as pd

import backtest
import config
import portfolio
import simulate

TRAIN_WEEKS = 52  # weeks used to choose the setting
TEST_WEEKS = 26   # weeks in which the chosen setting is used

# Settings tried in the rolling validation: three trend windows x three volatility windows
GRID = [
    {"SMA_SHORT": short, "SMA_LONG": long, "VOL_WINDOW": window}
    for short, long in [(20, 100), (50, 150), (50, 200)]
    for window in [21, 63, 126]
]
DEFAULT = {"SMA_SHORT": config.SMA_SHORT, "SMA_LONG": config.SMA_LONG, "VOL_WINDOW": config.VOL_WINDOW}  # the setting in config.py

# Lengths of the recent windows in weeks: 3, 6 and 12 months
RECENT_WEEKS = [13, 26, 52]

# Hold bands compared with the one in config.py (0 = always trade to the target)
BANDS = [0.0, 0.01, 0.03, 0.05]

# Settings changed one at a time (the others stay as in config.py)
ONE_AT_A_TIME = [
    {"MAX_WEIGHT": 0.15}, {"MAX_WEIGHT": 0.25},
    {"MIN_MARKET_WEIGHT": 0.10}, {"MIN_MARKET_WEIGHT": 0.30},
    {"VOL_FLOOR": 0.05}, {"VOL_FLOOR": 0.20},
]


@contextmanager
def use_settings(settings):
    """Changes some values in config for a moment and puts the old values back afterwards.

    The Phase 2 functions read their settings from config, so this is how another setting is tried.
    """
    old = {name: getattr(config, name) for name in settings}
    for name, value in settings.items():
        setattr(config, name, value)
    try:
        yield
    finally:
        for name, value in old.items():
            setattr(config, name, value)


# Readable names of the settings that are changed one at a time
NAMES = {"MAX_WEIGHT": "Limit per instrument", "MIN_MARKET_WEIGHT": "Minimum per market", "VOL_FLOOR": "Volatility floor"}

# The lira money market fund: the portfolio is also compared with simply holding it
MONEY_MARKET = "DLY"


def label(settings):
    """Short name of a setting, for example 'SMA 50/200, vol 63 days' or 'Limit per instrument 15%'."""
    if "SMA_SHORT" in settings:
        return f"SMA {settings['SMA_SHORT']}/{settings['SMA_LONG']}, vol {settings['VOL_WINDOW']} days"
    return ", ".join(f"{NAMES[name]} {value:.0%}" for name, value in settings.items())


def strategy_weights(prices, settings, weekday="W-MON"):
    """Weekly target weights of the Phase 2 algorithm with the given settings.

    weekday: the decision day, Monday for version 1.2 and "W-FRI" for versions 1.0 and 1.1.
    """
    with use_settings(settings):
        trend, volatility, first_day = portfolio.compute_signals(prices)
        weights = portfolio.weekly_weights(trend, volatility, first_day, weekday=weekday)
        portfolio.check_rules(weights)
    return weights


def equal_weights(decision_days):
    """Benchmark weights: every instrument 1/N on every decision day, no cash."""
    weights = pd.DataFrame(1 / len(simulate.SYMBOLS), index=decision_days, columns=simulate.SYMBOLS)
    weights[portfolio.CASH] = 0.0
    return weights


def every_friday(weights, strategy):
    """The rows of weights for a portfolio that decides every Friday but starts together with the strategy.

    Its first decision is the first one of the strategy (a Monday), so both buy on the same day.
    """
    return pd.concat([strategy.iloc[:1], weights.loc[weights.index > strategy.index[0]]])


def compare(strategy, data, start):
    """Simulates the strategy and both benchmarks from the decision day `start` on.

    The weekly benchmark makes its first purchase together with the strategy and is then
    rebalanced with the prices of every Friday.
    The buy-and-hold benchmark gets only the first row of equal weights: it is bought
    once and never rebalanced, so its weights drift with the prices.
    """
    days = strategy.index[strategy.index >= start]
    fridays = pd.date_range(days[0], data["own"].index[-1], freq="W-FRI")
    benchmark = equal_weights(days[:1].append(fridays))
    results = {
        "Strategy": simulate.simulate(strategy.loc[days], data, band=config.HOLD_BAND),
        "Equal weights, weekly": simulate.simulate(benchmark, data),
        "Equal weights, buy and hold": simulate.simulate(benchmark.iloc[:1], data),
    }
    return results


def window_return(value, start, end):
    """Return of a value series between two decision days (the last values known on these days)."""
    begin = value.asof(start)
    if pd.isna(begin):  # before its first order the portfolio is all cash
        begin = config.INITIAL_CAPITAL
    return float(value.asof(end) / begin - 1)


def walk_forward(prices, data):
    """Chooses a setting on every training window and uses it on the test window after it.

    Returns (folds, weights): one row of information per step, and the weekly weights of the
    walk-forward strategy (in every test window the weights of the setting chosen for it).
    """
    by_setting = [strategy_weights(prices, settings) for settings in GRID]
    # Use only the weeks on which every setting has a decision
    weeks = by_setting[0].index
    for weights in by_setting[1:]:
        weeks = weeks.intersection(weights.index)

    folds, parts = [], []
    start = 0
    while start + TRAIN_WEEKS < len(weeks):
        train = weeks[start:start + TRAIN_WEEKS]
        test = weeks[start + TRAIN_WEEKS:start + TRAIN_WEEKS + TEST_WEEKS]

        # Training: each setting is simulated on the training weeks with the prices known
        # before the first test decision (until the day before it).
        known = simulate.prepare(last_day=test[0] - pd.Timedelta(days=1))
        sharpe = [
            simulate.metrics(simulate.simulate(weights.loc[train], known, band=config.HOLD_BAND))["sharpe"] for weights in by_setting
        ]
        best = max(range(len(GRID)), key=lambda k: sharpe[k])  # highest Sharpe ratio in training

        folds.append({
            "train": [train[0].strftime("%Y-%m-%d"), train[-1].strftime("%Y-%m-%d")],
            "test": [test[0].strftime("%Y-%m-%d"), test[-1].strftime("%Y-%m-%d")],
            "chosen": label(GRID[best]),
            "train_sharpe": sharpe[best],
            "default_train_sharpe": sharpe[GRID.index(DEFAULT)],
        })
        parts.append(by_setting[best].loc[test])
        start += TEST_WEEKS
    return folds, pd.concat(parts)



def check_no_future_data(prices, cut="2025-06-30"):
    """Shows that the simulation does not use prices or rates that come after a day.

    Everything is computed again as if the data had been downloaded on `cut`: every price
    file and the exchange rate file end on that day. The values must be the same as with
    the full data until the day before the cut (the value of the cut day itself needs the
    exchange rate of the next day).
    """
    cut = pd.Timestamp(cut)
    short = {symbol: price.loc[:cut] for symbol, price in prices.items()}
    full = simulate.simulate(strategy_weights(prices, {}), simulate.prepare(), band=config.HOLD_BAND)["value"]
    part = simulate.simulate(strategy_weights(short, {}), simulate.prepare(last_day=cut), band=config.HOLD_BAND)["value"]
    until = cut - pd.Timedelta(days=1)
    difference = (full.loc[:until] - part.loc[:until]).abs().max()
    assert difference < 1e-9, f"the values before {cut.date()} depend on later prices"
    return float(difference)


def check_order_days(data):
    """The order days of the Friday decisions must be the same as before version 1.2.

    Until version 1.1 the orders were given on the first day after the decision on which both
    markets are open. Now it is the first such day, two days after the decision or later. For a
    Friday both rules must give the same day, so the old results do not change.
    """
    own = data["own"]
    fridays = pd.date_range(own.index[0], own.index[-1], freq="W-FRI")
    us = simulate.MARKET == simulate.US
    both_open = own.index[own.loc[:, us].notna().any(axis=1) & own.loc[:, ~us].notna().any(axis=1)]
    before = {both_open[both_open > day][0]: day for day in fridays if (both_open > day).any()}
    now = {own.index[position]: day for position, day in simulate.order_days(fridays, own).items()}
    assert now == before, "the order days of the Friday decisions changed"


def check_buy_and_hold(result, data):
    """Checks the simulation with a formula that can be computed by hand.

    Bought once with 1/N of the capital each (cost paid from the amount):
    value(t) = sum over i of  capital / N * price_i(t) / (price_i(start) * (1 + fee_i))
    """
    lira = data["lira"].loc[result["value"].index]
    fee = config.COMMISSION + config.FX_COST * (simulate.MARKET == simulate.US)
    by_hand = (config.INITIAL_CAPITAL / len(simulate.SYMBOLS) * lira / (lira.iloc[0] * (1 + fee))).sum(axis=1)
    difference = (by_hand - result["value"]).abs().max()
    assert difference < 1e-6, "the buy-and-hold value does not match the formula"
    return float(difference)


def weekly(series):
    """Keeps the last value of every week (Friday), to keep the JSON file small."""
    return series.resample("W-FRI").last().dropna()


def recent_windows(results):
    """The last 13, 26 and 52 weeks of the historical simulation, from the weekly values.

    A window is defined only by its length and ends with the last price, so no start date is
    chosen and the windows move forward with every update.
    """
    windows = []
    for weeks in RECENT_WEEKS:
        portfolios = {}
        for name, result in results.items():
            value = weekly(result["value"]).iloc[-(weeks + 1):]  # the value before the first week, then every week
            portfolios[name] = {
                "total_return_pct": round(float((value.iloc[-1] / value.iloc[0] - 1) * 100), 2),
                "max_drawdown_pct": round(float((value / value.cummax() - 1).min() * 100), 2),
                "volatility_pct": round(float(value.pct_change().std() * np.sqrt(52) * 100), 2),
            }
        windows.append({
            "weeks": weeks,
            "start": value.index[0].strftime("%Y-%m-%d"),
            # The last week may not be over yet, so the end is the last day with a value
            "end": result["value"].index[-1].strftime("%Y-%m-%d"),
            "portfolios": portfolios,
        })
    return windows


def main():
    """Runs the comparison, the rolling validation and the sensitivity, and writes validation.json."""
    prices = portfolio.load_prices()
    data = simulate.prepare()
    strategy = strategy_weights(prices, {})

    # ---- 1) Whole period: strategy against the two benchmarks ----
    first_week = strategy.index[0]
    whole = compare(strategy, data, first_week)
    fridays = every_friday(strategy_weights(prices, {}, weekday="W-FRI"), strategy)
    whole["Strategy 1.1 (every Friday)"] = simulate.simulate(fridays, data, band=config.HOLD_BAND)
    whole["Strategy 1.0 (every Friday, no hold band)"] = simulate.simulate(fridays, data)
    whole_metrics = {name: simulate.metrics(result) for name, result in whole.items()}
    check_order_days(data)
    checks = {
        "buy_and_hold_formula_difference": check_buy_and_hold(whole["Equal weights, buy and hold"], data),
        "future_data_difference": check_no_future_data(prices),
    }

    # ---- 2) Rolling validation ----
    folds, walk_weights = walk_forward(prices, data)
    test_start = walk_weights.index[0]
    tested = compare(walk_weights, data, test_start)
    tested["Strategy, fixed setting"] = simulate.simulate(strategy.loc[test_start:], data, band=config.HOLD_BAND)
    tested_metrics = {name: simulate.metrics(result) for name, result in tested.items()}

    # Return of every portfolio in every test window
    boundaries = [pd.Timestamp(fold["test"][0]) for fold in folds] + [tested["Strategy"]["value"].index[-1]]
    for k, fold in enumerate(folds):
        fold["returns_pct"] = {
            name: round(window_return(result["value"], boundaries[k], boundaries[k + 1]) * 100, 2)
            for name, result in tested.items()
        }

    # ---- 3) Sensitivity: every setting over the whole period ----
    sensitivity = []
    for settings in GRID + ONE_AT_A_TIME:
        weights = strategy_weights(prices, settings).loc[first_week:]
        with use_settings(settings):  # the hold rule reads the limits too
            result = simulate.simulate(weights, data, band=config.HOLD_BAND)
        sensitivity.append({"setting": label(settings), "default": settings == DEFAULT, **simulate.metrics(result)})
    for band in BANDS:
        name = f"Hold band {band * 100:.0f} point{'s' if band != 0.01 else ''}"
        result = simulate.simulate(strategy, data, band=band)
        sensitivity.append({"setting": name, "default": False, **simulate.metrics(result)})
    # The decision schedule: the same weights and the same start, decided on other days
    schedule = "Decision schedule: "
    sensitivity.append({"setting": schedule + "every Friday (version 1.1)", "default": False, **whole_metrics["Strategy 1.1 (every Friday)"]})
    sensitivity.append({
        "setting": schedule + "every Friday, no hold band (version 1.0)", "default": False,
        **whole_metrics["Strategy 1.0 (every Friday, no hold band)"],
    })
    for weeks, name in [
        (1, "every Monday"),
        (2, "every two weeks, with a check in between (version 1.2)"),
        (4, "every four weeks, with checks in between"),
    ]:
        with use_settings({"FULL_DECISION_EVERY": weeks}):
            result = simulate.simulate(strategy, data, band=config.HOLD_BAND)
        sensitivity.append({"setting": schedule + name, "default": weeks == config.FULL_DECISION_EVERY, **simulate.metrics(result)})
    for name, commission, fx_cost in [("No costs", 0.0, 0.0), ("Double costs", 2 * config.COMMISSION, 2 * config.FX_COST)]:
        result = simulate.simulate(strategy, data, commission=commission, fx_cost=fx_cost, band=config.HOLD_BAND)
        sensitivity.append({"setting": name, "default": False, **simulate.metrics(result)})

    # ---- 4) For comparison: the money market fund alone, bought on the first order day (no costs) ----
    start_day = whole["Strategy"]["value"].index[0]
    money_market = data["own"][MONEY_MARKET].dropna().loc[start_day:]

    backtest.write_json(
        config.OUTPUT_DIR / "validation.json",
        {
            "updated_at": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "version": portfolio.VERSION,
            "hold_band": config.HOLD_BAND,
            "assumptions": {
                "initial_capital": config.INITIAL_CAPITAL,
                "report_currency": config.REPORT_CURRENCY,
                "commission": config.COMMISSION,
                "fx_cost": config.FX_COST,
                "train_weeks": TRAIN_WEEKS,
                "test_weeks": TEST_WEEKS,
            },
            "whole_period": whole_metrics,
            "whole_period_values": {
                name: {day.strftime("%Y-%m-%d"): round(float(value), 2) for day, value in weekly(result["value"]).items()}
                for name, result in whole.items()
            },
            "recent_windows": recent_windows(whole),
            "rolling": {"folds": folds, "metrics": tested_metrics},
            "sensitivity": sensitivity,
            "money_market": {
                "symbol": MONEY_MARKET,
                "name": config.SYMBOLS[MONEY_MARKET]["name"],
                "start": money_market.index[0].strftime("%Y-%m-%d"),
                "end": money_market.index[-1].strftime("%Y-%m-%d"),
                "total_return_pct": round(float((money_market.iloc[-1] / money_market.iloc[0] - 1) * 100), 2),
            },
            "checks": checks,
        },
    )

    for name, item in whole_metrics.items():
        print(f"  {name:28s} return {item['total_return_pct']:8.2f}%  Sharpe {item['sharpe']:5.2f}  max drawdown {item['max_drawdown_pct']:7.2f}%")
    for name, item in tested_metrics.items():
        print(f"  test windows: {name:28s} return {item['total_return_pct']:8.2f}%  Sharpe {item['sharpe']:5.2f}")


if __name__ == "__main__":
    main()

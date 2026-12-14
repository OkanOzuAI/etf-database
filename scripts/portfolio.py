"""Step 4 - Portfolio weights (Phase 2).

On every decision day (decision_days) the algorithm looks at the prices up to that day and
decides which share of the portfolio goes to each instrument. The rest stays in cash.
Only price signals are used: the trend (two moving averages) and the volatility.
The signals are computed in the instrument's own currency; the exchange rate is
not a signal. The result is written to public/data/portfolio.json.
"""
import numpy as np
import pandas as pd

import backtest
import config

CASH = "CASH"
VERSION_1_0 = "1.0 (price only)"          # the starting algorithm of the competition (git tag v1.0)
VERSION_1_1 = "1.1 (price only, hold band)"  # 1.0 plus the hold rule (trade_reasons)
VERSION = "1.2 (price only, two-week schedule)"  # the current version: 1.1 plus the new decision days


def version(decision_day):
    """The algorithm version that makes the decision of this day."""
    if decision_day >= config.FIRST_MONDAY_DECISION:
        return VERSION
    return VERSION_1_1 if decision_day >= config.HOLD_BAND_FROM else VERSION_1_0


def decision_days(first_day, last_day):
    """The decision days between two days: Fridays until LAST_FRIDAY_DECISION, then Mondays from FIRST_MONDAY_DECISION."""
    fridays = pd.date_range(first_day, min(last_day, pd.Timestamp(config.LAST_FRIDAY_DECISION)), freq="W-FRI")
    mondays = pd.date_range(max(first_day, pd.Timestamp(config.FIRST_MONDAY_DECISION)), last_day, freq="W-MON")
    return fridays.append(mondays)


def is_check_week(decision_day):
    """True for a Monday between two full decisions. On such a day we only check (see trade_reasons).

    The full decisions are counted in both directions from FIRST_MONDAY_DECISION, so the rule also
    works for the simulation of the years before. The Friday decisions were all full decisions.
    """
    weeks = (decision_day - pd.Timestamp(config.FIRST_MONDAY_DECISION)).days // 7
    return decision_day.weekday() == 0 and weeks % config.FULL_DECISION_EVERY != 0


MARKET_MINIMUM = "needed for the market minimum"  # reason of a trade, used in two places
TOLERANCE = 1e-9              # two weights that differ by less than this are counted as equal

# The market of every instrument: "Türkiye" or "United States"
MARKETS = pd.Series({symbol: info["market"] for symbol, info in config.SYMBOLS.items()})


def load_prices(last_day=None):
    """Reads the clean price (adjusted close, own currency) of every instrument.

    If last_day is given, prices after that day are left out. The look-ahead test
    uses this to show that a decision does not depend on later prices.
    """
    return {symbol: backtest.load_clean(symbol)["adj_close"].loc[:last_day] for symbol in config.SYMBOLS}


def compute_signals(prices):
    """Computes the two price signals of every instrument for every calendar day.

    prices is a dictionary {symbol: price series}. Returns (trend, volatility, first_day):
    - trend: True if the short moving average is above the long one (uptrend),
    - volatility: yearly volatility of the daily returns of the last VOL_WINDOW days,
    - first_day: the first day on which every instrument has both signals.
    """
    trend, volatility, ready = {}, {}, []
    for symbol, price in prices.items():
        data = backtest.add_signals(pd.DataFrame({"adj_close": price}))
        trend[symbol] = data["signal"]  # 1: the short average is above the long one, 0: it is not
        daily_return = data["price"].pct_change()
        volatility[symbol] = daily_return.rolling(config.VOL_WINDOW).std() * np.sqrt(config.TRADING_DAYS)
        # first day with both a long average and a volatility
        ready.append(max(data["sma_long"].first_valid_index(), volatility[symbol].first_valid_index()))

    # Put all instruments on one calendar. The two markets have different holidays: a day
    # without a price gets the last known signal, so only past information is used.
    trend = pd.DataFrame(trend)
    days = pd.date_range(trend.index[0], trend.index[-1], freq="D")
    trend = trend.reindex(days).ffill().fillna(0) == 1  # True: uptrend. Before the first price: False
    volatility = pd.DataFrame(volatility).reindex(days).ffill()
    return trend, volatility, max(ready)


def cap_weights(weights, cap):
    """Limits every weight to the cap. The cut part goes to the holdings below the cap."""
    weights = weights.copy()
    while True:
        over = weights > cap + TOLERANCE
        if not over.any():
            return weights
        excess = (weights[over] - cap).sum()
        weights[over] = cap
        free = (weights > 0) & (weights < cap - TOLERANCE)  # holdings that can still grow
        if not free.any():
            return weights  # nobody can take the excess: it stays in cash
        weights[free] += excess * weights[free] / weights[free].sum()


def fill_market(weights, in_market, need, uptrend, volatility):
    """Raises the total weight of one market by `need`, so that it reaches its minimum."""
    # Who receives it: instruments in an uptrend first, then the others; inside each
    # group the calmest one first. An instrument without a known volatility is left out.
    known = volatility[in_market].dropna()
    order = sorted(known.index, key=lambda symbol: (not uptrend[symbol], known[symbol]))

    weights = weights.copy()
    for symbol in order:
        added = min(need, config.MAX_WEIGHT - weights[symbol])  # never above the cap
        weights[symbol] += added
        need -= added
        if need <= TOLERANCE:
            break
    return weights


def scores(uptrend, volatility):
    """Score of every fund: 1 / volatility for an instrument in an uptrend, 0 for the others.

    A volatility below VOL_FLOOR is counted as VOL_FLOOR. Without this a very calm
    fund (for example a money market fund) would take almost the whole portfolio.
    """
    return (1 / volatility.clip(lower=config.VOL_FLOOR)).where(uptrend, 0).fillna(0)


def allocate(uptrend, volatility, market):
    """Turns the signals of one decision day into portfolio weights.

    All three inputs have one value per instrument. The weights that come back add
    up to 1 or less; what is not given to an instrument stays in cash.
    """
    # 1) Score: 1 / volatility for an instrument in an uptrend, 0 for the others
    score = scores(uptrend, volatility)

    # 2) Weights in proportion to the scores (all zero if nothing is in an uptrend)
    weights = score / score.sum() if score.sum() > 0 else score

    # 3) No instrument above MAX_WEIGHT
    weights = cap_weights(weights, config.MAX_WEIGHT)

    # 4) Every market holds at least MIN_MARKET_WEIGHT, also when it has no uptrend
    for name in market.unique():
        in_market = market == name
        need = config.MIN_MARKET_WEIGHT - weights[in_market].sum()
        if need > TOLERANCE:
            weights = fill_market(weights, in_market, need, uptrend, volatility)

    # 5) The total cannot be above 100%. This can only happen after step 4. Then the
    #    markets that are above their minimum give the extra part back, in proportion.
    extra = weights.sum() - 1
    if extra > TOLERANCE:
        totals = weights.groupby(market).sum()
        room = (totals - config.MIN_MARKET_WEIGHT).clip(lower=0)  # what each market can give back
        keep = 1 - extra * room / room.sum() / totals.where(totals > 0, 1)
        weights = weights * market.map(keep)
    return weights


def weekly_weights(trend, volatility, first_day, market=MARKETS, weekday=None):
    """Runs the allocation for every decision day. Returns one row of weights per decision day.

    weekday: "W-FRI" or "W-MON" to decide on this day in every week, instead of on the real
    decision days. The historical validation uses it to run one version over the whole history.
    """
    last_day = trend.index[-1]
    days = decision_days(first_day, last_day) if weekday is None else pd.date_range(first_day, last_day, freq=weekday)
    rows = {}
    for day in days:
        # Only the signals of this day are used. They were computed from prices up to this
        # day, so no later price can enter the decision. The weights apply from the next trading day.
        rows[day] = allocate(trend.loc[day], volatility.loc[day], market)
    weights = pd.DataFrame(rows).T
    # Cash is what is left. Adding up decimal numbers can give a result like -0.0000000000000004
    # instead of 0; such a tiny negative value is set to 0.
    weights[CASH] = (1 - weights.sum(axis=1)).clip(lower=0)
    return weights


def trade_reasons(target, current, band, market=MARKETS, check_only=False):
    """Decides for every fund whether it is traded to its target this week or kept as it is, and why.

    target:  the weights of ALLOCATE for this week,
    current: the weights the portfolio has now (last week's holdings, moved by the prices),
    band:    a fund whose target is closer than this to its current weight is kept.
    check_only: a week between two full decisions (version 1.2). Every fund is kept, unless the
             trend of a held fund ended or a limit is broken (a fund above the limit per fund, a
             market below its minimum). Then the full decision is made this week.
    Returns a Series: the reason of the trade to the target (BUY or SELL), or "" = KEEP.
    A fund with more than one reason gets the first one.

    A trade costs money, and a small difference to the target is not worth that cost, so
    the fund is held. A fund is always traded when its trend ends (target 0), when it is
    new (current 0), or when it is above the limit per fund. If holding would leave a
    market below its minimum, every fund of that market is traded to its target. If holding
    would leave more cash than the target cash plus the band (for example after the sale of a
    fund whose trend ended), every fund below its target is bought to its target. If the
    purchases have to be made smaller (weights_after) and a market would then be below its
    minimum, every fund is traded to its target.
    With band = 0 every fund is traded to its target (version 1.0).
    """
    reason = pd.Series("", index=target.index)
    if check_only:
        ended = ((target <= TOLERANCE) & (current > TOLERANCE)).any()
        broken = (current > config.MAX_WEIGHT + TOLERANCE).any() or any(
            current[market == name].sum() < config.MIN_MARKET_WEIGHT - TOLERANCE for name in market.unique()
        )
        if not (ended or broken):
            return reason

    def trade(funds, why):
        """Trades these funds. A fund that is already traded keeps its first reason."""
        reason[funds & (reason == "")] = why

    trade((target <= TOLERANCE) & (current > TOLERANCE), "trend ended")     # sell everything
    trade((current <= TOLERANCE) & (target > TOLERANCE), "new uptrend")     # new fund: buy its target
    trade(current > config.MAX_WEIGHT + TOLERANCE, "above the limit")       # sell down to the target
    trade((target - current).abs() >= band - TOLERANCE, f"{band * 100:g} points or more from the target")

    after = current.where(reason == "", target)  # weights after this week's trades
    for name in market.unique():
        in_market = market == name
        if after[in_market].sum() < config.MIN_MARKET_WEIGHT - TOLERANCE:
            trade(in_market, MARKET_MINIMUM)

    # The money of the sales is invested: if holding would leave more cash than the target
    # cash plus the band, the funds below their targets are bought too.
    after = current.where(reason == "", target)
    if target.sum() - after.sum() >= band - TOLERANCE:
        trade(target > current + TOLERANCE, "invests the money of a sale")

    after = weights_after(target, current, reason != "")
    for name in market.unique():
        if after[market == name].sum() < config.MIN_MARKET_WEIGHT - TOLERANCE:
            reason[reason == ""] = MARKET_MINIMUM  # the rule cannot keep the minimum: trade like version 1.0
    return reason


def trade_or_hold(target, current, band, market=MARKETS, check_only=False):
    """True for a fund that is traded to its target, False for a fund that is kept (see trade_reasons)."""
    return trade_reasons(target, current, band, market, check_only) != ""


def weights_after(target, current, trade):
    """Weights after this week's trades: the target for a traded fund, the current weight for a held one.

    If the funds that are held keep more than their targets, the money is not enough for every
    purchase; then all purchases are made smaller in the same proportion (as in the simulation).
    What is left over stays in cash.
    """
    weights = current.where(~trade, target)
    extra = weights.sum() - 1
    if extra > TOLERANCE:
        buying = trade & (target > current)
        bought = (target - current)[buying].sum()
        weights[buying] = current[buying] + (target - current)[buying] * (1 - extra / bought)
    return weights


def actions(target, current, trade):
    """Names the decision for every fund: BUY, SELL or KEEP ('-' for a fund that is not held and gets no weight).

    KEEP was called HOLD until version 1.1. It got a new name, because HOLD was read as "buy and hold".
    """
    names = pd.Series("KEEP", index=target.index)
    names[trade & (target > current + TOLERANCE)] = "BUY"
    names[trade & (target < current - TOLERANCE)] = "SELL"
    names[(current <= TOLERANCE) & ((target <= TOLERANCE) | ~trade)] = "-"  # also a new fund that has to wait for the full decision
    return names


def check_rules(weights, market=MARKETS):
    """Stops with an error if a row of weights breaks one of the portfolio rules."""
    holdings = weights.drop(columns=CASH)
    assert (weights >= -TOLERANCE).all().all(), "a weight is negative (short selling or borrowing)"
    assert (holdings <= config.MAX_WEIGHT + TOLERANCE).all().all(), "an instrument is above MAX_WEIGHT"
    assert ((weights.sum(axis=1) - 1).abs() <= TOLERANCE).all(), "the weights do not add up to 100%"
    for name in market.unique():
        total = holdings.loc[:, market == name].sum(axis=1)
        assert (total >= config.MIN_MARKET_WEIGHT - TOLERANCE).all(), f"{name} is below MIN_MARKET_WEIGHT"


def market_totals(weights, market=MARKETS):
    """Adds the weights up per market. Returns one column per market and one for cash."""
    totals = weights.drop(columns=CASH).T.groupby(market).sum().T
    totals[CASH] = weights[CASH]
    return totals


def round_to_total(points, total):
    """Rounds every value down to a whole number. The few units that are left over go
    to the values that lost the most by rounding down, so the result adds up to `total`.

    Equal values (for example funds at the volatility floor) lose the same amount; then the
    units go to them in the order of the list, so every run gives the same result."""
    whole = np.floor(points + TOLERANCE)
    left_over = int(round(total - whole.sum()))
    lost = (points - whole).round(9)  # tiny differences from floating point count as equal
    lost_most = lost.sort_values(ascending=False, kind="stable").index[:left_over]
    whole[lost_most] += 1
    return whole


def to_percent(weights, market=MARKETS):
    """Turns a row of weights into percent with two decimals that add up to exactly 100.

    First the total of each market and of cash is rounded, then the weights inside each
    market. So a market that holds exactly its minimum also shows it after rounding.
    """
    points = weights * 10_000                            # in hundredths of a percent
    group = market.reindex(points.index).fillna(CASH)    # the market of every weight; cash is its own group
    totals = round_to_total(points.groupby(group).sum(), 10_000)
    parts = [round_to_total(points[group == name], totals[name]) for name in totals.index]
    return (pd.concat(parts)[points.index] / 100).round(2)


def main():
    """Computes the weekly weights and writes the last decision and the history as JSON."""
    prices = load_prices()
    trend, volatility, first_day = compute_signals(prices)
    weights = weekly_weights(trend, volatility, first_day)
    check_rules(weights)

    day = weights.index[-1]                 # the last decision day
    last = to_percent(weights.iloc[-1])
    previous = to_percent(weights.iloc[-2])
    rate = backtest.load_clean(config.FX_NAME)["adj_close"]  # lira per US dollar

    # The steps of the decision, shown on the site: both averages, the score, and the weight before the limits
    averages = {
        symbol: backtest.add_signals(pd.DataFrame({"adj_close": price.loc[:day]})).iloc[-1]
        for symbol, price in prices.items()
    }
    score = scores(trend.loc[day], volatility.loc[day])
    score_sum = score.sum()

    holdings = [
        {
            "symbol": symbol,
            "name": info["name"],
            "type": info["type"],
            "market": info["market"],
            "currency": info["currency"],
            "weight": float(last[symbol]),
            "change": round(float(last[symbol] - previous[symbol]), 2),  # against the week before
            "uptrend": bool(trend.loc[day, symbol]),
            "volatility": round(float(volatility.loc[day, symbol] * 100), 2),
            "price": round(float(averages[symbol]["price"]), backtest.PRICE_DECIMALS),
            "sma_short": round(float(averages[symbol]["sma_short"]), backtest.PRICE_DECIMALS),
            "sma_long": round(float(averages[symbol]["sma_long"]), backtest.PRICE_DECIMALS),
            "score": round(float(score[symbol]), 4),
            "weight_before_limits": round(float(score[symbol] / score_sum * 100), 2) if score_sum > 0 else 0.0,
        }
        for symbol, info in config.SYMBOLS.items()
    ]

    # Weekly history: every single weight, and the total of each market and of cash.
    # The totals are added up from the rounded weights, so they match the table exactly.
    history = []
    for date in weights.index:
        percent = to_percent(weights.loc[date])
        totals = {name: round(float(percent[MARKETS.index[MARKETS == name]].sum()), 2) for name in MARKETS.unique()}
        totals[CASH] = float(percent[CASH])
        history.append({
            "date": date.strftime("%Y-%m-%d"),
            "totals": totals,
            "weights": {name: float(value) for name, value in percent.items()},
        })

    backtest.write_json(
        config.OUTPUT_DIR / "portfolio.json",
        {
            "updated_at": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "version": version(day.strftime("%Y-%m-%d")),
            "decision_day": day.strftime("%Y-%m-%d"),
            # the last day with a price in each market when the decision was made
            "data_until": {
                name: max(prices[symbol].loc[:day].index[-1] for symbol in MARKETS.index[MARKETS == name]).strftime("%Y-%m-%d")
                for name in MARKETS.unique()
            },
            "report_currency": config.REPORT_CURRENCY,
            # exchange rate of the decision day: used to value US holdings in lira, not as a signal
            "usdtry": round(float(rate.asof(day)), 4),
            "settings": {
                "sma_short": config.SMA_SHORT,
                "sma_long": config.SMA_LONG,
                "vol_window": config.VOL_WINDOW,
                "vol_floor": config.VOL_FLOOR,
                "max_weight": config.MAX_WEIGHT,
                "min_market_weight": config.MIN_MARKET_WEIGHT,
            },
            "score_sum": round(float(score_sum), 4),
            "holdings": holdings,
            "cash": float(last[CASH]),
            "totals": history[-1]["totals"],
            "history": history,
        },
    )

    shares = ", ".join(f"{name} {value}%" for name, value in history[-1]["totals"].items())
    print(f"  decision day {day.date()}: {shares}")
    for item in holdings:
        if item["weight"] > 0:
            print(f"    {item['symbol']:4s} {item['weight']:6.2f}%  {item['name']}")


if __name__ == "__main__":
    main()

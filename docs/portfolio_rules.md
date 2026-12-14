# Portfolio rules and algorithm

This file describes the price-only algorithm of Phase 2: the rules of the portfolio, the algorithm in pseudocode, its computational cost, and how future data is kept out. The code is in [`scripts/portfolio.py`](../scripts/portfolio.py).

Our main algorithm is **Trend + Calm (trend-filtered inverse-volatility allocation)**: we hold only funds that are rising, and we give calmer funds more money.

1. **Trend:** the 50-day average price is above the 200-day average. If not, the weight is 0.
2. **Risk:** the yearly volatility of the last 63 daily returns, counted as at least 10%.
3. **Weight:** score = 1 / volatility; weight = score / sum of all scores.
4. **Limits:** at most 20% per fund, at least 20% per market.
5. **Trade or keep:** trade if the target is 2 points or more away, or if the trend ended; otherwise keep.

Steps 1 to 4 are `ALLOCATE` and give the target weights. Step 5 is `TRADE_OR_HOLD` (section 3 has both in pseudocode, with the special cases). Buy and hold is not our algorithm. It is one of the two benchmarks the project asks for. The Portfolio page of the site shows the five steps with the numbers of the current decision, and the same steps for one fund.

## 1. Portfolio rules

| Rule | Value | Where |
|---|---|---|
| Investment universe | 10 US-listed ETFs and 10 Turkish funds | `SYMBOLS` in `scripts/config.py` |
| Decision day | Monday, with the prices published up to and including that day (for Turkish funds this is the market until Friday; see the data dictionary, section 5). Every second Monday is a full decision, the first one on December 21, 2026; on the Monday in between we only check | `decision_days`, `is_check_week` |
| Orders | on Wednesday, or on the next day on which both markets are open; the weights apply until the orders of the next decision | `ORDER_DELAY_DAYS` |
| Before version 1.2 | a full decision every Friday until December 11, 2026, with orders normally on Monday | `LAST_FRIDAY_DECISION` |
| Signals | price only: trend and volatility, in the instrument's own currency | `compute_signals` |
| Trend (asset selection) | uptrend if the 50-day average price is above the 200-day average | `SMA_SHORT`, `SMA_LONG` |
| Volatility | standard deviation of the last 63 daily returns, as a yearly value | `VOL_WINDOW` |
| Allocation method | weight in proportion to 1 / volatility, only for instruments in an uptrend (one exception: the minimum per market) | `allocate` |
| Volatility floor | a volatility below 10% is counted as 10% | `VOL_FLOOR` |
| Limit per instrument | at most 20% of the portfolio | `MAX_WEIGHT` |
| Minimum per market | at least 20% in Türkiye and at least 20% in the United States; if a market has no instrument in an uptrend, its calmest instrument is held to reach this minimum | `MIN_MARKET_WEIGHT` |
| Cash | what the rules cannot give to an instrument stays in cash (lira) | |
| Not allowed | negative weights (short selling) and a total above 100% (borrowing) | `check_rules` |
| Reporting currency | Turkish lira | `REPORT_CURRENCY` |

**Observation window.** The longest window is 200 trading days. An instrument has no signal before it has 200 prices, so the first decision in the historical validation is on the first decision day on which all 20 instruments have 200 prices (Monday, October 3, 2022 with the prices until December 11, 2026). This day moves forward over time, because TEFAS gives only the last 60 months.

**Why these limits?**

- *20% per instrument:* no single fund can decide the result, and a fully invested portfolio holds at least five instruments.
- *20% per market:* the project asks for investment in both markets at all times. With 20% the algorithm can still move 60% of the portfolio between the two markets when their trends differ.
- *Volatility floor of 10%:* a money market fund has a yearly volatility near 1%. Without the floor, 1 / volatility would give it and the other calm lira funds almost the whole portfolio.
- All limits are settings in `scripts/config.py`. They will be set to the common competition limits when these are announced.

**Cash policy.** Cash is not a target; it is what is left. In the target weights of `ALLOCATE` it can appear only when fewer than five instruments are in an uptrend, because each of them can take at most 20%; with the data so far at least 10 instruments were in an uptrend in every week, so the target cash was 0% in all decisions. Since version 1.1 a little cash can also be left after the trades: when the held funds are below their targets and the money of the sales is less than the band, it stays in cash until a later week (0.27% of the portfolio on average in the historical validation). Cash is held in lira and earns no interest in our calculations.

**The exchange rate is not a signal.** In Phase 2 only price signals are allowed. Every signal is computed from the instrument's own prices in its own currency. The USD/TRY rate is used only to value US holdings in lira.

**Why these rules: a prediction and an optimization.** The two signals are predictions, and the weights are the best portfolio under these predictions.

- *Prediction of the direction.* A price whose 50-day average is above its 200-day average has been rising for months. Such trends tend to continue for some weeks ("time-series momentum", Moskowitz, Ooi and Pedersen, 2012). So a fund in an uptrend is predicted to earn a positive return next week, and a fund in a downtrend is predicted to earn nothing.
- *Prediction of the risk.* The volatility of the last 63 days is a good prediction of the volatility of the next weeks, because calm and turbulent periods last.
- *Optimization.* Mean-variance optimization chooses the weights that give the highest expected return for the risk taken. If the correlations between the funds are left out, the best weight of a fund is in proportion to expected return / variance = μ / σ². If every fund in an uptrend is predicted to have the same return per unit of risk (the same Sharpe ratio s, so μ = s · σ), this becomes s · σ / σ² = s / σ: **the weight is in proportion to 1 / volatility**, exactly step 2 of `ALLOCATE`. A fund in a downtrend has μ = 0, so its weight is 0. The limits (20% per fund, 20% per market) are the constraints of this optimization.

**When to trade: the hold rule (version 1.1, from December 4, 2026).** `ALLOCATE` gives the target weights. The current weights are different, because the prices moved since the last decision. A trade from the current weight to the target costs money (0.1% commission, 0.3% for a US ETF with the exchange cost), and a small difference to the target is not worth that cost: the risk of being 1 point away from the target for one week is tiny compared with the cost of trading it away every week. So a fund whose target is closer than 2 percentage points to its current weight is **kept** (the action KEEP; until December 11, 2026 it was called HOLD); otherwise it is **bought or sold** to its target. When a sale (for example of a fund whose trend ended) would leave more than 2 points of cash, the funds below their targets are bought too, so the money does not wait in cash without interest. Trading only outside a band around the target is the known best policy when trades have a proportional cost (Constantinides, 1986; Leland, 2000). How the band of 2 points was chosen is in [`competition.md`](competition.md), section 3.

**When to decide: the schedule (version 1.2, from December 21, 2026).**

- *Monday decides, Wednesday trades.* The decision uses the prices up to Monday's close, it is published on Tuesday, and the orders are given on Wednesday. The longest settlement is two business days, so the payments arrive on Friday, in the same week. With a Friday decision the orders always had to wait for the weekend (3.1 days on average in the history, now 2.1).
- *A full decision every second Monday.* The trend and the volatility change slowly, so a decision every week is not needed.
- *Only a check on the Monday in between.* Every fund is kept, unless the trend of a held fund ended, a fund is above 20% or a market is below 20%. Then the full decision is made in that week. A trend that ends on a Thursday is therefore sold after the next Monday, not on the next day.
- *Still one announcement every week*, also when nothing changes, because the project asks for it.
- *A decision that is published too late has no trades.* If the announcement is not published before its order day (Istanbul time), every fund is kept until the next decision.

The change was **not** made for a higher return: the history shows almost no difference ([`validation.md`](validation.md), section 5). It avoids the weekend between the decision and the orders, it lets payments settle inside the week, and it makes fewer decisions.

## 2. Weekly decision procedure

1. On Tuesday, after 03:00 Istanbul time (00:00 UTC), download and clean the prices (`python run_all.py`). The script only takes days that have ended in UTC, so a run on Monday evening does not have Monday's prices yet. The automatic update on GitHub does this at 01:30 UTC, and on Tuesdays again at 06:30 UTC in case the first run failed.
2. For every instrument compute the two signals from its prices up to Monday.
3. Run `ALLOCATE` (below). The result is one target weight per instrument and a cash weight; together they are 100% (`public/data/portfolio.json`).
4. Run `TRADE_OR_HOLD` (below), as a full decision or only as a check: compare every target with the current weight and decide BUY, SELL or KEEP, with the reason (`scripts/decide.py`, `public/data/decision.json`).
5. Announce the weights after the trades, the total of each market and the cash (the Portfolio page of the dashboard and `archive/announcements/`). The orders are given on Wednesday. Nothing is changed before the next decision. The Portfolio page also has a "Trend watch" line, updated every day: it says whether a held fund has lost its uptrend since then. It is information only, not a trade.

## 3. Pseudocode

```
WEEKLY_DECISION(day):
    for each instrument i:
        p = prices of i up to and including day        # no later price is read
        uptrend[i]    = mean(last 50 values of p) > mean(last 200 values of p)
        volatility[i] = standard deviation(last 63 daily returns of p) * sqrt(252)
    return ALLOCATE(uptrend, volatility)


ALLOCATE(uptrend, volatility):
    # 1. score: calm instruments in an uptrend get a high score
    for each instrument i:
        if uptrend[i]:  score[i] = 1 / max(volatility[i], VOL_FLOOR)
        else:           score[i] = 0

    # 2. weights in proportion to the scores
    if sum(score) > 0:  w[i] = score[i] / sum(score)   for each i
    else:               w[i] = 0                       for each i

    # 3. no instrument above the cap
    w = CAP(w)

    # 4. every market at least its minimum
    for each market m:
        need = MIN_MARKET_WEIGHT - sum(w[i] for i in m)
        if need > 0:  w = FILL(w, m, need)

    # 5. never more than 100% in total
    extra = sum(w) - 1
    if extra > 0:
        for each market m:  room[m] = max(total(m) - MIN_MARKET_WEIGHT, 0)
        for each market m, for each i in m:
            w[i] = w[i] * (1 - extra * room[m] / sum(room) / total(m))

    cash = 1 - sum(w)
    return w, cash


CAP(w):
    repeat:
        over = all i with w[i] > MAX_WEIGHT
        if over is empty:  return w
        excess = sum(w[i] - MAX_WEIGHT for i in over)
        w[i] = MAX_WEIGHT for i in over
        free = all i with 0 < w[i] < MAX_WEIGHT
        if free is empty:  return w                    # the excess stays in cash
        for i in free:  w[i] = w[i] + excess * w[i] / sum(w[j] for j in free)


TRADE_OR_HOLD(target, current, check_only):           # BAND = 2 percentage points
    if check_only:                                     # version 1.2: the Monday between two full decisions
        ended  = any i with target[i] = 0 and current[i] > 0
        broken = any i with current[i] > MAX_WEIGHT, or any market m with total(current in m) < MIN_MARKET_WEIGHT
        if not ended and not broken:  KEEP every instrument and stop
    for each instrument i:
        trade[i] = |target[i] - current[i]| >= BAND
                   or (target[i] = 0 and current[i] > 0)    # trend ended: sell all
                   or (current[i] = 0 and target[i] > 0)    # new: buy the target
                   or current[i] > MAX_WEIGHT                # above the limit
    for each market m:
        if sum over i in m of (target[i] if trade[i] else current[i]) < MIN_MARKET_WEIGHT:
            trade[i] = true for every i in m                # the whole market goes to its targets
    if sum(target) - sum(target[i] if trade[i] else current[i]) >= BAND:
        trade[i] = true for every i with target[i] > current[i]   # invest the money of the sales
    for each instrument i:
        new[i] = target[i] if trade[i] else current[i]
        action[i] = BUY if new[i] > current[i], SELL if new[i] < current[i], else KEEP
    if sum(new) > 1:                                       # held funds above their targets use money
        make every BUY smaller in the same proportion until sum(new) = 1
    cash = 1 - sum(new)
    return new, action, cash


FILL(w, m, need):
    order = instruments of m: first those in an uptrend, then the others;
            inside each group from the lowest to the highest volatility
    for i in order:
        added = min(need, MAX_WEIGHT - w[i])
        w[i]  = w[i] + added
        need  = need - added
        if need = 0:  stop
    return w
```

What the steps do:

- **Step 3 (CAP).** A weight above 20% is cut to 20%, and the cut part is shared by the holdings below 20% in proportion to their weights. This can push another holding above 20%, so the step is repeated.
- **Step 4 (FILL).** If a market is below 20%, it is raised to 20%. Instruments in an uptrend receive first. If the market has no instrument in an uptrend, its calmest instrument is held anyway, because the portfolio must stay invested in both markets.
- **Step 5.** Step 4 can push the total above 100% when the other market already held more than 80%. Then the market above its minimum is scaled down until the total is 100%.

## 4. Computational complexity

Let `n` be the number of instruments, `T` the number of days in the price history and `D` the number of weekly decisions, full decisions and checks together (about `T / 5`).

| Part | Time | Why |
|---|---|---|
| Signals for all days | O(n · T) | A moving average is updated from the day before: one value enters the window and one leaves. So each day costs a constant amount of work, not 200 additions. |
| `CAP` | O(n) | One pass looks at every weight once. Every pass puts at least one more instrument at the cap, and at most 1 / MAX_WEIGHT = 5 instruments fit at the cap, so there are at most 6 passes. |
| `FILL` | O(n log n) | The instruments of the market are sorted once. It only runs when a market is below its minimum. |
| `ALLOCATE` (one decision) | O(n log n) | Steps 1, 2 and 5 look at every instrument once; step 3 is `CAP`; step 4 is `FILL`. |
| `TRADE_OR_HOLD` (one decision) | O(n) | Every instrument is compared with its target once, and every market total is added up once. |
| All decisions | O(D · n log n) | `ALLOCATE` and `TRADE_OR_HOLD` are called once per week. |
| Whole algorithm | O(n · T + D · n log n) | signals + decisions |

Memory: O(n · T), the table of prices and the two tables of signals.

A simpler but slower design would compute every average again from its 200 prices on each decision day: O(D · n · 200). The running update avoids this.

## 5. Measured runtime

`python scripts/runtime_test.py` builds random price series of any size and times the algorithm on them. The tables and charts are in section 9 of the notebook. In short:

- **More instruments** (5 years of prices): the time for the signals doubles when the number of instruments doubles. The time for the weekly decisions hardly changes, because for these sizes the fixed cost of one call is larger than the cost per instrument.
- **More days** (20 instruments): the time for the weekly decisions grows in proportion to the number of decisions.
- **One decision** with 100 to 1,000,000 instruments: above about 10,000 instruments the time grows 10 times when the input grows 10 times.

In these random inputs a market is almost never below its minimum, so `FILL`, the only step that sorts, almost never runs, and never in the test of one decision. The measured times therefore show the steps that look at every instrument once.

These results match the table in section 4: the algorithm is close to linear in the number of instruments and in the number of days. With the real data (20 instruments, 10 years) one full run takes about a tenth of a second.

## 6. How future data is kept out

- A moving average or a volatility of day `d` is computed only from prices up to day `d`.
- A decision reads only the signals of its decision day. On a market holiday the last known signal is used, never a later one.
- The orders are given two days after the decision or later, so the decision never earns the return of its own day.
- **Test.** The notebook recomputes several decisions after deleting all prices after the decision day. The weights are exactly the same as in the full run. If any later price entered a decision, the two would differ.

## 7. Known limits of this version

- The trend is measured in nominal prices. With high inflation the price of almost every lira fund rises, so lira funds are in an "uptrend" most of the time.
- Volatility is measured in the instrument's own currency. For an investor who counts in lira, a US ETF also carries the risk of the exchange rate, which this version does not see.
- A Turkish price is one trading day older than its date (see the data dictionary, section 5). On Monday the signals of the Turkish funds know the market until Friday.
- The rules use fixed settings (50, 200, 63 days; 20%; 10%). Phase 3 tested how sensitive the results are to them ([`validation.md`](validation.md), section 5).
- `ALLOCATE` only produces target weights. Trading costs, settlement days and the gap between a decision and its execution are simulated in the historical validation of Phase 3 ([`validation.md`](validation.md), section 1). Since version 1.1 the weekly decision also looks at the current weights (`TRADE_OR_HOLD`).

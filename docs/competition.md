# Live competition

This file describes Phase 5: how the weekly decisions are announced and archived, which algorithm versions were used, what was changed and why, how the live results are computed, and how a weekly allocation can be reproduced.

| What | Where |
|---|---|
| Weekly announcements, as first published | [`archive/announcements/`](../archive/announcements/README.md) |
| Prices each decision was made with | `archive/data/<decision day>/` |
| The weekly decision (BUY, SELL or KEEP for every fund; KEEP was called HOLD until December 11, 2026) | [`scripts/decide.py`](../scripts/decide.py) → `public/data/decision.json` |
| Archiving the announcements | [`scripts/announce.py`](../scripts/announce.py) |
| Live results against the benchmarks | [`scripts/live.py`](../scripts/live.py) → `public/data/live.json`, and the **Live** view of the site |
| Computing an announced decision again | [`scripts/reproduce.py`](../scripts/reproduce.py) |

## 1. How the weekly decisions are announced

The competition started in week 7 of the project, on Monday, November 16, 2026. Its first decision was made on Friday, November 13.

- The decision is computed by the daily update of the repository (GitHub Actions, 01:30 UTC) on the day after the decision day and published on the site, https://etf-database.vercel.app. The instructor received the link to the site. Until December 11, 2026 the decision day was Friday. From December 21, 2026 it is Monday: the decision is published on Tuesday and its orders are given on Wednesday. On Tuesdays the update runs a second time (06:30 UTC), because a run can fail or start many hours late.
- There is one announcement every week, also when nothing changes. There was no decision on Friday, December 18: the decision of December 11 stays until the orders of December 23.
- A decision must be published before its order day (Istanbul time). If it is late, the announcement has no trades and the holdings stay as they are, as the project description says for a missing update. The next decision follows the normal schedule.
- On the same run the decision is archived in `archive/announcements/<decision day>.json` and `.md`. A file that exists is never written again, so a later run, later data or later code cannot change an earlier announcement. The git history shows when each file was committed.
- The decisions of November 13, 20 and 27 were published on the site before this archive existed. They were taken from the git history (`python scripts/announce.py --backfill`): for each decision day the first commit that published it, with the time of that commit. The git history also shows that none of them changed after it was first published.

Each announcement has the fields asked for in the project description:

| Field | In the announcement |
|---|---|
| Developer | `developer` |
| Submission timestamp | `submitted_at`: when the decision was first published on the site (UTC). `commit` names the commit for the three decisions taken from the git history; for later ones it is empty, and the git history shows the commit that added the file |
| Latest available data | `data_until`: the last day with a price in each market |
| Algorithm version | `algorithm_version` (and `settings`) |
| Intended effective window | `effective_window`: orders on the first weekday two days after the decision or later, held until the orders of the next decision |
| Complete allocation | `allocation`: every holding with its market, currency and weight; from version 1.1 also its current weight, target and action |
| Market totals, cash by currency | `market_totals`, `cash` (TRY and USD) |
| Explanation of signals and changes | `explanation`: the funds in an uptrend, and the changes against the decision before: in version 1.0 every fund added or removed and every weight that moved by 1 point or more; from version 1.1 the BUY, SELL or HOLD (from version 1.2: KEEP) of every fund with its current weight and target, and from version 1.2 the reason of every action |

| Decision day | Published (UTC) | Version | Türkiye | United States | Cash |
|---|---|---|---:|---:|---:|
| November 13, 2026 | 2026-11-14 08:05 | 1.0 | 62.42% | 37.58% | 0.00% |
| November 20, 2026 | 2026-11-21 08:48 | 1.0 | 71.57% | 28.43% | 0.00% |
| November 27, 2026 | 2026-11-28 09:22 | 1.0 | 72.53% | 27.47% | 0.00% |

Later announcements are listed in [`archive/announcements/README.md`](../archive/announcements/README.md).

## 2. Algorithm versions

| Version | Used for the decisions | Code | What it does |
|---|---|---|---|
| **1.0 (price only)**: the archived starting algorithm | November 13 to November 27, 2026 | git tag `v1.0` (commit `fd4d707`) | Target weights of ALLOCATE ([`portfolio_rules.md`](portfolio_rules.md)); every week each fund is brought back to its target. |
| **1.1 (price only, hold band)** | December 4 and December 11, 2026 | git tag `v1.1` | The same target weights. A fund whose target is closer than 2 percentage points to its current weight is held instead of traded (section 3). |
| **1.2 (price only, two-week schedule)** | from December 21, 2026 | git tag `v1.2` | The same target weights and the same 2-point rule. Decisions on Monday with orders on Wednesday, a full decision every second Monday and only a check in between (section 3). The action HOLD is called KEEP. |

The settings of version 1.0 are in `scripts/config.py` at the tag `v1.0`: 50/200-day moving averages, volatility of 63 days with a floor of 10%, at most 20% per fund, at least 20% per market, 0.1% commission. Version 1.1 adds `HOLD_BAND = 0.02` and `HOLD_BAND_FROM = "2026-12-04"`; nothing else in the decision changed. Version 1.2 adds `LAST_FRIDAY_DECISION`, `FIRST_MONDAY_DECISION`, `FULL_DECISION_EVERY = 2` and `ORDER_DELAY_DAYS = 2`.

The archived starting algorithm is run on the same new prices next to the announced decisions (`scripts/live.py`), so the effect of the changes can be followed every week. It keeps deciding every Friday, and the weekly benchmark also keeps its Friday schedule; only the announced strategy follows the new decision days.

## 3. Change log

| Date of the change | First decision | Change | Why | Data used |
|---|---|---|---|---|
| December 15, 2026 | (none) | **Extension with interest rates (Phase 4): tested, not adopted.** The trend was measured above the policy interest rate of the fund's currency (`scripts/extension.py`). The algorithm stays version 1.2; no decision uses the rates. | In the test windows the extension earned about 1 point more per year, but with 43% more volatility, a deeper drawdown and more than twice the trading. Its Sharpe ratio was lower (2.87 against 3.96), so it did not pass the decision rule ([`extension.md`](extension.md)). | Prices until December 11, 2026; policy rates of the BIS downloaded on December 14, 2026. |
| December 14, 2026 | December 21, 2026 | **New decision schedule (version 1.2).** The decision uses the prices up to Monday, is published on Tuesday and has its orders on Wednesday. Every second Monday is a full decision. On the Monday in between every fund is kept, unless the trend of a held fund ended or a limit is broken (a fund above 20%, a market below 20%); then the full decision is made in that week. An announcement that is published too late has no trades. | Feedback of the instructor after the presentation: a decision on Friday is followed by the weekend and payments settle days later, and a longer rhythm is better. The change was **not** made for a higher return, and the history shows almost no difference. It avoids the weekend between the decision and the orders, lets payments settle inside the week, and makes fewer decisions. | Prices until December 11, 2026. The same historical validation, with five schedules (table below). |
| December 14, 2026 | December 21, 2026 | The action HOLD is called KEEP, and `decision.json` gives the reason of every action. The site names the main algorithm, Trend + Calm, and shows its five steps. | HOLD was read as "buy and hold", which is only a benchmark. | — |
| December 14, 2026 | (reporting only) | The decision table and the announcements show the reason of every action. The Live view compares every decision with the same portfolio without its trades (`trade_effects`). | The results should show whether the trades of a decision helped. | — |
| December 14, 2026 | (reporting only) | The order day is now the first day, two days after the decision or later, on which both markets are open. For a Friday decision this is always the same day as before; `validation.check_order_days` tests it for every Friday of the history. | One rule for Friday and Monday decisions. | — |
| November 30, 2026 | December 4, 2026 | **Hold rule (version 1.1).** For every fund the current weight (last week's holdings, moved by the prices, valued with the prices known on the decision day) is compared with the target. If they differ by less than 2 percentage points, the fund is held. A fund is still always traded when its trend ends (target 0), when it is new, when it is above the limit per fund, or when holding would leave its market below the minimum. If holding would leave more than 2 points of cash beyond the target cash (for example after the sale of a fund whose trend ended), every fund below its target is bought to its target, so the money of the sales is invested. | Feedback in class: a decision to buy, hold or sell should follow a reason. Version 1.0 traded every small difference every week: for example on November 27 it made ten trades, the largest 1.9 points. A trade costs 0.1% (0.3% for a US ETF with the exchange cost), and a small difference to the target is not worth that. | Prices until November 27, 2026. The same historical validation as Phase 3, with the hold band 0, 1, 2, 3 and 5 points (table below). |
| November 30, 2026 | December 4, 2026 | Before the first decision of version 1.1, an independent review of the new code found three problems, which were fixed: (1) when every fund was held, the rounding could announce −0.01% cash; now the weights are rounded the same way as in version 1.0 (market totals first), and a held fund shows its announced weight as its current weight; (2) if the purchases had to be made smaller, a market could end below its minimum; now every fund is then traded to its target, as in version 1.0; (3) in the historical simulation a purchase filled on an order day could count in that day's current weights; now the current weights use the holdings known on the decision day. | So that the announced weights always add up to 100% with no negative cash and keep both market minimums. | Prices until November 27, 2026; 20,000 random decisions were also tested. |
| November 30, 2026 | (reporting only) | Equal weights are rounded in a fixed order (`portfolio.round_to_total`). Before, the last hundredth of a percent could go to a different one of several funds with exactly the same weight from one run to the next. | So that a decision computed again gives exactly the same numbers. | — |
| November 30, 2026 | (reporting only) | Weekly announcements and their prices are archived; live results are computed (`announce.py`, `live.py`); the site shows the trades of each decision and a Live view; `worksheet.py` writes an Excel workbook to check a decision by hand. | Phase 5 asks for intact weekly announcements, a change log and live results; the instructor asked to be able to check a decision without the code. | — |

**Evidence for the decision schedule** (whole period October 5, 2022 to December 11, 2026, 10,000 lira, same start, rules and costs; `public/data/validation.json`, sensitivity table):

| Decision schedule | Yearly return | Volatility | Max drawdown | Turnover / year | Weeks with trades (of 219) |
|---|---:|---:|---:|---:|---:|
| every Friday, orders on Monday (version 1.1) | 44.59% | 9.01% | −6.14% | 1.46 | 139 |
| every Monday, orders on Wednesday | 43.94% | 9.01% | −6.19% | 1.48 | 138 |
| **every two weeks with a check in between (version 1.2)** | **44.16%** | **9.00%** | **−6.04%** | **1.46** | **95** |
| every four weeks with checks in between | 44.47% | 9.04% | −6.26% | 1.38 | |

The differences are too small to mean anything, and version 1.2 earned a little less than version 1.1. The schedule was chosen for the reasons in the change log, not with this table. In the 109 check weeks of version 1.2 there were trades in 19: in 13 the trend of a held fund had ended, in 6 only a limit was broken.

**Evidence for the hold band** (whole period September 19, 2022 to November 27, 2026, 10,000 lira, same rules and costs; `public/data/validation.json`, sensitivity table):

| Hold band | Total return | Volatility | Max drawdown | Turnover / year | Costs paid | Cash on average | Türkiye on average |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 points (version 1.0) | 372.73% | 8.98% | −6.22% | 2.92 | ₺675.62 | 0.33% | 60.27% |
| 1 point | 381.53% | 9.05% | −6.18% | 1.82 | ₺425.74 | 0.21% | 60.79% |
| **2 points (version 1.1)** | **382.71%** | **9.12%** | **−6.14%** | **1.46** | **₺346.71** | **0.27%** | **61.97%** |
| 3 points | 384.93% | 9.13% | −7.34% | 1.32 | ₺317.57 | 0.35% | 64.78% |
| 5 points | 399.97% | 9.34% | −8.28% | 1.21 | ₺300.11 | 0.35% | 66.34% |

How the band was chosen: the costs and the turnover fall steadily as the band grows; that is the reason for the rule. A wider band also lets the portfolio drift further from its targets: with 3 and 5 points the Turkish funds that rose kept a larger share (65% and 66% on average) and the maximum drawdown grew (−7.34% and −8.28%). Their higher returns come from this drift, which the algorithm did not choose, so they were not used to decide. 2 points is the widest band that halves the costs without a larger drawdown. In the rolling validation (same test windows as in Phase 3) the fixed setting returned 173.81% with the hold band and 168.20% without it.

A first version of the rule (tested on the same day, not used for any decision) did not have the last step: the money of a sale stayed in cash when the other funds were held. On November 20 it would have kept about 10% of the portfolio in cash without interest. The step that invests this money was added before the rule was used.

## 4. Live results

`scripts/live.py` simulates the announced decisions with the same function, prices, costs and settlement rules as the historical validation (`scripts/simulate.py`), from the first orders of the competition (November 16, 2026). A fund that was announced as HOLD or KEEP is not traded. Next to it run, with the same capital on the same day:

- the archived starting algorithm (version 1.0) on the same prices,
- equal weights rebalanced weekly, and equal weights bought once and held.

`public/data/live.json` and the Live view of the site report the weekly and cumulative returns, the value, the maximum drawdown, the turnover and the costs, and split the gain into the Turkish funds, the US ETFs in dollars, the change of USD/TRY on the US holdings and the costs. Each live week of the strategy is also placed among its weeks in the historical validation (rank from 0 to 100).

**Did the trades help?** The Live view also compares every announced decision with the same portfolio without the trades of that decision, from its order day until the next order day, after costs (`trade_effects` in `live.json`). Only this one decision is changed: the decisions before it stay as announced. The first decision is left out, because it was the first purchase. A decision enters the table when its order day is in the data, and its last row moves every day until the next orders. A few decisions are too few to judge.

With the change to Mondays one period is longer than a week: the decision of December 11 runs from its orders on December 14 to the orders of December 23.

A few weeks are far too short to judge the algorithm. The live results show how the decisions worked out, not whether the algorithm has a reliable advantage.

## 5. Reproducing a weekly allocation

The prices of every decision are kept in `archive/data/<decision day>/`, one CSV per instrument with the columns `date` and `adj_close` (the same format as `data/clean`). For the three decisions taken from the git history the prices come from the files of the site at the commit that published them (`public/data/<SYMBOL>.json`, prices with 6 decimals); the exchange rate is taken from a later download, because it is only used to report the rate, not to decide.

**With the current code** (version 1.0 decisions are computed with the same ALLOCATE code):

```bash
cd scripts
python reproduce.py 2026-11-20
```

The script uses the archived prices instead of `data/clean`, writes its results to a temporary folder, prints the announced and the computed weight of every fund and ends with `RESULT: the same as announced`.

**With the exact code of that week** (version 1.0, git tag `v1.0`):

```bash
git worktree add ../etf-v1.0 v1.0                              # the code of that week in its own folder
mkdir -p ../etf-v1.0/data/clean
cp archive/data/2026-11-20/*.csv ../etf-v1.0/data/clean/       # the prices of that week
cd ../etf-v1.0/scripts && python portfolio.py                  # writes public/data/portfolio.json there
```

The weights in `../etf-v1.0/public/data/portfolio.json` (`holdings`) are the announced weights of `archive/announcements/2026-11-20.json`. They can differ by 0.01 points where several funds have exactly the same weight, because version 1.0 did not fix the order in which the last hundredth of a percent was given to equal weights (see the change log). For the same reason `reproduce.py` counts a difference of 0.01 points as rounding, with the current code too; a larger difference is reported.

**Reproducing a historical benchmark comparison:** `python run_all.py` downloads the data and runs everything; `cd scripts && python validation.py` runs only the comparison with the data already downloaded (results in `public/data/validation.json`).

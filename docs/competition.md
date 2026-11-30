# Live competition

This file describes Phase 5: how the weekly decisions are announced and archived, which algorithm versions were used, what was changed and why, how the live results are computed, and how a weekly allocation can be reproduced.

| What | Where |
|---|---|
| Weekly announcements, as first published | [`archive/announcements/`](../archive/announcements/README.md) |
| Prices each decision was made with | `archive/data/<decision day>/` |
| The weekly decision (BUY, SELL or HOLD for every fund) | [`scripts/decide.py`](../scripts/decide.py) → `public/data/decision.json` |
| Archiving the announcements | [`scripts/announce.py`](../scripts/announce.py) |
| Live results against the benchmarks | [`scripts/live.py`](../scripts/live.py) → `public/data/live.json`, and the **Live** view of the site |
| Computing an announced decision again | [`scripts/reproduce.py`](../scripts/reproduce.py) |

## 1. How the weekly decisions are announced

The competition started in week 7 of the project, on Monday, November 16, 2026. Its first decision was made on Friday, November 13.

- Every Friday's decision is computed by the daily update of the repository (GitHub Actions, 01:30 UTC) on the following Saturday morning and published on the site, https://etf-database.vercel.app. The instructor received the link to the site.
- On the same run the decision is archived in `archive/announcements/<decision day>.json` and `.md`. A file that exists is never written again, so a later run, later data or later code cannot change an earlier announcement. The git history shows when each file was committed.
- The decisions of November 13, 20 and 27 were published on the site before this archive existed. They were taken from the git history (`python scripts/announce.py --backfill`): for each decision day the first commit that published it, with the time of that commit. The git history also shows that none of them changed after it was first published.

Each announcement has the fields asked for in the project description:

| Field | In the announcement |
|---|---|
| Developer | `developer` |
| Submission timestamp | `submitted_at`: when the decision was first published on the site (UTC), and `commit` |
| Latest available data | `data_until`: the last day with a price in each market |
| Algorithm version | `algorithm_version` (and `settings`) |
| Intended effective window | `effective_window`: orders on the first weekday after the decision, held until the orders of the next decision |
| Complete allocation | `allocation`: every holding with its market, currency and weight; from version 1.1 also its current weight, target and action |
| Market totals, cash by currency | `market_totals`, `cash` (TRY and USD) |
| Explanation of signals and changes | `explanation`: the funds in an uptrend, and every change against the decision before |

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
| **1.1 (price only, hold band)** | from December 4, 2026 | the commit of November 30, 2026 that adds the last step of the hold rule, and later | The same target weights. A fund whose target is closer than 2 percentage points to its current weight is held instead of traded (section 3). |

The settings of version 1.0 are in `scripts/config.py` at the tag `v1.0`: 50/200-day moving averages, volatility of 63 days with a floor of 10%, at most 20% per fund, at least 20% per market, 0.1% commission. Version 1.1 adds `HOLD_BAND = 0.02` and `HOLD_BAND_FROM = "2026-12-04"`; nothing else in the decision changed.

The archived starting algorithm is run on the same new prices next to the announced decisions (`scripts/live.py`), so the effect of the change can be followed every week.

## 3. Change log

| Date of the change | First decision | Change | Why | Data used |
|---|---|---|---|---|
| November 30, 2026 | December 4, 2026 | **Hold rule (version 1.1).** For every fund the current weight (last week's holdings, moved by the prices, valued with the prices known on the decision day) is compared with the target. If they differ by less than 2 percentage points, the fund is held. A fund is still always traded when its trend ends (target 0), when it is new, when it is above the limit per fund, or when holding would leave its market below the minimum. If holding would leave more than 2 points of cash beyond the target cash (for example after the sale of a fund whose trend ended), every fund below its target is bought to its target, so the money of the sales is invested. | Feedback in class: a decision to buy, hold or sell should follow a reason. Version 1.0 traded every small difference every week: for example on November 27 it made ten trades, the largest 1.9 points. A trade costs 0.1% (0.3% for a US ETF with the exchange cost), and a small difference to the target is not worth that. | Prices until November 27, 2026. The same historical validation as Phase 3, with the hold band 0, 1, 2, 3 and 5 points (table below). |
| November 30, 2026 | (reporting only) | Equal weights are rounded in a fixed order (`portfolio.round_to_total`). Before, the last hundredth of a percent could go to a different one of several funds with exactly the same weight from one run to the next. | So that a decision computed again gives exactly the same numbers. | — |
| November 30, 2026 | (reporting only) | Weekly announcements and their prices are archived; live results are computed (`announce.py`, `live.py`); the site shows the trades of each decision and a Live view; `worksheet.py` writes an Excel workbook to check a decision by hand. | Phase 5 asks for intact weekly announcements, a change log and live results; the instructor asked to be able to check a decision without the code. | — |

**Evidence for the hold band** (whole period September 19, 2022 to November 27, 2026, 10,000 lira, same rules and costs; `public/data/validation.json`, sensitivity table):

| Hold band | Total return | Volatility | Max drawdown | Turnover / year | Costs paid | Cash on average | Türkiye on average |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 points (version 1.0) | 372.73% | 8.98% | −6.22% | 2.92 | ₺675.62 | 0.33% | 60.27% |
| 1 point | 381.73% | 9.07% | −6.18% | 1.80 | ₺424.03 | 0.20% | 60.85% |
| **2 points (version 1.1)** | **383.76%** | **9.14%** | **−6.14%** | **1.45** | **₺345.85** | **0.24%** | **62.06%** |
| 3 points | 386.45% | 9.19% | −7.28% | 1.33 | ₺325.58 | 0.40% | 64.01% |
| 5 points | 406.00% | 9.46% | −8.28% | 1.22 | ₺306.55 | 0.51% | 66.16% |

How the band was chosen: the costs and the turnover fall steadily as the band grows; that is the reason for the rule. A wider band also lets the portfolio drift further from its targets: with 3 and 5 points the Turkish funds that rose kept a larger share (64% and 66% on average) and the maximum drawdown grew (−7.28% and −8.28%). Their higher returns come from this drift, which the algorithm did not choose, so they were not used to decide. 2 points is the widest band that halves the costs without a larger drawdown. In the rolling validation (same test windows as in Phase 3) the fixed setting returned 173.81% with the hold band and 168.20% without it.

A first version of the rule (tested on the same day, not used for any decision) did not have the last step: the money of a sale stayed in cash when the other funds were held. On November 20 it would have kept about 10% of the portfolio in cash without interest. The step that invests this money was added before the rule was used.

## 4. Live results

`scripts/live.py` simulates the announced decisions with the same function, prices, costs and settlement rules as the historical validation (`scripts/simulate.py`), from the first orders of the competition (November 16, 2026). A fund that was announced as HOLD is not traded. Next to it run, with the same capital on the same day:

- the archived starting algorithm (version 1.0) on the same prices,
- equal weights rebalanced weekly, and equal weights bought once and held.

`public/data/live.json` and the Live view of the site report the weekly and cumulative returns, the value, the maximum drawdown, the turnover and the costs, and split the gain into the Turkish funds, the US ETFs in dollars, the change of USD/TRY on the US holdings and the costs. Each live week of the strategy is also placed among its weeks in the historical validation (rank from 0 to 100).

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

The weights in `../etf-v1.0/public/data/portfolio.json` (`holdings`) are the announced weights of `archive/announcements/2026-11-20.json`. They can differ by 0.01 points where several funds have exactly the same weight, because version 1.0 did not fix the order in which the last hundredth of a percent was given to equal weights (see the change log).

**Reproducing a historical benchmark comparison:** `python run_all.py` downloads the data and runs everything; `cd scripts && python validation.py` runs only the comparison with the data already downloaded (results in `public/data/validation.json`).

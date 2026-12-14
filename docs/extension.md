# Extension with interest rates (Phase 4)

This file describes Phase 4: the algorithm was extended with one information source other than prices, the policy interest rates of two central banks, and compared with the price-only version.

**Result: tested, not adopted.** The extension earned about 1 percentage point more per year, but with 43% more volatility, a deeper drawdown and more than twice the trading. The price-only version 1.2 stays in the competition.

| What | Where |
|---|---|
| Code (started by hand, not part of `run_all.py`) | [`scripts/extension.py`](../scripts/extension.py) |
| Interest rates (day, rate and status, as downloaded) and the download time | [`archive/extension/`](../archive/extension/) |
| Prices (until December 11, 2026) | [`archive/data/2026-12-11/`](../archive/data/2026-12-11/) |
| All results as data | `public/data/extension.json` |

## 1. The idea

Trend + Calm asks: "is this fund rising?", in the fund's own currency. When lira interest is 40–50% a year, almost every lira fund is rising, also a fund that earns less than a bank deposit. The research behind our trend step measures returns **above the risk-free interest rate** (Moskowitz, Ooi and Pedersen, 2012). So the extension asks: "is this fund rising **faster than cash in its own currency**?"

## 2. The rules

The rules were fixed before the first result and were not tuned.

1. **Cash index.** For each currency an index starts at 1 and grows every calendar day by rate / 365, with the rate of the day before.
2. **Trend.** The price of a fund is divided by the cash index of its currency (lira for Turkish funds, dollar for US ETFs). The fund is eligible if the 50-day average of this ratio is above its 200-day average.
3. **DLY is always eligible.** It is the lira money market fund, so it is itself the cash of this comparison.
4. **Nothing else changes.** The volatility, the weights and the limits use the normal prices. The schedule, the costs and the 2-point rule are those of version 1.2.

This is **Trend + Calm + Rates (E1)**. A second version, **E2**, uses the rate only for the lira funds.

## 3. The data

| | |
|---|---|
| Source | Bank for International Settlements (BIS), central bank policy rates, series `D.TR` and `D.US` of `WS_CBPOL`, no key needed: https://data.bis.org/topics/CBPOL |
| Türkiye | one-week repo rate of the central bank (CBRT) |
| United States | middle of the target range of the Federal Reserve (Fed) |
| Period | daily, from September 1, 2021. The file for Türkiye ends on December 4, 2026, the file for the US on December 10, 2026 |
| Downloaded | once, on December 14, 2026 at 22:17 UTC (`archive/extension/source.json`) |
| Missing values | the file for Türkiye has no value on weekends and holidays: the last known rate is kept |

- **When was it available?** A central bank announces its decision on one day, and the file has the new rate from the next day. For example, the CBRT announced 36% on October 22, 2026, and the file has it from October 23. So a decision of day D never uses a rate that was not public on day D.
- **Publication delay.** The banks publish a decision at once, but the BIS file is some days late. A live decision would carry the last known rate forward. Section 4 shows that this does not matter: with every rate known 14 days later, the result is almost the same.
- **Revisions.** A policy rate is a decision, not an estimate, so it is normally not revised.
- **Check.** The last five changes of each rate are below. They are the same on the pages of the [CBRT](https://www.tcmb.gov.tr/wps/wcm/connect/EN/TCMB+EN/Main+Menu/Core+Functions/Monetary+Policy/Central+Bank+Interest+Rates/1+Week+Repo) and of the [Fed](https://www.federalreserve.gov/monetarypolicy/openmarket.htm) (the Fed gives the range, for example 4.00–4.25% for 4.125%).

| Türkiye, from | Rate | United States, from | Rate |
|---|---:|---|---:|
| September 12, 2025 | 43% → 40.5% | September 18, 2025 | 4.375% → 4.125% |
| October 24, 2025 | 40.5% → 39.5% | October 30, 2025 | 4.125% → 3.875% |
| December 12, 2025 | 39.5% → 38% | December 11, 2025 | 3.875% → 3.625% |
| January 23, 2026 | 38% → 37% | September 17, 2026 | 3.625% → 3.875% |
| October 23, 2026 | 37% → 36% | December 10, 2026 | 3.875% → 4.125% |

## 4. Comparison with the price-only version

All portfolios use the test windows of the rolling validation ([`validation.md`](validation.md), section 4) with the same start, capital, costs and execution rules. The first decision is on October 2, 2023, the first orders are on October 4, 2023, and the last prices are from December 11, 2026.

| All test windows together | Total return | Per year | Per year minus lira cash | Volatility | Max drawdown | Sharpe (risk-free rate 0) | Turnover / year | Costs (lira) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Price-only 1.2** | **177.91%** | **37.81%** | **−15.21** | **8.20%** | **−6.04%** | **3.96** | **1.47** | **176.10** |
| Trend + Calm + Rates (E1) | 184.81% | 38.88% | −14.14 | 11.73% | −8.33% | 2.87 | 3.36 | 468.03 |
| E2, rates for the lira funds only | 185.36% | 38.96% | −14.06 | 11.49% | −8.50% | 2.93 | 2.93 | 403.74 |
| Equal weights, weekly | 181.17% | 38.32% | −14.70 | 11.15% | −10.34% | 2.97 | 1.10 | 138.64 |
| Equal weights, buy and hold | 179.77% | 38.10% | −14.92 | 13.93% | −16.46% | 2.39 | 0.16 | 19.95 |
| DLY alone | 277.52% | 51.72% | −1.30 | 1.77% | −0.02% | – | 0.15 | 9.99 |
| Lira cash at the policy rate | 287.98% | 53.02% | 0.00 | 1.57% | 0.00% | – | 0.00 | 0.00 |

- **DLY alone** and **lira cash at the policy rate** are reference lines, not portfolios that we could hold: they ignore the limit of 20% per fund and the minimum of 20% in the US. Lira cash is made only of market information. It has no costs and cannot be bought directly. Its small volatility comes from the calendar: after a weekend the interest of several days arrives at once.
- We do not use the Sharpe ratio above lira cash as an argument. Every portfolio is below cash here, and with a negative number more risk looks better. The table shows the yearly return minus lira cash, in percentage points, instead.

**Return in each test window** (the last window is shorter):

| From | To | Price-only 1.2 | E1 | E2 | Equal, weekly | Buy and hold | DLY | Lira cash |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2023-10-02 | 2024-04-01 | 30.98% | 31.04% | 31.41% | 32.35% | 32.40% | 21.60% | 22.12% |
| 2024-04-01 | 2024-09-30 | 17.19% | 15.96% | 16.32% | 18.28% | 17.96% | 27.62% | 28.29% |
| 2024-09-30 | 2025-03-31 | 11.13% | 9.49% | 10.31% | 11.32% | 11.54% | 25.04% | 26.69% |
| 2025-03-31 | 2025-09-29 | 22.45% | 26.27% | 27.34% | 26.77% | 28.12% | 24.80% | 24.72% |
| 2025-09-29 | 2026-03-30 | 13.93% | 16.17% | 15.86% | 16.64% | 18.61% | 20.44% | 21.08% |
| 2026-03-30 | 2026-09-28 | 18.39% | 20.88% | 19.07% | 15.54% | 13.26% | 20.93% | 20.25% |
| 2026-09-28 | 2026-12-11 | −1.34% | −3.46% | −3.66% | −5.56% | −6.70% | 7.03% | 7.64% |

E1 was better than price-only in 4 of 7 windows, once by only 0.06 points. E2 was also better in 4 of 7.

**Robustness** (the same test windows):

| | Total return | Per year | Volatility | Max drawdown | Sharpe | Turnover / year |
|---|---:|---:|---:|---:|---:|---:|
| Price-only 1.2, SMA 20/100 | 172.88% | 37.03% | 7.80% | −6.66% | 4.08 | 3.62 |
| E1, SMA 20/100 | 188.40% | 39.43% | 10.67% | −7.55% | 3.17 | 8.02 |
| Price-only 1.2, SMA 50/150 | 177.00% | 37.67% | 7.96% | −6.14% | 4.07 | 1.99 |
| E1, SMA 50/150 | 192.47% | 40.04% | 11.71% | −8.45% | 2.94 | 4.34 |
| E1, DLY not always eligible | 164.40% | 35.68% | 12.64% | −8.40% | 2.48 | 4.42 |
| E1, every rate known 14 days later | 183.24% | 38.64% | 11.78% | −8.33% | 2.84 | 3.42 |

With the other trend windows the picture is the same: more return, but a lower Sharpe ratio, a deeper drawdown and more than twice the trading. Without the exception for DLY the extension earned less than price-only.

**Why?** The rate removes the calm lira funds, which rise, but more slowly than cash. The lira bond fund TI6 was eligible in 100% of the test weeks with price-only, and in 11% with E1; the Eurobond fund AKE went from 100% to 19%, and the dollar Treasury bill fund FUS from 100% to 13%. Their money goes to other funds, above all to US stocks: SPY, QQQ and DIA together had 17% of the target weights before and 28% with E1. So E1 takes more stock risk. Equal weights, with about the same risk, earned about the same without any signal.

## 5. Decision

**Rule:** the extension replaces the price-only version only if, in the test windows and after costs, it earns more **and** its Sharpe ratio is not lower.

| Condition | Price-only 1.2 | E1 | Passed? |
|---|---:|---:|---|
| Higher total return | 177.91% | 184.81% | yes |
| Sharpe ratio not lower | 3.96 | 2.87 | **no** |

The extension is not worth its complexity. It needs a second data source and trades more than twice as much, and its small extra return comes with more stock risk. **Price-only 1.2 stays in the competition, and this is reported as an unsuccessful extension.**

## 6. Limits

- **This is a historical comparison, not an untouched test.** The rules of E1 and E2 were fixed before the first result, but the decision rule was written after a first prototype was seen.
- **We did not search for another variant that wins.** Seven windows are too few, and a search would only find luck.
- **The policy rate is not always what lira cash really earned.** From December 2022 to December 2023 DLY returned 31%, the policy rate index only 19%.
- **The most useful result is not E1, it is the last line of the first table.** In this period no portfolio of these funds, ours or the benchmarks, came near lira cash: all were 14 to 15 points per year behind. Our limits (at most 20% per fund, at least 20% in the US) do not allow us to simply hold cash. A result in lira also hides the fall of the lira.

## 7. How to repeat it

```bash
python scripts/extension.py
```

It uses the archived prices and rates, so the numbers are always the same, and it downloads nothing while the rate files are there. It is not part of the daily update: a problem at the BIS must never stop an announcement. The script stops with an error if one of these checks fails:

- **Zero rates:** with both rates set to 0 and without the exception for DLY, the extension gives exactly the price-only weights.
- **No future data:** when all prices and rates end on June 30, 2025, the cash indexes and all E1 weights until that day are exactly the same as in the full run.
- **Portfolio rules:** every weekly decision follows the rules of Phase 2.

The price-only row and both benchmarks are the same numbers as in the rolling validation of `validation.py` with the same prices.

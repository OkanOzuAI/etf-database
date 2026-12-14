"""Phase 4 - The extension with information other than prices: the interest rates of the central banks.

Trend + Calm asks "is this fund rising?". The extension asks "is this fund rising faster than
cash in its own currency?". Only the trend step changes: the price of a fund is divided by a
cash index that grows with the policy interest rate, and the two moving averages are computed
from this ratio. The other steps, the schedule, the limits and the costs are those of version 1.2.

Usage:  python scripts/extension.py

It is started by hand and is not part of run_all.py, so a problem with the interest rates can
never stop an announcement. The rates were downloaded once (archive/extension/) and the prices are
the archived ones of PRICES_OF, so everybody gets the same numbers. The result is written to
public/data/extension.json. The description and the decision are in docs/extension.md.
"""
import io
import json

import pandas as pd

import backtest
import config
import fetch_data
import portfolio
import simulate
import validation

PRICES_OF = "2026-12-11"  # the archived prices used here: archive/data/<this day>/
RATES_DIR = config.ROOT / "archive" / "extension"

# Policy interest rates from the Bank for International Settlements (BIS), no key needed
BIS_URL = "https://stats.bis.org/api/v1/data/WS_CBPOL/D.{country}/all?startPeriod=2021-09-01&format=csv"
COUNTRIES = {"TRY": "TR", "USD": "US"}  # currency -> country code at the BIS

CASH_FUND = "DLY"  # the lira money market fund is itself cash, so it is always eligible

PRICE_ONLY = "Price-only 1.2"
E1 = "Trend + Calm + Rates (E1)"
E2 = "E2, rates for the lira funds only"
DLY_ALONE = "DLY alone"
LIRA_CASH = "Lira cash at the policy rate"
REFERENCES = [DLY_ALONE, LIRA_CASH]  # cash, not portfolios: a Sharpe ratio says nothing about them


def download_rates():
    """Downloads the two rate files once and writes down when. Existing files are never replaced."""
    if (RATES_DIR / "source.json").exists():
        return
    RATES_DIR.mkdir(parents=True, exist_ok=True)
    source = {"downloaded_at": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"), "files": {}}
    for country in COUNTRIES.values():
        url = BIS_URL.format(country=country)
        table = pd.read_csv(io.StringIO(fetch_data.request_with_retry(url).text))
        # The other columns repeat the same description on every row
        table[["TIME_PERIOD", "OBS_VALUE", "OBS_STATUS"]].to_csv(RATES_DIR / f"{country}.csv", index=False)
        source["files"][f"{country}.csv"] = url
    backtest.write_json(RATES_DIR / "source.json", source, indent=2)


def load_rates(last_day=None):
    """Reads the policy rate (% per year) of every currency. A day without a value keeps the last known rate."""
    rates = {}
    for currency, country in COUNTRIES.items():
        table = pd.read_csv(RATES_DIR / f"{country}.csv", index_col="TIME_PERIOD", parse_dates=True)
        rates[currency] = table["OBS_VALUE"].ffill().loc[:last_day]
    return rates


def cash_index(rate, last_day, days_late=0):
    """Value of 1 unit of cash that earns the policy rate: it grows every calendar day by rate / 365.

    The growth of a day uses the rate of the day before. After the last day of the file the last
    known rate is carried forward.
    days_late: use every rate this many days later, as if it had been published late. The first
    days of the file (September 2021, before the first decision) then use the first rate.
    """
    days = pd.date_range(rate.index[0], last_day)
    known = rate.reindex(days).ffill().shift(days_late).bfill()
    return (1 + known.shift(1, fill_value=0) / 100 / 365).cumprod()


def extension_signals(prices, rates, currencies=("TRY", "USD"), always=(CASH_FUND,), days_late=0):
    """The signals of the extension: the trend above cash, and the volatility of the normal prices.

    currencies: the funds in these currencies are compared with cash, the others keep the normal trend.
    always:     funds that are always eligible.
    """
    last_day = max(price.index[-1] for price in prices.values())
    cash = {currency: cash_index(rates[currency], last_day, days_late) for currency in currencies}
    above_cash = {}
    for symbol, price in prices.items():
        currency = config.SYMBOLS[symbol]["currency"]
        if currency in currencies:
            price = price.loc[cash[currency].index[0]:]  # no rate before the first day of the file
            price = price / cash[currency].reindex(price.index)
        above_cash[symbol] = price
    trend, _, _ = portfolio.compute_signals(above_cash)
    trend[list(always)] = True
    _, volatility, first_day = portfolio.compute_signals(prices)
    return trend, volatility, first_day


def extension_weights(prices, rates, settings=None, **options):
    """Weekly target weights of the extension. options: see extension_signals."""
    with validation.use_settings(settings or {}):
        weights = portfolio.weekly_weights(*extension_signals(prices, rates, **options), weekday="W-MON")
        portfolio.check_rules(weights)
    return weights


def lira_cash(rate, like):
    """Reference line: the starting capital in lira at the policy rate, on the days of the portfolio `like`.

    It has no costs and cannot be bought. It has the form of a simulated portfolio without
    funds, so simulate.metrics can be used for it too.
    """
    days = like["value"].index
    index = cash_index(rate, days[-1]).loc[days]
    return {
        "value": config.INITIAL_CAPITAL * index / index.iloc[0],
        "held": like["held"] * 0,
        "usdtry": like["usdtry"],
        "costs": 0.0,
        "traded": 0.0,
    }


def last_changes(rate, count=5):
    """The last changes of a policy rate: the first day of the new rate, the old and the new rate."""
    changes = rate[rate.diff().fillna(0) != 0].tail(count)
    return [
        {"from": day.strftime("%Y-%m-%d"), "old": float(rate.shift(1)[day]), "new": float(new)}
        for day, new in changes.items()
    ]


def check_zero_rates(prices, rates, price_only):
    """With interest rates of 0 and no exception for DLY the extension must be the price-only algorithm."""
    zero = {currency: rate * 0 for currency, rate in rates.items()}
    assert extension_weights(prices, zero, always=()).equals(price_only), "zero rates do not give the price-only weights"


def check_no_future_data(rates, weights, cut="2025-06-30"):
    """The cash indexes and the weights until `cut` must be the same when all prices and rates after that day are left out.

    The indexes are compared too, because a small error in them does not always change a weight.
    """
    short_rates = load_rates(last_day=cut)
    for currency, rate in rates.items():
        full = cash_index(rate, rate.index[-1]).loc[:cut]
        assert cash_index(short_rates[currency], cut).equals(full), f"the {currency} cash index before {cut} depends on later rates"
    short = extension_weights(portfolio.load_prices(last_day=cut), short_rates)
    assert short.equals(weights.loc[:cut]), f"the weights before {cut} depend on later prices or rates"


def main():
    """Compares the extension with version 1.2 in the test windows of validation.py and writes extension.json."""
    download_rates()
    config.CLEAN_DIR = config.ROOT / "archive" / "data" / PRICES_OF  # read the archived prices
    prices = portfolio.load_prices()
    data = simulate.prepare()
    rates = load_rates()

    price_only = validation.strategy_weights(prices, {})
    weights = {
        PRICE_ONLY: price_only,
        E1: extension_weights(prices, rates),
        E2: extension_weights(prices, rates, currencies=("TRY",)),
    }
    check_zero_rates(prices, rates, price_only)
    check_no_future_data(rates, weights[E1])

    # ---- The test windows of validation.py: the first TRAIN_WEEKS weeks are left out, then TEST_WEEKS each ----
    starts = price_only.index[validation.TRAIN_WEEKS::validation.TEST_WEEKS]

    def run(targets):
        """Simulates from the first test week on, with the rules and costs of version 1.2."""
        return simulate.simulate(targets.loc[starts[0]:], data, band=config.HOLD_BAND)

    results = {name: run(targets) for name, targets in weights.items()}
    benchmarks = validation.compare(price_only, data, starts[0])
    for name in ["Equal weights, weekly", "Equal weights, buy and hold"]:
        results[name] = benchmarks[name]
    # DLY alone: bought once, with the same cost. It breaks the limits of the project, so it is only a reference.
    only_dly = validation.equal_weights(starts[:1]) * 0
    only_dly[CASH_FUND] = 1.0
    results[DLY_ALONE] = simulate.simulate(only_dly, data)
    results[LIRA_CASH] = lira_cash(rates["TRY"], results[PRICE_ONLY])

    metrics = {name: simulate.metrics(result) for name, result in results.items()}
    for name in REFERENCES:
        metrics[name]["sharpe"] = None
    cash_return = metrics[LIRA_CASH]["cagr_pct"]

    def with_cash(item):
        """Adds the yearly return minus lira cash, in percentage points."""
        return {**item, "minus_lira_cash": round(item["cagr_pct"] - cash_return, 2)}

    # ---- Return of every portfolio in every test window ----
    last_day = results[PRICE_ONLY]["value"].index[-1]
    windows = []
    for start, end in zip(starts, list(starts[1:]) + [last_day]):
        returns = {name: round(validation.window_return(result["value"], start, end) * 100, 2) for name, result in results.items()}
        windows.append({"start": start.strftime("%Y-%m-%d"), "end": end.strftime("%Y-%m-%d"), "returns_pct": returns})

    # ---- Robustness: other trend windows, DLY without the exception, the rates known later ----
    robustness = {}
    for short, long in [(20, 100), (50, 150)]:
        settings = {"SMA_SHORT": short, "SMA_LONG": long}
        robustness[f"{PRICE_ONLY}, SMA {short}/{long}"] = run(validation.strategy_weights(prices, settings))
        robustness[f"E1, SMA {short}/{long}"] = run(extension_weights(prices, rates, settings))
    robustness["E1, DLY not always eligible"] = run(extension_weights(prices, rates, always=()))
    robustness["E1, every rate known 14 days later"] = run(extension_weights(prices, rates, days_late=14))

    # ---- Why: how often a fund is eligible, and its average target weight, in the test windows ----
    weeks = price_only.loc[starts[0]:].index
    trends = {PRICE_ONLY: portfolio.compute_signals(prices)[0], E1: extension_signals(prices, rates)[0]}
    funds = {
        symbol: {
            name: {
                "eligible_weeks_pct": round(float(trend.loc[weeks, symbol].mean() * 100), 1),
                "average_weight_pct": round(float(weights[name].loc[weeks, symbol].mean() * 100), 1),
            }
            for name, trend in trends.items()
        }
        for symbol in config.SYMBOLS
    }

    # ---- Decision rule: the extension must earn more AND its Sharpe ratio must not be lower ----
    earns_more = metrics[E1]["total_return_pct"] > metrics[PRICE_ONLY]["total_return_pct"]
    sharpe_not_lower = metrics[E1]["sharpe"] >= metrics[PRICE_ONLY]["sharpe"]

    source = json.loads((RATES_DIR / "source.json").read_text())
    backtest.write_json(
        config.OUTPUT_DIR / "extension.json",
        {
            "created_at": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ"),
            "compared_with": portfolio.VERSION,
            "prices_until": PRICES_OF,
            "rates": {
                "downloaded_at": source["downloaded_at"],
                **{
                    currency: {"until": rate.index[-1].strftime("%Y-%m-%d"), "last_changes": last_changes(rate)}
                    for currency, rate in rates.items()
                },
            },
            "portfolios": {name: with_cash(item) for name, item in metrics.items()},
            "windows": windows,
            "robustness": {name: with_cash(simulate.metrics(result)) for name, result in robustness.items()},
            "funds": funds,
            "decision": {"earns_more": earns_more, "sharpe_not_lower": sharpe_not_lower, "adopted": earns_more and sharpe_not_lower},
        },
    )

    for currency, rate in rates.items():
        changes = ", ".join(f"{item['from']}: {item['old']:g} -> {item['new']:g}" for item in last_changes(rate))
        print(f"  {currency} rate until {rate.index[-1].date()}, last changes {changes}")
    for name, item in list(metrics.items()) + [(name, simulate.metrics(result)) for name, result in robustness.items()]:
        print(
            f"  {name:36s} return {item['total_return_pct']:7.2f}%  per year {item['cagr_pct']:6.2f}%  volatility {item['volatility_pct']:5.2f}%"
            f"  max drawdown {item['max_drawdown_pct']:6.2f}%  Sharpe {item['sharpe']}  turnover {item['turnover_per_year']:5.2f}  costs {item['costs']:7.2f}"
        )
    print(f"  decision: earns more: {earns_more}, Sharpe ratio not lower: {sharpe_not_lower}")


if __name__ == "__main__":
    main()

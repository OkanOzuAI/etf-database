"""Writes an Excel workbook that lets a reader check one weekly decision by hand, without Python.

Usage:  python worksheet.py 2026-11-20     ->  docs/worksheets/decision_2026-11-20.xlsx

The workbook holds the prices the decision was made with (archive/data/<decision day>/) and
Excel formulas for every step of the algorithm: moving averages, trend, volatility, score,
weight, the limit per fund, the market totals and, on the sheet "Hold rule", the BUY / SELL /
HOLD rule of version 1.1. Only the prices, the settings and the announced weights are typed in;
everything else is a formula, so a reader can change a setting and see what happens.
"""
import json
import sys

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import config

FONT = "Arial"
INPUT = Font(name=FONT, color="0000FF")  # typed-in values (prices, settings, announced weights)
BOLD = Font(name=FONT, bold=True)
PLAIN = Font(name=FONT)
HEADER_FILL = PatternFill("solid", fgColor="E8EEF7")
KEY_FILL = PatternFill("solid", fgColor="FFF2CC")  # settings a reader may change


def write(sheet, cell, value, font=PLAIN, number_format=None, fill=None):
    """Writes one cell with its font, number format and fill."""
    sheet[cell] = value
    sheet[cell].font = font
    if number_format:
        sheet[cell].number_format = number_format
    if fill:
        sheet[cell].fill = fill


def header(sheet, row, titles):
    """Writes a header row."""
    for column, title in enumerate(titles, 1):
        cell = sheet.cell(row=row, column=column, value=title)
        cell.font = BOLD
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="top")


def load(decision_day):
    """The archived prices (last SMA_LONG prices up to the decision day), the announcement and the one before."""
    folder = config.ROOT / "archive" / "data" / decision_day
    prices = {}
    for symbol in config.SYMBOLS:
        price = pd.read_csv(folder / f"{symbol}.csv", index_col="date", parse_dates=True)["adj_close"]
        prices[symbol] = price.loc[:decision_day].iloc[-config.SMA_LONG:]
    announcements = sorted((config.ROOT / "archive" / "announcements").glob("*.json"))
    days = [path.stem for path in announcements]
    announced = json.loads(announcements[days.index(decision_day)].read_text())
    previous = json.loads(announcements[days.index(decision_day) - 1].read_text()) if days.index(decision_day) > 0 else None
    return prices, announced, previous


def main(decision_day):
    prices, announced, previous = load(decision_day)
    symbols = list(config.SYMBOLS)
    n = len(symbols)
    workbook = Workbook()

    # ---------------- Read me ----------------
    readme = workbook.active
    readme.title = "Read me"
    lines = [
        (f"Checking the weekly decision of {decision_day} by hand", BOLD),
        ("", PLAIN),
        ("This workbook repeats every step of the algorithm with Excel formulas. No Python is needed.", PLAIN),
        ("Blue numbers are typed in: the archived prices, the settings and the announced weights. Everything else is a formula.", PLAIN),
        ("Yellow cells are settings: change one and the whole decision is computed again. The window lengths are fixed in this workbook (the ranges of the formulas).", PLAIN),
        ("", PLAIN),
        ("Sheets", BOLD),
        (f"Settings: the settings of the algorithm (scripts/config.py).", PLAIN),
        (f"Prices: the last {config.SMA_LONG} adjusted closing prices of every fund up to {decision_day}, as archived with the decision (archive/data/{decision_day}/).", PLAIN),
        (f"Returns: the last {config.VOL_WINDOW} daily returns of every fund.", PLAIN),
        ("Decision: moving averages, trend, volatility, score, weight, limit per fund, market totals, and the announced weights for comparison.", PLAIN),
        ("Hold rule: the BUY / SELL / HOLD rule of version 1.1 for the same week (current weight against target).", PLAIN),
        ("", PLAIN),
        ("Steps (docs/portfolio_rules.md, section 3)", BOLD),
        ("1. Trend: a fund is in an uptrend if the average of its last 50 prices is above the average of its last 200 prices.", PLAIN),
        ("2. Volatility: standard deviation of the last 63 daily returns x square root of 252.", PLAIN),
        ("3. Score: 1 / max(volatility, 10%) for a fund in an uptrend, 0 for the others.", PLAIN),
        ("4. Weight: score / sum of all scores.", PLAIN),
        ("5. No fund above 20%: the part above 20% goes to the funds below 20%, in proportion to their weights.", PLAIN),
        ("6. Each market at least 20%: the sheet checks this; if a market were below, its calmest fund would be raised.", PLAIN),
        ("", PLAIN),
        ("Note: the announced weights are rounded to 0.01 so that they add up to exactly 100%. A difference of 0.01 is this rounding.", PLAIN),
        ("Note: the dates of the Turkish funds are TEFAS publication dates; a price dated D comes from the market of the business day before.", PLAIN),
    ]
    for row, (text, font) in enumerate(lines, 1):
        write(readme, f"A{row}", text, font)
    readme.column_dimensions["A"].width = 120

    # ---------------- Settings ----------------
    settings = workbook.create_sheet("Settings")
    header(settings, 1, ["Setting", "Value", "Where"])
    values = [
        ("Short moving average (days)", config.SMA_SHORT, "SMA_SHORT", "0"),
        ("Long moving average (days)", config.SMA_LONG, "SMA_LONG", "0"),
        ("Volatility window (daily returns)", config.VOL_WINDOW, "VOL_WINDOW", "0"),
        ("Trading days per year", config.TRADING_DAYS, "TRADING_DAYS", "0"),
        ("Volatility floor", config.VOL_FLOOR, "VOL_FLOOR", "0%"),
        ("Limit per fund", config.MAX_WEIGHT, "MAX_WEIGHT", "0%"),
        ("Minimum per market", config.MIN_MARKET_WEIGHT, "MIN_MARKET_WEIGHT", "0%"),
        ("Hold band (version 1.1)", config.HOLD_BAND, "HOLD_BAND", "0.0%"),
    ]
    for row, (name, value, where, fmt) in enumerate(values, 2):
        fixed = row <= 4  # the window lengths are the ranges of the formulas, so changing them here has no effect
        write(settings, f"A{row}", name + (" (fixed in this workbook)" if fixed else ""))
        write(settings, f"B{row}", value, INPUT, fmt, None if fixed else KEY_FILL)
        write(settings, f"C{row}", f"scripts/config.py: {where}")
    _, _, _, days, floor, cap, minimum, band = (f"Settings!$B${row}" for row in range(2, 10))
    for column, width in zip("ABC", [36, 12, 36]):
        settings.column_dimensions[column].width = width

    # ---------------- Prices: two columns per fund (date, price), oldest first ----------------
    sheet = workbook.create_sheet("Prices")
    first = 2  # first row of prices
    last = first + config.SMA_LONG - 1
    for k, symbol in enumerate(symbols):
        date_col = get_column_letter(2 * k + 1)
        price_col = get_column_letter(2 * k + 2)
        write(sheet, f"{date_col}1", f"{symbol} date", BOLD, fill=HEADER_FILL)
        write(sheet, f"{price_col}1", f"{symbol} price", BOLD, fill=HEADER_FILL)
        for row, (day, value) in enumerate(prices[symbol].items(), first):
            write(sheet, f"{date_col}{row}", day.to_pydatetime(), INPUT, "yyyy-mm-dd")
            write(sheet, f"{price_col}{row}", float(value), INPUT, "#,##0.000000")
        sheet.column_dimensions[date_col].width = 11
        sheet.column_dimensions[price_col].width = 13
    sheet.freeze_panes = "A2"

    # ---------------- Returns: the last VOL_WINDOW daily returns of every fund ----------------
    returns = workbook.create_sheet("Returns")
    r_first = 2
    r_last = r_first + config.VOL_WINDOW - 1
    for k, symbol in enumerate(symbols):
        price_col = get_column_letter(2 * k + 2)
        column = get_column_letter(k + 1)
        write(returns, f"{column}1", f"{symbol} return", BOLD, fill=HEADER_FILL)
        for i, row in enumerate(range(r_first, r_last + 1)):
            price_row = last - config.VOL_WINDOW + 1 + i  # the return of this price against the one before
            write(returns, f"{column}{row}", f"=Prices!{price_col}{price_row}/Prices!{price_col}{price_row - 1}-1", number_format="0.000%")
        returns.column_dimensions[column].width = 12

    # ---------------- Decision ----------------
    decision = workbook.create_sheet("Decision")
    titles = [
        "Fund", "Market", "Last price date", f"Average of last {config.SMA_SHORT} prices", f"Average of last {config.SMA_LONG} prices",
        "Uptrend?", "Volatility (yearly)", "Score", "Weight before the limit", "Weight after the limit",
        "Weight (%)", "Announced weight (%)", "Difference (points)", "Announced the week before (%)", "Change (points)", "Trade",
    ]
    header(decision, 1, titles)
    top, bottom = 2, 1 + n
    announced_weights = {row["symbol"]: row["weight"] for row in announced["allocation"]}
    previous_weights = {row["symbol"]: row["weight"] for row in previous["allocation"]} if previous else {}
    for k, symbol in enumerate(symbols):
        row = top + k
        price_col = get_column_letter(2 * k + 2)
        date_col = get_column_letter(2 * k + 1)
        r_col = get_column_letter(k + 1)
        write(decision, f"A{row}", symbol, BOLD)
        write(decision, f"B{row}", config.SYMBOLS[symbol]["market"])
        write(decision, f"C{row}", f"=Prices!{date_col}{last}", number_format="yyyy-mm-dd")
        # Averages of the last SMA_SHORT and of all SMA_LONG prices (the newest price is in the last row)
        write(decision, f"D{row}", f"=AVERAGE(Prices!{price_col}{last - config.SMA_SHORT + 1}:{price_col}{last})", number_format="#,##0.0000")
        write(decision, f"E{row}", f"=AVERAGE(Prices!{price_col}{first}:{price_col}{last})", number_format="#,##0.0000")
        write(decision, f"F{row}", f"=D{row}>E{row}")
        write(decision, f"G{row}", f"=STDEV(Returns!{r_col}{r_first}:{r_col}{r_last})*SQRT({days})", number_format="0.00%")
        write(decision, f"H{row}", f"=IF(F{row},1/MAX(G{row},{floor}),0)", number_format="0.000")
        write(decision, f"I{row}", f"=IF(SUM($H${top}:$H${bottom})>0,H{row}/SUM($H${top}:$H${bottom}),0)", number_format="0.00%")
        # One pass of the limit: a weight above the limit is cut, the cut part goes to the funds below it
        write(
            decision,
            f"J{row}",
            f"=IF(I{row}>{cap},{cap},IF(I{row}>0,I{row}+$B${bottom + 3}*I{row}/$B${bottom + 4},0))",
            number_format="0.00%",
        )
        write(decision, f"K{row}", f"=ROUND(J{row}*100,2)", number_format="0.00")
        write(decision, f"L{row}", announced_weights.get(symbol, 0.0), INPUT, "0.00")
        write(decision, f"M{row}", f"=K{row}-L{row}", number_format="0.00")
        write(decision, f"N{row}", previous_weights.get(symbol, 0.0), INPUT, "0.00")
        write(decision, f"O{row}", f"=L{row}-N{row}", number_format="+0.00;-0.00;0.00")
        write(decision, f"P{row}", f'=IF(L{row}>N{row},"BUY",IF(L{row}<N{row},"SELL",IF(L{row}>0,"HOLD","-")))')

    # Totals and checks under the table
    row = bottom + 1
    write(decision, f"A{row}", "Total", BOLD)
    write(decision, f"I{row}", f"=SUM(I{top}:I{bottom})", BOLD, "0.00%")
    write(decision, f"J{row}", f"=SUM(J{top}:J{bottom})", BOLD, "0.00%")
    write(decision, f"K{row}", f"=SUM(K{top}:K{bottom})", BOLD, "0.00")
    write(decision, f"L{row}", f"=SUM(L{top}:L{bottom})", BOLD, "0.00")
    checks = [
        ("Part above the limit (cut)", f"=SUMPRODUCT((I{top}:I{bottom}>{cap})*(I{top}:I{bottom}-{cap}))", "0.00%"),
        ("Weights below the limit (they share the cut part)", f'=SUMIFS(I{top}:I{bottom},I{top}:I{bottom},"<"&{cap},I{top}:I{bottom},">0")', "0.00%"),
        ("Largest weight after the limit (must be at most the limit)", f"=MAX(J{top}:J{bottom})", "0.00%"),
        ("Türkiye total", f'=SUMIF(B{top}:B{bottom},"Türkiye",J{top}:J{bottom})', "0.00%"),
        ("United States total", f'=SUMIF(B{top}:B{bottom},"United States",J{top}:J{bottom})', "0.00%"),
        ("Both markets at least the minimum?", f"=AND(B{bottom + 6}>={minimum},B{bottom + 7}>={minimum})", None),
        ("Cash", f"=1-J{bottom + 1}", "0.00%"),
        ("Largest difference to the announcement (points)", f"=MAX(MAX(M{top}:M{bottom}),-MIN(M{top}:M{bottom}))", "0.00"),
    ]
    for i, (name, formula, fmt) in enumerate(checks):
        r = bottom + 3 + i
        write(decision, f"A{r}", name, BOLD)
        write(decision, f"B{r}", formula, number_format=fmt)
    note = bottom + 3 + len(checks) + 1
    write(decision, f"A{note}", "If the largest weight after the limit were still above the limit, the step would be repeated (CAP in docs/portfolio_rules.md).")
    write(decision, f"A{note + 1}", "If a market were below its minimum, its calmest fund would be raised until it reaches it (FILL).")
    write(decision, f"A{note + 2}", "Trade: the change against the announcement of the week before, as version 1.0 trades every difference to its target.")
    for column, width in zip("ABCDEFGHIJKLMNOP", [10, 15, 13, 14, 14, 10, 12, 9, 13, 13, 10, 13, 12, 14, 11, 8]):
        decision.column_dimensions[column].width = width
    decision.freeze_panes = "B2"

    # ---------------- Hold rule (version 1.1) for the same week ----------------
    import announce
    import decide

    config.CLEAN_DIR = config.ROOT / "archive" / "data" / decision_day  # the prices of that week
    current, current_cash = decide.current_weights(decision_day, announce.load_all())
    hold = workbook.create_sheet("Hold rule")
    write(hold, "A1", f"Version 1.1 for the week of {decision_day}: trade a fund only if its target is far enough from its current weight", BOLD)
    write(hold, "A2", "Current: last week's announced holdings, moved by the prices until the decision day (scripts/decide.py). Target: column J of the sheet Decision.")
    header(hold, 4, [
        "Fund", "Market", "Current weight", "Target weight", "Difference", "1. First check: trade?",
        "2. Market below its minimum?", "Trade after step 2", "3. Trade? (with the money of the sales)", "Action", "Weight after the trades",
    ])
    h_top, h_bottom = 5, 4 + n
    r = h_bottom + 1
    extra_cash = f"$C${r + 3}"  # cash that steps 1 and 2 would leave beyond the target cash
    funds = lambda column: f"${column}${h_top}:${column}${h_bottom}"
    for k, symbol in enumerate(symbols):
        row = h_top + k
        write(hold, f"A{row}", symbol, BOLD)
        write(hold, f"B{row}", config.SYMBOLS[symbol]["market"])
        write(hold, f"C{row}", round(float(current[symbol]), 6), INPUT, "0.00%")
        write(hold, f"D{row}", f"=Decision!J{top + k}", number_format="0.00%")
        write(hold, f"E{row}", f"=D{row}-C{row}", number_format="+0.00%;-0.00%;0.00%")
        # 1. far from the target, trend ended, new fund, or above the limit (TRADE_OR_HOLD)
        write(hold, f"F{row}", f"=OR(ABS(E{row})>={band},AND(D{row}=0,C{row}>0),AND(C{row}=0,D{row}>0),C{row}>{cap})")
        # 2. the market of this fund after step 1: below the minimum means every fund of the market is traded
        write(
            hold,
            f"G{row}",
            f"=SUMPRODUCT(({funds('B')}=B{row})*(--{funds('F')}*{funds('D')}+(1-{funds('F')})*{funds('C')}))<{minimum}",
        )
        write(hold, f"H{row}", f"=OR(F{row},G{row})")
        # 3. the money of the sales is invested: if too much cash would be left, funds below their targets are bought
        write(hold, f"I{row}", f"=OR(H{row},AND({extra_cash}>={band},D{row}>C{row}))")
        write(hold, f"J{row}", f'=IF(I{row},IF(D{row}>C{row},"BUY",IF(D{row}<C{row},"SELL","HOLD")),IF(AND(C{row}=0,D{row}=0),"-","HOLD"))')
        write(hold, f"K{row}", f"=IF(I{row},D{row},C{row})", number_format="0.00%")
    write(hold, f"A{r}", "Total", BOLD)
    write(hold, f"C{r}", f"=SUM(C{h_top}:C{h_bottom})", BOLD, "0.00%")
    write(hold, f"D{r}", f"=SUM(D{h_top}:D{h_bottom})", BOLD, "0.00%")
    write(hold, f"K{r}", f"=SUM(K{h_top}:K{h_bottom})", BOLD, "0.00%")
    write(hold, f"A{r + 2}", "Cash now", BOLD)
    write(hold, f"C{r + 2}", round(float(current_cash), 6), INPUT, "0.00%")
    write(hold, f"A{r + 3}", "Cash left beyond the target cash after steps 1 and 2", BOLD)
    write(hold, f"C{r + 3}", f"=D{r}-(SUMPRODUCT(--{funds('H')},{funds('D')})+SUMPRODUCT(1-{funds('H')},{funds('C')}))", number_format="0.00%")
    write(hold, f"A{r + 4}", "Türkiye after the trades", BOLD)
    write(hold, f"C{r + 4}", f'=SUMIF(B{h_top}:B{h_bottom},"Türkiye",K{h_top}:K{h_bottom})', number_format="0.00%")
    write(hold, f"A{r + 5}", "United States after the trades", BOLD)
    write(hold, f"C{r + 5}", f'=SUMIF(B{h_top}:B{h_bottom},"United States",K{h_top}:K{h_bottom})', number_format="0.00%")
    write(hold, f"A{r + 6}", "Purchases made smaller? (total after the trades above 100%)", BOLD)
    write(hold, f"C{r + 6}", f"=K{r}>1.00001")
    write(hold, f"A{r + 8}", "If the total after the trades is above 100%, every BUY is made smaller in the same proportion; what is left stays in cash.")
    write(hold, f"A{r + 9}", "If a market were then below its minimum, every fund would be traded to its target, as in version 1.0.")
    for column, width in zip("ABCDEFGHIJK", [10, 15, 14, 14, 12, 14, 14, 12, 16, 9, 18]):
        hold.column_dimensions[column].width = width

    out = config.DOCS_DIR / "worksheets" / f"decision_{decision_day}.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(out)
    print(f"  wrote {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1])

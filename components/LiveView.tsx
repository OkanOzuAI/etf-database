import type { ReactNode } from "react";
import { formatDate, formatDateTime, formatDay, formatMoney, formatNumber, formatPercent } from "@/lib/format";
import type { Live, TradeEffect, Validation } from "@/lib/types";
import Card from "./Card";
import RecentWindows from "./RecentWindows";
import StatTile from "./StatTile";
import { ColorKey, HeadCell, PercentCell, RowHead, Table, toneClass, ValueCell } from "./TableParts";
import ValueChart from "./ValueChart";

const ARCHIVE_URL = "https://github.com/OkanOzuAI/etf-database/blob/main/archive/announcements";

// ---- The portfolios, with their names in live.json ----
// The colours are the same as in the Validation view: the strategy is orange, buy and hold blue.
type Column = { key: string; label: string; short: string; color: string };
const STRATEGY: Column = { key: "Announced strategy", label: "Announced strategy", short: "Strategy", color: "var(--series-2)" };
const ARCHIVED: Column = {
  key: "Archived starting algorithm (1.0)",
  label: "Archived starting algorithm (1.0)",
  short: "Archived 1.0",
  color: "var(--series-4)",
};
const WEEKLY: Column = { key: "Equal weights, weekly", label: "Equal weights, rebalanced weekly", short: "Equal, weekly", color: "var(--series-3)" };
const HOLD: Column = { key: "Equal weights, buy and hold", label: "Equal weights, buy and hold", short: "Buy and hold", color: "var(--series-1)" };
const PORTFOLIOS = [STRATEGY, ARCHIVED, WEEKLY, HOLD];

const WIDE_ONLY = "hidden md:table-cell";
const HEAD = "px-2.5 py-2 text-xs font-medium whitespace-nowrap text-ink-2 text-right";

// Live view (Phase 5): the announced weekly decisions, simulated with the same rules and costs
// as the historical validation, against the two benchmarks and the archived starting algorithm.
export default function LiveView({ live, validation }: { live: Live; validation: Validation | null }) {
  const strategy = live.metrics[STRATEGY.key];
  const weeks = live.weeks;
  const history = live.historical_reference[STRATEGY.key];
  const contributions = live.contributions;

  // ---- What the live weeks show. The sentences are made from the numbers. ----
  const benchmarks = [live.metrics[WEEKLY.key].total_return_pct, live.metrics[HOLD.key].total_return_pct];
  let resultText = `Since ${formatDate(strategy.start)} the announced strategy returned ${formatPercent(strategy.total_return_pct)}, between the two benchmarks (${formatPercent(benchmarks[0])} and ${formatPercent(benchmarks[1])}).`;
  if (strategy.total_return_pct > Math.max(...benchmarks))
    resultText = `Since ${formatDate(strategy.start)} the announced strategy returned ${formatPercent(strategy.total_return_pct)}, more than both benchmarks (${formatPercent(benchmarks[0])} and ${formatPercent(benchmarks[1])}).`;
  if (strategy.total_return_pct < Math.min(...benchmarks))
    resultText = `Since ${formatDate(strategy.start)} the announced strategy returned ${formatPercent(strategy.total_return_pct)}, less than both benchmarks (${formatPercent(benchmarks[0])} and ${formatPercent(benchmarks[1])}).`;
  const unusual = weeks.filter((week) => week.historical_percentile < 5 || week.historical_percentile > 95);
  const historyText = `In the historical validation a week of the strategy returned ${formatPercent(history.mean_weekly_return_pct)} on average, with a standard deviation of ${formatPercent(history.std_weekly_return_pct)} (${history.weeks} weeks). ${
    unusual.length > 0
      ? `${unusual.length} of the ${weeks.length} live weeks ${unusual.length === 1 ? "lies" : "lie"} outside the middle 90% of the historical weeks: ${unusual.map((week) => `the week of ${formatDate(week.orders_on)} (${formatPercent(Number(week[STRATEGY.key]), 2, true)})`).join(", ")}.`
      : `All ${weeks.length} live weeks lie inside the middle 90% of the historical weeks.`
  }`;

  return (
    <div className="space-y-6">
      {/* ---- What this view is ---- */}
      <header>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-4xl">Live competition</h1>
        <p className="mt-3 max-w-3xl text-ink-2 sm:text-lg">
          Every weekly decision is published on this site before its orders are given, and archived as it was published.
          Here the announced decisions are simulated with the same prices, costs and settlement rules as the historical
          validation, from the first competition week on.
        </p>
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-ink-2">
          <span>
            Period: {formatDate(strategy.start)} to {formatDate(strategy.end)}
          </span>
          <span>{`${live.announcements.length} weekly announcements`}</span>
          <span>Last update: {formatDateTime(live.updated_at)}</span>
        </p>
      </header>

      {/* ---- Return of every portfolio since the first competition week ---- */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {PORTFOLIOS.map((item) => (
          <StatTile
            key={item.key}
            label={item.label}
            color={item.color}
            value={formatPercent(live.metrics[item.key].total_return_pct, 2, true)}
            tone={live.metrics[item.key].total_return_pct}
            note={`value ${formatMoney(live.metrics[item.key].final_value, "TRY", 0)} · max drawdown ${formatPercent(live.metrics[item.key].max_drawdown_pct)}`}
          />
        ))}
      </div>

      <ValueChart
        values={live.values}
        // The archived algorithm is dashed: while no change is in force it lies on the announced strategy.
        series={PORTFOLIOS.map((item) => ({ key: item.key, label: item.label, color: item.color, dashed: item === ARCHIVED }))}
        capital={10_000}
        title="Value of ₺10,000 in the competition"
        description="Value of each portfolio after all costs, in Turkish lira, on every day since the first orders of the competition. All four start with the same capital on the same day."
        dateLabel="Value on"
      />

      {/* ---- Week by week ---- */}
      <Card
        title="Week by week"
        description="Return of every portfolio from the orders of one decision to the orders of the next. The last column shows where the strategy's week lies among its weeks in the historical validation (0 = the worst week, 100 = the best)."
      >
        <Table>
          <thead>
            <tr className="border-b border-line">
              <HeadCell left>Week</HeadCell>
              {PORTFOLIOS.map((item) => (
                <HeadCell key={item.key}>
                  <ColumnName item={item} />
                </HeadCell>
              ))}
              <th scope="col" className={`${HEAD} ${WIDE_ONLY}`}>
                Historical rank
              </th>
            </tr>
          </thead>
          <tbody>
            {weeks.map((week) => (
              <tr key={week.orders_on} className="border-b border-line last:border-b-0">
                <RowHead>
                  <span className="whitespace-nowrap">{formatDate(week.orders_on)}</span>
                  <span className="block text-xs whitespace-nowrap text-ink-2">to {formatDate(week.until)}</span>
                </RowHead>
                {PORTFOLIOS.map((item) => (
                  <PercentCell key={item.key} value={Number(week[item.key])} />
                ))}
                <td className={`px-2.5 py-2.5 text-right whitespace-nowrap ${WIDE_ONLY}`}>
                  {`${Math.round(week.historical_percentile)} / 100`}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
        <Findings items={[resultText, historyText]} />
      </Card>

      {live.trade_effects.length > 0 && <TradeEffects effects={live.trade_effects} />}

      {/* ---- Where the gain or loss came from ---- */}
      <Card
        title="Where the gain or loss came from"
        description="The change in value split into the Turkish funds, the US ETFs in dollars, the change of the USD/TRY rate on the US holdings, and the trading costs. The parts add up to the total."
      >
        <Table>
          <thead>
            <tr className="border-b border-line">
              <HeadCell left>
                <span className="sr-only">Part</span>
              </HeadCell>
              {[STRATEGY, WEEKLY, HOLD].map((item) => (
                <HeadCell key={item.key}>
                  <ColumnName item={item} />
                </HeadCell>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.keys(contributions[STRATEGY.key]).map((part) => (
              <tr key={part} className={`border-b border-line last:border-b-0 ${part === "Total gain" ? "font-semibold" : ""}`}>
                <RowHead>{part}</RowHead>
                {[STRATEGY, WEEKLY, HOLD].map((item) => (
                  <ValueCell key={item.key}>{formatMoney(contributions[item.key][part], "TRY", 2, true)}</ValueCell>
                ))}
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>

      {/* ---- The weekly announcements ---- */}
      <Card
        title="Weekly announcements"
        description="Every decision as it was first published. The archive files are never changed afterwards; each one also lists the full allocation and the reasons for the changes."
      >
        <Table>
          <thead>
            <tr className="border-b border-line">
              <HeadCell left>Decision</HeadCell>
              <th scope="col" className={`${HEAD} ${WIDE_ONLY} text-left`}>
                Published (UTC)
              </th>
              <th scope="col" className={`${HEAD} ${WIDE_ONLY} text-left`}>
                Version
              </th>
              <HeadCell>Türkiye</HeadCell>
              <HeadCell>United States</HeadCell>
              <HeadCell>Cash</HeadCell>
            </tr>
          </thead>
          <tbody>
            {live.announcements.map((item) => (
              <tr key={item.decision_day} className="border-b border-line last:border-b-0">
                <RowHead>
                  <a className="text-accent underline" href={`${ARCHIVE_URL}/${item.decision_day}.md`}>
                    {formatDate(item.decision_day)}
                  </a>
                </RowHead>
                <td className={`px-2.5 py-2.5 text-left whitespace-nowrap text-ink-2 ${WIDE_ONLY}`}>
                  {item.submitted_at.replace("T", " ").replace("Z", "")}
                </td>
                <td className={`px-2.5 py-2.5 text-left whitespace-nowrap text-ink-2 ${WIDE_ONLY}`}>{item.algorithm_version}</td>
                <ValueCell>{formatPercent(item.market_totals["Türkiye"])}</ValueCell>
                <ValueCell>{formatPercent(item.market_totals["United States"])}</ValueCell>
                <ValueCell>{formatPercent(Object.values(item.cash).reduce((sum, value) => sum + value, 0))}</ValueCell>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>

      <Card title="How to read these numbers">
        <ul className="list-disc space-y-2 pl-5 text-sm">
          <li>
            {
              "A few weeks are far too short to judge an algorithm: one bad week of the markets decides most of the result. These numbers show how the decisions worked out, not whether the algorithm has a reliable advantage."
            }
          </li>
          <li>
            {
              "The archived starting algorithm is version 1.0, run on the same new prices. It shows whether the changes made during the competition added value. While no change was in force, it is the same as the announced strategy. It keeps deciding every Friday, and the weekly benchmark is also still rebalanced with Friday's prices; only the announced strategy decides on Mondays since December 21, 2026."
            }
          </li>
          <li>{"Same rules as the historical validation: orders at the closing price of the order day (Monday for a Friday decision, Wednesday for a Monday decision), settlement days, 0.1% commission and 0.2% exchange cost on US trades, cash without interest."}</li>
        </ul>
      </Card>

      {/* ---- Not live: the last months of the historical simulation ---- */}
      {validation && <RecentWindows validation={validation} />}
    </div>
  );
}

// "Did the trades help?": every decision against the same portfolio without its trades
function TradeEffects({ effects }: { effects: TradeEffect[] }) {
  const helped = effects.filter((item) => item.difference_points > 0).length;
  const hurt = effects.filter((item) => item.difference_points < 0).length;
  const same = effects.length - helped - hurt;
  const points = (value: number) => `${formatNumber(value, 2, true)} points`;
  const size = (item: { symbol: string; points: number }) => `${item.symbol} ${formatNumber(item.points, 2, true)}`;

  return (
    <Card
      title="Did the trades help?"
      description="Each decision is compared with the same portfolio without the trades of that decision, from its orders until the next orders, after costs. The difference is in percentage points. The first decision is not here: it was the first purchase, so there is nothing to compare it with. Under each decision are its trades, in percentage points of the portfolio at the prices of the order day."
    >
      <Table>
        <thead>
          <tr className="border-b border-line">
            <HeadCell left>Decision</HeadCell>
            <HeadCell>With trades</HeadCell>
            <HeadCell>Without</HeadCell>
            <HeadCell>Difference</HeadCell>
          </tr>
        </thead>
        {effects.map((item) => (
          <tbody key={item.decision_day} className="border-b border-line last:border-b-0">
            <tr>
              <RowHead>
                {formatDate(item.decision_day)}
                <span className="block text-xs text-ink-2">
                  {formatDay(item.orders_on)} to {formatDay(item.until)}
                </span>
              </RowHead>
              <PercentCell value={item.with_trades_pct} />
              <PercentCell value={item.without_trades_pct} />
              <td className={`px-2.5 py-2.5 text-right font-semibold whitespace-nowrap ${toneClass(item.difference_points)}`}>
                {formatNumber(item.difference_points, 2, true)}
              </td>
            </tr>
            <tr>
              <td colSpan={4} className="px-2.5 pb-2.5 text-xs text-ink-2">
                {item.trades.length === 0
                  ? "No trades: every fund was kept."
                  : [
                      ["Bought", item.trades.filter((trade) => trade.points > 0)] as const,
                      ["Sold", item.trades.filter((trade) => trade.points < 0)] as const,
                    ]
                      .filter(([, trades]) => trades.length > 0)
                      .map(([name, trades]) => `${name}: ${trades.map(size).join(", ")}.`)
                      .join(" ")}
              </td>
            </tr>
          </tbody>
        ))}
      </Table>
      <Findings
        items={[
          `The trades helped in ${helped} of ${effects.length} decisions, hurt in ${hurt} and made no difference in ${same}. The differences add up to ${points(effects.reduce((sum, item) => sum + item.difference_points, 0))}. A few decisions are too few to judge.`,
        ]}
      />
      <p className="mt-3 text-xs text-ink-2">The differences are computed before the returns are rounded.</p>
    </Card>
  );
}

// Column header with the colour key of the portfolio
function ColumnName({ item }: { item: Column }) {
  return (
    <span className="inline-flex items-center gap-1.5" title={item.label}>
      <ColorKey color={item.color} />
      {item.short}
    </span>
  );
}

// "What this shows": short sentences under a table
function Findings({ items }: { items: ReactNode[] }) {
  return (
    <div className="mt-4 rounded-xl bg-track p-3 text-sm sm:p-4">
      <p className="mb-1 font-semibold">What this shows</p>
      <ul className="list-disc space-y-2 pl-5">
        {items.map((item, i) => (
          <li key={i}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

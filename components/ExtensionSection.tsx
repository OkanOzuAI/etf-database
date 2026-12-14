import { formatDate, formatMoney, formatNumber, formatPercent } from "@/lib/format";
import type { Extension } from "@/lib/types";
import Card from "./Card";
import { HeadCell, RowHead, Table, ValueCell } from "./TableParts";

const DOCS_URL = "https://github.com/OkanOzuAI/etf-database/blob/main/docs/extension.md";

// The two versions that are compared, with their names in extension.json
const PRICE_ONLY = "Price-only 1.2";
const EXTENSION = "Trend + Calm + Rates (E1)";

// Phase 4 in the Validation view: the extension with interest rates against the price-only version.
export default function ExtensionSection({ extension }: { extension: Extension }) {
  const { portfolios, windows } = extension;
  const before = portfolios[PRICE_ONLY];
  const after = portfolios[EXTENSION];
  const better = windows.filter((item) => item.returns_pct[EXTENSION] > item.returns_pct[PRICE_ONLY]).length;

  return (
    <Card
      title="Phase 4: adding interest rates"
      description={`Historical comparison, prices until ${formatDate(extension.prices_until)}. The idea: a fund counts as rising only if it rises faster than cash in its own currency, measured with the policy interest rates of the Turkish and the US central bank.`}
    >
      <Table>
        <thead>
          <tr className="border-b border-line">
            <HeadCell left>All test windows together</HeadCell>
            <HeadCell>Total return</HeadCell>
            <HeadCell>Per year</HeadCell>
            <HeadCell>Minus lira cash</HeadCell>
            <HeadCell>Volatility</HeadCell>
            <HeadCell>Max drawdown</HeadCell>
            <HeadCell>Sharpe</HeadCell>
            <HeadCell>Turnover / year</HeadCell>
            <HeadCell>Costs</HeadCell>
          </tr>
        </thead>
        <tbody>
          {Object.entries(portfolios).map(([name, item]) => (
            <tr
              key={name}
              className={`border-b border-line last:border-b-0 ${name === PRICE_ONLY ? "bg-accent-soft font-semibold" : ""}`}
            >
              <RowHead>
                {name}
                {name === PRICE_ONLY && <span className="block text-xs font-normal text-ink-2">used in the competition</span>}
              </RowHead>
              <ValueCell>{formatPercent(item.total_return_pct)}</ValueCell>
              <ValueCell>{formatPercent(item.cagr_pct)}</ValueCell>
              <ValueCell>{`${formatNumber(item.minus_lira_cash)} pts`}</ValueCell>
              <ValueCell>{formatPercent(item.volatility_pct)}</ValueCell>
              <ValueCell>{formatPercent(item.max_drawdown_pct)}</ValueCell>
              <ValueCell>{item.sharpe === null ? "–" : formatNumber(item.sharpe)}</ValueCell>
              <ValueCell>{`${formatNumber(item.turnover_per_year)}×`}</ValueCell>
              <ValueCell>{formatMoney(item.costs, "TRY", 0)}</ValueCell>
            </tr>
          ))}
        </tbody>
      </Table>

      <p className="mt-4 text-sm">
        <span className="font-semibold">Result: </span>
        {`with interest rates the algorithm earned ${formatPercent(after.cagr_pct)} per year instead of ${formatPercent(before.cagr_pct)} and was better in ${better} of ${windows.length} test windows, but its volatility was ${formatPercent(after.volatility_pct)} instead of ${formatPercent(before.volatility_pct)} and it traded ${formatNumber(after.turnover_per_year / before.turnover_per_year, 1)} times as much.`}
      </p>
      <p className="mt-2 text-sm">
        <span className="font-semibold">Decision: </span>
        {`tested, not adopted. The extension had to earn more without a lower Sharpe ratio, and its Sharpe ratio is ${formatNumber(after.sharpe ?? 0)} against ${formatNumber(before.sharpe ?? 0)}, so the price-only version stays in the competition.`}
      </p>
      <p className="mt-2 text-xs text-ink-2">
        {
          "Same test windows, start, capital and costs as the rolling validation. DLY alone and lira cash are reference lines that ignore the limits of the portfolio. Lira cash is made only of the policy rate: it has no costs and cannot be bought directly. No portfolio here came near it. The rules, the data and the limits of this test are in "
        }
        <a className="text-accent underline" href={DOCS_URL}>
          extension.md
        </a>
        {"."}
      </p>
    </Card>
  );
}

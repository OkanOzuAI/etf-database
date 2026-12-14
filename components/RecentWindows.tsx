import { formatDate, formatPercent } from "@/lib/format";
import type { Validation } from "@/lib/types";
import Card from "./Card";
import { ColorKey, RowHead, Table, toneClass } from "./TableParts";

// The portfolios, with their names in validation.json. The first one is the strategy.
const PORTFOLIOS = [
  { key: "Strategy", label: "Strategy", color: "var(--series-2)" },
  { key: "Equal weights, weekly", label: "Equal, weekly", color: "var(--series-3)" },
  { key: "Equal weights, buy and hold", label: "Buy and hold", color: "var(--series-1)" },
];
const [STRATEGY, ...BENCHMARKS] = PORTFOLIOS.map((item) => item.key);

// The last 3, 6 and 12 months of the historical simulation, shown in the Live and the Validation view.
export default function RecentWindows({ validation }: { validation: Validation }) {
  const windows = validation.recent_windows;
  // Windows in which the strategy was better than both benchmarks (a drawdown is negative)
  const better = (field: "total_return_pct" | "max_drawdown_pct") =>
    windows.filter(({ portfolios }) => BENCHMARKS.every((key) => portfolios[STRATEGY][field] > portfolios[key][field])).length;

  return (
    <Card
      title="Recent windows (historical simulation)"
      description={`The last 3, 6 and 12 months (13, 26 and 52 weeks) until ${formatDate(windows[0].end)}: return after costs in lira, and below it the maximum drawdown inside the window, from weekly values. A window is defined only by its length, so it moves forward with every update.`}
    >
      <Table>
        <thead>
          <tr className="border-b border-line text-xs text-ink-2">
            <th scope="col" className="px-2.5 py-2 text-left font-medium">
              Window
            </th>
            {PORTFOLIOS.map((item) => (
              <th key={item.key} scope="col" className="px-2.5 py-2 text-right font-medium">
                <span className="inline-flex items-center gap-2">
                  <ColorKey color={item.color} />
                  {item.label}
                </span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {windows.map((item) => (
            <tr key={item.weeks} className="border-b border-line last:border-b-0">
              <RowHead>
                {Math.round(item.weeks / 4.33)} months
                <span className="block text-xs text-ink-2">from {formatDate(item.start)}</span>
              </RowHead>
              {PORTFOLIOS.map(({ key }) => {
                const result = item.portfolios[key];
                return (
                  <td key={key} className="px-2.5 py-2.5 text-right whitespace-nowrap">
                    <span className={toneClass(result.total_return_pct)}>{formatPercent(result.total_return_pct, 2, true)}</span>
                    <span className="block text-xs text-ink-2">{formatPercent(result.max_drawdown_pct)}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </Table>
      <p className="mt-4 text-sm">
        {`The strategy returned more than both benchmarks in ${better("total_return_pct")} of the ${windows.length} windows, and its maximum drawdown was smaller than theirs in ${better("max_drawdown_pct")} of ${windows.length}.`}
      </p>
      <p className="mt-2 text-xs text-ink-2">
        {`Historical simulation on past prices with the fixed setting, version ${validation.version}. It is not the live competition, and the setting was chosen on the same history.`}
      </p>
    </Card>
  );
}

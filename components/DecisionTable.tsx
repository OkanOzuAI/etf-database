import { formatDate, formatPercent } from "@/lib/format";
import type { Action, Decision, DecisionRow } from "@/lib/types";
import { weekNote } from "./Algorithm";
import Card from "./Card";
import { ColorKey, HeadCell, Table, ValueCell } from "./TableParts";

type Props = {
  decision: Decision;
  colors: Record<string, string>; // colour of each market
};

// A phone has no room for the market column
const WIDE_ONLY = "hidden sm:table-cell";
// The reason has its own column on a wide screen; on a narrow one it is a line under the fund
const REASON_COLUMN = "hidden lg:table-cell";
const HEAD = "px-2.5 py-2 text-xs font-medium whitespace-nowrap text-ink-2";

// The action of a fund: an arrow and a word, so the meaning is not in the colour alone
const ACTION_LOOK: Record<Action, { sign: string; className: string }> = {
  BUY: { sign: "▲", className: "text-good-text" },
  SELL: { sign: "▼", className: "text-critical-text" },
  KEEP: { sign: "=", className: "text-ink-2" },
  "-": { sign: "", className: "text-ink-2" },
};

// Table of the weekly decision: for every fund its current weight, its target, the action
// (BUY, SELL or KEEP), the weight after the trades, which is the announced weight, and the reason.
export default function DecisionTable({ decision, colors }: Props) {
  const band = decision.hold_band * 100;
  const rows = decision.rows
    .filter((row) => row.current > 0 || row.target > 0 || row.weight > 0)
    .sort((a, b) => a.market.localeCompare(b.market) || b.weight - a.weight);
  const note = weekNote(decision);
  const count = (action: Action) => decision.rows.filter((row) => row.action === action).length;

  return (
    <Card
      title={`Trades of the decision of ${formatDate(decision.decision_day)}`}
      description={
        band > 0
          ? `Current: the weight a fund has now. Target: the weight the algorithm wants. A fund is bought or sold if its target is at least ${band} percentage points away from its current weight, if its trend ended, if it is new, or if it is above the limit; otherwise it is kept, because a small trade costs more than it is worth. If keeping would leave a market below its minimum, that market's funds are traded too, and if the sales would leave more than ${band} points in cash, the funds below their targets are bought. Weight: after the trades; this is the announced weight.`
          : "Current: the weight a fund has now. Target: the weight the algorithm wants. Version 1.0 brings every fund back to its target every week, so every difference is bought or sold. Weight: after the trades; this is the announced weight."
      }
    >
      <p className="mb-3 text-sm text-ink-2">
        {`Algorithm version ${decision.version}: ${count("BUY")} buy, ${count("SELL")} sell, ${count("KEEP")} keep.${note ? ` ${note}` : ""}`}
      </p>
      <Table>
        <thead>
          <tr className="border-b border-line">
            <HeadCell left>Fund</HeadCell>
            <th scope="col" className={`${HEAD} ${WIDE_ONLY} text-left`}>
              Market
            </th>
            <HeadCell>Current</HeadCell>
            <HeadCell>Target</HeadCell>
            <HeadCell left>Action</HeadCell>
            <HeadCell>Weight</HeadCell>
            <th scope="col" className={`${HEAD} ${REASON_COLUMN} text-left`}>
              Reason
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <Row key={row.symbol} row={row} color={colors[row.market]} />
          ))}
        </tbody>
        <tfoot>
          <tr className="border-b border-line">
            <th scope="row" className="px-2.5 py-2.5 text-left font-normal">
              Cash (Turkish lira)
            </th>
            <td className={WIDE_ONLY} />
            <ValueCell>{formatPercent(decision.current_cash)}</ValueCell>
            <td />
            <td />
            <ValueCell>{formatPercent(decision.cash)}</ValueCell>
            <td className={REASON_COLUMN} />
          </tr>
        </tfoot>
      </Table>
    </Card>
  );
}

// One fund: name, market, current weight, target, action and weight after the trades
function Row({ row, color }: { row: DecisionRow; color: string }) {
  const look = ACTION_LOOK[row.action];
  return (
    <>
      <tr className={row.reason ? "lg:border-b lg:border-line" : "border-b border-line"}>
        <th scope="row" className="px-2.5 py-2.5 text-left font-normal">
          <span className="flex items-center gap-2">
            <ColorKey color={color} />
            <span className="font-semibold">{row.symbol}</span>
            <span className="hidden text-ink-2 md:inline">{row.name}</span>
          </span>
        </th>
        <td className={`px-2.5 py-2.5 text-left whitespace-nowrap text-ink-2 ${WIDE_ONLY}`}>{row.market}</td>
        <ValueCell>{formatPercent(row.current)}</ValueCell>
        <ValueCell>{formatPercent(row.target)}</ValueCell>
        <td className={`px-2.5 py-2.5 text-left font-semibold whitespace-nowrap ${look.className}`}>
          {look.sign} {row.action}
        </td>
        <td className="px-2.5 py-2.5 text-right font-semibold whitespace-nowrap">{formatPercent(row.weight)}</td>
        <td className={`px-2.5 py-2.5 text-left text-ink-2 ${REASON_COLUMN}`}>{row.reason}</td>
      </tr>
      {row.reason && (
        <tr className="border-b border-line lg:hidden">
          <td colSpan={6} className="px-2.5 pb-2.5 text-xs text-ink-2">
            {row.reason}
          </td>
        </tr>
      )}
    </>
  );
}

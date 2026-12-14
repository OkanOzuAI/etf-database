import { formatDate, formatNumber, formatPercent } from "@/lib/format";
import type { DateRange, Mode, Params, PickedSymbol } from "@/lib/types";
import Card from "./Card";
import { HeadCell, PercentCell, PickedName, Table, ValueCell } from "./TableParts";

type Props = {
  picked: PickedSymbol[];
  mode: Mode;
  modeName: string; // "Always invested" or "SMA strategy"
  dataRange: DateRange; // first and last day of the data
  params: Params;
};

// Table of the Compare view: the full-period metrics of the picked symbols (from summary.json).
export default function RiskTable({ picked, mode, modeName, dataRange, params }: Props) {
  return (
    <Card
      title="Risk and return, full period"
      description={`${modeName} over all the data of each symbol (until ${formatDate(dataRange.to)}), starting with ${formatNumber(params.initial_capital, 0)} in the symbol's own currency. The date range does not change this table.`}
    >
      <Table>
        <thead>
          <tr className="border-b border-line">
            <HeadCell left>Symbol</HeadCell>
            <HeadCell>Currency</HeadCell>
            <HeadCell>Data since</HeadCell>
            <HeadCell>Total return</HeadCell>
            <HeadCell>CAGR</HeadCell>
            <HeadCell>Volatility</HeadCell>
            <HeadCell>Sharpe ratio</HeadCell>
            <HeadCell>Max drawdown</HeadCell>
            <HeadCell>Trades</HeadCell>
          </tr>
        </thead>
        <tbody>
          {picked.map((item) => {
            const metrics = item.info[mode]; // the metrics of the strategy or of Always invested
            return (
              <tr key={item.info.symbol} className="border-b border-line">
                <PickedName item={item} withName />
                <ValueCell>{item.info.currency}</ValueCell>
                <ValueCell>{formatDate(item.info.start)}</ValueCell>
                <PercentCell value={metrics.total_return_pct} />
                <PercentCell value={metrics.cagr_pct} />
                <ValueCell>{formatPercent(metrics.volatility_pct)}</ValueCell>
                <ValueCell>{formatNumber(metrics.sharpe)}</ValueCell>
                <ValueCell>{formatPercent(metrics.max_drawdown_pct)}</ValueCell>
                <ValueCell>{formatNumber(metrics.trades, 0)}</ValueCell>
              </tr>
            );
          })}
        </tbody>
      </Table>
    </Card>
  );
}

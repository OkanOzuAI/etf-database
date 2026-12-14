import type { ReactNode } from "react";
import { formatDate, formatNumber, formatPercent, formatPrice, formatRate } from "@/lib/format";
import type { Action, Decision, DecisionRow, Holding, Portfolio } from "@/lib/types";
import Card from "./Card";

// The name of the main algorithm and the sentence that explains it, the same in every view
export const ALGORITHM_NAME = "Trend + Calm (trend-filtered inverse-volatility allocation)";
export const ALGORITHM_SENTENCE = "We hold only funds that are rising, and we give calmer funds more money.";

const UNITED_STATES = "United States";
const MARKET_MINIMUM = "needed for the market minimum"; // reasons in decision.json (portfolio.py)
const SALE_MONEY = "invests the money of a sale";

// What kind of week the decision belongs to ("" for a full decision)
export function weekNote(decision: Decision): string {
  if (decision.late) return "This decision was published too late for its orders, so nothing is traded and the holdings stay.";
  if (!decision.check_week) return "";
  return decision.rows.some((row) => row.action === "BUY" || row.action === "SELL")
    ? "Check week: the trend of a held fund ended or a limit was broken, so the full decision was made."
    : "Check week: no held fund lost its uptrend and no limit is broken, so every fund is kept.";
}

type Props = { portfolio: Portfolio; decision: Decision };

// The main algorithm in five steps, each with its result for the current decision, and under it
// the same steps for one fund with its real numbers. All numbers come from the JSON files.
export default function Algorithm({ portfolio, decision }: Props) {
  const { holdings, settings } = portfolio;
  const rising = holdings.filter((item) => item.uptrend);
  const floor = settings.vol_floor * 100;
  const band = decision.hold_band * 100;

  // ---- The calmest and the most volatile of the rising funds ----
  const byRisk = [...rising].sort((a, b) => a.volatility - b.volatility);
  const calmest = byRisk[0];
  const wildest = byRisk[byRisk.length - 1];
  const atFloor = rising.filter((item) => item.volatility < floor).length;

  // ---- Did a limit change a weight? (0.02 points is only rounding) ----
  const limited = holdings.filter((item) => Math.abs(item.weight - item.weight_before_limits) > 0.02).length;
  const markets = Object.entries(portfolio.totals)
    .filter(([name]) => name !== "CASH")
    .map(([name, total]) => `${name} ${formatPercent(total)}`)
    .join(", ");

  return (
    <>
      <Card
        title={`Our main algorithm: ${ALGORITHM_NAME}`}
        description={`${ALGORITHM_SENTENCE} Five steps lead from the prices to the trades. The grey boxes show what each step gave in the decision of ${formatDate(portfolio.decision_day)}.`}
      >
        <Steps
          items={[
            {
              name: "Trend",
              rule: `A fund is rising if its ${settings.sma_short}-day average price is above its ${settings.sma_long}-day average. If not, its weight is 0.`,
              result: `${rising.length} of ${holdings.length} funds are rising${rising.length > 0 ? `: ${rising.map((item) => item.symbol).join(", ")}` : ""}.`,
            },
            {
              name: "Risk",
              rule: `The yearly volatility of the last ${settings.vol_window} daily returns, counted as at least ${formatRate(settings.vol_floor)}.`,
              result:
                rising.length > 0
                  ? `From ${formatPercent(calmest.volatility)} (${calmest.symbol}) to ${formatPercent(wildest.volatility)} (${wildest.symbol}). ${atFloor} of the rising funds are below ${formatRate(settings.vol_floor)} and are counted as ${formatRate(settings.vol_floor)}.`
                  : "No fund is rising.",
            },
            {
              name: "Weight",
              rule: "Score = 1 / volatility. Weight = score / sum of all scores.",
              result:
                rising.length > 0
                  ? `The scores add up to ${formatNumber(portfolio.score_sum)}. The weights go from ${formatPercent(wildest.weight_before_limits)} (${wildest.symbol}) to ${formatPercent(calmest.weight_before_limits)} (${calmest.symbol}).`
                  : "No fund has a score.",
            },
            {
              name: "Limits",
              rule: `At most ${formatRate(settings.max_weight)} per fund, at least ${formatRate(settings.min_market_weight)} per market.`,
              result: `${limited === 0 ? "All weights are inside the limits" : `The limits changed the weight of ${limited} funds`}: ${markets}.`,
            },
            {
              name: "Trade or keep",
              rule: `Trade if the target is ${band} points or more away, or if the trend ended. Otherwise keep. Smaller trades are made only to keep a market at its minimum or to invest the money of a sale. On the Monday between two full decisions we only check: we trade only if the trend of a held fund ended or a limit is broken.`,
              result: `${weekNote(decision)} ${tradeSummary(decision)}`.trim(),
            },
          ]}
        />
      </Card>
      <Example portfolio={portfolio} decision={decision} />
    </>
  );
}

// "9 buy, 1 sell, 0 keep. Reasons: ..." for step 5
function tradeSummary(decision: Decision): string {
  const count = (action: Action) => decision.rows.filter((row) => row.action === action).length;
  const trades = decision.rows.filter((row) => row.action === "BUY" || row.action === "SELL");
  const reasons = [...new Set(trades.map((row) => row.reason))].map(
    (reason) => `${reason} (${trades.filter((row) => row.reason === reason).map((row) => row.symbol).join(", ")})`,
  );
  const text = `${count("BUY")} buy, ${count("SELL")} sell, ${count("KEEP")} keep.`;
  return reasons.length > 0 ? `${text} Reasons: ${reasons.join("; ")}.` : text;
}

// ---- The worked example ----

// SPY if it is held, otherwise the largest US holding
function exampleRow(decision: Decision): DecisionRow | undefined {
  const held = decision.rows
    .filter((row) => row.market === UNITED_STATES && row.weight > 0)
    .sort((a, b) => b.weight - a.weight);
  return held.find((row) => row.symbol === "SPY") ?? held[0];
}

// The five steps for one fund, from its prices to its final weight.
function Example({ portfolio, decision }: Props) {
  const row = exampleRow(decision);
  const item = portfolio.holdings.find((holding) => holding.symbol === row?.symbol);
  if (!row || !item) return null;

  const { settings } = portfolio;
  const price = (value: number) => formatPrice(value, item.currency);
  const atFloor = item.volatility < settings.vol_floor * 100;
  const counted = Math.max(item.volatility, settings.vol_floor * 100); // the volatility used in the score

  return (
    <Card
      title={`Worked example: ${item.symbol} (${item.name})`}
      description={`The same five steps for one fund, with the real numbers of the decision of ${formatDate(portfolio.decision_day)}. Its last price was ${price(item.price)}.`}
    >
      <Steps
        items={[
          {
            name: "Trend",
            rule: `${settings.sma_short}-day average ${price(item.sma_short)}, ${settings.sma_long}-day average ${price(item.sma_long)}.`,
            result: item.uptrend
              ? "The short average is above the long one: the fund is rising."
              : "The short average is not above the long one: the fund is not rising.",
          },
          {
            name: "Risk",
            rule: `Yearly volatility ${formatPercent(item.volatility)}.`,
            result: atFloor
              ? `This is below ${formatRate(settings.vol_floor)}, so it is counted as ${formatRate(settings.vol_floor)}.`
              : `This is above ${formatRate(settings.vol_floor)}, so it is used as it is.`,
          },
          {
            name: "Weight",
            rule: item.uptrend
              ? `Score = 1 / ${formatNumber(counted / 100, 4)} = ${formatNumber(item.score)}.`
              : "A fund that is not rising has the score 0.",
            result: `Weight = ${formatNumber(item.score)} / ${formatNumber(portfolio.score_sum)} = ${formatPercent(item.weight_before_limits)}.`,
          },
          {
            name: "Limits",
            rule: `At most ${formatRate(settings.max_weight)} per fund. ${item.market}: ${formatPercent(portfolio.totals[item.market])} in total, at least ${formatRate(settings.min_market_weight)}.`,
            result: limitText(item),
          },
          {
            name: "Trade or keep",
            rule: `Current weight ${formatPercent(row.current)}, target ${formatPercent(row.target)}: a gap of ${formatNumber(Math.abs(row.target - row.current))} points.`,
            result: actionText(row, decision, settings.min_market_weight * 100),
          },
        ]}
      />
    </Card>
  );
}

// Step 4 of the example: did a limit change the weight of this fund?
function limitText(item: Holding): string {
  if (Math.abs(item.weight - item.weight_before_limits) <= 0.02)
    return `The weight is inside the limits: the target stays ${formatPercent(item.weight)}.`;
  return `The limits change the weight from ${formatPercent(item.weight_before_limits)} to a target of ${formatPercent(item.weight)}.`;
}

// Step 5 of the example: what is done and why. The reason comes from decision.json.
function actionText(row: DecisionRow, decision: Decision, minimum: number): string {
  const band = decision.hold_band * 100;
  const small = Math.abs(row.target - row.current) < band ? `The gap is smaller than ${band} points, but ` : "";
  const sold = (rows: DecisionRow[]) =>
    rows
      .filter((other) => other.action === "SELL" && other.weight === 0)
      .map((other) => `${other.symbol} (${formatPercent(other.current)})`)
      .join(", ");

  let why = `Reason: ${row.reason}.`;
  if (row.action === "KEEP") {
    const traded = decision.rows.some((other) => other.action === "BUY" || other.action === "SELL");
    const ruleUsed = !decision.late && (!decision.check_week || traded); // was the 2-point rule used this week?
    why = ruleUsed ? `The gap is smaller than ${band} points, so the fund is kept.` : weekNote(decision);
  }
  if (row.reason === MARKET_MINIMUM) {
    // The total of this market if its funds with this reason were kept as they are
    const market = decision.rows.filter((other) => other.market === row.market);
    const left = market.reduce((sum, other) => sum + (other.reason === MARKET_MINIMUM ? other.current : other.weight), 0);
    const sales = sold(market);
    why =
      left < minimum
        ? `${small}${sales ? `${sales} was sold completely. Without more trades its market ` : `the market `}(${row.market}) would have only ${formatPercent(left)}, less than the minimum of ${minimum}%. So the funds of this market go to their targets.`
        : `${small}without this trade a market would be below its minimum of ${minimum}%.`;
  }
  if (row.reason === SALE_MONEY) {
    const sales = sold(decision.rows);
    why = `${small}${sales ? `${sales} was sold completely, and that money` : "the portfolio has money left, and it"} is invested: the funds below their targets are bought.`;
  }
  return `${why[0].toUpperCase()}${why.slice(1)} ${row.action}: the final weight is ${formatPercent(row.weight)}.`;
}

// ---- A numbered list of steps: the rule on the left, its result on the right ----
export function Steps({ items }: { items: { name: string; rule: ReactNode; result: ReactNode }[] }) {
  return (
    <ol className="space-y-3 text-sm">
      {items.map((item, i) => (
        <li key={item.name} className="grid gap-2 border-t border-line pt-3 first:border-t-0 first:pt-0 md:grid-cols-2 md:gap-6">
          <div className="flex gap-3">
            <span aria-hidden="true" className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent">
              {i + 1}
            </span>
            <p>
              <span className="font-semibold">{item.name}. </span>
              {item.rule}
            </p>
          </div>
          <div className="ml-9 rounded-xl bg-track px-3 py-2 md:ml-0">{item.result}</div>
        </li>
      ))}
    </ol>
  );
}

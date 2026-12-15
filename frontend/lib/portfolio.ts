import type { Portfolio, Position } from './types';

/** Latest known price per ticker, from the SSE stream (or a server fallback). */
export type PriceMap = Record<string, number>;

export interface LivePosition extends Position {
  price: number;
  marketValue: number;
  pnl: number;
  pnlPct: number;
}

/** Recompute position values using live prices. Falls back to the server's price. */
export function livePositions(portfolio: Portfolio | null, prices: PriceMap): LivePosition[] {
  if (!portfolio) return [];
  return portfolio.positions.map((p) => {
    const price = prices[p.ticker] ?? p.current_price;
    const marketValue = p.quantity * price;
    const pnl = marketValue - p.quantity * p.avg_cost;
    const pnlPct = p.avg_cost ? ((price - p.avg_cost) / p.avg_cost) * 100 : 0;
    return { ...p, price, marketValue, pnl, pnlPct };
  });
}

/** Total portfolio value = cash + sum(quantity x latest price). Matches the server formula. */
export function totalValue(portfolio: Portfolio | null, prices: PriceMap): number {
  if (!portfolio) return 0;
  const invested = livePositions(portfolio, prices).reduce((sum, p) => sum + p.marketValue, 0);
  return portfolio.cash_balance + invested;
}

/** Map unrealized P&L percent to a color strength in [0, 1], saturating at +/-5%. */
export function pnlIntensity(pnlPct: number): number {
  return Math.min(Math.abs(pnlPct) / 5, 1);
}

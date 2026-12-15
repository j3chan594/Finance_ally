import { describe, expect, it } from 'vitest';
import { livePositions, pnlIntensity, totalValue } from '@/lib/portfolio';
import type { Portfolio } from '@/lib/types';

const portfolio: Portfolio = {
  cash_balance: 1000,
  total_value: 0,
  unrealized_pnl: 0,
  positions: [
    { ticker: 'AAPL', quantity: 10, avg_cost: 100, current_price: 110, market_value: 1100, unrealized_pnl: 100, pct_change: 10 },
    { ticker: 'MSFT', quantity: 5, avg_cost: 200, current_price: 190, market_value: 950, unrealized_pnl: -50, pct_change: -5 },
  ],
};

describe('portfolio math', () => {
  it('uses live prices when present and falls back to server price otherwise', () => {
    const rows = livePositions(portfolio, { AAPL: 120 });
    expect(rows[0].price).toBe(120);
    expect(rows[0].marketValue).toBe(1200);
    expect(rows[0].pnl).toBe(200);
    expect(rows[1].price).toBe(190);
  });

  it('computes total value as cash plus live market value', () => {
    expect(totalValue(portfolio, { AAPL: 120, MSFT: 200 })).toBe(1000 + 1200 + 1000);
  });

  it('returns zero for an empty portfolio', () => {
    expect(totalValue(null, {})).toBe(0);
    expect(livePositions(null, {})).toEqual([]);
  });

  it('saturates heatmap intensity at 5 percent', () => {
    expect(pnlIntensity(2.5)).toBeCloseTo(0.5);
    expect(pnlIntensity(-12)).toBe(1);
    expect(pnlIntensity(0)).toBe(0);
  });
});

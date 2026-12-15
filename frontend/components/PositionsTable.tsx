'use client';

import type { LivePosition } from '@/lib/portfolio';
import { formatMoney, formatPercent, formatQuantity } from '@/lib/format';

interface PositionsTableProps {
  positions: LivePosition[];
}

export function PositionsTable({ positions }: PositionsTableProps) {
  return (
    <section className="flex h-full min-h-0 flex-col bg-terminal-panel">
      <header className="border-b border-terminal-border px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">Positions</h2>
      </header>
      {positions.length === 0 ? (
        <div className="flex flex-1 items-center justify-center text-sm text-terminal-muted">
          No positions
        </div>
      ) : (
        <div className="min-h-0 flex-1 overflow-auto">
          <table className="w-full text-right font-mono text-xs">
            <thead className="sticky top-0 bg-terminal-panel text-terminal-muted">
              <tr className="border-b border-terminal-border">
                <th className="px-3 py-1.5 text-left font-medium">Ticker</th>
                <th className="px-3 py-1.5 font-medium">Qty</th>
                <th className="px-3 py-1.5 font-medium">Avg cost</th>
                <th className="px-3 py-1.5 font-medium">Price</th>
                <th className="px-3 py-1.5 font-medium">Unrealized P&amp;L</th>
                <th className="px-3 py-1.5 font-medium">% vs cost</th>
              </tr>
            </thead>
            <tbody>
              {positions.map((p) => {
                const tone = p.pnl >= 0 ? 'text-terminal-up' : 'text-terminal-down';
                return (
                  <tr key={p.ticker} className="border-b border-terminal-border/60 text-terminal-text">
                    <td className="px-3 py-1.5 text-left font-semibold">{p.ticker}</td>
                    <td className="px-3 py-1.5">{formatQuantity(p.quantity)}</td>
                    <td className="px-3 py-1.5">{formatMoney(p.avg_cost)}</td>
                    <td className="px-3 py-1.5">{formatMoney(p.price)}</td>
                    <td className={`px-3 py-1.5 ${tone}`}>{formatMoney(p.pnl)}</td>
                    <td className={`px-3 py-1.5 ${tone}`}>{formatPercent(p.pnlPct)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

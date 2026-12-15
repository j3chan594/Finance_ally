'use client';

import { Treemap, ResponsiveContainer } from 'recharts';
import { pnlIntensity, type LivePosition } from '@/lib/portfolio';
import { formatPercent } from '@/lib/format';

interface HeatmapProps {
  positions: LivePosition[];
}

interface Cell {
  name: string;
  size: number;
  pnlPct: number;
}

/** Green for gains, red for losses; saturates at +/-5% unrealized P&L. */
export function pnlColor(pnlPct: number): string {
  const strength = pnlIntensity(pnlPct);
  const alpha = 0.25 + 0.6 * strength;
  return pnlPct >= 0 ? `rgba(38, 162, 105, ${alpha})` : `rgba(229, 72, 77, ${alpha})`;
}

export function Heatmap({ positions }: HeatmapProps) {
  if (positions.length === 0) {
    return (
      <Panel title="Portfolio heatmap">
        <div className="flex h-full items-center justify-center text-sm text-terminal-muted">
          Buy a position to see your portfolio heatmap.
        </div>
      </Panel>
    );
  }

  const cells: Cell[] = positions.map((p) => ({
    name: p.ticker,
    size: Math.max(p.marketValue, 0.01),
    pnlPct: p.pnlPct,
  }));

  return (
    <Panel title="Portfolio heatmap">
      <ResponsiveContainer width="100%" height="100%">
        <Treemap
          data={cells}
          dataKey="size"
          stroke="#0d1117"
          isAnimationActive={false}
          content={<CellContent />}
        />
      </ResponsiveContainer>
    </Panel>
  );
}

// Recharts passes each node's geometry plus its data fields to `content`.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function CellContent(props: any) {
  const { x, y, width, height, name, pnlPct } = props;
  if (!name || width < 4 || height < 4) return null;
  const pct = typeof pnlPct === 'number' ? pnlPct : 0;
  const showLabel = width > 48 && height > 32;
  return (
    <g>
      <rect x={x} y={y} width={width} height={height} fill={pnlColor(pct)} stroke="#0d1117" />
      {showLabel && (
        <>
          <text x={x + 6} y={y + 16} fill="#e6edf3" fontSize={12} fontFamily="monospace" fontWeight={600}>
            {name}
          </text>
          <text x={x + 6} y={y + 30} fill="#e6edf3" fontSize={11} fontFamily="monospace">
            {formatPercent(pct)}
          </text>
        </>
      )}
    </g>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="flex h-full min-h-0 flex-col bg-terminal-panel">
      <header className="border-b border-terminal-border px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">{title}</h2>
      </header>
      <div className="min-h-0 flex-1 p-2">{children}</div>
    </section>
  );
}

export { Panel };

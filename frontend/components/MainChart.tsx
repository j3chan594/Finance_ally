'use client';

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatClock, formatMoney, formatPercent } from '@/lib/format';
import type { PriceUpdate } from '@/lib/types';
import type { HistoryPoint } from '@/hooks/usePriceStream';

export type ChartRange = 'live' | 'day';

interface MainChartProps {
  ticker: string | null;
  /** Live points collected since page load. */
  series: HistoryPoint[];
  /** Stored minute samples for the last 24 hours. */
  daySeries: HistoryPoint[];
  range: ChartRange;
  onRangeChange: (range: ChartRange) => void;
  update: PriceUpdate | undefined;
}

export function MainChart({ ticker, series, daySeries, range, onRangeChange, update }: MainChartProps) {
  const points = range === 'day' ? daySeries : series;
  const data = points.map((point, index) => ({ index, value: point.price, time: point.time }));
  const up = points.length < 2 || points[points.length - 1].price >= points[0].price;
  const color = up ? '#26a269' : '#e5484d';
  const emptyText =
    range === 'day'
      ? 'No stored history yet. Minute samples appear once the app has been running for a minute.'
      : ticker
        ? 'Waiting for live prices...'
        : 'Click a ticker to chart it';

  return (
    <section className="flex h-full min-h-0 flex-col bg-terminal-panel">
      <header className="flex items-baseline justify-between border-b border-terminal-border px-3 py-2">
        <div className="flex items-baseline gap-3">
          <h2 className="font-mono text-base font-semibold text-terminal-accent">
            {ticker ?? 'Select a ticker'}
          </h2>
          {update && (
            <span className="font-mono text-sm text-terminal-text">{formatMoney(update.price)}</span>
          )}
        </div>
        <div className="flex items-center gap-3">
          {update && range === 'live' && (
            <span
              className={`font-mono text-xs ${
                update.change_percent >= 0 ? 'text-terminal-up' : 'text-terminal-down'
              }`}
            >
              {formatPercent(update.change_percent)} since load
            </span>
          )}
          <div role="group" aria-label="Chart range" className="flex overflow-hidden rounded border border-terminal-border text-xs">
            {(['live', 'day'] as const).map((r) => (
              <button
                key={r}
                type="button"
                aria-pressed={range === r}
                onClick={() => onRangeChange(r)}
                className={`px-2 py-0.5 font-mono uppercase ${
                  range === r ? 'bg-terminal-raised text-terminal-accent' : 'text-terminal-muted hover:text-terminal-text'
                }`}
              >
                {r === 'live' ? 'Live' : '24h'}
              </button>
            ))}
          </div>
        </div>
      </header>
      <div className="min-h-0 flex-1 p-2">
        {ticker && points.length > 1 ? (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={color} stopOpacity={0.25} />
                  <stop offset="100%" stopColor={color} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#30363d" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="index"
                tickFormatter={(i: number) => (data[i] ? formatClock(data[i].time) : '')}
                tick={{ fill: '#8b949e', fontSize: 11 }}
                stroke="#30363d"
                minTickGap={48}
                interval="preserveStartEnd"
              />
              <YAxis
                domain={['auto', 'auto']}
                tick={{ fill: '#8b949e', fontSize: 11 }}
                tickFormatter={(v: number) => v.toFixed(2)}
                width={64}
                stroke="#30363d"
              />
              <Tooltip
                contentStyle={{ background: '#1c2330', border: '1px solid #30363d', fontSize: 12 }}
                labelFormatter={(i: number) => (data[i] ? formatClock(data[i].time) : '')}
                formatter={(v: number) => [formatMoney(v), 'Price']}
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke={color}
                strokeWidth={1.75}
                fill="url(#priceFill)"
                dot={false}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <div className="flex h-full items-center justify-center px-6 text-center text-sm text-terminal-muted">
            {emptyText}
          </div>
        )}
      </div>
    </section>
  );
}

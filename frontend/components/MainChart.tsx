'use client';

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatClock, formatMoney, formatPercent } from '@/lib/format';
import type { PriceUpdate } from '@/lib/types';
import type { HistoryPoint } from '@/hooks/usePriceStream';

interface MainChartProps {
  ticker: string | null;
  series: HistoryPoint[];
  update: PriceUpdate | undefined;
}

export function MainChart({ ticker, series, update }: MainChartProps) {
  const data = series.map((point, index) => ({ index, value: point.price, time: point.time }));
  const up = series.length < 2 || series[series.length - 1].price >= series[0].price;
  const color = up ? '#26a269' : '#e5484d';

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
        {update && (
          <span
            className={`font-mono text-xs ${
              update.change_percent >= 0 ? 'text-terminal-up' : 'text-terminal-down'
            }`}
          >
            {formatPercent(update.change_percent)} since load
          </span>
        )}
      </header>
      <div className="min-h-0 flex-1 p-2">
        {ticker && series.length > 1 ? (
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
          <div className="flex h-full items-center justify-center text-sm text-terminal-muted">
            {ticker ? 'Waiting for live prices...' : 'Click a ticker to chart it'}
          </div>
        )}
      </div>
    </section>
  );
}

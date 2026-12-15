'use client';

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { formatMoney } from '@/lib/format';
import type { Snapshot } from '@/lib/types';
import { Panel } from './Heatmap';

interface PnlChartProps {
  snapshots: Snapshot[];
}

function timeLabel(iso: string): string {
  return new Date(iso).toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

export function PnlChart({ snapshots }: PnlChartProps) {
  const data = snapshots.map((s) => ({ time: timeLabel(s.recorded_at), value: s.total_value }));
  const first = snapshots[0]?.total_value ?? 0;
  const last = snapshots[snapshots.length - 1]?.total_value ?? 0;
  const up = last >= first;

  return (
    <Panel title="Portfolio value">
      {snapshots.length === 0 ? (
        <div className="flex h-full items-center justify-center text-sm text-terminal-muted">
          No snapshots yet.
        </div>
      ) : (
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#30363d" strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="time"
              tick={{ fill: '#8b949e', fontSize: 11 }}
              stroke="#30363d"
              minTickGap={48}
              interval="preserveStartEnd"
            />
            <YAxis
              domain={['auto', 'auto']}
              tick={{ fill: '#8b949e', fontSize: 11 }}
              tickFormatter={(v: number) => v.toLocaleString('en-US', { maximumFractionDigits: 0 })}
              width={72}
              stroke="#30363d"
            />
            <Tooltip
              contentStyle={{ background: '#1c2330', border: '1px solid #30363d', fontSize: 12 }}
              formatter={(v: number) => [formatMoney(v), 'Total value']}
            />
            <Line
              type="monotone"
              dataKey="value"
              stroke={up ? '#ecad0a' : '#e5484d'}
              strokeWidth={1.75}
              dot={snapshots.length === 1}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      )}
    </Panel>
  );
}

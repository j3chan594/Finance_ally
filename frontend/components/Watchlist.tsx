'use client';

import { useState } from 'react';
import { Line, LineChart, ResponsiveContainer, YAxis } from 'recharts';
import { formatPercent } from '@/lib/format';
import { usePriceFlash, type Flash } from '@/hooks/usePriceFlash';
import type { PriceUpdate, WatchlistItem } from '@/lib/types';
import type { HistoryPoint } from '@/hooks/usePriceStream';

interface WatchlistProps {
  items: WatchlistItem[];
  latest: Record<string, PriceUpdate>;
  history: Record<string, HistoryPoint[]>;
  selected: string | null;
  onSelect: (ticker: string) => void;
  onAdd: (ticker: string) => Promise<void>;
  onRemove: (ticker: string) => Promise<void>;
  error: string | null;
}

export function Watchlist({
  items,
  latest,
  history,
  selected,
  onSelect,
  onAdd,
  onRemove,
  error,
}: WatchlistProps) {
  const [draft, setDraft] = useState('');

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const ticker = draft.trim().toUpperCase();
    if (!ticker) return;
    await onAdd(ticker);
    setDraft('');
  };

  return (
    <section className="flex h-full flex-col overflow-hidden bg-terminal-panel">
      <header className="flex items-center justify-between border-b border-terminal-border px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">
          Watchlist
        </h2>
        <span className="font-mono text-xs text-terminal-muted">{items.length}</span>
      </header>

      <form onSubmit={submit} className="flex gap-2 border-b border-terminal-border p-2">
        <input
          aria-label="Add ticker to watchlist"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Add ticker"
          maxLength={10}
          className="min-w-0 flex-1 rounded bg-terminal-bg px-2 py-1 font-mono text-sm uppercase text-terminal-text outline-none focus:ring-1 focus:ring-terminal-blue"
        />
        <button
          type="submit"
          className="rounded bg-terminal-blue px-3 py-1 text-xs font-semibold text-white hover:brightness-110"
        >
          Add
        </button>
      </form>

      {error && (
        <p role="alert" className="border-b border-terminal-border px-3 py-1 text-xs text-terminal-down">
          {error}
        </p>
      )}

      <ul className="flex-1 overflow-y-auto">
        {items.map((item) => (
          <WatchlistRow
            key={item.ticker}
            item={item}
            live={latest[item.ticker]}
            series={history[item.ticker] ?? []}
            active={item.ticker === selected}
            onSelect={() => onSelect(item.ticker)}
            onRemove={() => onRemove(item.ticker)}
          />
        ))}
      </ul>
    </section>
  );
}

interface RowProps {
  item: WatchlistItem;
  live: PriceUpdate | undefined;
  series: HistoryPoint[];
  active: boolean;
  onSelect: () => void;
  onRemove: () => void;
}

function WatchlistRow({ item, live, series, active, onSelect, onRemove }: RowProps) {
  const price = live?.price ?? item.price;
  const changePct = live?.change_percent ?? item.change_percent;
  const flash = usePriceFlash(price);

  return (
    <li
      className={`group grid cursor-pointer grid-cols-[1fr_auto] items-center gap-2 border-b border-terminal-border/60 px-3 py-2 hover:bg-terminal-raised ${
        active ? 'bg-terminal-raised' : ''
      }`}
      onClick={onSelect}
      data-testid={`watchlist-row-${item.ticker}`}
    >
      <div className="min-w-0">
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-sm font-semibold text-terminal-text">{item.ticker}</span>
          <span
            className={`font-mono text-xs ${
              (changePct ?? 0) >= 0 ? 'text-terminal-up' : 'text-terminal-down'
            }`}
          >
            {formatPercent(changePct)}
          </span>
        </div>
        <div className="mt-1 h-6 w-full">
          <Sparkline series={series} />
        </div>
      </div>
      <div className="flex flex-col items-end gap-1">
        <span
          data-testid={`price-${item.ticker}`}
          className={`rounded px-1.5 py-0.5 font-mono text-sm text-terminal-text ${flashClass(flash)}`}
        >
          {price === null || price === undefined ? '--' : price.toFixed(2)}
        </span>
        <button
          type="button"
          aria-label={`Remove ${item.ticker}`}
          onClick={(e) => {
            e.stopPropagation();
            onRemove();
          }}
          className="text-xs text-terminal-muted opacity-0 hover:text-terminal-down group-hover:opacity-100"
        >
          remove
        </button>
      </div>
    </li>
  );
}

export function flashClass(flash: Flash): string {
  if (flash === 'up') return 'flash-up';
  if (flash === 'down') return 'flash-down';
  return '';
}

function Sparkline({ series }: { series: HistoryPoint[] }) {
  if (series.length < 2) return null;
  const data = series.map((point, index) => ({ index, value: point.price }));
  const up = series[series.length - 1].price >= series[0].price;
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data}>
        <YAxis hide domain={['dataMin', 'dataMax']} />
        <Line
          type="monotone"
          dataKey="value"
          dot={false}
          isAnimationActive={false}
          stroke={up ? '#26a269' : '#e5484d'}
          strokeWidth={1.5}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

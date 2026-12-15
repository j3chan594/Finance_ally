'use client';

import { useState } from 'react';

interface TradeBarProps {
  defaultTicker: string | null;
  onTrade: (ticker: string, quantity: number, side: 'buy' | 'sell') => Promise<string | null>;
}

/** Market orders only. Returns an error message from onTrade, or null on success. */
export function TradeBar({ defaultTicker, onTrade }: TradeBarProps) {
  const [ticker, setTicker] = useState('');
  const [quantity, setQuantity] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (side: 'buy' | 'sell') => {
    const symbol = (ticker || defaultTicker || '').trim().toUpperCase();
    const qty = Number(quantity);
    if (!symbol) return setError('Enter a ticker');
    if (!Number.isFinite(qty) || qty <= 0) return setError('Enter a quantity above zero');

    setBusy(true);
    setError(null);
    const message = await onTrade(symbol, qty, side);
    setBusy(false);
    if (message) {
      setError(message);
    } else {
      setQuantity('');
    }
  };

  return (
    <form
      className="flex flex-wrap items-center gap-2 border-b border-terminal-border bg-terminal-panel px-3 py-2"
      onSubmit={(e) => {
        e.preventDefault();
        void submit('buy');
      }}
    >
      <span className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">Trade</span>
      <input
        aria-label="Trade ticker"
        value={ticker}
        onChange={(e) => setTicker(e.target.value.toUpperCase())}
        placeholder={defaultTicker ?? 'TICKER'}
        maxLength={10}
        className="w-28 rounded bg-terminal-bg px-2 py-1 font-mono text-sm uppercase text-terminal-text outline-none focus:ring-1 focus:ring-terminal-blue"
      />
      <input
        aria-label="Trade quantity"
        value={quantity}
        onChange={(e) => setQuantity(e.target.value)}
        placeholder="Qty"
        inputMode="decimal"
        className="w-28 rounded bg-terminal-bg px-2 py-1 font-mono text-sm text-terminal-text outline-none focus:ring-1 focus:ring-terminal-blue"
      />
      <button
        type="button"
        disabled={busy}
        onClick={() => void submit('buy')}
        className="rounded bg-terminal-up px-4 py-1 text-sm font-semibold text-white hover:brightness-110 disabled:opacity-50"
      >
        Buy
      </button>
      <button
        type="button"
        disabled={busy}
        onClick={() => void submit('sell')}
        className="rounded bg-terminal-down px-4 py-1 text-sm font-semibold text-white hover:brightness-110 disabled:opacity-50"
      >
        Sell
      </button>
      {error && (
        <span role="alert" className="text-xs text-terminal-down">
          {error}
        </span>
      )}
    </form>
  );
}

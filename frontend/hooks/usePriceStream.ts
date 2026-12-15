'use client';

import { useEffect, useRef, useState } from 'react';
import type { ConnectionStatus, PriceUpdate } from '@/lib/types';

export const HISTORY_LIMIT = 300;

/** One sampled price, stamped with the browser clock when it arrived. */
export interface HistoryPoint {
  time: number; // epoch milliseconds
  price: number;
}

export interface PriceStreamState {
  /** Latest update per ticker. */
  latest: Record<string, PriceUpdate>;
  /** Price history per ticker since page load, capped at HISTORY_LIMIT points. */
  history: Record<string, HistoryPoint[]>;
  status: ConnectionStatus;
}

export function appendHistory(
  history: Record<string, HistoryPoint[]>,
  ticker: string,
  price: number,
  time: number = Date.now(),
): Record<string, HistoryPoint[]> {
  const series = history[ticker] ?? [];
  const next = series.length >= HISTORY_LIMIT ? series.slice(1) : series.slice();
  next.push({ time, price });
  return { ...history, [ticker]: next };
}

/** Subscribe to GET /api/stream/prices with EventSource. Reconnects automatically. */
export function usePriceStream(url = '/api/stream/prices'): PriceStreamState {
  const [latest, setLatest] = useState<Record<string, PriceUpdate>>({});
  const [history, setHistory] = useState<Record<string, HistoryPoint[]>>({});
  const [status, setStatus] = useState<ConnectionStatus>('reconnecting');
  const pending = useRef<Record<string, PriceUpdate>>({});
  const flushScheduled = useRef(false);

  useEffect(() => {
    if (typeof EventSource === 'undefined') {
      setStatus('disconnected');
      return;
    }

    // Batch bursts of events into one render per animation frame.
    const flush = () => {
      flushScheduled.current = false;
      const batch = pending.current;
      pending.current = {};
      const tickers = Object.keys(batch);
      if (tickers.length === 0) return;
      const now = Date.now();
      setLatest((prev) => ({ ...prev, ...batch }));
      setHistory((prev) => {
        let next = prev;
        for (const t of tickers) next = appendHistory(next, t, batch[t].price, now);
        return next;
      });
    };

    const source = new EventSource(url);
    source.onopen = () => setStatus('connected');
    source.onerror = () => {
      // CLOSED means the browser gave up; CONNECTING means it is retrying.
      setStatus(source.readyState === EventSource.CLOSED ? 'disconnected' : 'reconnecting');
    };
    source.addEventListener('price', (event) => {
      const update = JSON.parse((event as MessageEvent<string>).data) as PriceUpdate;
      pending.current[update.ticker] = update;
      if (!flushScheduled.current) {
        flushScheduled.current = true;
        requestAnimationFrame(flush);
      }
    });

    return () => {
      source.close();
    };
  }, [url]);

  return { latest, history, status };
}

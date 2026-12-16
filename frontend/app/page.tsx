'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { api, ApiError } from '@/lib/api';
import { livePositions, totalValue, type PriceMap } from '@/lib/portfolio';
import type { ChatMessage, Portfolio, Snapshot, TradeResult, WatchlistItem } from '@/lib/types';
import { usePriceStream, type HistoryPoint } from '@/hooks/usePriceStream';
import { Header } from '@/components/Header';
import { Watchlist } from '@/components/Watchlist';
import { MainChart, type ChartRange } from '@/components/MainChart';
import { Heatmap } from '@/components/Heatmap';
import { PnlChart } from '@/components/PnlChart';
import { PositionsTable } from '@/components/PositionsTable';
import { TradeBar } from '@/components/TradeBar';
import { ChatPanel } from '@/components/ChatPanel';

const HISTORY_REFRESH_MS = 30_000;

function errorText(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return 'Something went wrong';
}

export default function Home() {
  const stream = usePriceStream();
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [range, setRange] = useState<ChartRange>('live');
  const [daySeries, setDaySeries] = useState<HistoryPoint[]>([]);
  const [watchError, setWatchError] = useState<string | null>(null);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [chatCollapsed, setChatCollapsed] = useState(false);
  const [pageError, setPageError] = useState<string | null>(null);

  const refreshPortfolio = useCallback(async () => {
    try {
      setPortfolio(await api.getPortfolio());
    } catch (err) {
      setPageError(errorText(err));
    }
  }, []);

  const refreshWatchlist = useCallback(async () => {
    try {
      const { watchlist: items } = await api.getWatchlist();
      setWatchlist(items);
      setSelected((current) => current ?? items[0]?.ticker ?? null);
    } catch (err) {
      setPageError(errorText(err));
    }
  }, []);

  const refreshHistory = useCallback(async () => {
    try {
      const { snapshots: rows } = await api.getHistory();
      setSnapshots(rows);
    } catch (err) {
      setPageError(errorText(err));
    }
  }, []);

  // Initial load.
  useEffect(() => {
    void refreshPortfolio();
    void refreshWatchlist();
    void refreshHistory();
    api
      .getChatHistory()
      .then(({ messages: rows }) => setMessages(rows))
      .catch(() => setMessages([]));
  }, [refreshPortfolio, refreshWatchlist, refreshHistory]);

  // 24-hour view: load stored minute samples for the selected ticker and refresh them.
  useEffect(() => {
    if (range !== 'day' || !selected) return;
    let cancelled = false;
    setDaySeries([]);
    const load = () =>
      api
        .getPriceHistory(selected)
        .then(({ samples }) => {
          if (cancelled) return;
          setDaySeries(samples.map((s) => ({ time: Date.parse(s.time), price: s.price })));
        })
        .catch((err) => {
          if (!cancelled) setPageError(errorText(err));
        });
    void load();
    const timer = setInterval(() => void load(), HISTORY_REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [range, selected]);

  // Snapshots accrue on the server every 30s; keep the P&L chart current.
  useEffect(() => {
    const timer = setInterval(() => void refreshHistory(), HISTORY_REFRESH_MS);
    return () => clearInterval(timer);
  }, [refreshHistory]);

  const prices: PriceMap = useMemo(() => {
    const map: PriceMap = {};
    for (const item of watchlist) {
      if (item.price !== null) map[item.ticker] = item.price;
    }
    for (const [ticker, update] of Object.entries(stream.latest)) {
      map[ticker] = update.price;
    }
    return map;
  }, [watchlist, stream.latest]);

  const positions = useMemo(() => livePositions(portfolio, prices), [portfolio, prices]);
  const total = totalValue(portfolio, prices);

  const afterChange = useCallback(async () => {
    await Promise.all([refreshPortfolio(), refreshHistory(), refreshWatchlist()]);
  }, [refreshPortfolio, refreshHistory, refreshWatchlist]);

  const handleTrade = useCallback(
    async (ticker: string, quantity: number, side: 'buy' | 'sell') => {
      try {
        await api.trade(ticker, quantity, side);
        await refreshPortfolio();
        await refreshHistory();
        return null;
      } catch (err) {
        return errorText(err);
      }
    },
    [refreshPortfolio, refreshHistory],
  );

  const addTicker = useCallback(
    async (ticker: string) => {
      setWatchError(null);
      try {
        await api.addWatchlist(ticker);
        await refreshWatchlist();
      } catch (err) {
        setWatchError(errorText(err));
      }
    },
    [refreshWatchlist],
  );

  const removeTicker = useCallback(
    async (ticker: string) => {
      setWatchError(null);
      try {
        await api.removeWatchlist(ticker);
        await refreshWatchlist();
        await refreshPortfolio();
      } catch (err) {
        setWatchError(errorText(err));
      }
    },
    [refreshWatchlist, refreshPortfolio],
  );

  const sendChat = useCallback(
    async (text: string) => {
      const optimistic: ChatMessage = {
        id: `local-${Date.now()}`,
        role: 'user',
        content: text,
        actions: null,
        created_at: new Date().toISOString(),
      };
      setMessages((prev) => [...prev, optimistic]);
      setChatLoading(true);
      setChatError(null);
      try {
        const reply = await api.sendChat(text);
        const assistant: ChatMessage = {
          id: `reply-${Date.now()}`,
          role: 'assistant',
          content: reply.message,
          actions: { trades: reply.trades, watchlist_changes: reply.watchlist_changes },
          created_at: new Date().toISOString(),
        };
        setMessages((prev) => [...prev, assistant]);
        await afterChange();
      } catch (err) {
        setChatError(errorText(err));
      } finally {
        setChatLoading(false);
      }
    },
    [afterChange],
  );

  // Confirm or reject a trade proposed in chat, then show the result on its message.
  const resolveTrade = useCallback(
    async (tradeId: string, action: 'confirm' | 'reject') => {
      setChatError(null);
      try {
        const updated: TradeResult =
          action === 'confirm' ? await api.confirmTrade(tradeId) : await api.rejectTrade(tradeId);
        setMessages((prev) =>
          prev.map((m) =>
            m.actions?.trades?.some((t) => t.id === updated.id)
              ? {
                  ...m,
                  actions: {
                    ...m.actions,
                    trades: m.actions.trades?.map((t) => (t.id === updated.id ? updated : t)),
                  },
                }
              : m,
          ),
        );
      } catch (err) {
        setChatError(errorText(err));
        // Another request may have resolved the trade already; reload the stored chat.
        api
          .getChatHistory()
          .then(({ messages: rows }) => setMessages(rows))
          .catch(() => undefined);
      }
      await afterChange();
    },
    [afterChange],
  );

  return (
    <div className="flex h-screen min-h-0 flex-col bg-terminal-bg text-terminal-text">
      <Header totalValue={total} cash={portfolio?.cash_balance ?? 0} status={stream.status} />
      {pageError && (
        <div role="alert" className="bg-terminal-down/20 px-4 py-1 text-xs text-terminal-down">
          {pageError}
        </div>
      )}
      <div className="grid min-h-0 flex-1 grid-cols-[260px_minmax(0,1fr)_auto] gap-px bg-terminal-border">
        <div className="min-h-0">
          <Watchlist
            items={watchlist}
            latest={stream.latest}
            history={stream.history}
            selected={selected}
            onSelect={setSelected}
            onAdd={addTicker}
            onRemove={removeTicker}
            error={watchError}
          />
        </div>

        <main className="flex min-h-0 min-w-0 flex-col gap-px">
          <div className="flex min-h-0 flex-[3] flex-col">
            <MainChart
              ticker={selected}
              series={selected ? stream.history[selected] ?? [] : []}
              daySeries={daySeries}
              range={range}
              onRangeChange={setRange}
              update={selected ? stream.latest[selected] : undefined}
            />
          </div>
          <TradeBar defaultTicker={selected} onTrade={handleTrade} />
          <div className="grid min-h-0 flex-[2] grid-cols-2 gap-px">
            <Heatmap positions={positions} />
            <PnlChart snapshots={snapshots} />
          </div>
          <div className="flex min-h-0 flex-[2] flex-col">
            <PositionsTable positions={positions} />
          </div>
        </main>

        <div className={chatCollapsed ? 'min-h-0' : 'min-h-0 w-[340px]'}>
          <ChatPanel
            messages={messages}
            loading={chatLoading}
            error={chatError}
            onSend={sendChat}
            onConfirmTrade={(id) => void resolveTrade(id, 'confirm')}
            onRejectTrade={(id) => void resolveTrade(id, 'reject')}
            collapsed={chatCollapsed}
            onToggle={() => setChatCollapsed((c) => !c)}
          />
        </div>
      </div>
    </div>
  );
}

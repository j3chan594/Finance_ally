'use client';

import { useEffect, useRef, useState } from 'react';
import type { ChatMessage, TradeResult, WatchlistResult } from '@/lib/types';

interface ChatPanelProps {
  messages: ChatMessage[];
  loading: boolean;
  error: string | null;
  onSend: (text: string) => Promise<void>;
  onConfirmTrade: (tradeId: string) => void;
  onRejectTrade: (tradeId: string) => void;
  collapsed: boolean;
  onToggle: () => void;
}

export function ChatPanel({
  messages,
  loading,
  error,
  onSend,
  onConfirmTrade,
  onRejectTrade,
  collapsed,
  onToggle,
}: ChatPanelProps) {
  const [draft, setDraft] = useState('');
  const listRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [messages, loading]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || loading) return;
    setDraft('');
    await onSend(text);
  };

  if (collapsed) {
    return (
      <button
        type="button"
        onClick={onToggle}
        className="flex h-full w-10 items-start justify-center bg-terminal-panel pt-3 text-xs font-semibold uppercase tracking-wider text-terminal-accent hover:bg-terminal-raised"
        aria-label="Expand AI chat"
      >
        AI
      </button>
    );
  }

  return (
    <section className="flex h-full min-h-0 flex-col bg-terminal-panel">
      <header className="flex items-center justify-between border-b border-terminal-border px-3 py-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-terminal-accent">FinAlly AI</h2>
        <button
          type="button"
          onClick={onToggle}
          aria-label="Collapse AI chat"
          className="text-xs text-terminal-muted hover:text-terminal-text"
        >
          hide
        </button>
      </header>

      <div ref={listRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3" data-testid="chat-log">
        {messages.length === 0 && !loading && (
          <p className="text-sm text-terminal-muted">
            Ask about your portfolio, request a trade, or ask me to manage your watchlist.
          </p>
        )}
        {messages.map((m) => (
          <ChatBubble key={m.id} message={m} onConfirmTrade={onConfirmTrade} onRejectTrade={onRejectTrade} />
        ))}
        {loading && (
          <div className="flex items-center gap-2 text-xs text-terminal-muted" data-testid="chat-loading">
            <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-terminal-accent" />
            Thinking...
          </div>
        )}
        {error && (
          <p role="alert" className="text-xs text-terminal-down">
            {error}
          </p>
        )}
      </div>

      <form onSubmit={submit} className="flex gap-2 border-t border-terminal-border p-2">
        <input
          aria-label="Chat message"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Ask FinAlly..."
          className="min-w-0 flex-1 rounded bg-terminal-bg px-2 py-1.5 text-sm text-terminal-text outline-none focus:ring-1 focus:ring-terminal-blue"
        />
        <button
          type="submit"
          disabled={loading}
          className="rounded bg-terminal-purple px-3 py-1.5 text-sm font-semibold text-white hover:brightness-110 disabled:opacity-50"
        >
          Send
        </button>
      </form>
    </section>
  );
}

interface ChatBubbleProps {
  message: ChatMessage;
  onConfirmTrade: (tradeId: string) => void;
  onRejectTrade: (tradeId: string) => void;
}

function ChatBubble({ message, onConfirmTrade, onRejectTrade }: ChatBubbleProps) {
  const isUser = message.role === 'user';
  const trades = message.actions?.trades ?? [];
  const watch = message.actions?.watchlist_changes ?? [];
  return (
    <div className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
      <div
        className={`max-w-[92%] whitespace-pre-wrap rounded px-3 py-2 text-sm ${
          isUser ? 'bg-terminal-blue/20 text-terminal-text' : 'bg-terminal-raised text-terminal-text'
        }`}
      >
        {message.content}
      </div>
      {trades.map((t, i) => (
        <TradeLine
          key={t.id ?? `t${i}`}
          trade={t}
          onConfirm={onConfirmTrade}
          onReject={onRejectTrade}
        />
      ))}
      {watch.map((w, i) => (
        <ActionLine key={`w${i}`} label={describeWatch(w)} tone={w.status === 'executed' ? 'up' : 'down'} error={w.error} />
      ))}
    </div>
  );
}

function TradeLine({
  trade,
  onConfirm,
  onReject,
}: {
  trade: TradeResult;
  onConfirm: (tradeId: string) => void;
  onReject: (tradeId: string) => void;
}) {
  const tone = toneFor(trade.status);
  const isPending = trade.status === 'pending' && !!trade.id;
  return (
    <div className="mt-1">
      <ActionLine label={describeTrade(trade)} tone={tone} error={trade.error} />
      {isPending && trade.id && (
        <div className="mt-1 flex gap-2">
          <button
            type="button"
            onClick={() => onConfirm(trade.id as string)}
            className="rounded border border-terminal-up px-2 py-0.5 text-xs font-semibold text-terminal-up hover:bg-terminal-up/10"
          >
            Confirm
          </button>
          <button
            type="button"
            onClick={() => onReject(trade.id as string)}
            className="rounded border border-terminal-border px-2 py-0.5 text-xs text-terminal-muted hover:text-terminal-text"
          >
            Reject
          </button>
        </div>
      )}
    </div>
  );
}

type Tone = 'up' | 'down' | 'muted';

function toneFor(status: TradeResult['status']): Tone {
  if (status === 'executed') return 'up';
  if (status === 'failed') return 'down';
  return 'muted';
}

function ActionLine({ label, tone, error }: { label: string; tone: Tone; error: string | null }) {
  const color = tone === 'up' ? 'text-terminal-up' : tone === 'down' ? 'text-terminal-down' : 'text-terminal-muted';
  return (
    <div className={`mt-1 font-mono text-xs ${color}`}>
      {label}
      {tone === 'down' && error ? `: ${error}` : ''}
    </div>
  );
}

export function describeTrade(t: TradeResult): string {
  const qty = Number(t.quantity).toLocaleString('en-US', { maximumFractionDigits: 4 });
  const verb = t.side.toUpperCase();
  if (t.status === 'executed' && t.price) {
    return `${verb} ${qty} ${t.ticker} @ $${t.price.toFixed(2)}`;
  }
  if (t.status === 'pending') return `${verb} ${qty} ${t.ticker} awaiting your confirmation`;
  if (t.status === 'processing') return `${verb} ${qty} ${t.ticker} executing...`;
  if (t.status === 'rejected') return `${verb} ${qty} ${t.ticker} rejected`;
  return `${verb} ${qty} ${t.ticker} failed`;
}

export function describeWatch(w: WatchlistResult): string {
  const verb = w.action === 'add' ? 'Added' : 'Removed';
  return w.status === 'executed' ? `${verb} ${w.ticker} to watchlist` : `${w.action} ${w.ticker} failed`;
}

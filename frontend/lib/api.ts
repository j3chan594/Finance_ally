import type {
  ChatMessage,
  ChatResponse,
  Portfolio,
  PriceSample,
  Snapshot,
  TradeResult,
  WatchlistItem,
} from './types';

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let code = 'http_error';
    let detail = `Request failed (${res.status})`;
    try {
      const body = (await res.json()) as { error?: string; detail?: string };
      code = body.error ?? code;
      detail = body.detail ?? detail;
    } catch {
      // Non-JSON error body; keep the generic message.
    }
    throw new ApiError(res.status, code, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  getPortfolio: () => request<Portfolio>('/api/portfolio'),
  getHistory: () => request<{ snapshots: Snapshot[] }>('/api/portfolio/history'),
  trade: (ticker: string, quantity: number, side: 'buy' | 'sell') =>
    request<{ trade: TradeResult; cash_balance: number }>('/api/portfolio/trade', {
      method: 'POST',
      body: JSON.stringify({ ticker, quantity, side }),
    }),
  getWatchlist: () => request<{ watchlist: WatchlistItem[] }>('/api/watchlist'),
  addWatchlist: (ticker: string) =>
    request<{ ticker: string }>('/api/watchlist', {
      method: 'POST',
      body: JSON.stringify({ ticker }),
    }),
  removeWatchlist: (ticker: string) =>
    request<{ ticker: string }>(`/api/watchlist/${encodeURIComponent(ticker)}`, {
      method: 'DELETE',
    }),
  getChatHistory: () => request<{ messages: ChatMessage[] }>('/api/chat/history'),
  getPriceHistory: (ticker: string) =>
    request<{ ticker: string; samples: PriceSample[] }>(
      `/api/prices/history?ticker=${encodeURIComponent(ticker)}`,
    ),
  sendChat: (message: string) =>
    request<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),
  confirmTrade: (tradeId: string) =>
    request<TradeResult>(`/api/chat/trades/${encodeURIComponent(tradeId)}/confirm`, {
      method: 'POST',
    }),
  rejectTrade: (tradeId: string) =>
    request<TradeResult>(`/api/chat/trades/${encodeURIComponent(tradeId)}/reject`, {
      method: 'POST',
    }),
};

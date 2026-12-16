export type Direction = 'up' | 'down' | 'flat';

/** One `price` event from GET /api/stream/prices. */
export interface PriceUpdate {
  ticker: string;
  price: number;
  previous_price: number;
  timestamp: number;
  change: number;
  change_percent: number;
  direction: Direction;
}

export interface Position {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price: number;
  market_value: number;
  unrealized_pnl: number;
  pct_change: number;
}

export interface Portfolio {
  cash_balance: number;
  total_value: number;
  unrealized_pnl: number;
  positions: Position[];
}

export interface WatchlistItem {
  ticker: string;
  price: number | null;
  previous_price: number | null;
  change_percent: number | null;
  direction: Direction | null;
}

export interface Snapshot {
  total_value: number;
  recorded_at: string;
}

export interface TradeRecord {
  ticker: string;
  side: 'buy' | 'sell';
  quantity: number;
  price?: number | null;
}

export interface TradeResult {
  ticker: string;
  side: 'buy' | 'sell';
  quantity: number;
  /** Set for chat-proposed trades; used to confirm or reject them. */
  id?: string;
  status: 'pending' | 'processing' | 'executed' | 'failed' | 'rejected';
  price: number | null;
  error: string | null;
}

export interface WatchlistResult {
  ticker: string;
  action: 'add' | 'remove';
  status: 'executed' | 'failed';
  error: string | null;
}

export interface ChatActions {
  trades?: TradeResult[];
  watchlist_changes?: WatchlistResult[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  actions: ChatActions | null;
  created_at: string;
}

export interface ChatResponse {
  message: string;
  trades: TradeResult[];
  watchlist_changes: WatchlistResult[];
}

export type ConnectionStatus = 'connected' | 'reconnecting' | 'disconnected';

/** One stored minute sample from GET /api/prices/history. */
export interface PriceSample {
  time: string; // ISO minute, e.g. 2026-12-15T22:26:00Z
  price: number;
}

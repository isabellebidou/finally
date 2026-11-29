export type PriceUpdate = {
  ticker: string;
  price: number;
  previous_price: number;
  timestamp: number;
  change: number;
  change_percent: number;
  direction: string;
};

export type PriceMap = Record<string, PriceUpdate>;

export type Position = {
  ticker: string;
  quantity: number;
  avg_cost: number;
  current_price: number | null;
  market_value: number;
  unrealized_pnl: number;
  pnl_percent: number;
};

export type Portfolio = {
  cash_balance: number;
  total_value: number;
  unrealized_pnl: number;
  positions: Position[];
};

export type Snapshot = { total_value: number; recorded_at: string };

export type WatchItem = { ticker: string; price: number | null };

export type ChatAction = {
  type: "trade" | "watchlist";
  ticker: string;
  status: "ok" | "error";
  error: string | null;
  side: "buy" | "sell" | null;
  quantity: number | null;
  price: number | null;
  action: "add" | "remove" | null;
};

export type ChatMessage = {
  id?: number;
  role: "user" | "assistant";
  content: string;
  actions: ChatAction[] | null;
  created_at?: string;
};

export type ConnectionStatus = "connecting" | "connected" | "reconnecting" | "disconnected";

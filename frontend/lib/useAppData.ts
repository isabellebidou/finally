"use client";

import { useCallback, useEffect, useState } from "react";
import { api, parseActions } from "./api";
import type { ChatMessage, Portfolio, Snapshot, WatchItem } from "./types";

const HISTORY_POLL_MS = 60_000;

export function useAppData() {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [history, setHistory] = useState<Snapshot[]>([]);
  const [watchlist, setWatchlist] = useState<WatchItem[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);

  const refreshPortfolio = useCallback(async () => {
    const [p, h] = await Promise.all([api.portfolio(), api.history()]);
    setPortfolio(p);
    setHistory(h);
  }, []);

  const refreshWatchlist = useCallback(async () => setWatchlist(await api.watchlist()), []);

  useEffect(() => {
    refreshPortfolio().catch(() => {});
    refreshWatchlist().catch(() => {});
    api
      .chatHistory()
      .then((ms) => setMessages(ms.map((m) => ({ ...m, actions: parseActions(m.actions) }))))
      .catch(() => {});
    const id = setInterval(() => api.history().then(setHistory).catch(() => {}), HISTORY_POLL_MS);
    return () => clearInterval(id);
  }, [refreshPortfolio, refreshWatchlist]);

  const trade = useCallback(async (ticker: string, quantity: number, side: "buy" | "sell") => {
    const res = await api.trade(ticker, quantity, side);
    setPortfolio(res.portfolio);
    api.history().then(setHistory).catch(() => {});
  }, []);

  const addTicker = useCallback(async (ticker: string) => {
    await api.addTicker(ticker);
    await refreshWatchlist();
  }, [refreshWatchlist]);

  const removeTicker = useCallback(async (ticker: string) => {
    await api.removeTicker(ticker);
    await refreshWatchlist();
  }, [refreshWatchlist]);

  const sendChat = useCallback(async (text: string) => {
    setMessages((ms) => [...ms, { role: "user", content: text, actions: null }]);
    setChatLoading(true);
    try {
      const res = await api.chat(text);
      const actions = parseActions(res.actions);
      setMessages((ms) => [...ms, { role: "assistant", content: res.message, actions }]);
      if (actions.length) await Promise.all([refreshPortfolio(), refreshWatchlist()]).catch(() => {});
    } catch (err) {
      setMessages((ms) => [...ms, { role: "assistant", content: `Sorry, the assistant is unavailable (${(err as Error).message}).`, actions: null }]);
    } finally {
      setChatLoading(false);
    }
  }, [refreshPortfolio, refreshWatchlist]);

  return { portfolio, history, watchlist, messages, chatLoading, trade, addTicker, removeTicker, sendChat };
}

"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  Treemap,
  XAxis,
  YAxis,
} from "recharts";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";

type Price = { ticker: string; price: number; previous_price: number; timestamp: number; change: number; change_percent: number; direction: "up" | "down" | "flat" };
type Position = { ticker: string; quantity: number; avg_cost: number; current_price: number | null; market_value: number; unrealized_pnl: number; pnl_percent: number };
type Portfolio = { cash_balance: number; total_value: number; unrealized_pnl: number; positions: Position[] };
type Snapshot = { total_value: number; recorded_at: string };
type WatchItem = { ticker: string; price: number | null };
type Tick = { time: number; price: number };
type Connection = "connecting" | "connected" | "reconnecting" | "offline";
type ChatAction = { type: "trade" | "watchlist"; ticker: string; status: "ok" | "error"; error: string | null; side?: string | null; quantity?: number | null; price?: number | null; action?: string | null };
type ChatMessage = { id?: number; role: "user" | "assistant"; content: string; actions?: ChatAction[] | null; created_at?: string };

const MAX_POINTS = 300;
const currency = (value: number, digits = 2) => value.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits });
const signedCurrency = (value: number) => (value >= 0 ? "+" : "−") + currency(Math.abs(value));
const pct = (value: number) => (value >= 0 ? "+" : "−") + Math.abs(value).toFixed(2) + "%";
const compactTime = (time: number | string) => new Date(typeof time === "number" ? time * 1000 : time).toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" });

async function requestJson<T>(path: string, init?: RequestInit, timeoutMs = 15000): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(path, { ...init, signal: controller.signal, headers: { "Content-Type": "application/json", ...init?.headers } });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(body?.detail ?? "Request failed (" + response.status + ")");
    }
    if (response.status === 204) return undefined as T;
    return await response.json() as T;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new Error("Request timed out. Check the app connection and try again.");
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

function Icon({ name, size = 16 }: { name: string; size?: number }) {
  const p = { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  if (name === "spark") return <svg {...p}><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/><path d="m19 16 .8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z"/></svg>;
  if (name === "plus") return <svg {...p}><path d="M12 5v14M5 12h14"/></svg>;
  if (name === "close") return <svg {...p}><path d="m18 6-12 12M6 6l12 12"/></svg>;
  if (name === "arrow") return <svg {...p}><path d="M7 17 17 7M7 7h10v10"/></svg>;
  if (name === "chart") return <svg {...p}><path d="M4 19V5M4 19h17"/><path d="m7 15 4-4 3 2 6-7"/></svg>;
  if (name === "wallet") return <svg {...p}><path d="M4 6.5A2.5 2.5 0 0 1 6.5 4H20v16H6.5A2.5 2.5 0 0 1 4 17.5v-11Z"/><path d="M4 7h16M16 13h.01"/></svg>;
  if (name === "chevron") return <svg {...p}><path d="m9 18 6-6-6-6"/></svg>;
  if (name === "send") return <svg {...p}><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg>;
  if (name === "clock") return <svg {...p}><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>;
  return <svg {...p}><circle cx="12" cy="12" r="9"/><path d="M12 8v4M12 16h.01"/></svg>;
}

function SectionTitle({ eyebrow, title, action }: { eyebrow?: string; title: string; action?: React.ReactNode }) {
  return <div className="section-title"><div>{eyebrow && <span className="eyebrow">{eyebrow}</span>}<h2>{title}</h2></div>{action}</div>;
}

function EmptyChart({ label }: { label: string }) {
  return <div className="empty-chart"><span className="empty-orbit"><i /></span><span>{label}</span></div>;
}

function HeatCell(props: any) {
  const { x, y, width, height, ticker, pnl, pnl_percent } = props;
  if (width < 2 || height < 2) return null;
  const positive = Number(pnl) >= 0;
  return <g><rect x={x + 2} y={y + 2} width={Math.max(0, width - 4)} height={Math.max(0, height - 4)} rx="9" fill={positive ? "rgba(50,177,133,.2)" : "rgba(232,93,93,.2)"} stroke={positive ? "rgba(60,190,145,.28)" : "rgba(232,93,93,.3)"}/>{width > 76 && height > 44 && <><text x={x + 14} y={y + 25} fill="#ecf1f8" fontSize="12" fontWeight="700">{ticker}</text>{height > 66 && <text x={x + 14} y={y + 45} fill={positive ? "#60d6a5" : "#ff8585"} fontSize="11">{pct(Number(pnl_percent))}</text>}</>}</g>;
}

export default function Home() {
  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [watchlist, setWatchlist] = useState<WatchItem[]>([]);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [prices, setPrices] = useState<Record<string, Price>>({});
  const [openedAt, setOpenedAt] = useState<Record<string, number>>({});
  const [series, setSeries] = useState<Record<string, Tick[]>>({});
  const [flashes, setFlashes] = useState<Record<string, string>>({});
  const [connection, setConnection] = useState<Connection>("connecting");
  const [selected, setSelected] = useState("AAPL");
  const [tickerInput, setTickerInput] = useState("");
  const [tradeTicker, setTradeTicker] = useState("AAPL");
  const [quantity, setQuantity] = useState("1");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [chatAvailable, setChatAvailable] = useState<boolean | null>(null);
  const [chatConfigured, setChatConfigured] = useState<boolean | null>(null);
  const [chatDraft, setChatDraft] = useState("");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatBusy, setChatBusy] = useState(false);
  const [chatOpen, setChatOpen] = useState(true);
  const chatBody = useRef<HTMLDivElement>(null);
  const timers = useRef<Record<string, ReturnType<typeof setTimeout>>>({});

  useEffect(() => {
    let active = true;
    Promise.all([requestJson<Portfolio>("/api/portfolio"), requestJson<WatchItem[]>("/api/watchlist"), requestJson<Snapshot[]>("/api/portfolio/history")])
      .then(([nextPortfolio, nextWatchlist, nextSnapshots]) => {
        if (!active) return;
        setPortfolio(nextPortfolio);
        setWatchlist(nextWatchlist);
        setSnapshots(nextSnapshots);
        if (nextWatchlist[0]) { setSelected(nextWatchlist[0].ticker); setTradeTicker(nextWatchlist[0].ticker); }
      })
      .catch((error: Error) => setNotice(error.message));

    const stream = new EventSource("/api/stream/prices");
    stream.onopen = () => setConnection("connected");
    stream.onerror = () => setConnection("reconnecting");
    stream.onmessage = (event) => {
      try {
        const updates = JSON.parse(event.data) as Record<string, Price>;
        setConnection("connected");
        setPrices((current) => ({ ...current, ...updates }));
        setOpenedAt((current) => {
          const next = { ...current };
          for (const [ticker, update] of Object.entries(updates)) next[ticker] ??= update.price;
          return next;
        });
        setSeries((current) => {
          const next = { ...current };
          for (const [ticker, update] of Object.entries(updates)) {
            const points = next[ticker] ?? [];
            if (points.at(-1)?.price !== update.price) next[ticker] = [...points, { time: update.timestamp, price: update.price }].slice(-MAX_POINTS);
          }
          return next;
        });
        setFlashes((current) => {
          const next = { ...current };
          for (const [ticker, update] of Object.entries(updates)) {
            if (update.direction !== "flat") {
              next[ticker] = update.direction;
              clearTimeout(timers.current[ticker]);
              timers.current[ticker] = setTimeout(() => setFlashes((state) => ({ ...state, [ticker]: "" })), 550);
            }
          }
          return next;
        });
      } catch { setConnection("reconnecting"); }
    };
    Promise.all([requestJson<ChatMessage[]>("/api/chat"), requestJson<{ configured: boolean }>("/api/chat/status")])
      .then(([messages, status]) => { setChatMessages(messages); setChatConfigured(status.configured); setChatAvailable(true); })
      .catch(() => setChatAvailable(false));
    return () => { active = false; stream.close(); Object.values(timers.current).forEach(clearTimeout); };
  }, []);

  useEffect(() => { chatBody.current?.scrollTo({ top: chatBody.current.scrollHeight, behavior: "smooth" }); }, [chatMessages, chatBusy]);

  const livePositions = useMemo(() => (portfolio?.positions ?? []).map((position) => {
    const price = prices[position.ticker]?.price ?? position.current_price ?? position.avg_cost;
    const marketValue = position.quantity * price;
    const pnl = marketValue - position.quantity * position.avg_cost;
    const cost = position.quantity * position.avg_cost;
    return { ...position, current_price: price, market_value: marketValue, unrealized_pnl: pnl, pnl_percent: cost ? pnl / cost * 100 : 0 };
  }), [portfolio, prices]);
  const liveTotal = (portfolio?.cash_balance ?? 0) + livePositions.reduce((sum, p) => sum + p.market_value, 0);
  const livePnl = livePositions.reduce((sum, p) => sum + p.unrealized_pnl, 0);
  const selectedSeries = series[selected] ?? [];
  const livePrice = prices[selected]?.price ?? watchlist.find((item) => item.ticker === selected)?.price;
  const liveChange = livePrice != null && openedAt[selected] != null ? livePrice - openedAt[selected] : 0;
  const liveChangePercent = openedAt[selected] ? liveChange / openedAt[selected] * 100 : 0;
  const chartSnapshots = snapshots.length ? snapshots : portfolio ? [{ total_value: liveTotal, recorded_at: new Date().toISOString() }] : [];
  const selectedProfile = watchlist.some((item) => item.ticker === selected) || livePositions.some((p) => p.ticker === selected);

  async function refreshPortfolio() {
    const [nextPortfolio, nextSnapshots] = await Promise.all([requestJson<Portfolio>("/api/portfolio"), requestJson<Snapshot[]>("/api/portfolio/history")]);
    setPortfolio(nextPortfolio); setSnapshots(nextSnapshots);
  }
  async function addTicker(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const ticker = tickerInput.trim().toUpperCase();
    if (!ticker) return;
    try {
      const added = await requestJson<WatchItem>("/api/watchlist", { method: "POST", body: JSON.stringify({ ticker }) });
      setWatchlist((items) => items.some((item) => item.ticker === added.ticker) ? items : [...items, added].sort((a, b) => a.ticker.localeCompare(b.ticker)));
      setSelected(added.ticker); setTradeTicker(added.ticker); setTickerInput(""); setNotice(added.ticker + " added to your watchlist");
    } catch (error) { setNotice((error as Error).message); }
  }
  async function removeTicker(ticker: string) {
    try {
      await requestJson<void>("/api/watchlist/" + ticker, { method: "DELETE" });
      setWatchlist((items) => items.filter((item) => item.ticker !== ticker));
      if (selected === ticker) setSelected(watchlist.find((item) => item.ticker !== ticker)?.ticker ?? "AAPL");
      setNotice(ticker + " removed from your watchlist");
    } catch (error) { setNotice((error as Error).message); }
  }
  async function submitTrade(side: "buy" | "sell") {
    const tradeQuantity = Number(quantity);
    if (!tradeTicker || !Number.isFinite(tradeQuantity) || tradeQuantity <= 0) { setNotice("Enter a ticker and a positive share quantity"); return; }
    setBusy(true);
    try {
      const result = await requestJson<{ trade: { ticker: string; side: string; quantity: number; price: number } }>("/api/portfolio/trade", { method: "POST", body: JSON.stringify({ ticker: tradeTicker.toUpperCase(), quantity: tradeQuantity, side }) });
      setNotice((side === "buy" ? "Bought " : "Sold ") + result.trade.quantity + " " + result.trade.ticker + " at " + currency(result.trade.price));
      setBusy(false);
      refreshPortfolio().catch((error: Error) => setNotice("Order filled, but the portfolio view could not refresh: " + error.message));
    } catch (error) { setNotice((error as Error).message); }
    finally { setBusy(false); }
  }
  async function submitChat(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const message = chatDraft.trim();
    if (!message || chatBusy) return;
    setChatDraft(""); setChatBusy(true);
    setChatMessages((messages) => [...messages, { role: "user", content: message }]);
    try {
      const result = await requestJson<{ message: string; actions: ChatAction[] }>("/api/chat", { method: "POST", body: JSON.stringify({ message }) }, 35000);
      setChatMessages((messages) => [...messages, { role: "assistant", content: result.message, actions: result.actions }]);
      if (result.actions.some((action) => action.status === "ok" && action.type === "trade")) refreshPortfolio().catch((error: Error) => setNotice("Trade completed, but the portfolio view could not refresh: " + error.message));
      if (result.actions.some((action) => action.status === "ok" && action.type === "watchlist")) requestJson<WatchItem[]>("/api/watchlist").then(setWatchlist).catch(() => undefined);
    } catch (error) {
      setChatMessages((messages) => [...messages, { role: "assistant", content: (error as Error).message }]);
    } finally { setChatBusy(false); }
  }

  return (
    <main className="terminal-shell">
      <header className="topbar">
        <div className="brand-lockup"><div className="brand-mark">F<span>.</span></div><div><div className="brand-name">FinAlly</div><div className="brand-subtitle">MARKET WORKSTATION</div></div></div>
        <div className="topbar-center"><span className="market-tag"><i /> PAPER MARKET</span><span className="date-label">US EQUITIES <b>·</b> LIVE SESSION</span></div>
        <div className="topbar-right"><span className={"connection " + connection}><i />{connection === "connected" ? "Live" : connection === "connecting" ? "Connecting" : connection === "offline" ? "Offline" : "Reconnecting"}</span><button className="icon-button" aria-label="Toggle AI assistant" onClick={() => setChatOpen((open) => !open)}><Icon name="spark" /></button><div className="avatar">FA</div></div>
      </header>

      <div className="workspace">
        <aside className="watchlist-panel panel">
          <div className="panel-heading watch-heading"><SectionTitle eyebrow="YOUR MARKET" title="Watchlist" action={<span className="count-pill">{watchlist.length}</span>} /></div>
          <form className="add-symbol" onSubmit={addTicker}><Icon name="plus" /><input aria-label="Add ticker" placeholder="Add symbol…" value={tickerInput} onChange={(e) => setTickerInput(e.target.value)} maxLength={5}/><button type="submit" aria-label="Add ticker"><Icon name="arrow" size={14}/></button></form>
          <div className="watchlist-labels"><span>ASSET</span><span>PRICE / SINCE OPEN</span></div>
          <div className="watchlist-scroll">
            {watchlist.map((item) => {
              const price = prices[item.ticker]?.price ?? item.price;
              const baseline = openedAt[item.ticker];
              const change = baseline && price != null ? (price - baseline) / baseline * 100 : 0;
              const points = series[item.ticker] ?? [];
              const rising = (prices[item.ticker]?.direction ?? "flat") !== "down";
              return <div className={"watch-row " + (selected === item.ticker ? "selected" : "")} key={item.ticker}>
                <button className="watch-select" onClick={() => { setSelected(item.ticker); setTradeTicker(item.ticker); }}><span className={"ticker-badge ticker-" + item.ticker.slice(0, 1).toLowerCase()}>{item.ticker.slice(0, 1)}</span><span className="ticker-meta"><b>{item.ticker}</b><small>{item.ticker === "AAPL" ? "Apple Inc." : item.ticker === "NVDA" ? "NVIDIA Corp." : item.ticker === "MSFT" ? "Microsoft" : "US equity"}</small></span></button>
                <div className="watch-market"><div className={"watch-price " + (flashes[item.ticker] ? "flash-" + flashes[item.ticker] : "")}>{price == null ? "—" : currency(price)}</div><div className="watch-bottom"><span className={change >= 0 ? "positive" : "negative"}>{baseline ? pct(change) : "—"}</span><div className="sparkline">{points.length > 1 && <ResponsiveContainer width="100%" height="100%"><LineChart data={points}><Line type="monotone" dataKey="price" stroke={rising ? "#54c99b" : "#ed7777"} strokeWidth={1.5} dot={false} isAnimationActive={false}/></LineChart></ResponsiveContainer>}</div></div></div>
                <button className="watch-remove" aria-label={"Remove " + item.ticker} onClick={() => removeTicker(item.ticker)}><Icon name="close" size={13}/></button>
              </div>;
            })}
            {!watchlist.length && <div className="empty-list">Your watchlist is clear.<br/>Add a ticker to get started.</div>}
          </div>
          <div className="watchlist-footer"><span className="live-dot"/> Prices update from the live feed</div>
        </aside>

        <section className="main-column">
          <section className="overview-grid">
            <div className="metric-card portfolio-card"><div className="metric-label"><span>PORTFOLIO VALUE</span><Icon name="wallet" size={15}/></div><div className="metric-value">{portfolio ? currency(liveTotal) : "—"}</div><div className="metric-sub"><span className={livePnl >= 0 ? "positive" : "negative"}>{signedCurrency(livePnl)} ({portfolio ? pct(liveTotal ? livePnl / liveTotal * 100 : 0) : "—"})</span><span className="subtle">UNREALIZED P&amp;L</span></div><div className="metric-decoration"><i/><i/><i/><i/><i/><i/><i/></div></div>
            <div className="metric-card"><div className="metric-label"><span>AVAILABLE CASH</span><Icon name="wallet" size={15}/></div><div className="metric-value">{portfolio ? currency(portfolio.cash_balance) : "—"}</div><div className="metric-sub"><span className="neutral">PAPER ACCOUNT</span><span className="subtle">USD</span></div></div>
            <div className="metric-card"><div className="metric-label"><span>OPEN POSITIONS</span><Icon name="chart" size={15}/></div><div className="metric-value">{String(livePositions.length).padStart(2, "0")}</div><div className="metric-sub"><span className="neutral">{livePositions.length ? livePositions.length + " assets held" : "No active holdings"}</span><span className="subtle">POSITIONS</span></div></div>
          </section>

          <div className="price-trading-row">
          <section className="panel hero-chart">
            <div className="chart-header"><div className="asset-title"><div className="asset-icon">{selected.slice(0, 1)}</div><div><div className="asset-name-row"><h1>{selected}</h1><span className="asset-market">NASDAQ</span></div><span className="asset-company">{selected === "AAPL" ? "Apple Inc." : selected === "NVDA" ? "NVIDIA Corporation" : selected === "MSFT" ? "Microsoft Corporation" : selected + " · United States"}</span></div></div>
              <div className="selected-price"><strong>{livePrice == null ? "—" : currency(livePrice)}</strong><span className={liveChange >= 0 ? "positive" : "negative"}>{livePrice == null ? "Waiting for first tick" : signedCurrency(liveChange) + " (" + pct(liveChangePercent) + ") since page load"}</span></div>
            </div>
            <div className="chart-toolbar"><div className="chart-legend"><span className="legend-line"/> PRICE HISTORY <small>· SINCE PAGE LOAD</small></div><div className="range-tabs"><button className="active">LIVE</button><button disabled>1D</button><button disabled>1W</button><button disabled>1M</button></div></div>
            <div className="hero-chart-area">{selectedSeries.length > 1 ? <ResponsiveContainer width="100%" height="100%"><AreaChart data={selectedSeries} margin={{ top: 8, right: 2, left: 0, bottom: 0 }}><defs><linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#35bd90" stopOpacity={0.25}/><stop offset="100%" stopColor="#35bd90" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#202b3a" vertical={false} strokeDasharray="3 6"/><XAxis dataKey="time" tickFormatter={compactTime} tick={{ fill: "#758399", fontSize: 10 }} axisLine={false} tickLine={false} minTickGap={45}/><YAxis orientation="right" domain={["auto", "auto"]} tickFormatter={(value: number) => "$" + value.toFixed(0)} tick={{ fill: "#758399", fontSize: 10 }} axisLine={false} tickLine={false} width={55}/><Tooltip labelFormatter={(value) => compactTime(Number(value))} formatter={(value) => [currency(Number(value)), "Price"]} contentStyle={{ background: "#111a27", border: "1px solid #29364a", borderRadius: 8, color: "#e8edf5", fontSize: 12 }}/><Area type="monotone" dataKey="price" stroke="#45c99b" strokeWidth={2} fill="url(#priceFill)" dot={false} isAnimationActive={false}/></AreaChart></ResponsiveContainer> : <EmptyChart label={selectedProfile ? "Gathering live price history" : "Select a watched or held ticker"}/>}</div>
            <div className="chart-foot"><span><Icon name="clock" size={13}/> {selectedSeries.length} ticks accumulated</span><span>STREAMING VIA SSE <i className={connection === "connected" ? "" : "muted-dot"}/></span></div>
          </section>
          <section className="trade-panel panel" id="trade-bar"><div className="trade-title"><div className="trade-icon"><Icon name="chart"/></div><div><b>Place an order</b><small>Market order · Instant paper fill</small></div></div><div className="trade-inputs"><label><span>SYMBOL</span><input value={tradeTicker} maxLength={5} onChange={(e) => setTradeTicker(e.target.value.toUpperCase())}/></label><label><span>SHARES</span><input type="number" min="0.000001" step="any" value={quantity} onChange={(e) => setQuantity(e.target.value)}/></label><div className="trade-buttons"><button className="buy-button" disabled={busy} onClick={() => submitTrade("buy")}>{busy ? "WORKING…" : "BUY"}</button><button className="sell-button" disabled={busy} onClick={() => submitTrade("sell")}>{busy ? "WORKING…" : "SELL"}</button></div></div></section>
          </div>

          <section className="lower-grid">
            <div className="panel heatmap-panel"><div className="panel-heading"><SectionTitle eyebrow="ALLOCATION" title="Portfolio map" action={<span className="muted-label">SIZE · MARKET VALUE</span>}/></div>
              {livePositions.length ? <div className="heatmap"><ResponsiveContainer width="100%" height="100%"><Treemap data={livePositions.map((p) => ({ name: p.ticker, ticker: p.ticker, size: Math.max(p.market_value, 1), pnl: p.unrealized_pnl, pnl_percent: p.pnl_percent }))} dataKey="size" aspectRatio={1.75} content={<HeatCell/>} isAnimationActive={false}/></ResponsiveContainer></div> : <div className="empty-state"><span className="empty-icon"><Icon name="chart" size={18}/></span><b>No positions yet</b><span>Your holdings will appear here, sized by portfolio weight.</span></div>}
              <div className="heatmap-legend"><span><i className="legend-green"/> GAINING</span><span><i className="legend-red"/> LOSING</span><span>COLOR = UNREALIZED P&amp;L</span></div>
            </div>
            <div className="panel performance-panel"><div className="panel-heading"><SectionTitle eyebrow="ACCOUNT PERFORMANCE" title="Portfolio value" action={<span className="tiny-live"><i/> VALUE</span>}/></div><div className="performance-summary"><strong>{currency(liveTotal)}</strong><span className={livePnl >= 0 ? "positive" : "negative"}>{signedCurrency(livePnl)}</span></div>
              <div className="performance-chart">{chartSnapshots.length ? <ResponsiveContainer width="100%" height="100%"><LineChart data={chartSnapshots} margin={{ top: 8, right: 0, left: 0, bottom: 0 }}><CartesianGrid stroke="#202b3a" vertical={false} strokeDasharray="3 6"/><XAxis dataKey="recorded_at" tickFormatter={(value) => compactTime(value)} tick={{ fill: "#758399", fontSize: 9 }} axisLine={false} tickLine={false} minTickGap={35}/><YAxis hide domain={["auto", "auto"]}/><Tooltip labelFormatter={(value) => compactTime(String(value))} formatter={(value) => [currency(Number(value)), "Portfolio"]} contentStyle={{ background: "#111a27", border: "1px solid #29364a", borderRadius: 8, color: "#e8edf5", fontSize: 11 }}/><Line type="monotone" dataKey="total_value" stroke="#6e9eff" strokeWidth={2} dot={false} isAnimationActive={false}/></LineChart></ResponsiveContainer> : <EmptyChart label="Portfolio history starts after your first trade"/>}</div>
              <div className="performance-foot"><span><i className="blue-dot"/> TOTAL VALUE</span><span>{snapshots.length} SAVED POINTS</span></div>
            </div>
          </section>

          <section className="panel positions-panel"><div className="panel-heading positions-heading"><SectionTitle eyebrow="YOUR CAPITAL" title="Positions" action={<span className="count-pill">{livePositions.length}</span>}/></div><div className="table-wrap"><table><thead><tr><th>ASSET</th><th>SHARES</th><th>AVG. COST</th><th>MARKET PRICE</th><th>MARKET VALUE</th><th>UNREALIZED P&amp;L</th><th/></tr></thead><tbody>
            {livePositions.map((position) => <tr key={position.ticker}><td><button className="table-asset" onClick={() => setSelected(position.ticker)}><span className="mini-logo">{position.ticker.slice(0, 1)}</span><b>{position.ticker}</b></button></td><td>{position.quantity.toLocaleString("en-US", { maximumFractionDigits: 6 })}</td><td>{currency(position.avg_cost)}</td><td>{currency(position.current_price ?? 0)}</td><td>{currency(position.market_value)}</td><td><span className={position.unrealized_pnl >= 0 ? "positive" : "negative"}>{signedCurrency(position.unrealized_pnl)} <small>({pct(position.pnl_percent)})</small></span></td><td><button className="sell-shortcut" onClick={() => { setTradeTicker(position.ticker); setQuantity(String(position.quantity)); document.getElementById("trade-bar")?.scrollIntoView({ behavior: "smooth", block: "center" }); }}>TRADE</button></td></tr>)}
            {!livePositions.length && <tr><td colSpan={7}><div className="table-empty">Your account is ready. Place a paper trade to open your first position.</div></td></tr>}
          </tbody></table></div></section>

          {notice && <button className="notice" onClick={() => setNotice("")}><span>{notice}</span><Icon name="close" size={13}/></button>}
        </section>

        <aside className={"assistant-panel panel " + (chatOpen ? "open" : "closed")}>
          <div className="assistant-head"><div className="assistant-avatar"><Icon name="spark" size={17}/></div><div className="assistant-title"><b>FinAlly AI</b><span><i className={chatAvailable && chatConfigured ? "" : "offline-dot"}/>{chatAvailable === false ? "ASSISTANT OFFLINE" : chatConfigured ? "READY TO ASSIST" : chatAvailable ? "OPENROUTER KEY REQUIRED" : "CONNECTING"}</span></div><button className="collapse-chat" aria-label="Collapse assistant" onClick={() => setChatOpen(false)}><Icon name="chevron"/></button></div>
          <div className="assistant-context"><span>PORTFOLIO CONTEXT</span><b>{currency(liveTotal)}</b><small>{livePositions.length} positions <i/> {currency(portfolio?.cash_balance ?? 0)} cash</small></div>
          <div className="chat-body" ref={chatBody}><div className="day-divider"><span>CONVERSATION</span></div>
            {chatAvailable === false && <div className="chat-unavailable"><Icon name="info" size={14}/><span>The chat service could not be reached. Check the backend connection and try again.</span></div>}
            {chatAvailable && chatConfigured === false && <div className="chat-unavailable"><Icon name="info" size={14}/><span>Add OPENROUTER_API_KEY to the project root .env file and restart the app to enable AI responses. Chat history is available meanwhile.</span></div>}
            {chatMessages.length === 0 && <div className="assistant-message"><div className="message-badge"><Icon name="spark" size={13}/></div><div><div className="message-meta">FINALLY AI</div><p>Welcome to your workstation. I can review your portfolio and market activity.</p><p>Ask for a position summary, or tell me how you want to manage your paper trades.</p></div></div>}
            {chatMessages.map((message, index) => <div className={message.role === "user" ? "user-message" : "assistant-message"} key={message.id ?? `${message.role}-${index}`}>
              {message.role === "assistant" && <div className="message-badge"><Icon name="spark" size={13}/></div>}
              <div>{message.role === "assistant" && <div className="message-meta">FINALLY AI</div>}<p>{message.content}</p>
                {message.actions?.map((action, actionIndex) => <div className={"chat-action " + action.status} key={actionIndex}>{action.status === "ok" ? action.type === "trade" ? `${action.side?.toUpperCase()} ${action.quantity} ${action.ticker} at ${currency(action.price ?? 0)}` : `${action.action === "add" ? "Added" : "Removed"} ${action.ticker} ${action.action === "add" ? "to" : "from"} watchlist` : `${action.type === "trade" ? `${action.side} ${action.ticker}` : `${action.action} ${action.ticker}`} failed: ${action.error}`}</div>)}
              </div>
            </div>)}
            {chatBusy && <div className="assistant-message chat-thinking"><div className="message-badge"><Icon name="spark" size={13}/></div><div><div className="message-meta">FINALLY AI</div><p>Thinking…</p></div></div>}
            {chatMessages.length === 0 && <><div className="suggestion-label">QUICK PROMPTS</div><button className="suggestion" onClick={() => setChatDraft("Summarize my portfolio exposure")}>Summarize my portfolio exposure <Icon name="chevron" size={13}/></button><button className="suggestion" onClick={() => setChatDraft("What is driving my P&L today?")}>What is driving my P&amp;L? <Icon name="chevron" size={13}/></button></>}
          </div>
          <form className="chat-composer" onSubmit={submitChat}><textarea aria-label="Message FinAlly AI" placeholder={chatAvailable ? "Ask about your portfolio…" : "Connecting to chat…"} value={chatDraft} onChange={(e) => setChatDraft(e.target.value)} disabled={chatAvailable !== true || chatBusy} rows={2}/><div className="composer-bottom"><span><i/> PAPER TRADING</span><button aria-label="Send message" disabled={chatAvailable !== true || !chatDraft.trim() || chatBusy}><Icon name="send" size={15}/></button></div></form>
          <div className="assistant-disclaimer">AI responses are for informational purposes. All trades use simulated funds.</div>
        </aside>
      </div>
      {!chatOpen && <button className="reopen-chat" onClick={() => setChatOpen(true)}><Icon name="spark"/> Ask FinAlly</button>}
      <footer className="footer-bar"><span>FINALLY <b>v0.1</b></span><span>MARKET DATA IS SIMULATED UNLESS A MASSIVE API KEY IS CONFIGURED</span><span>BUILT FOR PAPER TRADING</span></footer>
    </main>
  );
}


"use client";

import { useEffect, useRef, useState } from "react";
import type { ChatMessage } from "@/lib/types";
import { ChatActionItem } from "./ChatAction";

type Props = {
  messages: ChatMessage[];
  loading: boolean;
  onSend: (text: string) => void;
};

export function ChatPanel({ messages, loading, onSend }: Props) {
  const [open, setOpen] = useState(true);
  const [text, setText] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ block: "end" });
  }, [messages.length, loading]);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const t = text.trim();
    if (!t || loading) return;
    onSend(t);
    setText("");
  }

  if (!open) {
    return (
      <aside className="flex w-10 flex-col items-center border-l border-border bg-panel py-3">
        <button data-testid="chat-toggle" onClick={() => setOpen(true)} className="text-accent [writing-mode:vertical-rl]" aria-label="Open assistant">
          AI ASSISTANT
        </button>
      </aside>
    );
  }

  return (
    <aside data-testid="chat-panel" className="flex w-[360px] shrink-0 flex-col border-l border-border bg-panel">
      <div className="flex items-center justify-between border-b border-border px-3 py-2">
        <h2 className="panel-title">
          <span className="text-accent">AI</span> Assistant
        </h2>
        <button data-testid="chat-toggle" onClick={() => setOpen(false)} className="text-muted hover:text-text" aria-label="Collapse assistant">
          &raquo;
        </button>
      </div>
      <div data-testid="chat-messages" className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3">
        {messages.length === 0 && !loading && (
          <p className="text-muted">Ask about your portfolio, or tell me to trade. Try &quot;buy 5 NVDA&quot;.</p>
        )}
        {messages.map((m, i) => (
          <div key={m.id ?? `m${i}`} data-testid="chat-message" data-role={m.role} className={m.role === "user" ? "flex justify-end" : ""}>
            <div className={`max-w-[90%] whitespace-pre-wrap rounded px-3 py-2 ${m.role === "user" ? "bg-primary/20 text-text" : "bg-panel-2"}`}>
              {m.content}
              {m.actions?.map((a, j) => <ChatActionItem key={j} action={a} />)}
            </div>
          </div>
        ))}
        {loading && (
          <div data-testid="chat-loading" className="flex items-center gap-1 text-muted">
            <span className="dot-pulse h-1.5 w-1.5 rounded-full bg-accent" />
            <span className="dot-pulse h-1.5 w-1.5 rounded-full bg-accent [animation-delay:200ms]" />
            <span className="dot-pulse h-1.5 w-1.5 rounded-full bg-accent [animation-delay:400ms]" />
            <span className="ml-1">Thinking...</span>
          </div>
        )}
        <div ref={endRef} />
      </div>
      <form onSubmit={submit} className="flex gap-2 border-t border-border p-2">
        <input
          data-testid="chat-input"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Message FinAlly..."
          className="min-w-0 flex-1 rounded border border-border bg-bg px-2 py-1.5 outline-none focus:border-primary"
        />
        <button data-testid="chat-send" type="submit" disabled={loading || !text.trim()} className="rounded bg-secondary px-3 py-1.5 font-semibold text-white hover:brightness-110 disabled:opacity-50">
          Send
        </button>
      </form>
    </aside>
  );
}

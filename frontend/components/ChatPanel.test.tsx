import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { ChatMessage } from "@/lib/types";
import { ChatPanel } from "./ChatPanel";

const messages: ChatMessage[] = [
  { id: 1, role: "user", content: "buy apple", actions: null },
  {
    id: 2,
    role: "assistant",
    content: "Buying 1 AAPL.",
    actions: [
      { type: "trade", ticker: "AAPL", status: "ok", error: null, side: "buy", quantity: 1, price: 190.5, action: null },
      { type: "trade", ticker: "TSLA", status: "error", error: "Insufficient cash", side: "buy", quantity: 999, price: null, action: null },
      { type: "watchlist", ticker: "PYPL", status: "ok", error: null, side: null, quantity: null, price: null, action: "add" },
    ],
  },
];

describe("ChatPanel", () => {
  it("renders messages with inline actions and errors", () => {
    render(<ChatPanel messages={messages} loading={false} onSend={() => {}} />);
    expect(screen.getAllByTestId("chat-message")).toHaveLength(2);
    const actions = screen.getAllByTestId("chat-action");
    expect(actions[0]).toHaveTextContent("BUY 1 AAPL @ 190.50");
    expect(actions[1]).toHaveAttribute("data-status", "error");
    expect(actions[1]).toHaveTextContent("Insufficient cash");
    expect(actions[2]).toHaveTextContent("Added PYPL to watchlist");
  });

  it("shows loading indicator and disables send", () => {
    render(<ChatPanel messages={[]} loading onSend={() => {}} />);
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getByTestId("chat-send")).toBeDisabled();
  });

  it("sends trimmed text and clears input", async () => {
    const onSend = vi.fn();
    render(<ChatPanel messages={[]} loading={false} onSend={onSend} />);
    const input = screen.getByTestId("chat-input");
    await userEvent.type(input, "  hello  {enter}");
    expect(onSend).toHaveBeenCalledWith("hello");
    expect(input).toHaveValue("");
  });

  it("collapses and reopens", async () => {
    render(<ChatPanel messages={[]} loading={false} onSend={() => {}} />);
    await userEvent.click(screen.getByTestId("chat-toggle"));
    expect(screen.queryByTestId("chat-panel")).not.toBeInTheDocument();
    await userEvent.click(screen.getByTestId("chat-toggle"));
    expect(screen.getByTestId("chat-panel")).toBeInTheDocument();
  });
});

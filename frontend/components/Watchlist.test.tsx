import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { applyTick, emptyPriceState } from "@/lib/priceState";
import { FLASH_MS } from "./useFlash";
import { Watchlist } from "./Watchlist";
import { WatchlistRow } from "./WatchlistRow";

const row = (price: number) => (
  <table>
    <tbody>
      <WatchlistRow ticker="AAPL" price={price} changePct={0} points={[]} selected={false} onSelect={() => {}} onRemove={() => {}} />
    </tbody>
  </table>
);

describe("WatchlistRow flash", () => {
  it("flashes up then clears", () => {
    vi.useFakeTimers();
    const { rerender } = render(row(100));
    const cell = screen.getByTestId("watchlist-price-AAPL");
    expect(cell.className).not.toMatch(/flash-(up|down)/);
    rerender(row(101));
    expect(cell).toHaveClass("flash-up");
    act(() => vi.advanceTimersByTime(FLASH_MS + 1));
    expect(cell).not.toHaveClass("flash-up");
    rerender(row(99));
    expect(cell).toHaveClass("flash-down");
    vi.useRealTimers();
  });
});

describe("Watchlist", () => {
  const prices = applyTick(emptyPriceState, {
    AAPL: { ticker: "AAPL", price: 190, previous_price: 189, timestamp: 1, change: 1, change_percent: 0.5, direction: "up" },
  });

  it("renders rows with live prices and falls back to --", () => {
    render(
      <Watchlist
        items={[{ ticker: "AAPL", price: 1 }, { ticker: "ZZZ", price: null }]}
        prices={prices}
        selected="AAPL"
        onSelect={() => {}}
        onAdd={async () => {}}
        onRemove={async () => {}}
      />,
    );
    expect(screen.getByTestId("watchlist-price-AAPL")).toHaveTextContent("190.00");
    expect(screen.getByTestId("watchlist-price-ZZZ")).toHaveTextContent("--");
  });

  it("adds an uppercased ticker and removes a row", async () => {
    const onAdd = vi.fn(async () => {});
    const onRemove = vi.fn(async () => {});
    render(
      <Watchlist items={[{ ticker: "AAPL", price: 1 }]} prices={prices} selected={null} onSelect={() => {}} onAdd={onAdd} onRemove={onRemove} />,
    );
    await userEvent.type(screen.getByTestId("watchlist-add-input"), "pypl");
    await userEvent.click(screen.getByTestId("watchlist-add-button"));
    expect(onAdd).toHaveBeenCalledWith("PYPL");
    await userEvent.click(screen.getByTestId("watchlist-remove-AAPL"));
    expect(onRemove).toHaveBeenCalledWith("AAPL");
  });

  it("rejects invalid tickers", async () => {
    const onAdd = vi.fn(async () => {});
    render(<Watchlist items={[]} prices={prices} selected={null} onSelect={() => {}} onAdd={onAdd} onRemove={async () => {}} />);
    await userEvent.type(screen.getByTestId("watchlist-add-input"), "12");
    await userEvent.click(screen.getByTestId("watchlist-add-button"));
    expect(onAdd).not.toHaveBeenCalled();
    expect(screen.getByTestId("watchlist-error")).toBeInTheDocument();
  });
});

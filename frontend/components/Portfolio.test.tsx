import { render, screen } from "@testing-library/react";
import type { Position } from "@/lib/types";
import { Header } from "./Header";
import { Heatmap, pnlColor } from "./Heatmap";
import { PnlChart } from "./PnlChart";
import { PositionsTable } from "./PositionsTable";

const positions: Position[] = [
  { ticker: "AAPL", quantity: 10, avg_cost: 100, current_price: 110, market_value: 1100, unrealized_pnl: 100, pnl_percent: 10 },
  { ticker: "TSLA", quantity: 2, avg_cost: 200, current_price: 180, market_value: 360, unrealized_pnl: -40, pnl_percent: -10 },
];

describe("Header", () => {
  it("shows values and connection status", () => {
    render(<Header totalValue={10500} cash={9000} pnl={-5} status="reconnecting" />);
    expect(screen.getByTestId("total-value")).toHaveTextContent("$10,500.00");
    expect(screen.getByTestId("cash-balance")).toHaveTextContent("$9,000.00");
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "reconnecting");
  });
});

describe("PositionsTable", () => {
  it("renders a row per position with P&L", () => {
    render(<PositionsTable positions={positions} onSelect={() => {}} />);
    expect(screen.getByTestId("position-row-AAPL")).toHaveTextContent("+10.00%");
    expect(screen.getByTestId("position-row-TSLA")).toHaveTextContent("-10.00%");
  });

  it("shows empty state", () => {
    render(<PositionsTable positions={[]} onSelect={() => {}} />);
    expect(screen.getByText(/No positions/)).toBeInTheDocument();
  });
});

describe("Heatmap and P&L chart", () => {
  it("colors profit green and loss red", () => {
    expect(pnlColor(3)).toMatch(/^rgba\(34,197,94/);
    expect(pnlColor(-3)).toMatch(/^rgba\(239,68,68/);
  });

  it("renders containers", () => {
    render(<Heatmap positions={positions} />);
    expect(screen.getByTestId("heatmap")).toBeInTheDocument();
    render(<PnlChart history={[{ total_value: 10000, recorded_at: "2026-01-01T00:00:00Z" }]} />);
    expect(screen.getByTestId("pnl-chart")).toHaveAttribute("data-points", "1");
  });
});

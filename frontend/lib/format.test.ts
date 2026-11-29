import { fmtMoney, fmtPct, fmtPrice, fmtQty } from "./format";

describe("format", () => {
  it("formats money and nulls", () => {
    expect(fmtMoney(10000)).toBe("$10,000.00");
    expect(fmtMoney(null)).toBe("--");
  });
  it("formats price, pct, qty", () => {
    expect(fmtPrice(190.123)).toBe("190.12");
    expect(fmtPct(1.5)).toBe("+1.50%");
    expect(fmtPct(-0.25)).toBe("-0.25%");
    expect(fmtQty(3)).toBe("3");
    expect(fmtQty(0.5)).toBe("0.5");
  });
});

export function fmtMoney(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "--";
  return v.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export function fmtPrice(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "--";
  return v.toFixed(2);
}

export function fmtPct(v: number | null | undefined): string {
  if (v == null || Number.isNaN(v)) return "--";
  return `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
}

export function fmtQty(v: number): string {
  return Number.isInteger(v) ? String(v) : v.toFixed(4).replace(/0+$/, "");
}

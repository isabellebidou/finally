"use client";

import { useEffect, useRef, useState } from "react";

export const FLASH_MS = 120;

/** Returns "flash-up" / "flash-down" briefly after the value changes, else "". */
export function useFlash(value: number | null | undefined): string {
  const prev = useRef(value);
  const [cls, setCls] = useState("");

  useEffect(() => {
    const before = prev.current;
    prev.current = value;
    if (before == null || value == null || before === value) return;
    setCls(value > before ? "flash-up" : "flash-down");
    const t = setTimeout(() => setCls(""), FLASH_MS);
    return () => clearTimeout(t);
  }, [value]);

  return cls;
}

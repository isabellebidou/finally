"use client";

import { useEffect, useReducer, useState } from "react";
import { applyTick, emptyPriceState } from "./priceState";
import type { ConnectionStatus, PriceMap } from "./types";

export function usePriceStream(url = "/api/stream/prices") {
  const [state, dispatch] = useReducer(applyTick, emptyPriceState);
  const [status, setStatus] = useState<ConnectionStatus>("connecting");

  useEffect(() => {
    const es = new EventSource(url);
    es.onopen = () => setStatus("connected");
    es.onerror = () =>
      setStatus(es.readyState === EventSource.CLOSED ? "disconnected" : "reconnecting");
    es.onmessage = (ev) => {
      try {
        dispatch(JSON.parse(ev.data) as PriceMap);
        setStatus("connected");
      } catch {
        // ignore malformed frames
      }
    };
    return () => es.close();
  }, [url]);

  return { state, status };
}

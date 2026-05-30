/**
 * useKeepAlive — pings the backend /ping endpoint every 14 minutes
 * while the browser tab is open and the user is logged in.
 * This prevents Render free tier from spinning down.
 */
import { useEffect, useRef } from 'react';
import api from '../services/api';

const INTERVAL_MS = 14 * 60 * 1000; // 14 minutes

export function useKeepAlive(enabled = true) {
  const timerRef = useRef(null);

  useEffect(() => {
    if (!enabled) return;

    const ping = async () => {
      try {
        await api.get('/ping');
      } catch {
        // Silently ignore — server may be waking up
      }
    };

    // Ping immediately on mount, then every 14 minutes
    ping();
    timerRef.current = setInterval(ping, INTERVAL_MS);

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [enabled]);
}

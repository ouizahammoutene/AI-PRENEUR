import { useEffect, useRef } from "react";

/** Appelle `fn` toutes les `ms` millisecondes tant que `active` est vrai. */
export function usePolling(fn: () => void | Promise<void>, ms: number, active: boolean) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => { void ref.current(); }, ms);
    return () => window.clearInterval(id);
  }, [ms, active]);
}

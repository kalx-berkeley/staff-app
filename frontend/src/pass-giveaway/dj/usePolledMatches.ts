import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Polls for notifications the server keeps returning until someone dismisses
 * them (spin matches, station IDs), and keeps this tab's list in step.
 *
 * Each poll is authoritative: a notification the server no longer returns is
 * removed here too, which is how a dismissal in one tab clears it from every
 * other tab on their next poll. `remove` also remembers what this tab
 * dismissed, so a poll already in flight when it was dismissed can't bring it
 * back. Notifications otherwise stay until dismissed, to still be there at
 * the next mic break.
 */
export function usePolledMatches<T>(
  fetchMatches: () => Promise<T[]>,
  keyOf: (match: T) => string,
  intervalMs: number,
): [T[], (match: T) => void] {
  const [matches, setMatches] = useState<T[]>([]);
  const removedRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    let cancelled = false;
    const poll = () => {
      fetchMatches()
        .then((latest) => {
          if (cancelled) return;
          const current = latest.filter((m) => !removedRef.current.has(keyOf(m)));
          const currentByKey = new Map(current.map((m) => [keyOf(m), m]));
          setMatches((prev) => {
            const stillPresent = prev
              .filter((m) => currentByKey.has(keyOf(m)))
              .map((m) => currentByKey.get(keyOf(m)) as T);
            const presentKeys = new Set(stillPresent.map(keyOf));
            const added = current.filter((m) => !presentKeys.has(keyOf(m)));
            const unchanged =
              added.length === 0 &&
              stillPresent.length === prev.length &&
              stillPresent.every((m, i) => JSON.stringify(m) === JSON.stringify(prev[i]));
            return unchanged ? prev : [...stillPresent, ...added];
          });
        })
        .catch(() => {});
    };
    poll();
    const interval = setInterval(poll, intervalMs);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [fetchMatches, keyOf, intervalMs]);

  const remove = useCallback(
    (match: T) => {
      removedRef.current.add(keyOf(match));
      setMatches((prev) => prev.filter((m) => keyOf(m) !== keyOf(match)));
    },
    [keyOf],
  );

  return [matches, remove];
}

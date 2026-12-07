import { useCallback, useEffect, useRef, useState } from 'react';

/**
 * Dismissed notice keys shared by every DJ window open on the studio Mac
 * (caller ID decision 26): dismissing a call's notice in one window
 * dismisses it in all of them.
 */
export function useSharedDismissals(channelName: string): [Set<string>, (key: string) => void] {
  const [dismissed, setDismissed] = useState<Set<string>>(new Set());
  const channel = useRef<BroadcastChannel | null>(null);

  useEffect(() => {
    if (typeof BroadcastChannel === 'undefined') return;
    const ch = new BroadcastChannel(channelName);
    ch.onmessage = (event: MessageEvent) => {
      if (typeof event.data === 'string') {
        const key = event.data;
        setDismissed((prev) => (prev.has(key) ? prev : new Set(prev).add(key)));
      }
    };
    channel.current = ch;
    return () => {
      ch.close();
      channel.current = null;
    };
  }, [channelName]);

  const dismiss = useCallback((key: string) => {
    setDismissed((prev) => (prev.has(key) ? prev : new Set(prev).add(key)));
    channel.current?.postMessage(key);
  }, []);

  return [dismissed, dismiss];
}

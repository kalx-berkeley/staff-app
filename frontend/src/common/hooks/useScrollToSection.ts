import { useEffect, useRef, type RefObject } from 'react';
import { useLocation } from 'react-router-dom';

// How long to keep the section in place while the page's content loads
const SETTLE_MS = 5000;

const USER_INPUT = ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const;

/**
 * Scrolls to the section in the URL's hash. The browser can't do it itself on
 * a page rendered after it loads, and sections above that load their own
 * content would push the section away again, so this goes back to it whenever
 * the page changes height, until the user does something or the page has had
 * time to load. The section itself may also appear late. Attach the returned
 * ref to the element holding the sections, and pass `ready` as false until
 * that element is on the page.
 */
export function useScrollToSection<T extends HTMLElement = HTMLDivElement>(
  ready = true,
): RefObject<T | null> {
  const rootRef = useRef<T | null>(null);
  const { hash, key } = useLocation();

  useEffect(() => {
    const root = rootRef.current;
    if (!ready || !root || !hash) return;

    // (jsdom has neither scrollIntoView nor ResizeObserver)
    const scroll = () => {
      const section = document.getElementById(hash.slice(1));
      if (section && root.contains(section)) section.scrollIntoView?.({ block: 'start' });
    };
    scroll();
    if (typeof ResizeObserver === 'undefined') return;

    const observer = new ResizeObserver(scroll);
    const stop = () => {
      observer.disconnect();
      clearTimeout(timer);
      USER_INPUT.forEach((type) => window.removeEventListener(type, stop));
    };
    const timer = setTimeout(stop, SETTLE_MS);
    observer.observe(root);
    USER_INPUT.forEach((type) => window.addEventListener(type, stop, { passive: true }));
    return stop;
  }, [ready, hash, key]);

  return rootRef;
}

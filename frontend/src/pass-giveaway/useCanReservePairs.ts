import { useEffect, useState } from 'react';
import { passesAPI } from './api';

/**
 * Whether the signed-in staff member can reserve on-air pass pairs, for their
 * own DJ name or a show they're a member of (the same check the staff show
 * page uses). Null until it loads. False if it fails, or when *enabled* is
 * false (e.g. no staff profile).
 */
export function useCanReservePairs(enabled: boolean): boolean | null {
  const [canReserve, setCanReserve] = useState<boolean | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    passesAPI
      .getMyPreassignIdentities(false)
      .then((identities) => {
        if (!cancelled) setCanReserve(identities.length > 0);
      })
      .catch(() => {
        // Non-fatal: the shows page works as it does for non-DJs
        if (!cancelled) setCanReserve(false);
      });
    return () => {
      cancelled = true;
    };
  }, [enabled]);
  return enabled ? canReserve : false;
}

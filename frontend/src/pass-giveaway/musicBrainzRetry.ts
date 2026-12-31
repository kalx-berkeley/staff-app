/**
 * Retrying MusicBrainz lookups while it's busy.
 *
 * MusicBrainz limits requests across everyone who uses it, so it often turns
 * ours away for reasons that have nothing to do with us. The retries happen
 * here rather than on the server so that the page can say what's going on, stop
 * when nobody is waiting any more, and never leave a request hanging.
 */

/** MusicBrainz turned the lookup away or didn't answer, so it's worth retrying. */
export class MusicBrainzBusyError extends Error {
  constructor() {
    super('MusicBrainz is busy');
    this.name = 'MusicBrainzBusyError';
  }
}

/** How long to wait before each retry. */
const RETRY_DELAYS_MS = [1000, 2000, 3000, 5000, 8000, 10_000, 10_000, 10_000];

export const MAX_ATTEMPTS = RETRY_DELAYS_MS.length + 1;

const wait = (ms: number, signal: AbortSignal): Promise<void> =>
  new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer);
      signal.removeEventListener('abort', done);
      resolve();
    };
    const timer = setTimeout(done, ms);
    signal.addEventListener('abort', done);
  });

/**
 * Make a MusicBrainz lookup, retrying while MusicBrainz is busy.
 *
 * @param lookup - Makes one attempt
 * @param signal - Stops the retries when aborted
 * @param onRetry - Called with the attempt number (from 2) before each wait
 * @throws {MusicBrainzBusyError} When MusicBrainz is still busy after the last attempt
 */
export async function retryWhileBusy<T>(
  lookup: () => Promise<T>,
  signal: AbortSignal,
  onRetry: (attempt: number) => void
): Promise<T> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await lookup();
    } catch (error) {
      const canRetry = error instanceof MusicBrainzBusyError && attempt < MAX_ATTEMPTS;
      if (signal.aborted || !canRetry) throw error;
      onRetry(attempt + 1);
      await wait(RETRY_DELAYS_MS[attempt - 1], signal);
      if (signal.aborted) throw error;
    }
  }
}

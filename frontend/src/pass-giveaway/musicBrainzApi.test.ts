/** Which failed MusicBrainz lookups the API client says are worth retrying. */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { AxiosError, CanceledError, type AxiosResponse } from 'axios';
import apiClient from '../common/api';
import { showsAPI } from './api';
import { MusicBrainzBusyError } from './musicBrainzRetry';

const failWith = (error: unknown) => vi.spyOn(apiClient, 'get').mockRejectedValue(error);
const answered = (status: number) =>
  new AxiosError('failed', undefined, undefined, undefined, {
    status,
    data: { detail: 'nope' },
  } as AxiosResponse);

describe('MusicBrainz lookups', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it.each([
    ['a 503', answered(503)],
    ['a timeout', new AxiosError('timeout', AxiosError.ECONNABORTED)],
  ])('are worth retrying after %s', async (_, error) => {
    failWith(error);
    await expect(showsAPI.searchMusicBrainz('x')).rejects.toBeInstanceOf(MusicBrainzBusyError);
    await expect(showsAPI.suggestGenre('x')).rejects.toBeInstanceOf(MusicBrainzBusyError);
  });

  it.each([
    ['a 400', answered(400)],
    ['being cancelled', new CanceledError()],
  ])('are not worth retrying after %s', async (_, error) => {
    failWith(error);
    await expect(showsAPI.searchMusicBrainz('x')).rejects.not.toBeInstanceOf(MusicBrainzBusyError);
  });
});

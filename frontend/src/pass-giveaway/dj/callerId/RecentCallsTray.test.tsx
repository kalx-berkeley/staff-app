import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { renderAndSettle } from '../../../test/render';
import { prohibitedCallersAPI, venuePassesAPI } from '../../api';
import RecentCallsTray from './RecentCallsTray';
import { pageCall, prohibitedEntry, withCallerId } from './testAgent';

vi.mock('../../api', () => ({
  venuePassesAPI: { checkWinner: vi.fn() },
  prohibitedCallersAPI: { add: vi.fn() },
}));

const minutesAgo = (m: number) => new Date(Date.now() - m * 60000).toISOString();

describe('RecentCallsTray', () => {
  beforeEach(() => {
    vi.mocked(venuePassesAPI.checkWinner).mockReset();
    vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({ eligible: true, reason: null });
  });

  it('is hidden when the studio agent is not connected', async () => {
    const { container } = await renderAndSettle(
      withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={vi.fn()} />, { connected: false }),
    );
    expect(container).toBeEmptyDOMElement();
  });

  it('says when there have been no calls', async () => {
    await renderAndSettle(withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={vi.fn()} />));
    expect(screen.getByText('No calls in the last 15 minutes.')).toBeInTheDocument();
  });

  it('fills Winner Phone only when a call is tapped', async () => {
    const onFill = vi.fn();
    await renderAndSettle(
      withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={onFill} />, {
        calls: [
          pageCall({ id: 'a', line: 2, name: 'SMITH JOHN' }),
          pageCall({ id: 'b', line: 1, number: '', number_status: 'private', ended_at: minutesAgo(4) }),
          pageCall({ id: 'c', line: null, number: '', number_status: 'pending' }),
        ],
      }),
    );
    expect(onFill).not.toHaveBeenCalled();

    const fillable = screen.getByRole('button', { name: /^Line 2.*\(415\) 555-5555/ });
    expect(within(fillable).getByText('Line 2')).toBeInTheDocument();
    expect(within(fillable).getByText('Caller ID name: SMITH JOHN')).toBeInTheDocument();
    expect(within(fillable).getByText('ringing')).toBeInTheDocument();
    fireEvent.click(fillable);
    expect(onFill).toHaveBeenCalledWith(expect.objectContaining({ id: 'a', phone: '4155555555' }));

    // No number to fill in: no button (only Mark as abusive, for the known number)
    expect(screen.getAllByRole('button', { name: /^(?!Mark)/ })).toHaveLength(1);
    expect(screen.getByText('Private number')).toBeInTheDocument();
    expect(screen.getByText('4 min ago')).toBeInTheDocument();
    expect(screen.getByText('Line ?')).toBeInTheDocument();
    expect(screen.getByText('Waiting for caller ID…')).toBeInTheDocument();
  });

  it("shows only each line's latest call", async () => {
    const calls = [
      pageCall({ id: 'new2', line: 2, number: '4155550002' }),
      pageCall({ id: 'new1', line: 1, number: '4155550001', ended_at: minutesAgo(1) }),
      pageCall({ id: 'old2', line: 2, number: '4155550022', ended_at: minutesAgo(3) }),
      pageCall({ id: 'old1', line: 1, number: '4155550011', ended_at: minutesAgo(5) }),
    ];
    await renderAndSettle(withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={vi.fn()} />, { calls }));
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
    expect(screen.getByText('(415) 555-0002')).toBeInTheDocument();
    expect(screen.getByText('(415) 555-0001')).toBeInTheDocument();
    expect(screen.queryByText('(415) 555-0022')).not.toBeInTheDocument();
    expect(screen.queryByText('(415) 555-0011')).not.toBeInTheDocument();
  });

  it('shows at most five calls from an uncalibrated modem', async () => {
    const calls = Array.from({ length: 7 }, (_, i) =>
      pageCall({ id: `c${i}`, line: null, number: `41555500${10 + i}` }),
    );
    await renderAndSettle(withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={vi.fn()} />, { calls }));
    expect(screen.getAllByRole('listitem')).toHaveLength(5);
  });

  it('warns about a caller who won here too recently, without logging a form warning', async () => {
    vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({
      eligible: false,
      last_winner_name: 'Jane Doe',
      last_win_show: 'Band X',
      last_win_venue: 'The Venue',
      last_win_date: '2026-11-30',
      days_since: 10,
      required_days: 30,
      linked_number: true,
    });
    await renderAndSettle(
      withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={vi.fn()} />, {
        calls: [pageCall({ id: 'a', line: 1 })],
      }),
    );
    expect(venuePassesAPI.checkWinner).toHaveBeenCalledWith(1, '4155555555', 2, undefined, 'caller_id');
    const notice = await screen.findByRole('status');
    expect(notice).toHaveTextContent(
      'Line 1: Jane Doe won passes to Band X at The Venue (Nov 30) (linked number). Not eligible for shows here until Dec 30.',
    );
    expect(screen.getByText('⚠️ Won recently')).toBeInTheDocument();
  });

  it("marks staff callers, who can't be marked as abusive", async () => {
    await renderAndSettle(
      withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={vi.fn()} />, {
        calls: [pageCall({ id: 'a' }, [{ name: 'Alex Kim', dj_names: [] }])],
      }),
    );
    expect(screen.getByText('👤 Alex Kim')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /as abusive/ })).not.toBeInTheDocument();
  });

  it("never fills in a prohibited caller's number", async () => {
    const onFill = vi.fn();
    await renderAndSettle(
      withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={onFill} />, {
        calls: [pageCall({ id: 'a' }, undefined, prohibitedEntry())],
      }),
    );
    expect(screen.getByText('🚫 Abusive caller')).toBeInTheDocument();
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('marks a caller as abusive, with a note', async () => {
    vi.mocked(prohibitedCallersAPI.add).mockResolvedValue(prohibitedEntry());
    const refresh = vi.fn();
    await renderAndSettle(
      withCallerId(<RecentCallsTray venueId={1} showId={2} onFill={vi.fn()} />, {
        calls: [pageCall({ id: 'a' })],
        refreshProhibited: refresh,
      }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Mark (415) 555-5555 as abusive' }));
    const dialog = screen.getByRole('dialog', { name: 'Mark as abusive' });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Mark as abusive' }));
    expect(await within(dialog).findByText('Say why to avoid this caller')).toBeInTheDocument();
    expect(prohibitedCallersAPI.add).not.toHaveBeenCalled();

    fireEvent.change(within(dialog).getByLabelText('Why to avoid this caller'), {
      target: { value: 'Threatened the DJ' },
    });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Mark as abusive' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(prohibitedCallersAPI.add).toHaveBeenCalledWith('4155555555', 'Threatened the DJ');
    expect(refresh).toHaveBeenCalled();
  });
});

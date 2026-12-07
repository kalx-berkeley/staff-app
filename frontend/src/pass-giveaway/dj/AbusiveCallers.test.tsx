import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import { renderAndSettle } from '../../test/render';
import { prohibitedCallersAPI } from '../api';
import AbusiveCallers from './AbusiveCallers';
import { prohibitedEntry, withCallerId } from './callerId/testAgent';

vi.mock('../api', () => ({
  prohibitedCallersAPI: {
    list: vi.fn(),
    add: vi.fn(),
    addNote: vi.fn(),
    editNote: vi.fn(),
    deleteNote: vi.fn(),
    remove: vi.fn(),
  },
}));

describe('AbusiveCallers', () => {
  beforeEach(() => {
    vi.mocked(prohibitedCallersAPI.list).mockResolvedValue([prohibitedEntry()]);
    vi.spyOn(window, 'confirm').mockReturnValue(true);
  });

  it('lists the numbers and adds one, updating the warnings', async () => {
    const refresh = vi.fn();
    const added = prohibitedEntry({ id: 2, number: '5105550123' }, [{ text: 'Prank calls every night' }]);
    vi.mocked(prohibitedCallersAPI.add).mockResolvedValue(added);
    await renderAndSettle(withCallerId(<AbusiveCallers />, { refreshProhibited: refresh }));
    expect(screen.getByText('(415) 555-5555')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Phone number'), { target: { value: '510-555-0123' } });
    fireEvent.change(screen.getByLabelText('Why to avoid this caller'), { target: { value: 'Prank calls every night' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add number' }));
    expect(await screen.findByText('(510) 555-0123')).toBeInTheDocument();
    expect(prohibitedCallersAPI.add).toHaveBeenCalledWith('510-555-0123', 'Prank calls every night');
    expect(refresh).toHaveBeenCalled();
  });

  it('removes a number from the list', async () => {
    vi.mocked(prohibitedCallersAPI.remove).mockResolvedValue(
      prohibitedEntry({ removed_at: '2026-12-07T05:00:00Z', removed_by: 'DJ Foo' }),
    );
    await renderAndSettle(withCallerId(<AbusiveCallers />));
    fireEvent.click(screen.getByRole('button', { name: 'Remove' }));
    expect(await screen.findByText('No numbers on the list.')).toBeInTheDocument();
  });
});

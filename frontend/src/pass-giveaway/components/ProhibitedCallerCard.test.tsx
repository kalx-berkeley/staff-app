import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { renderAndSettle } from '../../test/render';
import type { ProhibitedCallersClient } from '../api';
import ProhibitedCallerCard from './ProhibitedCallerCard';
import { prohibitedEntry } from '../dj/callerId/testAgent';

const client = (): ProhibitedCallersClient => ({
  list: vi.fn(),
  add: vi.fn(),
  addNote: vi.fn(),
  editNote: vi.fn(),
  deleteNote: vi.fn(),
  remove: vi.fn(),
});

describe('ProhibitedCallerCard', () => {
  beforeEach(() => {
    vi.spyOn(window, 'confirm').mockReturnValue(true);
  });

  it('lets whoever wrote a note edit or delete it, and nobody else', async () => {
    const entry = prohibitedEntry({}, [
      { id: 2, text: 'Mine', can_edit: true },
      { id: 1, text: 'Theirs', can_edit: false, author: 'DJ Bar' },
    ]);
    await renderAndSettle(
      <ul>
        <ProhibitedCallerCard caller={entry} client={client()} onChange={vi.fn()} />
      </ul>,
    );
    expect(screen.getAllByRole('button', { name: 'Edit' })).toHaveLength(1);
    expect(screen.getAllByRole('button', { name: 'Delete' })).toHaveLength(1);
    expect(screen.getByText(/DJ Bar, /)).toBeInTheDocument();
    // DJs never change a number
    expect(screen.queryByRole('button', { name: 'Change number' })).not.toBeInTheDocument();
  });

  it('warns that deleting the only note removes the number', async () => {
    const api = client();
    const removed = prohibitedEntry({ removed_at: '2026-12-07T05:00:00Z', removed_by: 'DJ Foo' });
    vi.mocked(api.deleteNote).mockResolvedValue(removed);
    const onChange = vi.fn();
    await renderAndSettle(
      <ul>
        <ProhibitedCallerCard caller={prohibitedEntry()} client={api} onChange={onChange} />
      </ul>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }));
    expect(window.confirm).toHaveBeenCalledWith('Delete the only note? That takes the number off the list too.');
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(removed));
  });

  it('gives admins number changes and restoring', async () => {
    const restored = prohibitedEntry();
    const admin = { changeNumber: vi.fn(), restore: vi.fn().mockResolvedValue(restored) };
    const onChange = vi.fn();
    await renderAndSettle(
      <ul>
        <ProhibitedCallerCard
          caller={prohibitedEntry({ removed_at: '2026-12-07T05:00:00Z', removed_by: 'DJ Foo' })}
          client={client()}
          onChange={onChange}
          admin={admin}
        />
      </ul>,
    );
    expect(screen.getByText(/Removed by DJ Foo/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Add a note' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Restore' }));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(restored));
    expect(admin.restore).toHaveBeenCalledWith(1);
    expect(screen.getByRole('button', { name: 'Change number' })).toBeInTheDocument();
  });

  it('says when a note was edited, not when it was just saved', async () => {
    const entry = prohibitedEntry({}, [
      { id: 2, text: 'Edited later', updated_at: '2026-12-02T06:00:00Z' },
      { id: 1, text: 'Just saved', updated_at: '2026-12-01T05:40:00.000123Z' },
    ]);
    await renderAndSettle(
      <ul>
        <ProhibitedCallerCard caller={entry} client={client()} onChange={vi.fn()} />
      </ul>,
    );
    expect(screen.getAllByText(/\(edited /)).toHaveLength(1);
  });
});

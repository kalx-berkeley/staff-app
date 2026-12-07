import { describe, expect, it, vi } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import { renderAndSettle } from '../../test/render';
import { adminProhibitedCallersAPI } from '../api';
import ProhibitedCallersSection from './ProhibitedCallersSection';
import { prohibitedEntry } from '../dj/callerId/testAgent';

vi.mock('../api', () => ({
  adminProhibitedCallersAPI: {
    list: vi.fn(),
    add: vi.fn(),
    addNote: vi.fn(),
    editNote: vi.fn(),
    deleteNote: vi.fn(),
    remove: vi.fn(),
    changeNumber: vi.fn(),
    restore: vi.fn(),
  },
}));

describe('ProhibitedCallersSection', () => {
  it('shows removed numbers when asked, to restore them', async () => {
    vi.mocked(adminProhibitedCallersAPI.list).mockImplementation(async (includeRemoved) =>
      includeRemoved
        ? [prohibitedEntry({ removed_at: '2026-12-07T05:00:00Z', removed_by: 'DJ Foo' })]
        : [],
    );
    await renderAndSettle(<ProhibitedCallersSection />);
    expect(screen.getByText('No numbers on the list.')).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText('Show removed numbers'));
    expect(await screen.findByRole('button', { name: 'Restore' })).toBeInTheDocument();
    expect(adminProhibitedCallersAPI.list).toHaveBeenLastCalledWith(true);
  });
});

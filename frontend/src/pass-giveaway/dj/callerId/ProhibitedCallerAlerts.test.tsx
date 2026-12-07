import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { renderAndSettle } from '../../../test/render';
import { prohibitedCallersAPI } from '../../api';
import ProhibitedCallerAlerts from './ProhibitedCallerAlerts';
import { pageCall, prohibitedEntry, withCallerId } from './testAgent';

vi.mock('../../api', () => ({
  prohibitedCallersAPI: { addNote: vi.fn() },
}));

const entry = prohibitedEntry({}, [
  { id: 2, text: 'Called back yelling', created_at: '2026-12-07T05:40:00Z', author: 'DJ Bar' },
  { id: 1, text: 'Threatened the DJ' },
]);

const renderAt = (path: string, calls = [pageCall({ id: 'a', line: 2 }, undefined, entry)], refresh = vi.fn()) =>
  renderAndSettle(
    <MemoryRouter initialEntries={[path]}>
      {withCallerId(<ProhibitedCallerAlerts />, { calls, refreshProhibited: refresh })}
    </MemoryRouter>,
  );

describe('ProhibitedCallerAlerts', () => {
  beforeEach(() => vi.mocked(prohibitedCallersAPI.addNote).mockReset());

  it('covers other DJ pages with the latest note until dismissed', async () => {
    await renderAt('/dj/shows');
    const dialog = screen.getByRole('alertdialog', { name: 'Abusive caller' });
    expect(dialog).toHaveTextContent("Line 2: abusive caller, don't answer");
    expect(dialog).toHaveTextContent('(415) 555-5555');
    expect(dialog).toHaveTextContent('Called back yelling');
    expect(dialog).toHaveTextContent('DJ Bar, Dec 6, 2026, 9:40 PM · 2 notes');
    expect(dialog).not.toHaveTextContent('Threatened the DJ');

    fireEvent.click(screen.getByRole('button', { name: 'Show all notes' }));
    expect(dialog).toHaveTextContent('Threatened the DJ');

    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });

  it('is a banner on the giveaway page, so passes can still be given away', async () => {
    await renderAt('/dj/shows/3/giveaway');
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent("Line 2: abusive caller, don't answer");
    expect(screen.queryByRole('button', { name: 'Dismiss' })).not.toBeInTheDocument();
  });

  it('goes away when the phone stops ringing', async () => {
    const { container } = await renderAt('/dj/shows', [
      pageCall({ id: 'a', ended_at: new Date().toISOString() }, undefined, entry),
    ]);
    expect(container).toBeEmptyDOMElement();
  });

  it('adds a note', async () => {
    vi.mocked(prohibitedCallersAPI.addNote).mockResolvedValue(entry);
    const refresh = vi.fn();
    await renderAt('/dj/shows', undefined, refresh);
    fireEvent.click(screen.getByRole('button', { name: 'Add a note' }));
    fireEvent.change(screen.getByLabelText('What happened?'), { target: { value: 'Swore on air' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save note' }));
    expect(await screen.findByRole('button', { name: 'Add a note' })).toBeInTheDocument();
    expect(prohibitedCallersAPI.addNote).toHaveBeenCalledWith(1, 'Swore on air');
    expect(refresh).toHaveBeenCalled();
  });
});

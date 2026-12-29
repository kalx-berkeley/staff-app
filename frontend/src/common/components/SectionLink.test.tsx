import { afterEach, describe, expect, it } from 'vitest';
import { fireEvent, screen } from '@testing-library/react';
import { renderAndSettle } from '../../test/render';
import SectionLink from './SectionLink';

describe('SectionLink', () => {
  afterEach(() => window.history.replaceState({}, '', '/'));

  it('goes to the section without adding a history entry, so going back leaves the page', async () => {
    await renderAndSettle(<SectionLink anchor="lottery" title="Lottery" />);
    const entries = window.history.length;
    fireEvent.click(screen.getByRole('link', { name: 'Link to "Lottery" (copies the link)' }));
    expect(window.location.hash).toBe('#lottery');
    expect(window.history.length).toBe(entries);
  });

  it('leaves opening it in a new tab to the browser', async () => {
    await renderAndSettle(<SectionLink anchor="lottery" title="Lottery" />);
    const link = screen.getByRole('link');
    expect(fireEvent.click(link, { ctrlKey: true })).toBe(true);
  });
});

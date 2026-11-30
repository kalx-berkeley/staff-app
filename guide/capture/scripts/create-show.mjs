// Creating and publishing a show.
import { fakeMusicBrainz } from '../lib/fakes.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows', '/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await fakeMusicBrainz(page, [
      { id: '5b1c0e6a-0000-4000-8000-000000000001', name: 'Moth & Lantern', type: 'Group', country: 'US', tags: ['indie folk'] },
    ]);
    await s.open('/pass-giveaway/promotions/shows');
    await s.click(page.getByRole('link', { name: 'New Show' }));
    const eventName = page.getByRole('textbox', { name: /Event name/ });
    await s.type(eventName, 'Moth & Lantern');
    await s.selectText(eventName, 'Moth & Lantern');
    await s.click(page.locator('.band-search-result').getByRole('button', { name: 'Select', exact: true }).first());
    await s.select(page.getByLabel(/^Venue/), 'The Freight');
    await s.type(page.getByPlaceholder('MM/DD/YYYY').first(), '03/27/2026');
    await s.type(
      page.getByLabel('On-Air Description'),
      'Moth & Lantern play songs from their new album at The Freight in Berkeley.',
    );
    // Leaving the description checks its language, and the result moves the
    // buttons below it, so wait for it before clicking them
    await page.getByLabel('On-Air Description').blur();
    await page.getByText('No non-value-neutral language detected.').waitFor();
    await s.highlight(page.getByText('Planned Close Date / Time (Pacific)'));
    await s.click(page.getByRole('button', { name: 'Publish Show' }));
    await page.getByRole('heading', { name: 'Moth & Lantern' }).waitFor();
    await s.pause(800);
  },
};

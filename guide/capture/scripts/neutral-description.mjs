// The on-air description's language check.
import { startNewShow } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await startNewShow(s, { name: 'Moth & Lantern', venue: 'The Freight' });
    const description = page.getByLabel('On-Air Description');
    await s.type(description, "Don't miss the legendary Moth & Lantern! Grab your tickets now.");
    await description.blur();
    await s.pause(1200);
    await s.highlight(description.locator('xpath=following-sibling::*[1]'), 3000);
    await description.fill('');
    await s.type(description, 'Moth & Lantern play songs from their new album at The Freight.');
    await description.blur();
    await page.getByText('No non-value-neutral language detected.').waitFor();
    await s.highlight(page.getByText('No non-value-neutral language detected.'));
  },
};

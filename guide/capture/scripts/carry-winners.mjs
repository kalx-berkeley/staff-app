// Entering winners carried over from a cancelled or postponed show.
import { openAdvanced, startNewShow } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await startNewShow(s, { name: 'Dune Choir', venue: 'The Freight', date: '04/12/2026' });
    await openAdvanced(s);
    await s.click(page.getByRole('button', { name: /Enter winners from a previous show/ }));
    await s.highlight(page.getByText('No one is notified.').locator('..'), 2500);
    await s.click(page.getByRole('button', { name: 'Add on-air winner' }));
    await s.type(page.locator('[id^="entered_"][id$="_name"]').first(), 'Chris Okoye');
    await s.type(page.locator('[id^="entered_"][id$="_phone"]').first(), '5105550191');
    await s.highlight(page.getByRole('heading', { name: 'On-air winner 1' }).locator('..'), 2000);
  },
};

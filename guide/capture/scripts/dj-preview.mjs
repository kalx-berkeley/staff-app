// Trying the DJ giveaway form away from the studio.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/dj/shows', '/pass-giveaway/dj/shows/:id', '/pass-giveaway/dj/shows/:id/giveaway'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/shows');
    await s.click(page.getByRole('link', { name: 'DJ', exact: true }));
    await page.getByRole('heading', { name: 'Available Shows' }).waitFor();
    await s.click(s.card('Juniper Wade').getByRole('link', { name: 'Give Away Passes' }).first());
    await s.click(page.getByRole('button', { name: "I'm off the mic" }));
    await s.highlight(page.getByText('View only.').locator('..'), 3000);
  },
};

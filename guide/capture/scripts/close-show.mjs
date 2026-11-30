// Closing a show by hand, and the guest list it makes.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/:id'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/promotions/shows/${showId('Paper Lanterns')}`);
    await s.click(page.getByRole('button', { name: 'Close Show' }));
    await s.click(page.locator('.modal-content').getByRole('button', { name: 'Close Show' }));
    await page.getByRole('heading', { name: 'Guest List for Venue' }).waitFor();
    await s.highlight(page.locator('.guest-list-summary'), 3000);
    await s.click(page.getByRole('button', { name: 'Copy' }));
  },
};

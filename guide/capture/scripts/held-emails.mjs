// Closing a show whose promoter holds the +1 and alternate emails, then sending them.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/:id'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/promotions/shows/${showId('Marigold Static w/ The Low Tides')}`);
    await s.highlight(page.getByText(/not confirmed until/).first(), 1500);
    await s.click(page.getByRole('button', { name: 'Close Show' }));
    await s.click(page.locator('.modal-content').getByRole('button', { name: 'Close Show' }));
    const notify = page.getByRole('button', { name: 'Notify Staff and Alternates' });
    await notify.waitFor();
    await s.highlight(notify, 2000);
    await s.click(notify);
    await s.click(page.getByRole('button', { name: 'Send Notifications' }));
    await notify.waitFor({ state: 'detached' });
  },
};

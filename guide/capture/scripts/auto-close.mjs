// Scheduling a show to close itself.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/:id/edit'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/promotions/shows/${showId('Marigold Static w/ The Low Tides')}`);
    await s.click(page.getByRole('link', { name: 'Edit' }));
    await s.highlight(page.getByText('Planned Close Date / Time (Pacific)').locator('..'), 2000);
    await s.check(page.getByLabel(/Automatically close show at this time/));
    await s.click(page.getByRole('button', { name: 'Update Show' }));
    await page.getByRole('heading', { name: 'Shows' }).waitFor();
  },
};

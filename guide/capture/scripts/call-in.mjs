// Recording that you've called in a closed show's passes.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/:id'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/promotions/shows/${showId('Dune Choir')}`);
    await s.highlight(page.getByText("Passes haven't been called in to the venue yet."), 1800);
    await s.highlight(page.getByRole('heading', { name: 'Venue Call-In Instructions' }).locator('..'), 1800);
    await s.click(page.getByRole('button', { name: 'Mark Passes Called In' }));
    await page.getByRole('button', { name: 'Undo' }).waitFor();
    await s.highlight(page.getByRole('button', { name: 'Undo' }).locator('..'), 2000);
  },
};

// Giving a show more staff passes than one per pass pair.
import { openAdvanced, startNewShow } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await startNewShow(s, { name: 'Moth & Lantern', venue: 'The Freight', date: '04/02/2026' });
    await openAdvanced(s);
    const more = page.getByRole('button', { name: 'One more staff pass' });
    await s.click(more);
    await s.click(more);
    await s.highlight(more.locator('xpath=ancestor::div[contains(@class,"form-group")][1]'), 2500);
  },
};

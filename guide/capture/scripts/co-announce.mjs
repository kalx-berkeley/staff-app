// Setting up a co-announce show with tabler passes.
import { startNewShow } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await startNewShow(s, { name: 'Moth & Lantern', venue: 'The Freight', date: '04/02/2026' });
    await s.check(page.getByLabel('Co-Announce'));
    await s.highlight(page.getByLabel(/Tabler Passes/i).locator('..'), 2000);
    await s.highlight(page.locator('#tabler_open_days').locator('..'), 2000);
    await s.highlight(page.getByLabel('Tablers must be students').locator('../..'), 2000);
  },
};

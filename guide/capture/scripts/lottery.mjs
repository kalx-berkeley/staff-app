// Giving a show's passes by lottery.
import { openAdvanced, startNewShow } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await startNewShow(s, { name: 'Moth & Lantern', venue: 'The Freight', date: '04/02/2026' });
    await openAdvanced(s);
    await s.check(page.getByLabel('Enable lottery for this show'));
    const hours = page.getByLabel('Lottery window (hours)');
    await s.click(hours);
    await hours.fill('');
    await hours.pressSequentially('48', { delay: 80 });
    await s.highlight(hours.locator('..'), 2000);
  },
};

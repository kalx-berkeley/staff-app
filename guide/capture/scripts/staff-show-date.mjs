// A venue that gives staff passes for a different night: the show becomes two.
import { startNewShow } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await startNewShow(s, { name: 'Fernhill', venue: 'Rickshaw Stop', date: '04/03/2026' });
    await s.highlight(page.getByText(/gives staff passes for a different night/), 2200);
    await s.highlight(page.getByRole('region', { name: 'Saving creates two shows' }), 3000);
    await s.point(page.getByRole('button', { name: 'Publish 2 Shows' }), 1200);
  },
};

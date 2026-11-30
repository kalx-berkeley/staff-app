// Joining the alternate list for a show with no staff passes left.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Ruby Ansel Trio')}`);
    await s.highlight(page.getByText('All staff passes are taken.').locator('..'), 2200);
    await s.click(page.getByRole('button', { name: 'Join Alternate List' }));
    const confirm = page.getByRole('button', { name: /Join/ }).last();
    await s.click(confirm);
    await s.pause(1500);
  },
};

// Entering a show's staff pass lottery.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Hollow Pines, Sunday Static')}`);
    await s.highlight(page.getByText(/Claiming a pass during this window enters you into a lottery/), 2500);
    await s.click(page.getByRole('button', { name: 'Enter Lottery', exact: true }));
    await s.check(page.getByLabel('A pass for myself'));
    await s.click(page.getByRole('button', { name: 'Enter Lottery', exact: true }));
    await s.pause(1500);
  },
};

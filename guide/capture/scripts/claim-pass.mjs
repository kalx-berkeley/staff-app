// Claiming a staff pass with a +1 guest.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Cassette Weather')}`);
    await s.click(page.getByRole('button', { name: 'Claim with +1 Guest' }).first());
    await s.highlight(page.getByText('Will you go to the show if your guest can').locator('..'), 1800);
    await s.click(page.getByRole('button', { name: 'Claim with +1', exact: true }));
    await page.getByText(/Claimed by|Your pass|You have a staff pass/).first().waitFor();
    await s.pause(800);
  },
};

// Claiming a tabler pass for the KALX Co-Announce Table.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'publicity',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Velvet Orchard')}`);
    await s.highlight(page.getByRole('heading', { name: /KALX Co-Announce Table/ }).locator('..'), 2200);
    await s.click(page.getByRole('button', { name: 'Claim a tabler pass' }));
    await s.pause(1500);
  },
};

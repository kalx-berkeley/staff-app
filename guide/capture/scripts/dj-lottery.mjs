// Entering a show's lottery as a DJ, for a shift you're on air.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Hollow Pines, Sunday Static')}`);
    await s.click(page.getByRole('button', { name: 'Enter Lottery for Pass Pair' }));
    await s.type(page.getByPlaceholder('MM/DD/YYYY').first(), '03/16/2026');
    await s.click(page.getByRole('button', { name: 'Enter Lottery', exact: true }).first());
    await s.pause(1500);
  },
};

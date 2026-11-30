// Giving back a staff pass you can't use.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Juniper Wade')}`);
    // With someone waiting on the alternate list, it asks first and names them
    await s.click(page.getByRole('button', { name: 'Release', exact: true }));
    await page.getByRole('button', { name: 'Release', exact: true }).waitFor({ state: 'detached' });
    await s.pause(1200);
  },
};

// Fixing your +1 guest's name on the guest list.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Paper Lanterns')}`);
    await s.click(page.getByRole('button', { name: 'Fix guest name' }));
    const name = page.getByLabel(/Guest name/);
    await s.click(name);
    await name.fill('');
    await name.pressSequentially('Riley Parker', { delay: 55 });
    await s.click(page.getByRole('button', { name: /Save|Update/ }).first());
    await s.pause(1200);
  },
};

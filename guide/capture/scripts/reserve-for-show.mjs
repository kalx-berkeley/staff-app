// Reserving one of a show's on-air pass pairs for your Specialty Music Show.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'show-dj',
  routes: ['/pass-giveaway/staff/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/staff/shows/${showId('Velvet Orchard')}`);
    await s.click(page.getByRole('button', { name: 'Reserve for On-Air Giveaway' }).first());
    const reserveFor = page.getByLabel('Reserve for:');
    const lost = await reserveFor.locator('option', { hasText: 'Lost Frequencies' }).textContent();
    await s.select(reserveFor, lost.trim());
    await s.type(page.getByPlaceholder('MM/DD/YYYY').first(), '03/24/2026');
    await s.click(page.getByRole('button', { name: 'Save', exact: true }));
    await s.pause(1500);
  },
};

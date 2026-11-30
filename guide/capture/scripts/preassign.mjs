// Pre-assigning a pass pair to a DJ for a day they're on air.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/:id'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/promotions/shows/${showId('Juniper Wade')}`);
    await s.click(page.getByRole('button', { name: 'Pre-assign to DJ' }).first());
    await s.type(page.getByPlaceholder('DJ or show').first(), 'Samm');
    await s.click(page.locator('.autocomplete-item', { hasText: 'DJ Sammo' }));
    await s.highlight(page.getByPlaceholder('MM/DD/YYYY').first(), 1200);
    await s.type(page.getByPlaceholder('MM/DD/YYYY').first(), '03/16/2026');
    await s.click(page.getByRole('button', { name: 'Save', exact: true }));
    await s.pause(1200);
  },
};

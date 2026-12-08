// Marking a caller as abusive from the giveaway page's Recent calls: the
// call turns red and is marked as an abusive caller.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'dj-studio',
  callerId: true,
  routes: ['/pass-giveaway/dj/shows/:id/giveaway'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/dj/shows/${showId('Juniper Wade')}/giveaway`);
    const tray = page.getByRole('region', { name: 'Recent calls' });
    await tray.waitFor();
    await s.fakeCall({ line: 2, number: '5105550144', rings: 4 });
    const mark = tray.getByRole('button', { name: 'Mark (510) 555-0144 as abusive' });
    await mark.waitFor();
    await s.highlight(mark.locator('..'), 1500);
    await s.click(mark);
    const dialog = page.getByRole('dialog', { name: 'Mark as abusive' });
    await s.type(dialog.getByLabel('Why to avoid this caller'), 'Yelled at the DJ when they lost.');
    await s.click(dialog.getByRole('button', { name: 'Mark as abusive' }));
    const row = tray.locator('.recent-call-prohibited');
    await row.getByText('🚫 Abusive caller').waitFor();
    await s.highlight(row, 2500);
  },
};

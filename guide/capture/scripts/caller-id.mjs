// Caller ID on the giveaway page: a staff member and a recent winner call,
// then the winner's number is filled in from Recent calls with a tap.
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

    // Jamie Torres won Paper Lanterns at The Freight yesterday
    await s.fakeCall({ line: 2, number: '5105550188', rings: 1 });
    // Sam Okafor (DJ Sammo) is on staff
    await s.fakeCall({ line: 1, number: '5105550102', rings: 2 });
    const toast = page.locator('.staff-caller-toast');
    await toast.waitFor();
    await s.highlight(toast, 2500);
    const notice = tray.getByText(/Jamie Torres won passes to Paper Lanterns/);
    await notice.waitFor();
    await s.highlight(notice.locator('..'), 3000);

    // The winner, once line 2 is free again
    await page.locator('.recent-call-ringing').first().waitFor({ state: 'detached', timeout: 30000 });
    await s.fakeCall({ line: 2, number: '5105550177', name: 'REYES DAKOTA', rings: 3 });
    const winner = tray.getByRole('button', { name: /^Line 2.*\(510\) 555-0177/ });
    await winner.waitFor();
    await s.highlight(winner, 1500);
    await s.type(page.getByLabel('Winner Name *'), 'Dakota Reyes');
    await s.click(winner);
    await s.highlight(page.getByLabel('Winner Phone *'), 1200);
    await s.click(page.getByRole('button', { name: 'Give Away', exact: true }));
    await page.getByText(/Pass pair given away/).waitFor();
    await s.highlight(page.getByText(/Pass pair given away/), 1500);
  },
};

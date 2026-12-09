// Station ID notifications on the DJ pages: one plain, one asking which band.
export default {
  as: 'dj-studio',
  stationIds: true,
  routes: ['/pass-giveaway/dj/shows'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    const juniper = page.locator('.station-id-toast', { hasText: 'Juniper Wade' });
    const dune = page.locator('.station-id-toast', { hasText: 'Dune Choir' });
    await juniper.waitFor();
    await dune.waitFor();
    await s.highlight(juniper.locator('.station-id-toast-recordings'), 2200);
    await s.highlight(dune.locator('.station-id-toast-question'), 2200);
    await s.click(dune.getByRole('button', { name: 'Same band' }));
    await dune.getByText('Thanks!').waitFor();
    await s.pause(900);
    await s.click(juniper.getByRole('button', { name: 'Dismiss' }));
    await s.pause(1000);
  },
};

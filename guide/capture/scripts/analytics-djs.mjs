// How DJs are giving passes away, station ID notifications, and one DJ's page.
export default {
  as: 'site-admin',
  routes: ['/analytics/djs', '/analytics/djs/:djKey'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.click(page.getByRole('link', { name: 'DJs', exact: true }));
    await s.pause(1000);
    const stationIds = page.locator('#station-id-notifications');
    await stationIds.scrollIntoViewIfNeeded();
    await s.highlight(stationIds, 1800);
    await s.highlight(page.locator('#station-id-notifications-per-day'), 1800);
    await page.evaluate(() => window.scrollTo(0, 0));
    await s.click(page.getByRole('link', { name: 'DJ Sammo' }).first());
    await s.pause(1500);
  },
};

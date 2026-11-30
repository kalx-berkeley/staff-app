// How each venue's giveaways are going, and one venue's page.
export default {
  as: 'site-admin',
  routes: ['/analytics/venues', '/analytics/venues/:venueId'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.click(page.getByRole('link', { name: 'Venues', exact: true }));
    await page.getByRole('heading', { name: 'Venues', exact: true }).waitFor();
    await s.highlight(page.getByRole('row', { name: /The Freight/ }).first(), 2000);
    await s.click(page.getByRole('link', { name: 'The Freight' }).first());
    await s.pause(1500);
  },
};

// On-air winners, repeat winners and one winner's page.
export default {
  as: 'site-admin',
  routes: ['/analytics/winners', '/analytics/winners/:winId'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.click(page.getByRole('link', { name: 'On-air winners', exact: true }));
    await s.pause(1000);
    await s.highlight(page.getByRole('heading', { name: /Similar names, different phone numbers/ }).locator('..'), 2200);
    await s.click(page.getByRole('link', { name: 'Jamie Torres' }).first());
    await s.pause(1500);
  },
};

// Short link clicks and how the site is used.
export default {
  as: 'site-admin',
  routes: ['/analytics/short-links', '/analytics/usage'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.click(page.getByRole('link', { name: 'Short links', exact: true }));
    await s.pause(1500);
    await s.click(page.getByRole('link', { name: 'Site usage', exact: true }));
    await s.pause(1200);
    await s.highlight(page.getByRole('heading', { name: /DJ studio sessions by hour/ }).locator('..'), 2500);
  },
};

// Promotions reps: who posts each venue's shows.
export default {
  as: 'site-admin',
  routes: ['/analytics/reps'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.click(page.getByRole('link', { name: 'Promotions reps', exact: true }));
    await s.pause(1000);
    await s.highlight(page.getByRole('heading', { name: /Who posts each venue/ }).locator('..'), 2200);
    const month = page.getByRole('heading', { name: /Shows by promotions rep/ }).locator('..');
    await s.highlight(month, 2200);
  },
};

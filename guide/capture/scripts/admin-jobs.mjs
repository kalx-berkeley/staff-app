// KALX Staff Admin's scheduled jobs, and running one now.
export default {
  as: 'site-admin',
  routes: ['/admin'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/admin/');
    await s.highlight(page.getByRole('heading', { name: 'Scheduled Jobs' }).locator('..'), 2500);
    const row = page.getByRole('row', { name: /Expire stale DJ pre-assignments/ });
    await s.click(row.getByRole('button', { name: 'Run Now' }));
    await s.pause(1500);
    await s.highlight(row, 2000);
  },
};

// Searching the audit log.
export default {
  as: 'site-admin',
  routes: ['/admin'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/admin/');
    const log = page.getByRole('heading', { name: 'Audit Log' });
    await log.evaluate((el) => el.scrollIntoView({ block: 'start', behavior: 'smooth' }));
    await s.pause(700);
    await s.select(page.getByLabel('Area'), 'Radio Pass Giveaway');
    await s.type(page.getByLabel('Event type'), 'pass_claimed');
    await s.click(page.getByRole('button', { name: 'Load' }));
    await s.pause(1200);
    const results = page.getByRole('heading', { name: 'Audit Log' }).locator('..').getByRole('table');
    await results.evaluate((el) => el.scrollIntoView({ block: 'center', behavior: 'smooth' }));
    await s.pause(600);
    await s.highlight(results.getByRole('row').nth(1), 2200);
  },
};

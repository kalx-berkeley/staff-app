// Calls to the studio's phone lines, and the abusive callers who called.
export default {
  as: 'site-admin',
  routes: ['/analytics/calls'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.click(page.getByRole('link', { name: 'Calls', exact: true }));
    await page.getByRole('heading', { name: 'Calls per day, by line' }).waitFor();
    await s.pause(800);
    await s.highlight(page.getByRole('heading', { name: 'Calls per day, by line' }).locator('..'), 2000);
    const abusive = page.locator('#abusive-callers');
    await abusive.scrollIntoViewIfNeeded();
    await s.highlight(abusive, 2500);
    await s.click(abusive.getByRole('button', { name: '(510) 555-0166' }));
    await abusive.getByRole('table', { name: 'Abusive callers: details' }).scrollIntoViewIfNeeded();
    await s.pause(1500);
  },
};

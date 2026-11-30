// KALX Staff Analytics: picking a time window and reading what a metric means.
export default {
  as: 'site-admin',
  routes: ['/analytics'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.highlight(page.getByRole('tablist').or(page.locator('.analytics-tabs, nav').first()).first(), 1500);
    await s.select(page.getByLabel('Time window'), 'Last 30 days');
    await s.pause(1000);
    const explain = page.locator('.analytics-explain-button').first();
    await s.click(explain);
    await s.highlight(page.locator('.analytics-explain-popover').first(), 3000);
    await s.click(explain);
  },
};

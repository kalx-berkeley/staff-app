// Finding shows with staff passes, and what the badges mean.
export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/staff/shows');
    await s.highlight(s.card('Juniper Wade').locator('.feature-bin-badge, [class*="feature-bin"]').first(), 1500);
    await s.highlight(s.card('Cassette Weather').locator('[class*="kalx-live"]').first(), 1500);
    await s.select(page.locator('select:has(option[value="available"])'), 'Shows With Staff Passes Available');
    await s.click(s.card('Cassette Weather').getByRole('link', { name: 'View' }));
    await page.getByRole('heading', { name: /Staff Passes/ }).waitFor();
  },
};

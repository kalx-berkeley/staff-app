// Finding shows: searching, filtering by status and sorting by close date.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/shows');
    await s.click(page.getByRole('button', { name: 'All Shows' }));
    await s.select(page.locator('select:has(option[value="close"])'), 'Close date (soonest first)');
    await s.select(page.locator('select:has(option[value="closed"])'), 'Closed');
    await s.select(page.locator('select:has(option[value="closed"])'), 'Published');
    await s.type(page.getByPlaceholder(/Search by event name/), 'freight');
    await s.pause(800);
  },
};

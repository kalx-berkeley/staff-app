// The pass giveaway admin page's auto-close and lottery schedules.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/admin'],
  viewports: ['desktop'],
  still: true,
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/admin');
    await page.getByRole('heading', { name: 'Auto-close Schedules' }).evaluate((el) => el.scrollIntoView());
  },
};

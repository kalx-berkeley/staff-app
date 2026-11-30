// Limiting how often the same caller can win at a venue.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/venues/:id/edit'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/venues');
    await s.click(s.card('Ivy Room').getByRole('button', { name: 'Edit' }));
    await s.type(page.getByLabel('Win Frequency Limit (days)'), '60');
    await s.highlight(page.getByLabel('Shares a win frequency limit with'));
    await s.click(page.getByRole('button', { name: 'Update Venue' }));
    await page.getByRole('heading', { name: 'Venues' }).waitFor();
  },
};

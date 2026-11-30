// Finding a venue's KALX promotions reps, and another rep's contacts.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/venues', '/pass-giveaway/staff/venues'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/venues');
    await s.click(page.getByRole('button', { name: 'All Venues' }));
    await s.type(page.getByPlaceholder(/Filter by venue/), 'dana');
    await s.highlight(s.card('The UC Theatre'));
    await s.click(s.card('The UC Theatre').getByRole('button', { name: 'Edit' }));
    await s.click(page.getByText('Show venue contacts'));
    await s.highlight(page.getByRole('note'), 2500);
  },
};

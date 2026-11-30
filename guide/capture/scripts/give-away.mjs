// Giving away a pass pair on air.
export default {
  as: 'dj-studio',
  routes: ['/pass-giveaway/dj/shows', '/pass-giveaway/dj/shows/:id', '/pass-giveaway/dj/shows/:id/giveaway'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    await s.click(s.card('Cassette Weather').getByRole('link', { name: 'Give Away Passes' }));
    await s.highlight(page.getByText('Giveaways must be value neutral.').locator('..'), 2500);
    await s.click(page.getByRole('button', { name: "I'm off the mic" }));
    await s.type(page.getByLabel('Winner Name *'), 'Dakota Reyes');
    await s.type(page.getByLabel('Winner Phone *'), '5105550177');
    await s.click(page.getByRole('button', { name: 'Give Away', exact: true }));
    await page.getByText(/Pass pair given away/).waitFor();
    await s.highlight(page.getByText(/Pass pair given away/), 1500);
  },
};

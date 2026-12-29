// Recording that you announced a show but nobody called in.
export default {
  as: 'dj-studio',
  routes: ['/pass-giveaway/dj/shows', '/pass-giveaway/dj/shows/:id', '/pass-giveaway/dj/shows/:id/giveaway'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    await s.click(s.card('Silent Shorts Night').getByRole('link', { name: 'Give Away Passes' }));
    await s.click(page.getByRole('button', { name: "I'm off the mic" }));
    await s.highlight(page.getByText('No caller won?').locator('..'), 2000);
    await s.click(page.getByRole('button', { name: 'Tried', exact: true }));
    await page.getByText(/Attempt recorded/).waitFor();
    await s.highlight(page.getByText(/Attempt recorded/), 1500);
  },
};

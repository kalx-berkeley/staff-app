// Looking up a winner who calls the station office, and releasing their passes.
export default {
  as: 'station-office',
  routes: ['/pass-giveaway/dj/winner-search'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/');
    await page.getByRole('heading', { name: 'Winner Pass Search' }).waitFor();
    await s.type(page.getByPlaceholder("Enter winner's phone number"), '5105550188');
    await s.click(page.getByRole('button', { name: 'Search' }));
    await s.pause(1200);
    await s.highlight(page.getByText('Found 1 pass for this phone number.').locator('..'), 2500);
    await s.highlight(page.getByRole('heading', { name: 'Release These Passes' }).locator('..'), 3000);
  },
};

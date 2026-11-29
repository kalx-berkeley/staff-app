// The banner a tab shows once a new version of the site is deployed.
export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows'],
  viewports: ['desktop'],
  still: true,
  async run(s) {
    const { page } = s;
    // The backend says a newer version is live than the page was built from
    await page.route(/\/api\/version\b/, (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: '{"version":"v2.0.0"}' }),
    );
    await s.open('/pass-giveaway/staff/shows');
    // Tabs check every five minutes
    await page.clock.fastForward('05:01');
    await page.getByText('A new version of this site is available.').waitFor();
  },
};

// The DJ pages' My Passes: what's held for whoever is on air.
export default {
  as: 'dj-studio',
  routes: ['/pass-giveaway/dj/my-passes'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    await s.nav('My Passes');
    await s.pause(1200);
    await s.highlight(page.locator('main h2, main h3').first().locator('..'), 2500);
  },
};

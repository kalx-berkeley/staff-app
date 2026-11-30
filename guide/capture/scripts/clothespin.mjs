// Holding one of today's pass pairs with Clothespin, then releasing it.
export default {
  as: 'dj-studio',
  routes: ['/pass-giveaway/dj/shows'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    await s.click(page.getByRole('button', { name: 'Clothespin a pass pair for Ruby Ansel Trio' }));
    await s.pause(1500);
    await s.highlight(page.getByRole('heading', { name: 'Your Pre-assigned Shows' }).locator('..'), 2500);
    const release = page.getByRole('button', { name: /Release reservation for Ruby Ansel Trio/ });
    await s.click(release);
    await release.waitFor({ state: 'detached' });
    await s.pause(1000);
  },
};

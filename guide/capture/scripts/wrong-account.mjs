// What someone signed in with a Google account that isn't their KALX one sees.
export default {
  as: 'wrong-account',
  routes: ['/', '/pass-giveaway/unauthorized'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/');
    await page.getByRole('heading', { name: /can't access/ }).waitFor();
    await s.zoomTo(page.getByText("You're signed in as"), 1.5);
    await s.pause(800);
    await s.zoomOut();
    await s.point(page.getByText('Find your KALX email address.'), 1500);
    await s.point(page.getByRole('link', { name: 'Log out' }), 1500);
  },
};

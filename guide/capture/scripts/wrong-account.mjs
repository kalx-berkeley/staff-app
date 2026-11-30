// What someone signed in with a Google account that isn't their KALX one sees.
export default {
  as: 'wrong-account',
  routes: ['/', '/pass-giveaway/unauthorized'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/');
    await page.getByRole('heading', { name: /can't access/ }).waitFor();
    // The account you're signed in as, then what to do about it
    await s.highlight(page.getByText("You're signed in as"), 2200);
    await s.highlight(page.getByRole('listitem').filter({ hasText: 'Find your KALX email address.' }));
    await s.highlight(page.getByRole('link', { name: 'Log out' }), 1500);
  },
};

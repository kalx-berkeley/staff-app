// The DJ pages, as a computer in the DJ studio sees them without signing in.
export default {
  as: 'dj-studio',
  routes: ['/pass-giveaway/dj/shows'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj');
    await page.getByRole('heading', { name: 'Available Shows' }).waitFor();
    if (s.isPhone) await s.click(page.getByRole('button', { name: 'Open navigation' }));
    await s.highlight(page.getByText('DJ Guest'));
    await s.highlight(page.getByRole('link', { name: 'Help' }));
  },
};

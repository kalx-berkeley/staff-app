// A spin match: the DJ just played a band with passes to give away.
export default {
  as: 'dj-studio',
  spinMatches: true,
  routes: ['/pass-giveaway/dj/shows'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    const toast = page.locator('.spin-match-toast').first();
    await toast.waitFor();
    await s.highlight(toast, 3000);
    await s.click(toast.getByRole('link').first());
    await page.getByRole('button', { name: "I'm off the mic" }).waitFor();
    await s.pause(800);
  },
};

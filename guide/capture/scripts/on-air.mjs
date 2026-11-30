// Who the DJ pages think is on air, from the Spinitron schedule.
export default {
  as: 'dj-studio',
  routes: ['/pass-giveaway/dj/shows'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    await s.highlight(page.getByRole('region', { name: 'On air' }), 3500);
  },
};

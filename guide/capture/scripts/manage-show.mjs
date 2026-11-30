// Managing your Specialty Music Show's DJs and Spinitron link.
export default {
  as: 'show-dj',
  routes: [
    '/pass-giveaway/staff/specialty-shows',
    '/pass-giveaway/staff/specialty-shows/:id',
    '/pass-giveaway/staff/talk-shows',
    '/pass-giveaway/staff/talk-shows/:id',
  ],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/staff/specialty-shows');
    await s.click(s.card('Lost Frequencies').getByRole('link', { name: 'Manage' }));
    await s.highlight(page.getByRole('heading', { name: 'Spinitron' }).locator('..'), 2000);
    await s.highlight(page.getByRole('heading', { name: 'Owners' }).locator('..'), 1500);
    await s.type(page.getByPlaceholder('DJ name'), 'Samm');
    await s.click(page.locator('.autocomplete-item', { hasText: 'DJ Sammo' }));
    await s.click(page.getByRole('button', { name: 'Add DJ' }));
    await s.pause(1200);
  },
};

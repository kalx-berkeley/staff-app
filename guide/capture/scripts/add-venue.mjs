// Adding a venue that gives KALX passes.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/venues', '/pass-giveaway/promotions/venues/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/venues');
    await s.click(page.getByRole('button', { name: 'New Venue' }));
    await s.type(page.getByLabel(/^Venue Name/), 'Ashkenaz');
    await s.type(page.getByLabel(/^Address/), '1317 San Pablo Ave, Berkeley');
    await s.type(
      page.getByLabel('Venue Call-In Instructions'),
      'Email the guest list to the door manager by noon on the show day.',
    );
    await s.highlight(page.locator('.show-defaults-fieldset legend'));
    await s.check(page.getByLabel("Include winner's phone number in guest list"));
    await s.click(page.getByRole('button', { name: 'Create Venue' }));
    await page.getByRole('heading', { name: 'Venues' }).waitFor();
    await s.highlight(s.card('Ashkenaz'));
  },
};

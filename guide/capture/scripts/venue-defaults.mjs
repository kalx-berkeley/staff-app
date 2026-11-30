// Setting what new shows at a venue start with.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/venues/:id/edit'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/venues');
    await s.click(s.card('The Freight').getByRole('button', { name: 'Edit' }));
    await s.highlight(page.locator('.show-defaults-fieldset legend'));
    const pairs = page.getByLabel('Default On-Air Pass Pairs');
    await s.click(pairs);
    await pairs.fill('');
    await pairs.pressSequentially('3', { delay: 80 });
    await s.click(page.getByRole('button', { name: 'One more default staff pass' }));
    await s.type(
      page.getByLabel('Default Staff Instructions'),
      'Check in at the box office window, not the main door.',
    );
    await s.click(page.getByRole('button', { name: 'Update Venue' }));
    await page.getByRole('heading', { name: 'Venues' }).waitFor();
  },
};

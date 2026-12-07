// Promotions → Admin's Abusive Callers: removing a number, then restoring it.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/admin'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/admin');
    const section = page.locator('#abusive-callers');
    await section.scrollIntoViewIfNeeded();
    const card = section.locator('.prohibited-caller-card').first();
    await s.highlight(card, 2000);
    await s.click(card.getByRole('button', { name: 'Remove' }));
    await section.getByText('No numbers on the list.').waitFor();
    await s.click(section.getByLabel('Show removed numbers'));
    const removed = section.locator('.prohibited-caller-removed').first();
    await removed.waitFor();
    await s.highlight(removed, 1500);
    await s.click(removed.getByRole('button', { name: 'Restore' }));
    await section.locator('.prohibited-caller-card:not(.prohibited-caller-removed)').first().waitFor();
    await s.highlight(section.locator('.prohibited-caller-card').first(), 1500);
  },
};

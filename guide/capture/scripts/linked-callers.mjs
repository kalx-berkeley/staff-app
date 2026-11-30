// Linking one caller's phone numbers, so win limits check them all.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/admin'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/admin');
    const suggestion = page.locator('div', { has: page.getByText('Spellings: Jamie Torres, Jamie Tores') }).last();
    await s.highlight(suggestion, 2500);
    await s.click(page.getByRole('button', { name: 'Link checked numbers' }));
    await s.highlight(page.getByText('These numbers will be one caller').locator('..'), 2000);
    await s.click(page.getByRole('button', { name: 'Link these numbers' }));
    await s.pause(1000);
    await s.highlight(page.getByRole('heading', { name: 'Linked callers', exact: true }).locator('xpath=following-sibling::*[1]'), 2000);
  },
};

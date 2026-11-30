// Crediting an unattributed giveaway to the DJ who gave it away.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/admin'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/admin');
    const row = page.getByRole('row', { name: /Lowlight Parade/ });
    await s.highlight(row, 1800);
    await s.click(page.getByRole('button', { name: 'Re-credit the Lowlight Parade giveaway' }));
    await s.type(page.getByRole('textbox', { name: 'Credit the Lowlight Parade giveaway to' }), 'Samm');
    await s.click(page.locator('.autocomplete-item', { hasText: 'DJ Sammo' }));
    await s.click(row.getByRole('button', { name: 'Save', exact: true }));
    await s.pause(800);
    await s.check(page.getByLabel('Unattributed only'), false);
    await s.highlight(page.getByRole('row', { name: /Lowlight Parade/ }), 1800);
  },
};

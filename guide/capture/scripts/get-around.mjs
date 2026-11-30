// The home page, opening a sub-site from it, and switching views.
export default {
  as: 'promotions',
  routes: ['/', '/pass-giveaway/promotions/shows', '/pass-giveaway/staff/shows'],
  async run(s) {
    const { page } = s;
    await s.open('/');
    await s.highlight(page.getByRole('link', { name: /Radio Pass Giveaway/ }), 1200);
    await s.click(page.getByRole('link', { name: /Radio Pass Giveaway/ }));
    await page.getByRole('heading', { name: 'Shows' }).waitFor();
    if (s.isPhone) await s.click(page.getByRole('button', { name: 'Open navigation' }));
    await s.highlight(page.getByRole('list', { name: 'Switch view' }));
    await s.click(page.getByRole('link', { name: 'Staff', exact: true }));
    await page.getByRole('heading', { name: /Shows/ }).first().waitFor();
    await s.pause(800);
  },
};

// Adding a promoter, then making it a venue's default promoter.
export default {
  as: 'promotions',
  routes: [
    '/pass-giveaway/promotions/promoters',
    '/pass-giveaway/promotions/promoters/new',
    '/pass-giveaway/promotions/promoters/:id/edit',
  ],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/shows');
    await s.nav('Promoters');
    await s.click(page.getByRole('link', { name: 'New Promoter' }));
    await s.type(page.getByLabel(/^Promoter Name/), 'Golden Hour Presents');
    await s.type(page.getByPlaceholder('Name', { exact: true }).first(), 'Jo Alvarado');
    await s.type(page.getByLabel('Default On-Air Pass Pairs'), '2');
    await s.type(page.getByPlaceholder('Email', { exact: true }).first(), 'jo@example.org');
    await s.click(page.getByRole('button', { name: 'Create Promoter' }));
    await page.getByRole('heading', { name: 'Promoters' }).waitFor();
    await s.nav('Venues');
    await s.click(s.card('Ivy Room').getByRole('link', { name: 'Edit' }));
    await s.select(page.getByLabel('Default Promoter'), 'Golden Hour Presents');
    await s.click(page.getByRole('button', { name: 'Update Venue' }));
    await page.getByRole('heading', { name: 'Venues' }).waitFor();
  },
};

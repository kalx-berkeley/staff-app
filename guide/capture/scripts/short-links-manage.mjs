// Making a short link, and copying it to share.
export default {
  as: 'site-admin',
  routes: ['/admin'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/admin/');
    await s.highlight(page.getByRole('heading', { name: 'Short Links' }).locator('..'), 1800);
    await s.type(page.getByLabel('Slug'), 'handbook');
    await s.type(page.getByLabel('Target URL'), 'https://docs.example.org/kalx-staff-handbook');
    await s.type(page.getByLabel('Note'), 'Staff handbook');
    await s.click(page.getByRole('button', { name: 'Create' }));
    const row = page.getByRole('row', { name: /handbook/ });
    await row.waitFor();
    await s.highlight(row, 1500);
    await s.click(row.getByRole('button', { name: 'Copy' }));
  },
};

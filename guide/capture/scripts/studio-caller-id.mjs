// KALX Staff Admin's Studio Caller ID: whether caller ID works in the studio.
export default {
  as: 'site-admin',
  routes: ['/admin'],
  viewports: ['desktop'],
  still: true,
  async run(s) {
    const { page } = s;
    await s.open('/admin/');
    const section = page.getByRole('heading', { name: 'Studio Caller ID' }).locator('..');
    await section.scrollIntoViewIfNeeded();
    await s.highlight(section, 500);
  },
};

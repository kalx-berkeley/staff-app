// How DJs are giving passes away, and one DJ's page.
export default {
  as: 'site-admin',
  routes: ['/analytics/djs', '/analytics/djs/:djKey'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/analytics/');
    await s.click(page.getByRole('link', { name: 'DJs', exact: true }));
    await s.pause(1000);
    await s.click(page.getByRole('link', { name: 'DJ Sammo' }).first());
    await s.pause(1500);
  },
};

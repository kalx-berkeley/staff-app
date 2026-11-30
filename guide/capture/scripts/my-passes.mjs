// Your passes, and adding one to your calendar.
export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/my-passes'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/staff/shows');
    await s.nav('My Passes');
    await page.getByRole('heading', { name: 'My Passes' }).waitFor();
    await s.highlight(page.getByRole('heading', { name: 'Claimed Staff Passes' }).locator('xpath=following-sibling::*[1]'), 2000);
    await s.click(page.getByRole('link', { name: 'View Show' }).first());
    await s.highlight(page.getByRole('group', { name: 'Add to calendar' }), 2200);
  },
};

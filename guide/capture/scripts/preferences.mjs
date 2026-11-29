// Email notifications and the genres you like, on your profile.
export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/profile'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/staff/profile');
    await s.point(page.getByLabel('Email notifications enabled'), 1200);
    // The genre box's text input (its placeholder goes once a genre is added)
    const genres = page.locator('input[list]');
    await s.type(genres, 'folk');
    await genres.press('Enter');
    await s.pause(500);
    await genres.pressSequentially('jazz', { delay: 55 });
    await genres.press('Enter');
    await s.pause(1000);
  },
};

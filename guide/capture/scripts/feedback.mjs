// Sending feedback or a bug report from the pass giveaway.
export default {
  as: 'staff',
  routes: ['/pass-giveaway/staff/shows'],
  async run(s) {
    const { page } = s;
    // Pretend the email went, since nothing sends email during a recording
    await page.route('**/api/users/feedback', (route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: '{}' }),
    );
    await s.open('/pass-giveaway/staff/shows');
    if (s.isPhone) await s.click(page.getByRole('button', { name: 'Open navigation' }));
    await s.click(page.getByRole('button', { name: 'Send Feedback / Report a Bug' }));
    await s.type(
      page.getByLabel('Your feedback or bug report:'),
      "The Venues page doesn't show the Freight's reps.",
    );
    await s.click(page.getByRole('button', { name: 'Send Feedback', exact: true }));
    await page.getByText('Feedback sent!').waitFor();
    await s.pause(600);
  },
};

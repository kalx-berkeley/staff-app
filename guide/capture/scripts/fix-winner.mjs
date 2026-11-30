// Correcting a winner's name after giving away their pass pair.
export default {
  as: 'dj-studio',
  routes: ['/pass-giveaway/dj/shows/:id'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    await s.click(s.card('Marigold Static w/ The Low Tides').getByRole('link', { name: 'View Show' }));
    // You can't give away another pair this shift, but you can still open it
    await s.highlight(page.getByRole('heading', { name: "You can't give away passes to this show right now" }).locator('..'), 2500);
    await s.click(page.getByRole('button', { name: 'I understand, show me this show' }));
    const activity = page.getByRole('heading', { name: 'Previous Giveaway Activity' }).locator('..');
    await s.highlight(activity, 1800);
    await s.click(activity.getByRole('button', { name: /Edit|Correct|Fix/ }).first());
    const name = page.getByLabel('Winner Name *');
    await s.click(name);
    await name.fill('');
    await name.pressSequentially('Jamie Torres', { delay: 55 });
    await s.click(page.getByRole('button', { name: /Save/ }).first());
    await s.pause(1500);
  },
};

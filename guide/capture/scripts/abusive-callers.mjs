// An abusive caller rings while a DJ page is open: the warning covers the
// page until dismissed. Then a note on the Abusive Callers list.
export default {
  as: 'dj-studio',
  callerId: true,
  routes: ['/pass-giveaway/dj/shows', '/pass-giveaway/dj/abusive-callers'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/dj/shows');
    await s.pause(800);
    // Seeded on the list, with a note
    await s.fakeCall({ line: 1, number: '5105550166', rings: 2 });
    const warning = page.getByRole('alertdialog', { name: 'Abusive caller' });
    await warning.waitFor();
    await s.highlight(warning.locator('.prohibited-call'), 3500);
    await s.click(warning.getByRole('button', { name: 'Dismiss' }));

    await s.nav('Abusive Callers');
    const card = page.locator('.prohibited-caller-card').first();
    await card.waitFor();
    await s.highlight(card, 1500);
    await s.click(card.getByRole('button', { name: 'Add a note' }));
    await s.type(card.getByLabel('What happened?'), 'Called again during the 8pm giveaway.');
    await s.click(card.getByRole('button', { name: 'Save note' }));
    await card.getByText('Called again during the 8pm giveaway.').waitFor();
    await s.highlight(card.locator('.prohibited-caller-note').first(), 1500);
  },
};

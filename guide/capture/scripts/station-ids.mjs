// Promotions → Admin → Station IDs: the possible misspellings, then
// correcting a recording that's from two bands.
export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/admin/station-ids'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open('/pass-giveaway/promotions/admin/station-ids');
    const artists = page.locator('#artists');
    const name = (text) => artists.locator('summary strong', { hasText: new RegExp(`^${text}$`) });
    await name('Velvet Orchard').waitFor();

    await s.select(artists.getByLabel('Show'), 'Possible misspellings');
    const misspelled = name('Lowlight Parad');
    await misspelled.waitFor();
    await s.click(misspelled);
    await s.highlight(artists.locator('dt', { hasText: 'Possible misspelling of' }).locator('xpath=following-sibling::dd[1]'), 2200);

    await s.select(artists.getByLabel('Show'), 'All artists');
    const collaboration = name('Cassette Weather & Juniper Wade');
    await collaboration.waitFor();
    await s.click(collaboration);
    const card = artists.locator('.station-id-artist', { hasText: 'Cassette Weather & Juniper Wade' });
    await s.click(card.getByRole('button', { name: 'Correct artists' }));

    const editor = page.locator('.station-id-editor');
    const names = editor.getByLabel(/^Artists in this recording/);
    await names.fill('');
    await s.type(names, 'Cassette Weather\nJuniper Wade');
    await s.click(editor.getByRole('button', { name: 'Save' }));
    const saved = page.locator('.station-id-corrections li', { hasText: 'Cassette Weather, Juniper Wade' });
    await saved.waitFor();
    await s.highlight(saved, 2200);
  },
};

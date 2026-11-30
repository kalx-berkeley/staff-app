// Tagging the bands in a show's name with their MusicBrainz records.
import { fakeMusicBrainz } from '../lib/fakes.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/new'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await fakeMusicBrainz(page, [
      { id: '5b1c0e6a-0000-4000-8000-000000000002', name: 'Pale Harbor', type: 'Group', country: 'US', tags: ['dream pop', 'shoegaze'] },
      { id: '5b1c0e6a-0000-4000-8000-000000000003', name: 'Pale Harbor', type: 'Person', country: 'GB', disambiguation: 'Scottish folk singer' },
      { id: '5b1c0e6a-0000-4000-8000-000000000004', name: 'Fernhill', type: 'Group', country: 'US', tags: ['indie pop'] },
    ]);
    await s.open('/pass-giveaway/promotions/shows/new');
    const eventName = page.getByRole('textbox', { name: /Event name/ });
    await s.type(eventName, 'Pale Harbor with Fernhill');
    await s.selectText(eventName, 'Pale Harbor');
    await s.highlight(page.locator('.band-search-panel'), 1500);
    await s.click(page.locator('.band-search-result').first().getByRole('button', { name: 'Select', exact: true }));
    await s.selectText(eventName, 'Fernhill');
    await s.click(page.locator('.band-search-result').first().getByRole('button', { name: 'Select', exact: true }));
    await s.highlight(page.getByText('Tagged artists:').locator('..'), 2000);
  },
};

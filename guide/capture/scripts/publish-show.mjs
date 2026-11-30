// Publishing a draft show, and the reminder when no bands are tagged.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/:id'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/promotions/shows/${showId('Static Bloom')}`);
    await s.click(page.getByRole('button', { name: 'Publish Show' }));
    await s.highlight(page.getByText('No bands or artists are tagged').locator('..'), 3500);
    await s.click(page.getByRole('button', { name: 'Publish anyway' }));
    await page.locator('.status-badge, [class*="badge"]', { hasText: 'published' }).first().waitFor();
    await s.highlight(page.getByText('published', { exact: true }).first());
  },
};

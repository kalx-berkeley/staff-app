// Unpublishing, editing and deleting a show, and restoring a deleted one.
import { showId } from '../lib/flows.mjs';

export default {
  as: 'promotions',
  routes: ['/pass-giveaway/promotions/shows/:id/edit', '/pass-giveaway/promotions/admin'],
  viewports: ['desktop'],
  async run(s) {
    const { page } = s;
    await s.open(`/pass-giveaway/promotions/shows/${showId('Silent Shorts Night')}`);
    await s.point(page.getByRole('button', { name: 'Unpublish Show' }), 1000);
    await s.click(page.getByRole('link', { name: 'Edit' }));
    await s.click(page.getByRole('button', { name: 'Delete Show' }));
    await s.click(page.locator('.modal-content').getByRole('button', { name: /Delete/ }));
    await page.getByRole('heading', { name: 'Shows' }).waitFor();
    await s.nav('Admin');
    const deleted = page.getByRole('heading', { name: 'Deleted Shows' }).locator('..');
    await s.highlight(deleted, 1500);
    await s.click(deleted.getByRole('button', { name: /Restore|Undelete/ }).first());
  },
};

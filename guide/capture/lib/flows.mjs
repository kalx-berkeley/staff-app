// Steps several capture scripts share.

// The seeded shows' IDs, which are the order backend/scripts/seed_guide.py's
// SHOWS creates them in. Keep the two in step.
const SHOW_ORDER = [
  'Marigold Static w/ The Low Tides',
  'Juniper Wade',
  'Cassette Weather',
  'Silent Shorts Night',
  'Hollow Pines, Sunday Static',
  'Ruby Ansel Trio',
  'Static Bloom',
  'Velvet Orchard',
  'Paper Lanterns',
  'Lowlight Parade',
  'Dune Choir',
];

/** A seeded show's ID, by its event name. */
export function showId(name) {
  const index = SHOW_ORDER.indexOf(name);
  if (index === -1) throw new Error(`No seeded show "${name}"`);
  return index + 1;
}

/**
 * Open the Promotions view's new show form and fill in its name, venue and
 * date, the way every show starts.
 */
export async function startNewShow(s, { name, venue, date }) {
  const { page } = s;
  await s.open('/pass-giveaway/promotions/shows');
  await s.click(page.getByRole('link', { name: 'New Show' }));
  await s.type(page.getByRole('textbox', { name: /Event name/ }), name);
  if (venue) {
    const select = page.getByLabel(/^Venue/);
    const mine = await select.locator('option', { hasText: venue }).count();
    if (!mine) await s.click(page.getByRole('button', { name: 'All Venues' }));
    await s.select(select, venue);
  }
  if (date) await s.type(page.getByPlaceholder('MM/DD/YYYY').first(), date);
}

/** Open the show form's Advanced section. */
export async function openAdvanced(s) {
  await s.click(s.page.getByRole('button', { name: /Advanced/ }));
}

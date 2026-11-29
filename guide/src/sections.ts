/**
 * The guide's folders (under src/content/docs/) and their sidebar labels, in
 * sidebar order. astro.config.mjs builds the sidebar from this, so a new
 * folder only needs adding here.
 */
export const SECTIONS: Record<string, string> = {
  'start-here': 'Start here',
  basics: 'Basics',
  'pass-giveaway/promotions': 'Pass Giveaway: Promotions',
  'pass-giveaway/staff': 'Pass Giveaway: Staff',
  'pass-giveaway/dj': 'Pass Giveaway: DJ studio',
  'pass-giveaway/station-office': 'Pass Giveaway: Station office',
  admin: 'KALX Staff Admin',
  analytics: 'KALX Staff Analytics',
  reference: 'Reference',
};

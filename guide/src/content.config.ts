import { defineCollection, z } from 'astro:content';
import { docsLoader, i18nLoader } from '@astrojs/starlight/loaders';
import { docsSchema, i18nSchema } from '@astrojs/starlight/schema';
import { ROLE_IDS } from './roles';

export const collections = {
  // Starlight's interface text we change, in src/content/i18n/en.json
  i18n: defineCollection({ loader: i18nLoader(), schema: i18nSchema() }),
  docs: defineCollection({
    loader: docsLoader(),
    schema: docsSchema({
      extend: z.object({
        /** Who can do the task, shown as badges (see src/roles.ts). */
        roles: z.array(z.enum(ROLE_IDS)).default([]),
        /**
         * The app routes this page documents, as full paths with the
         * sub-site prefix (e.g. /pass-giveaway/promotions/shows/new).
         * frontend/src/guideCoverage.test.ts fails when an app route has no
         * page, or a page names a route that doesn't exist.
         */
        covers: z.array(z.string()).default([]),
      }),
    }),
  }),
};

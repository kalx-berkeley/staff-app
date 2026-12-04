import fs from 'node:fs';
import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import starlightLinksValidator from 'starlight-links-validator';
import { SECTIONS } from './src/sections';

// A sidebar group for each folder in SECTIONS that has pages yet
const sidebar = Object.entries(SECTIONS)
  .filter(([folder]) => fs.existsSync(new URL(`./src/content/docs/${folder}`, import.meta.url)))
  .map(([folder, label]) => ({
    label,
    collapsed: folder !== 'start-here' && folder !== 'basics',
    items: [{ autogenerate: { directory: folder } }],
  }));

// https://starlight.astro.build/reference/configuration/
export default defineConfig({
  // The production site, which Starlight uses for each page's canonical URL
  // and the sitemap. Staging builds use it too; the guide is behind the login,
  // so neither is ever crawled.
  site: 'https://staff.kalx.berkeley.edu',
  // Apache serves the built site at /guide/ (apache/sites/staff.conf)
  base: '/guide',
  trailingSlash: 'always',
  integrations: [
    starlight({
      title: 'KALX Staff Guide',
      description: 'How to use the KALX staff site, task by task.',
      logo: { src: './src/assets/logo.svg', alt: 'KALX' },
      favicon: '/favicon.svg',
      customCss: ['./src/styles/theme.css'],
      components: { PageTitle: './src/components/PageTitle.astro' },
      sidebar: [{ label: 'KALX Staff Site', link: '/', attrs: { target: '_self' } }, ...sidebar],
      lastUpdated: false,
      // The 404 page is src/content/docs/404.md, built at /guide/404/ like any
      // other page, which Apache's ErrorDocument shows (apache/sites/staff.conf).
      // Starlight's own 404 route would build the same page a second time.
      disable404Route: true,
      pagination: true,
      plugins: [
        // Fails the build on a broken link inside the guide. Links to the
        // staff site itself (outside /guide/) are left alone.
        starlightLinksValidator({ exclude: ['/', '/go/**', '/pass-giveaway/**', '/directory/**', '/workforms/**', '/admin/**', '/analytics/**'] }),
      ],
    }),
  ],
});

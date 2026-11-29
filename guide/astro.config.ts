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
      pagination: true,
      plugins: [
        // Fails the build on a broken link inside the guide. Links to the
        // staff site itself (outside /guide/) are left alone.
        starlightLinksValidator({ exclude: ['/', '/go/**', '/pass-giveaway/**', '/directory/**', '/workforms/**', '/admin/**', '/analytics/**'] }),
      ],
    }),
  ],
});

/**
 * The site's routes and the KALX Staff Guide's pages, read from source, for
 * the tests that keep the two in step (`src/guideCoverage.test.ts` and
 * `src/guideLinks.test.ts`).
 */

// Each sub-site's routes, by file (e.g. ../pass-giveaway/PassGiveawayApp.tsx)
const APP_SOURCES = import.meta.glob('../*/*App.tsx', {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

const GUIDE_DOCS = '../../../guide/src/content/docs/';

/** Each guide page's Markdown, by its path under /guide/ (e.g. "basics/sign-in"). */
export const GUIDE_PAGES: Record<string, string> = Object.fromEntries(
  Object.entries(
    import.meta.glob('../../../guide/src/content/docs/**/*.{md,mdx}', {
      query: '?raw',
      import: 'default',
      eager: true,
    }) as Record<string, string>,
  ).map(([file, markdown]) => [file.replace(GUIDE_DOCS, '').replace(/\.mdx?$/, ''), markdown]),
);

// Sub-sites whose guide pages are still to be written, by phase of
// docs/guide/specs/staff-guide/plan.md. Remove a prefix once its pages exist.
export const PENDING_PREFIXES = [
  '/directory', // phase 5
  '/workforms', // phase 5
];

/** Whether *route* is in a sub-site whose guide pages are still to come. */
export const isPending = (route: string): boolean =>
  PENDING_PREFIXES.some((prefix) => route === prefix || route.startsWith(`${prefix}/`));

export interface ParsedRoute {
  path: string;
  /** A redirect (Navigate or RoleBasedRedirect) or a catch-all, not a page. */
  redirect: boolean;
}

/** Read the <Route> tree of a sub-site's *App.tsx as full paths. */
export function parseRoutes(source: string, basePath: string): ParsedRoute[] {
  const routes: ParsedRoute[] = [];
  const stack: string[] = [basePath];
  const tag = /<Route(?![A-Za-z])|<\/Route>/g;
  let match: RegExpExecArray | null;
  while ((match = tag.exec(source))) {
    if (match[0] === '</Route>') {
      stack.pop();
      continue;
    }
    // Find the end of the opening tag, skipping {...} attribute values
    let depth = 0;
    let end = match.index + match[0].length;
    let selfClosing = false;
    for (; end < source.length; end++) {
      const char = source[end];
      if (char === '{') depth++;
      else if (char === '}') depth--;
      else if (depth === 0 && char === '>') {
        selfClosing = source[end - 1] === '/';
        break;
      }
    }
    const attributes = source.slice(match.index, end);
    tag.lastIndex = end;
    // Only the attributes outside {...}: a nested element's props don't count
    let outer = '';
    depth = 0;
    for (const char of attributes) {
      if (char === '{') depth++;
      if (depth === 0) outer += char;
      if (char === '}') depth--;
    }
    const parent = stack[stack.length - 1];
    const pathMatch = /\spath="([^"]*)"/.exec(outer);
    const isIndex = /\sindex(\s|\/|$)/.test(outer);
    let full = parent;
    if (pathMatch) {
      const own = pathMatch[1].replace(/^\/|\/$/g, '');
      full = own ? `${parent.replace(/\/$/, '')}/${own}` : parent;
    }
    full = full || '/';
    // A route with child routes is a layout around them, not a page
    if ((pathMatch || isIndex) && selfClosing) {
      routes.push({
        path: full,
        redirect: full.endsWith('*') || /<Navigate\b|<RoleBasedRedirect\b/.test(attributes),
      });
    }
    if (!selfClosing) stack.push(pathMatch ? full : parent);
  }
  return routes;
}

/** Every page route of the site, as full paths, without redirects. */
export function appRoutes(): string[] {
  const found = new Set<string>();
  for (const [file, source] of Object.entries(APP_SOURCES)) {
    // The folder is the sub-site's path, except the home page's
    const dir = file.split('/')[1];
    const basePath = dir === 'home' ? '' : `/${dir}`;
    for (const route of parseRoutes(source, basePath)) {
      if (!route.redirect) found.add(route.path);
    }
  }
  return [...found].sort();
}

const frontMatter = (markdown: string): string =>
  /^---\n([\s\S]*?)\n---/.exec(markdown)?.[1] ?? '';

const unquote = (value: string): string => {
  const quoted = /^(['"])(.*)\1$/.exec(value);
  return quoted ? quoted[2].replace(/''/g, "'") : value;
};

/** A page's `covers:` list, from its front matter (inline or one per line). */
export function parseCovers(markdown: string): string[] {
  const front = frontMatter(markdown);
  const inline = /^covers:\s*\[(.*)\]\s*$/m.exec(front);
  if (inline) {
    return inline[1]
      .split(',')
      .map((item) => unquote(item.trim()))
      .filter(Boolean);
  }
  const block = /^covers:\s*\n((?:\s+-\s.*\n?)*)/m.exec(front);
  if (!block) return [];
  return block[1]
    .split('\n')
    .map((line) => unquote(line.replace(/^\s+-\s*/, '').trim()))
    .filter(Boolean);
}

/** A page's title, from its front matter. */
export function parseTitle(markdown: string): string | null {
  const title = /^title:\s*(.+)$/m.exec(frontMatter(markdown));
  return title ? unquote(title[1].trim()) : null;
}

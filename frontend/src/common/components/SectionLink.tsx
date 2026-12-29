import { useEffect, useRef, useState, type MouseEvent } from 'react';

interface SectionLinkProps {
  /** The section's ID. */
  anchor: string;
  /** The section's title, for the link's label. */
  title: string;
  /** The URL to copy, when it's more than this page's path and the anchor. */
  getUrl?: () => string;
}

/**
 * A "#" link to a section of the page, which also copies the section's full
 * URL so it can be shared. Inside a `section-heading`, it only shows while the
 * heading is hovered or the link has focus (always, on touch screens).
 *
 * It replaces the page's history entry instead of adding one, so the back
 * button (and buttons that go back) still leave the page.
 */
export default function SectionLink({ anchor, title, getUrl }: SectionLinkProps) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  const handleClick = (e: MouseEvent) => {
    // Leave opening it in a new tab or window to the browser
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    const { origin, pathname } = window.location;
    window.location.replace(`#${anchor}`);
    navigator.clipboard
      ?.writeText(getUrl ? getUrl() : `${origin}${pathname}#${anchor}`)
      .then(() => {
        setCopied(true);
        clearTimeout(timer.current);
        timer.current = setTimeout(() => setCopied(false), 2000);
      })
      .catch(() => {});
  };

  return (
    <>
      <a
        className="section-link"
        href={`#${anchor}`}
        onClick={handleClick}
        aria-label={`Link to "${title}" (copies the link)`}
        title="Link to this section (copies the link)"
      >
        #
      </a>
      {copied && (
        <span className="section-link-copied" role="status">
          Link copied
        </span>
      )}
    </>
  );
}

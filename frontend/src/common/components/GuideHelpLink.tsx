import { useLocation } from 'react-router-dom';
import { guideLinkFor } from '../guideLinks';

/**
 * A "Help" link to the KALX Staff Guide's page for the page it's on (see
 * guideLinks.ts). DJ studio and station office guests can read the guide too.
 */
const GuideHelpLink = ({ className }: { className?: string }) => {
  // Re-render when the page changes; the guide page goes by the full path,
  // which includes the sub-site's prefix that the router's location leaves out
  useLocation();
  const { href, title } = guideLinkFor(window.location.pathname);
  return (
    <a
      className={className}
      href={href}
      title={title ? `KALX Staff Guide: ${title}` : 'KALX Staff Guide'}
    >
      Help
    </a>
  );
};

export default GuideHelpLink;

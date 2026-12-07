import { Link, useParams, useSearchParams } from 'react-router-dom';
import TabPage from './TabPage';
import { windowQuery } from './timeWindow';

export function OverviewPage() {
  return (
    <TabPage
      tab="overview"
      heading="Overview"
      intro="Radio Pass Giveaway metrics for the whole station. Click ⓘ next to any metric to see how it's calculated."
    />
  );
}

export function VenuesPage() {
  return <TabPage tab="venues" heading="Venues" intro="Click a venue for its own page." />;
}

function BackLink({ to, label }: { to: string; label: string }) {
  const [search] = useSearchParams();
  return (
    <Link className="analytics-back" to={`${to}${windowQuery(search)}`}>
      ← {label}
    </Link>
  );
}

export function VenuePage() {
  const { venueId = '' } = useParams();
  return (
    <>
      <BackLink to="/venues" label="All venues" />
      <TabPage tab="venue" heading="Venue" params={{ venue_id: venueId }} />
    </>
  );
}

export function DjsPage() {
  return <TabPage tab="djs" heading="DJs" intro="Click a DJ for their own page." />;
}

export function DjPage() {
  const { djKey = '' } = useParams();
  return (
    <>
      <BackLink to="/djs" label="All DJs" />
      <TabPage tab="dj" heading="DJ" params={{ dj: djKey }} />
    </>
  );
}

export function WinnersPage() {
  return (
    <TabPage
      tab="winners"
      heading="On-air winners"
      intro="Click a name for the winner's page: their wins, win-limit blocks and phone numbers."
    />
  );
}

export function WinnerPage() {
  const { winId = '' } = useParams();
  return (
    <>
      <BackLink to="/winners" label="All on-air winners" />
      <TabPage
        tab="winner"
        heading="On-air winner"
        params={{ win_id: winId }}
        intro="To link this winner's phone numbers or review similar names, click a name under Phone numbers: it opens Promotions → Admin → Linked Callers."
      />
    </>
  );
}

export function RepsPage() {
  return (
    <TabPage
      tab="reps"
      heading="Promotions reps"
      intro="Expand a row to see the shows. Highlighted shows were posted by someone who isn't one of the show's owners."
    />
  );
}

export function ShortLinksPage() {
  const [search] = useSearchParams();
  const slug = search.get('slug');
  return (
    <TabPage tab="short_links" heading="Short links" params={slug ? { slug } : undefined} />
  );
}

export function CallsPage() {
  return (
    <TabPage
      tab="calls"
      heading="Calls"
      intro="Calls to the DJ studio's phone lines, from caller ID on the studio computer, including calls from numbers on the abusive callers list."
    />
  );
}

export function UsagePage() {
  return <TabPage tab="usage" heading="Site usage" />;
}

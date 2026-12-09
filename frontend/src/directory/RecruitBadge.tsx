import type { DirectoryEntry } from './types';

/** A "Recruit" badge for people still in their first 3 months, or nothing for everyone else. */
export default function RecruitBadge({ entry }: { entry: DirectoryEntry }) {
  if (entry.lifecycle !== 'Recruit') return null;
  return (
    <>
      {' '}
      <span className="recruit-badge" title="In their first 3 months, not yet a Staffer">
        Recruit
      </span>
    </>
  );
}

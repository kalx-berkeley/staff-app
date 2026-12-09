import { useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import type { DirectoryEntry } from './types';
import { formatLeave } from '../common/utils';
import MarkdownContent from '../common/components/MarkdownContent';
import DjNames from './DjNames';
import { DJ_INELIGIBLE_NOTES, djIneligibility, hasOnLeaveStatus } from './djEligibility';
import RecruitBadge from './RecruitBadge';
import { lifecycleAndStatuses } from './directorySearch';
import StaffPhoto from './StaffPhoto';

interface DirectoryDetailProps {
  // null when the URL names someone who isn't in the directory
  entry: DirectoryEntry | null;
  isMe: boolean;
  // Whether to link to the full profile page: yours, or anyone's for site admins
  canSeeProfile: boolean;
  onClose: () => void;
}

// Everything the directory knows about one staff member, in a panel over the
// table. Its URL (/directory/:staffId) can be shared.
const DirectoryDetail = ({ entry, isMe, canSeeProfile, onClose }: DirectoryDetailProps) => {
  const closeRef = useRef<HTMLButtonElement>(null);
  const ineligible = entry && djIneligibility(entry);
  const leaveStatus = !!entry && hasOnLeaveStatus(entry);

  useEffect(() => {
    closeRef.current?.focus();
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [onClose]);

  return (
    <div className="directory-detail-overlay" onClick={onClose}>
      <aside
        className="directory-detail"
        role="dialog"
        aria-modal="true"
        aria-labelledby="directory-detail-name"
        onClick={(event) => event.stopPropagation()}
      >
        <button
          ref={closeRef}
          type="button"
          className="directory-detail-close"
          onClick={onClose}
          aria-label="Close"
        >
          ×
        </button>

        {entry === null ? (
          <p id="directory-detail-name">This person isn't in the staff directory.</p>
        ) : (
          <>
            <div className="directory-detail-heading">
              <StaffPhoto entry={entry} size="medium" />
              <div>
                <h2 id="directory-detail-name">
                  {entry.name}
                  <RecruitBadge entry={entry} />
                  {isMe && <span className="directory-me-tag">You</span>}
                </h2>
                {entry.pronouns && <div className="directory-pronouns">{entry.pronouns}</div>}
                {canSeeProfile && (
                  <Link
                    className="directory-profile-link"
                    to={isMe ? '/me' : `/${entry.id}/profile`}
                  >
                    {isMe ? 'View my full profile' : 'View full profile'}
                  </Link>
                )}
              </div>
            </div>

            {(leaveStatus || entry.loa_start || entry.loa_end) && (
              <p className="field-warning directory-leave">
                {entry.on_leave || leaveStatus ? 'On leave of absence' : 'Leave of absence scheduled'}:{' '}
                {formatLeave(entry) || 'dates not on record'}
              </p>
            )}

            <dl className="directory-detail-fields">
              <dt>Email</dt>
              <dd><a href={`mailto:${entry.email}`}>{entry.email}</a></dd>

              <dt>Phone</dt>
              <dd>{entry.phone ? <a href={`tel:${entry.phone}`}>{entry.phone}</a> : '—'}</dd>

              <dt>DJ name</dt>
              <dd>
                {entry.dj_name ? <DjNames entry={entry} /> : '—'}
                {entry.dj_name && ineligible && (
                  <p className="directory-dj-ineligible">{DJ_INELIGIBLE_NOTES[ineligible]}</p>
                )}
              </dd>

              {(entry.dj_name || entry.dj_quiz_years.length > 0) && (
                <>
                  <dt>DJ Quiz</dt>
                  <dd>
                    {entry.dj_quiz_years.length > 0 ? entry.dj_quiz_years.join(', ') : 'None on record'}
                  </dd>
                </>
              )}

              <dt>Departments</dt>
              <dd>{entry.departments.length > 0 ? entry.departments.join(', ') : '—'}</dd>

              <dt>Status</dt>
              <dd>{lifecycleAndStatuses(entry).join(', ')}</dd>

              <dt>Titles and roles</dt>
              <dd>
                {/* A rich text field in Airtable, which returns Markdown */}
                {entry.titles_and_roles ? (
                  <MarkdownContent className="directory-titles" content={entry.titles_and_roles} />
                ) : (
                  '—'
                )}
              </dd>
            </dl>
          </>
        )}
      </aside>
    </div>
  );
};

export default DirectoryDetail;

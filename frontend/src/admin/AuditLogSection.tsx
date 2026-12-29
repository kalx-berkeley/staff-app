import { useEffect, useState, type KeyboardEvent } from 'react';
import SectionLink from '../common/components/SectionLink';
import { useAuth } from '../common/contexts/authHooks';
import type { APIError } from '../common/types';
import { adminAPI } from './api';
import { AREAS, type AuditLogFilterOptions, type AuditLogItem } from './types';
import { toPacificDateInputValue } from './utils';
import { formatPacific } from '../common/dateTime';

const PAGE_SIZE = 50;

const defaultSince = (): string => {
  const d = new Date();
  d.setDate(d.getDate() - 7);
  return toPacificDateInputValue(d);
};

// The audit log of every sub-site, filtered by date, area, event type, actor
// and role. Promotions admins who aren't site admins get only the pass
// giveaway's entries, so they aren't shown the area.
export default function AuditLogSection() {
  const { user } = useAuth();
  const showArea = !!user?.is_site_admin;
  const [area, setArea] = useState('');
  const [entries, setEntries] = useState<AuditLogItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [offset, setOffset] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [eventType, setEventType] = useState('');
  const [actorEmail, setActorEmail] = useState('');
  const [actorRole, setActorRole] = useState('');
  const [since, setSince] = useState(defaultSince);
  const [until, setUntil] = useState(() => toPacificDateInputValue(new Date()));
  const [filterOptions, setFilterOptions] = useState<AuditLogFilterOptions>({
    event_types: [],
    actor_emails: [],
    actor_roles: [],
  });

  // Suggestions for the event type and actor email filters, and the role
  // menu's roles. Without them the text filters still work and the role menu
  // offers only "All roles", so a failure is ignored.
  useEffect(() => {
    let cancelled = false;
    adminAPI
      .getAuditLogFilterOptions()
      .then((options) => {
        if (!cancelled) setFilterOptions(options);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const load = async (reset: boolean) => {
    setLoading(true);
    setError(null);
    const from = reset ? 0 : offset;
    try {
      const page = await adminAPI.getAuditLog({
        event_type: eventType || undefined,
        area: area || undefined,
        actor_email: actorEmail || undefined,
        actor_role: actorRole || undefined,
        since: since || undefined,
        until: until || undefined,
        limit: PAGE_SIZE,
        offset: from,
      });
      setEntries((prev) => (reset ? page : [...prev, ...page]));
      setOffset(from + page.length);
      setHasMore(page.length === PAGE_SIZE);
    } catch (err) {
      const detail = (err as APIError).detail;
      setError(typeof detail === 'string' ? detail : 'Failed to load audit log');
    } finally {
      setLoading(false);
    }
  };

  const loadOnEnter = (e: KeyboardEvent) => {
    if (e.key === 'Enter') load(true);
  };

  return (
    <section className="admin-section" id="audit-log">
      <h2 className="section-heading">
        Audit Log
        <SectionLink anchor="audit-log" title="Audit Log" />
      </h2>
      <div className="audit-log-filters">
        <label className="audit-log-filter-label">
          From
          <input type="date" value={since} onChange={(e) => setSince(e.target.value)} />
        </label>
        <label className="audit-log-filter-label">
          To
          <input type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
        </label>
        {showArea && (
          <select aria-label="Area" value={area} onChange={(e) => setArea(e.target.value)}>
            <option value="">All areas</option>
            {AREAS.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </select>
        )}
        <input
          type="text"
          placeholder="Event type"
          aria-label="Event type"
          list="audit-log-event-types"
          value={eventType}
          onChange={(e) => setEventType(e.target.value)}
          onKeyDown={loadOnEnter}
        />
        <input
          type="text"
          placeholder="Actor email"
          aria-label="Actor email"
          list="audit-log-actor-emails"
          value={actorEmail}
          onChange={(e) => setActorEmail(e.target.value)}
          onKeyDown={loadOnEnter}
        />
        <select aria-label="Role" value={actorRole} onChange={(e) => setActorRole(e.target.value)}>
          <option value="">All roles</option>
          {filterOptions.actor_roles.map((role) => (
            <option key={role} value={role}>
              {role}
            </option>
          ))}
        </select>
        <datalist id="audit-log-event-types">
          {filterOptions.event_types.map((t) => (
            <option key={t} value={t} />
          ))}
        </datalist>
        <datalist id="audit-log-actor-emails">
          {filterOptions.actor_emails.map((email) => (
            <option key={email} value={email} />
          ))}
        </datalist>
        <button className="btn-primary" onClick={() => load(true)} disabled={loading}>
          {loading && entries.length === 0 ? 'Loading…' : 'Load'}
        </button>
      </div>
      {error && <div className="error-message">{error}</div>}
      {entries.length === 0 && !loading && !error && (
        <p className="field-help">Use the filters above and click Load to fetch entries.</p>
      )}
      {entries.length > 0 && (
        <>
          <div className="audit-log-table-wrapper">
            <table className="audit-log-table">
              <thead>
                <tr>
                  <th>Time</th>
                  {showArea && <th>Area</th>}
                  <th>Event</th>
                  <th>Actor</th>
                  <th>Role</th>
                  <th>Entity</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr key={entry.id}>
                    <td className="audit-log-time">
                      {formatPacific(entry.occurred_at)}
                    </td>
                    {showArea && <td>{entry.area}</td>}
                    <td>
                      <code>{entry.event_type}</code>
                    </td>
                    <td>{entry.actor_email ?? '—'}</td>
                    <td>{entry.actor_role ?? '—'}</td>
                    <td>
                      {entry.entity_type
                        ? `${entry.entity_type}${entry.entity_id != null ? ` #${entry.entity_id}` : ''}`
                        : '—'}
                    </td>
                    <td className="audit-log-details">
                      {entry.details ? (
                        <details>
                          <summary>{JSON.stringify(entry.details)}</summary>
                          <pre>{JSON.stringify(entry.details, null, 2)}</pre>
                        </details>
                      ) : (
                        '—'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {hasMore && (
            <button className="btn-secondary" onClick={() => load(false)} disabled={loading}>
              {loading ? 'Loading…' : 'Load More'}
            </button>
          )}
        </>
      )}
    </section>
  );
}

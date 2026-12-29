import { useState, useEffect, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { showsAPI } from '../api';
import SearchBar from '../promotions/SearchBar';
import { Tooltip, EnrichedShowName, FeatureBinBadge, KalxLiveBadge, DatePicker } from '../components';
import type { ShowSummary } from '../types';
import type { APIError } from '../../common/types';
import { usePageTitle } from '../../common/hooks/usePageTitle';
import { useRestoreScrollOnBack } from '../../common/hooks/useRestoreScrollOnBack';
import { AGE_CHECK_BADGES, WHEELCHAIR_ACCESSIBLE_LABELS, ageCheckMessage, compareShows, formatShowRating, isMovieShow } from '../utils';
import { formatCalendarDate, formatCalendarDateRange } from '../../common/dateTime';
import { useShowListFilters, type ShowListFilterOptions, type ShowSort } from '../showListUrlState';
import { useMyAgeChecks } from '../useMyAgeChecks';
import { useCanReservePairs } from '../useCanReservePairs';
import { useAuth } from '../../common/contexts/authHooks';
import type { AgeCheck } from '../types';

const VIEW_MODE_KEY = 'kalx_staff_view_mode';

type StatusFilter = 'available' | 'reservable' | 'published' | 'all';

// Staff passes left to claim, counting ones only held for another staff
// member's +1 guest (a claim takes those over).
const claimableStaffCount = (show: ShowSummary): number =>
  show.available_staff_count + show.guest_hold_staff_count;

// A show whose staff passes can still be claimed: published, before its
// planned close time, with at least one staff pass left.
const hasAvailableStaffPasses = (show: ShowSummary): boolean =>
  show.status === 'published' && !show.planned_close_passed && claimableStaffCount(show) > 0;

// Pass pairs a DJ can still reserve for a shift: none once the show has closed
// or its planned close time has passed. The show page also applies the show's
// reservation deadline, and stops reps reserving pairs at their own venues.
const reservablePairCount = (show: ShowSummary): number =>
  show.status === 'published' && !show.planned_close_passed ? show.unassigned_pair_count : 0;

const FILTER_OPTIONS: ShowListFilterOptions<StatusFilter> = {
  statuses: ['available', 'reservable', 'published', 'all'],
  defaultStatus: 'published',
};

const PAIRS_TOOLTIP =
  'Pass pairs no DJ has reserved yet. Reserve one from the show page to give away on air during your shift.';

/** A 21+ show the signed-in staff member is, or might be, too young for. */
const AgeCheckBadge = ({ check, show }: { check: AgeCheck | undefined; show: ShowSummary }) =>
  check ? (
    <span
      className={`age-check-badge${check === 'under_21' ? ' age-check-badge-under-21' : ''}`}
      title={ageCheckMessage(check, show)}
    >
      {AGE_CHECK_BADGES[check]}
    </span>
  ) : null;

const ShowBrowser = () => {
  usePageTitle('Shows · Staff');
  const { user } = useAuth();
  const ageChecks = useMyAgeChecks(!!user?.profile);
  const [rawShows, setRawShows] = useState<ShowSummary[]>([]);
  const [filteredShows, setFilteredShows] = useState<ShowSummary[]>([]);
  const [showsLoading, setShowsLoading] = useState(true);
  const canReservePairs = useCanReservePairs(!!user?.profile);
  // Wait for both, so shows don't un-dim or appear after the page is drawn
  const loading = showsLoading || canReservePairs === null;
  const scrollRootRef = useRestoreScrollOnBack(!loading);
  const [error, setError] = useState<string | null>(null);
  const [filters, updateFilters] = useShowListFilters(FILTER_OPTIONS);
  const { sort: sortBy, dateFrom, dateTo } = filters;
  // A shared link can ask for the DJs' filter for someone who doesn't have it
  const statusFilter =
    filters.status === 'reservable' && !canReservePairs
      ? FILTER_OPTIONS.defaultStatus
      : filters.status;
  const addGenre = (g: string) =>
    updateFilters({ genre: filters.genre ? filters.genre + ', ' + g : g });
  const [viewMode, setViewMode] = useState<'card' | 'compact'>(
    (localStorage.getItem(VIEW_MODE_KEY) as 'card' | 'compact') || 'card'
  );

  const loadShows = async () => {
    try {
      setShowsLoading(true);
      setError(null);
      const params = {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      };
      const data = await showsAPI.list(params);
      setRawShows(data.filter((show) => show.status !== 'draft'));
    } catch (err) {
      const apiError = err as APIError;
      setError(
        typeof apiError.detail === 'string' ? apiError.detail : 'Failed to load shows'
      );
    } finally {
      setShowsLoading(false);
    }
  };

  useEffect(() => {
    loadShows();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dateFrom, dateTo]);

  // Shows with no staff passes, such as the on-air half of a split show, are
  // only for people who can reserve their pass pairs
  // (see docs/pass-giveaway/specs/staff-passes-another-date/plan.md)
  const allShows = useMemo(
    () =>
      rawShows.filter(
        (show) => show.num_staff_passes > 0 || (canReservePairs && show.num_pass_pairs > 0)
      ),
    [rawShows, canReservePairs]
  );

  /** Nothing left on the show for this person, so it's greyed out. */
  const hasNothingLeft = (show: ShowSummary): boolean =>
    claimableStaffCount(show) === 0 && !(canReservePairs && reservablePairCount(show) > 0);

  const handleViewMode = (mode: 'card' | 'compact') => {
    setViewMode(mode);
    localStorage.setItem(VIEW_MODE_KEY, mode);
  };

  const formatDate = (dateStr: string) =>
    formatCalendarDate(dateStr, {
      weekday: 'short',
      year: 'numeric',
      month: 'short',
      day: 'numeric',
    });

  const formatDateShort = (dateStr: string) =>
    formatCalendarDate(dateStr, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });

  const formatTime = (timeStr: string) => {
    const [hours, minutes] = timeStr.split(':');
    const hour = parseInt(hours);
    const ampm = hour >= 12 ? 'PM' : 'AM';
    const displayHour = hour % 12 || 12;
    return `${displayHour}:${minutes} ${ampm}`;
  };

  const formatDateRange = (startDateStr: string, endDateStr: string): string =>
    formatCalendarDateRange(startDateStr, endDateStr);

  const statusFiltered =
    statusFilter === 'all'
      ? filteredShows
      : statusFilter === 'available'
        ? filteredShows.filter(hasAvailableStaffPasses)
        : statusFilter === 'reservable'
          ? filteredShows.filter((show) => reservablePairCount(show) > 0)
          : filteredShows.filter((show) => show.status === 'published');

  const sortedShows = [...statusFiltered].sort((a, b) => compareShows(a, b, sortBy));

  return (
    <div className="show-browser" ref={scrollRootRef}>
      <div className="page-header">
        <h2>Available Shows</h2>
        <p className="page-description">
          {canReservePairs
            ? 'Browse published shows, claim staff passes and reserve pass pairs to give away on your shift'
            : 'Browse published shows and claim staff passes'}
        </p>
      </div>

      <SearchBar shows={allShows} onSearch={setFilteredShows} filters={filters} onFiltersChange={updateFilters} />

      <div className="sort-controls">
        <span className="label-with-help" style={{ display: 'inline-flex' }}>
          <span>Filter by status:</span>
          <Tooltip text={`Shows With Staff Passes Available: only open shows with staff passes left to claim. ${canReservePairs ? 'Shows With Pass Pairs to Reserve: only open shows with pass pairs no DJ has reserved. ' : ''}Published Shows: every active show, including ones whose staff passes are all claimed. All Shows: also includes closed shows where passes are no longer available.`} />
        </span>
        <select
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => updateFilters({ status: e.target.value as StatusFilter })}
        >
          <option value="available">Shows With Staff Passes Available</option>
          {canReservePairs && (
            <option value="reservable">Shows With Pass Pairs to Reserve</option>
          )}
          <option value="published">Published Shows</option>
          <option value="all">All Shows</option>
        </select>

        <label htmlFor="staff-sort-by" style={{ marginLeft: '1rem' }}>Sort by:</label>
        <select
          id="staff-sort-by"
          value={sortBy}
          onChange={(e) => updateFilters({ sort: e.target.value as ShowSort })}
        >
          <option value="date">Date (soonest first)</option>
          <option value="band">Band name</option>
          <option value="venue">Venue name</option>
          <option value="published">Published (newest first)</option>
        </select>

        <span style={{ marginLeft: '1rem' }}>
          <label htmlFor="staff-date-from">From:</label>{' '}
          <DatePicker
            id="staff-date-from"
            value={dateFrom}
            onChange={(value) => updateFilters({ dateFrom: value })}
            style={{ fontSize: '0.9rem' }}
          />
        </span>
        <span style={{ marginLeft: '0.5rem' }}>
          <label htmlFor="staff-date-to">To:</label>{' '}
          <DatePicker
            id="staff-date-to"
            value={dateTo}
            onChange={(value) => updateFilters({ dateTo: value })}
            style={{ fontSize: '0.9rem' }}
          />
        </span>

        <div className="view-toggle">
          <button
            className={viewMode === 'card' ? 'active' : ''}
            onClick={() => handleViewMode('card')}
            title="Card view"
          >
            Cards
          </button>
          <button
            className={viewMode === 'compact' ? 'active' : ''}
            onClick={() => handleViewMode('compact')}
            title="Compact list view"
          >
            List
          </button>
        </div>
      </div>

      {error ? (
        <div className="error">
          <p>Error: {error}</p>
          <button onClick={loadShows} className="btn-primary">
            Retry
          </button>
        </div>
      ) : loading ? (
        <div className="loading">Loading shows...</div>
      ) : sortedShows.length === 0 ? (
        <div className="no-shows">
          <p>
            {statusFilter === 'available'
              ? 'No shows have staff passes available at this time.'
              : statusFilter === 'reservable'
                ? 'No shows have pass pairs to reserve at this time.'
                : statusFilter === 'published'
                  ? 'No published shows available at this time.'
                  : 'No shows available at this time.'}
          </p>
        </div>
      ) : viewMode === 'compact' ? (
        <div className="shows-list">
          <table className="shows-list-table">
            <thead>
              <tr>
                <th>Event</th>
                <th>Venue</th>
                <th>Date</th>
                <th>Time</th>
                <th>
                  Staff Passes
                  <Tooltip text="Available staff passes for this show" />
                </th>
                {canReservePairs && (
                  <th>
                    Pass Pairs to Reserve
                    <Tooltip text={PAIRS_TOOLTIP} />
                  </th>
                )}
                <th></th>
              </tr>
            </thead>
            <tbody>
              {sortedShows.map((show) => {
                const adjustedAvailableCount = claimableStaffCount(show);
                const noPasses = hasNothingLeft(show);
                const isClosed = show.status === 'closed';
                const rowClass = [noPasses ? 'show-dimmed' : '', isClosed ? 'show-row-closed' : ''].filter(Boolean).join(' ');
                const passCountDisplay = String(adjustedAvailableCount);
                return (
                  <tr key={show.id} className={[rowClass, show.co_announce ? 'show-row-co-announce' : ''].filter(Boolean).join(' ') || undefined}>
                    <td>
                      <EnrichedShowName eventName={show.event_name} bands={show.bands ?? []} onGenreClick={addGenre} />
                      {isClosed && <span className="status-badge status-closed" style={{ marginLeft: '0.5rem', fontSize: '0.7rem', verticalAlign: 'middle' }}>Closed</span>}
                      {show.co_announce && (
                        <span className="co-announce-badge" style={{ marginLeft: '0.5rem' }}>📢 Co-Announce</span>
                      )}
                      {ageChecks[show.id] && (
                        <span style={{ marginLeft: '0.5rem' }}>
                          <AgeCheckBadge check={ageChecks[show.id]} show={show} />
                        </span>
                      )}
                      {show.in_feature_bin && (
                        <span style={{ marginLeft: '0.5rem' }}>
                          <FeatureBinBadge releases={show.feature_bin_releases} />
                        </span>
                      )}
                      {show.on_kalx_live && (
                        <span style={{ marginLeft: '0.5rem' }}>
                          <KalxLiveBadge appearances={show.kalx_live_appearances} />
                        </span>
                      )}
                    </td>
                    <td>{show.venue.name}</td>
                    <td>{show.show_start_date ? formatDateRange(show.show_start_date, show.show_date) : formatDateShort(show.show_date)}</td>
                    <td>{show.show_start_date ? '—' : formatTime(show.show_time!)}</td>
                    <td>{passCountDisplay}</td>
                    {canReservePairs && <td>{reservablePairCount(show)}</td>}
                    <td>
                      <Link to={`/staff/shows/${show.id}`} className="btn-primary btn-small">
                        View
                      </Link>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="shows-grid">
          {sortedShows.map((show) => {
            const adjustedAvailableCount = claimableStaffCount(show);
            const noPasses = hasNothingLeft(show);
            const isClosed = show.status === 'closed';
            const cardClass = ['show-card', noPasses ? 'show-card-dimmed' : '', isClosed ? 'show-card-closed' : '', show.co_announce ? 'show-card-co-announce' : ''].filter(Boolean).join(' ');
            const passCountDisplay = String(adjustedAvailableCount);
            const cardTitle = !noPasses
              ? undefined
              : canReservePairs
                ? 'No staff passes or pass pairs available for this show'
                : 'No staff passes available for this show';
            return (
              <div
                key={show.id}
                className={cardClass}
                title={cardTitle}
              >
                <div className="show-card-header">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                    <h3 style={{ margin: 0 }}><EnrichedShowName eventName={show.event_name} bands={show.bands ?? []} onGenreClick={addGenre} /></h3>
                    {isClosed && <span className="status-badge status-closed">Closed</span>}
                    {show.co_announce && <span className="co-announce-badge">📢 Co-Announce</span>}
                    <AgeCheckBadge check={ageChecks[show.id]} show={show} />
                    {show.in_feature_bin && <FeatureBinBadge releases={show.feature_bin_releases} />}
                    {show.on_kalx_live && <KalxLiveBadge appearances={show.kalx_live_appearances} />}
                  </div>
                  <span className="show-genre-list">
                    {(show.genre ?? []).map((g) => (
                      <span
                        key={g}
                        className="show-genre show-genre-clickable"
                        onClick={() => updateFilters({ genre: g })}
                        title="Click to filter by this genre"
                      >
                        {g}
                      </span>
                    ))}
                  </span>
                </div>

                <div className="show-card-body">
                  <div className="show-card-details">
                    <div className="info-row">
                      <span className="info-label">Venue:</span>
                      <span className="info-value">{show.venue.name}</span>
                    </div>
                    <div className="info-row">
                      <span className="info-label">{show.show_start_date ? 'Dates:' : 'Date:'}</span>
                      <span className="info-value">{show.show_start_date ? formatDateRange(show.show_start_date, show.show_date) : formatDate(show.show_date)}</span>
                    </div>
                    {!show.show_start_date && (
                    <div className="info-row">
                      <span className="info-label">Time:</span>
                      <span className="info-value">{formatTime(show.show_time!)}</span>
                    </div>
                    )}
                    <div className="info-row">
                      <span className="info-label">{isMovieShow(show) ? 'Rating:' : 'Age:'}</span>
                      <span className="info-value">{formatShowRating(show)}</span>
                    </div>
                    <div className="info-row">
                      <span className="info-label">Accessible:</span>
                      <span className="info-value">
                        {WHEELCHAIR_ACCESSIBLE_LABELS[show.wheelchair_accessible]}
                      </span>
                    </div>
                  </div>

                  <div className="pass-availability">
                    <div className="availability-badge">
                      <span className="badge-label">
                        Staff Passes Available:
                        <Tooltip text="Staff passes let you attend the show. Claim one to reserve your spot — each pass admits 1 person." />
                      </span>
                      <span className="badge-count">{passCountDisplay}</span>
                    </div>
                    {canReservePairs && (
                      <div className="availability-badge">
                        <span className="badge-label">
                          Pass Pairs to Reserve:
                          <Tooltip text={PAIRS_TOOLTIP} />
                        </span>
                        <span className="badge-count">{reservablePairCount(show)}</span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="show-card-footer">
                  <Link to={`/staff/shows/${show.id}`} className="btn-primary">
                    View
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};

export default ShowBrowser;

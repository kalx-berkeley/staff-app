import { useState, useEffect, useCallback } from 'react';
import { Link, useParams, useNavigate, useLocation } from 'react-router-dom';
import { showsAPI } from '../api';
import { EnrichedShowName, FeatureBinBadge, KalxLiveBadge } from '../components';
import MarkdownContent from '../../common/components/MarkdownContent';
import { formatPhone } from '../../common/utils';
import { usePageTitle } from '../../common/hooks/usePageTitle';
import { DJ_SHOW_GIVEAWAY_WINDOW_HOURS, KALX_CALL_IN_PHONE, KALX_CALL_IN_PHONE_LETTERS, canDjEditWinner, findRecentDjGiveaway, formatShowRating, isDjGiveawayClosed, isMovieShow, isPreassignedTo } from '../utils';
import { useOnAir } from './onAirContext';
import WinnerEditForm from './WinnerEditForm';
import { clearGiveawayOutcome, peekGiveawayOutcome, peekGiveawayVisitId } from './giveawayOutcome';
import WheelchairAccessibleChecks from './WheelchairAccessibleChecks';
import GiveawayClosedNotice from './GiveawayClosedNotice';
import { useShowCloseRecheck } from './useRefreshWhileVisible';
import type { ShowResponse, PassResponse } from '../types';
import type { APIError } from '../../common/types';
import { formatCalendarDate, formatCalendarDateRange, formatPacific } from '../../common/dateTime';

/**
 * The DJ show page, remounted for each show. Going from one show straight to
 * another (the spin-match toast's "Go to show", or Back afterwards) would
 * otherwise keep the last show's state: its just-gave-away flag, the warnings
 * the DJ clicked through and the winner being edited.
 */
const ShowDetail = () => {
  const { id } = useParams<{ id: string }>();
  return <ShowDetailPage key={id} />;
};

const ShowDetailPage = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const location = useLocation();
  // Set by GiveawayPage after a successful giveaway (see giveawayOutcome.ts).
  // The DJ has just used their one pair for this show, so the "I'm off the
  // mic" button would only confuse them.
  const [{ justGaveAway, cameBackWithoutOutcome, giveawayVisitId }] = useState(() => {
    const outcome = peekGiveawayOutcome(id);
    return {
      justGaveAway: outcome === 'given_away',
      cameBackWithoutOutcome: outcome === 'opened',
      giveawayVisitId: peekGiveawayVisitId(id),
    };
  });
  // After Tried (there or in the prompt below) the DJ is also done with this
  // show for now, so the button goes too. The pass is still available, so the
  // button is back the next time they open the show.
  const [justTried, setJustTried] = useState(() => peekGiveawayOutcome(id) === 'tried');
  // The DJ left the giveaway form (browser Back or "Back to Show") without
  // Give Away or Tried. They may have announced the passes and got no
  // callers, or clicked "I'm off the mic" without ever going on air: ask.
  const [triedPrompt, setTriedPrompt] = useState<'asking' | 'saving' | 'done'>(
    cameBackWithoutOutcome ? 'asking' : 'done',
  );
  const [triedPromptError, setTriedPromptError] = useState<string | null>(null);
  useEffect(() => {
    clearGiveawayOutcome();
  }, []);
  // One page back, to wherever the DJ came from. If this tab opened on this
  // page, there's nowhere in the app to go back to, so go to the shows list.
  const goBack = () => {
    const firstPage =
      location.key === 'default' || (location.state as { firstPage?: boolean } | null)?.firstPage;
    if (firstPage) navigate('/dj/shows');
    else navigate(-1);
  };
  const [show, setShow] = useState<ShowResponse | null>(null);
  usePageTitle(`${show?.event_name ?? 'Show'} · DJ`);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const { identity } = useOnAir();
  const [editingPassId, setEditingPassId] = useState<number | null>(null);
  // Whether the DJ clicked through the "pre-assigned to another DJ" warning.
  const [acknowledgedOthersPreassigned, setAcknowledgedOthersPreassigned] = useState(false);
  // Whether the DJ clicked through the "you already gave away a pair" warning.
  const [acknowledgedRecentGiveaway, setAcknowledgedRecentGiveaway] = useState(false);

  const loadShow = useCallback(async () => {
    if (!id) return;
    try {
      setLoading(true);
      setError(null);
      const data = await showsAPI.get(parseInt(id));
      setShow(data);
    } catch (err) {
      const apiError = err as APIError;
      setError(
        typeof apiError.detail === 'string' ? apiError.detail : 'Failed to load show'
      );
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadShow();
  }, [loadShow]);
  // A tab left open on this page must notice when the show closes
  useShowCloseRecheck(id, setShow);

  const formatDate = (dateStr: string) =>
    formatCalendarDate(dateStr, {
      weekday: 'long',
      year: 'numeric',
      month: 'long',
      day: 'numeric',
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

  const formatDateTime = (dateTimeStr: string) =>
    formatPacific(dateTimeStr, {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    });

  const sortAvailablePasses = (passes: PassResponse[]): PassResponse[] => {
    return [...passes].sort((a, b) => {
      const aIsMe = isPreassignedTo(a, identity);
      const bIsMe = isPreassignedTo(b, identity);
      const aIsUnassigned = !a.preassigned_dj;
      const bIsUnassigned = !b.preassigned_dj;
      // Priority order: my pre-assigned (1) > unassigned (2) > others' pre-assigned (3)
      const aPriority = aIsMe ? 1 : aIsUnassigned ? 2 : 3;
      const bPriority = bIsMe ? 1 : bIsUnassigned ? 2 : 3;
      return aPriority - bPriority;
    });
  };

  const recordTriedFromPrompt = async () => {
    if (!show) return;
    setTriedPromptError(null);
    setTriedPrompt('saving');
    try {
      const attempt = await showsAPI.recordAttempt(show.id, giveawayVisitId);
      setShow((prev) => prev && { ...prev, attempts: [attempt, ...prev.attempts] });
      setTriedPrompt('done');
      setJustTried(true);
    } catch (err) {
      const apiError = err as APIError;
      setTriedPromptError(
        typeof apiError.detail === 'string' ? apiError.detail : 'Failed to log attempt',
      );
      setTriedPrompt('asking');
    }
  };

  const handleWinnerSaved = (updated: PassResponse) => {
    setShow((prev) =>
      prev && {
        ...prev,
        passes: prev.passes.map((p) => (p.id === updated.id ? { ...p, ...updated } : p)),
      },
    );
    setEditingPassId(null);
  };

  if (loading) {
    return <div className="loading">Loading show details...</div>;
  }

  if (error) {
    return (
      <div className="error">
        <p>Error: {error}</p>
        <button onClick={loadShow} className="btn-primary">Retry</button>
        <button onClick={goBack} className="btn-secondary">
          Back
        </button>
      </div>
    );
  }

  if (!show) {
    return <div className="error">Show not found</div>;
  }

  const passPairs = show.passes.filter((p) => p.pass_type === 'pair');
  const availablePasses = sortAvailablePasses(passPairs.filter((p) => p.status === 'available'));
  const givenAwayPasses = passPairs.filter((p) => p.status === 'given_away');
  const hasPreviousActivity = givenAwayPasses.length > 0 || show.attempts.length > 0;
  // The show list only links here with "View" after a recent giveaway, and
  // the backend refuses a second pair for the show this DJ shift.
  const recentDjGiveaway: Pick<PassResponse, 'given_away_at' | 'recipient_name'> | undefined =
    findRecentDjGiveaway(givenAwayPasses, identity);
  // Closed, or past its planned close time: nothing to give away, whatever
  // the passes' statuses say, and the DJ mustn't announce it
  const giveawayClosed = isDjGiveawayClosed(show);
  const canGiveAway =
    !giveawayClosed &&
    availablePasses.length > 0 &&
    !justGaveAway &&
    !justTried &&
    !recentDjGiveaway;
  // Every pair left is pre-assigned to another DJ, so giving one away on air
  // takes it from them. The DJ must click through a warning first.
  const othersPreassignedPasses = availablePasses.filter(
    (p) => p.preassigned_dj && !isPreassignedTo(p, identity),
  );
  // One line per DJ and airdate, with how many pairs they hold.
  const othersPreassignedGroups = [
    ...othersPreassignedPasses
      .reduce((groups, p) => {
        const key = `${p.preassigned_dj}|${p.preassigned_date ?? ''}`;
        const group = groups.get(key) ?? { dj: p.preassigned_dj!, date: p.preassigned_date, count: 0 };
        group.count += 1;
        return groups.set(key, group);
      }, new Map<string, { dj: string; date: string | null; count: number }>())
      .values(),
  ];
  const onlyOthersPreassigned =
    canGiveAway && othersPreassignedPasses.length === availablePasses.length;
  const age = show.age_restriction;

  // The DJ came here with "View" because they already gave away a pair this
  // shift, so there's no "I'm off the mic" button. Make sure they know before
  // they announce these passes and take calls they can't give a pair to.
  if (!giveawayClosed && recentDjGiveaway && !justGaveAway && !acknowledgedRecentGiveaway) {
    const givenAt = recentDjGiveaway.given_away_at ? new Date(recentDjGiveaway.given_away_at) : null;
    const availableAgainAt = givenAt
      ? new Date(givenAt.getTime() + DJ_SHOW_GIVEAWAY_WINDOW_HOURS * 60 * 60 * 1000)
      : null;
    return (
      <div className="dj-show-document">
        <div className="dj-preassigned-gate" role="alert">
          <h2>You can&apos;t give away passes to this show right now</h2>
          <p>
            You already gave away a pass pair for <strong>{show.event_name}</strong>
            {recentDjGiveaway.recipient_name && <> to <strong>{recentDjGiveaway.recipient_name}</strong></>}
            {givenAt && ` at ${formatDateTime(givenAt.toISOString())}`}. DJs can give away 1 pair
            per show every {DJ_SHOW_GIVEAWAY_WINDOW_HOURS} hours, so this page won&apos;t have
            an &ldquo;I&apos;m off the mic&rdquo; button and you can&apos;t record a winner.
          </p>
          <p>
            <strong>Please don&apos;t announce these passes on air.</strong> Listeners who call
            in won&apos;t be able to win them.
            {availableAgainAt && ` You can give away a pair for this show again after ${formatDateTime(availableAgainAt.toISOString())}.`}
          </p>
          <div className="dj-preassigned-gate-actions">
            <Link to="/dj/shows" className="btn-primary">
              ← Pick a different show
            </Link>
            <button
              onClick={() => setAcknowledgedRecentGiveaway(true)}
              className="btn-secondary"
            >
              I understand, show me this show
            </button>
          </div>
        </div>
      </div>
    );
  }

  if (onlyOthersPreassigned && !acknowledgedOthersPreassigned) {
    return (
      <div className="dj-show-document">
        <div className="dj-preassigned-gate" role="alert">
          <h2>These passes are pre-assigned to another DJ</h2>
          <p>
            Every pass pair left for <strong>{show.event_name}</strong> is
            pre-assigned:
          </p>
          <ul>
            {othersPreassignedGroups.map((g) => (
              <li key={`${g.dj}|${g.date ?? ''}`}>
                {g.count > 1 && `${g.count} pairs: `}
                <strong>{g.dj}</strong>
                {g.date && ` for their show on ${formatDate(g.date)}`}
              </li>
            ))}
          </ul>
          <p>
            If you announce these passes on air, you'll be giving away a pair
            meant for another DJ. If that's not what you want, please pick a
            different show.
          </p>
          <div className="dj-preassigned-gate-actions">
            <Link to="/dj/shows" className="btn-primary">
              ← Pick a different show
            </Link>
            <button
              onClick={() => setAcknowledgedOthersPreassigned(true)}
              className="btn-secondary"
            >
              I understand, show me this show
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="dj-show-document">

      {giveawayClosed && <GiveawayClosedNotice show={show} />}

      {!giveawayClosed && <div className="kalx-doc-instructions">
        <p>
          Giveaways must be value neutral. Give only factual information about
          shows and don't offer any "opinions" on shows.
        </p>
        <p>
          Please mention these passes are courtesy of{' '}
          <strong>{show.venue.name}</strong>.
        </p>
        <p>
          Listeners call <strong>{KALX_CALL_IN_PHONE}</strong> or{' '}
          <strong>{KALX_CALL_IN_PHONE_LETTERS}</strong> to win.
        </p>
      </div>}

      <div className="kalx-doc-show-info">
        <h1 className="kalx-show-name">
          <EnrichedShowName eventName={show.event_name} bands={show.bands ?? []} />
          {show.co_announce && <span className="co-announce-badge" style={{ marginLeft: '0.75rem', fontSize: '0.65em', verticalAlign: 'middle' }}>📢 Co-Announce</span>}
          {show.in_feature_bin && (
            <span style={{ marginLeft: '0.75rem', fontSize: '0.65em', verticalAlign: 'middle' }}>
              <FeatureBinBadge releases={show.feature_bin_releases} />
            </span>
          )}
          {show.on_kalx_live && (
            <span style={{ marginLeft: '0.75rem', fontSize: '0.65em', verticalAlign: 'middle' }}>
              <KalxLiveBadge appearances={show.kalx_live_appearances} />
            </span>
          )}
        </h1>
        <p className="kalx-show-genre">{(show.genre ?? []).join(', ')}</p>
        <div className="kalx-doc-fields">
          <span className="kalx-doc-label">Venue:</span>
          <span className="kalx-doc-value kalx-value-large">
            {show.venue.has_logo && (
              <img
                src={`/api/venues/${show.venue.id}/logo`}
                alt={show.venue.show_name_with_logo ? '' : show.venue.name}
                className="venue-logo-display"
              />
            )}
            {(!show.venue.has_logo || show.venue.show_name_with_logo) && show.venue.name}
          </span>

          <span className="kalx-doc-label">Address:</span>
          <span className="kalx-doc-value">{show.venue.address}</span>

          <span className="kalx-doc-label">{show.show_start_date ? 'Dates:' : 'Date & Time:'}</span>
          <span className="kalx-doc-value kalx-value-large">
            {show.show_start_date
              ? formatDateRange(show.show_start_date, show.show_date)
              : `${formatDate(show.show_date)} at ${formatTime(show.show_time!)}`}
          </span>

          {show.on_air_description && (
            <>
              <span className="kalx-doc-label">On-Air Description:</span>
              <span className="kalx-doc-value"><MarkdownContent content={show.on_air_description} /></span>
            </>
          )}

          {/* The DJ may still be on the phone with the winner */}
          {justGaveAway && show.caller_special_instructions && (
            <>
              <span className="kalx-doc-label">Caller Special Instructions:</span>
              <span className="kalx-doc-value"><MarkdownContent content={show.caller_special_instructions} /></span>
            </>
          )}

          {isMovieShow(show) ? (
            <>
              <span className="kalx-doc-label">Movie Rating:</span>
              <span className="kalx-doc-value">{formatShowRating(show)}</span>
            </>
          ) : (
            <>
              <span className="kalx-doc-label">Age Restriction:</span>
              <span className="kalx-doc-value kalx-age-restriction">
                <span>21+ {age === '21+' ? '☑' : '☐'}</span>
                <span>18+ {age === '18+' ? '☑' : '☐'}</span>
                <span>All Ages {age === 'all_ages' ? '☑' : '☐'}</span>
              </span>
            </>
          )}

          <span className="kalx-doc-label">Wheelchair accessible?</span>
          <span className="kalx-doc-value">
            <WheelchairAccessibleChecks value={show.wheelchair_accessible} />
          </span>
        </div>
      </div>

      {justGaveAway && (
        <div className="success-message dj-giveaway-success" role="status">
          Pass pair given away
          {recentDjGiveaway?.recipient_name && <> to <strong>{recentDjGiveaway.recipient_name}</strong></>}. Thanks!
        </div>
      )}

      {canGiveAway && triedPrompt !== 'done' && (
        <section className="dj-tried-prompt" aria-labelledby="dj-tried-prompt-title">
          <h2 id="dj-tried-prompt-title">Did nobody call in?</h2>
          <p>
            You left the giveaway page without recording a winner or clicking Tried. If you
            announced these passes on air and got no callers, record that you tried.
          </p>
          {triedPromptError && <div className="error-message">{triedPromptError}</div>}
          <div className="dj-tried-prompt-actions">
            <button
              className="btn-primary"
              onClick={recordTriedFromPrompt}
              disabled={triedPrompt === 'saving'}
            >
              {triedPrompt === 'saving' ? 'Recording…' : 'I announced them, nobody called: record Tried'}
            </button>
            <button
              className="btn-secondary"
              onClick={() => setTriedPrompt('done')}
              disabled={triedPrompt === 'saving'}
            >
              I didn&apos;t announce them
            </button>
          </div>
        </section>
      )}

      {justTried && (
        <div className="success-message dj-giveaway-success" role="status">
          Attempt recorded. No pass was given away, so it&apos;s still available. To try again
          later, open this show again. Thanks for trying!
        </div>
      )}

      {canGiveAway && (
        <div className="kalx-winner-cta">
          <p className="kalx-winner-cta-hint">
            After your mic-break, when you're ready to take calls from listeners,
            click the button below to record the winner.
          </p>
          <button
            className="btn-primary btn-winner-huge"
            onClick={() => navigate(`/dj/shows/${id}/giveaway`, { state: { fromShow: true } })}
          >
            I'm off the mic
          </button>
        </div>
      )}

      <div className="kalx-doc-passes">
        <h3 className="kalx-passes-title">
          Pass Pairs &mdash;{' '}
          {giveawayClosed
            ? 'giveaway closed'
            : `${show.available_pair_count} of ${passPairs.length} available`}
        </h3>

        {passPairs.length === 0 && (
          <p className="no-passes">No pass pairs for this show.</p>
        )}

        {hasPreviousActivity && (
          <div className="kalx-previous-winners">
            <h4 className="kalx-previous-winners-title">Previous Giveaway Activity</h4>
            {givenAwayPasses.map((pass) => (
              <div key={pass.id} className="kalx-pass-row">
                {editingPassId === pass.id ? (
                  <WinnerEditForm
                    pass={pass}
                    venueId={show.venue.id}
                    requiresEmail={show.guest_list_requirements.requires_email_address}
                    onSaved={handleWinnerSaved}
                    onCancel={() => setEditingPassId(null)}
                  />
                ) : (
                  <div className="kalx-pass-given-info">
                    Winner: <strong>{pass.recipient_name}</strong>
                    {pass.recipient_phone && ` · ${formatPhone(pass.recipient_phone)}`}
                    {pass.given_away_by_dj && ` · DJ: ${pass.given_away_by_dj}`}
                    {pass.given_away_at && ` · ${formatDateTime(pass.given_away_at)}`}
                    {canDjEditWinner(pass, show, identity) && (
                      <button
                        type="button"
                        className="btn-small btn-secondary kalx-winner-edit-btn"
                        onClick={() => setEditingPassId(pass.id)}
                        title={`Fix a typo in the winner's details. You can edit them for ${DJ_SHOW_GIVEAWAY_WINDOW_HOURS} hours after the giveaway.`}
                      >
                        Edit
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
            {show.attempts.map((attempt) => (
              <div key={attempt.id} className="kalx-pass-row">
                <div className="kalx-attempt-line">
                  No winner — attempted by <strong>{attempt.dj_name}</strong>
                  {` at ${formatDateTime(attempt.attempted_at)}`}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="kalx-doc-footer">
        <button onClick={goBack} className="btn-secondary">
          ← Back
        </button>
      </div>
    </div>
  );
};

export default ShowDetail;

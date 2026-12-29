import { useEffect, useState } from 'react';
import SectionLink from '../common/components/SectionLink';
import { errorMessage } from '../common/utils';
import { formatPacific } from '../common/dateTime';
import { adminAPI } from './api';
import type { StudioAgentStatus } from './types';

// Caller ID in the DJ studio: the studio agent on the studio Mac, as the DJ
// pages there report it, and whether it needs updating (the pass giveaway's
// caller ID, docs/pass-giveaway/specs/caller-id/plan.md decisions 14 and 22).
export default function StudioAgentSection() {
  const [status, setStatus] = useState<StudioAgentStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    adminAPI
      .getStudioAgentStatus()
      .then(setStatus)
      .catch((err) => setError(errorMessage(err)));
  }, []);

  return (
    <section className="admin-section studio-agent-section" id="studio-caller-id">
      <h2 className="section-heading">
        Studio Caller ID
        <SectionLink anchor="studio-caller-id" title="Studio Caller ID" />
      </h2>
      {error && <p className="error-message">{error}</p>}
      {status && !status.state && <p>No DJ page in the studio has reported yet.</p>}
      {status?.state && (
        <>
          <p className={`studio-agent-state studio-agent-state-${status.state}`}>
            {status.state === 'ok' ? '✓ ' : '⚠️ '}
            {status.state_label}
            {status.detail && status.state !== 'ok' && <>: {status.detail}</>}
            {status.since && <>, since {formatPacific(status.since)}</>}
          </p>
          {status.last_report_at && (
            <p className="field-hint">Last reported by a DJ page {formatPacific(status.last_report_at)}.</p>
          )}
        </>
      )}
      {status && (
        <p>
          {status.update_available ? (
            <strong>
              Studio agent {status.agent_version} installed, {status.expected_version} available. Run
              the install command again on the studio Mac.
            </strong>
          ) : status.agent_version ? (
            <>Studio agent {status.agent_version}, the version the DJ pages expect.</>
          ) : (
            <>The DJ pages expect studio agent {status.expected_version}.</>
          )}
        </p>
      )}
    </section>
  );
}

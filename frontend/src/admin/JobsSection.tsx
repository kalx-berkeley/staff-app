import { useEffect, useState } from 'react';
import SectionLink from '../common/components/SectionLink';
import { useAuth } from '../common/contexts/authHooks';
import { DATE_TIME, formatPacific } from '../common/dateTime';
import type { APIError } from '../common/types';
import { adminAPI } from './api';
import type { JobRunResult, JobStatus } from './types';
import { formatFutureTime, formatRelativeTime } from './utils';

// The exact time behind a relative "3 hours ago" / "in 2 hours", shown on hover.
const exactTime = (isoString: string | null): string | undefined =>
  isoString ? formatPacific(isoString, { ...DATE_TIME, weekday: 'short', timeZoneName: 'short' }) : undefined;

const errorDetail = (err: unknown, fallback: string): string => {
  const detail = (err as APIError).detail;
  return typeof detail === 'string' ? detail : fallback;
};

// The table scrolls, so a job that needs attention goes where it's seen.
const problemsFirst = (jobs: JobStatus[]): JobStatus[] => {
  const hasProblem = (job: JobStatus) => !!job.failing_since || job.overdue;
  return [...jobs.filter(hasProblem), ...jobs.filter((job) => !hasProblem(job))];
};

// Every sub-site's scheduled jobs, when they last ran and next run, and which
// are failing or overdue, with a button for site admins to run each one now.
export default function JobsSection() {
  const { user } = useAuth();
  const canRun = !!user?.is_site_admin;
  const [jobs, setJobs] = useState<JobStatus[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [running, setRunning] = useState<Record<string, boolean>>({});
  const [results, setResults] = useState<Record<string, JobRunResult | null>>({});

  const refresh = () => {
    adminAPI
      .getJobStatuses()
      .then(setJobs)
      .catch((err) => setLoadError(errorDetail(err, 'Failed to load scheduled jobs')));
  };

  useEffect(refresh, []);

  const handleRun = async (jobId: string) => {
    setRunning((prev) => ({ ...prev, [jobId]: true }));
    setResults((prev) => ({ ...prev, [jobId]: null }));
    try {
      const result = await adminAPI.triggerJob(jobId);
      setResults((prev) => ({ ...prev, [jobId]: result }));
      refresh();
    } catch (err) {
      setResults((prev) => ({
        ...prev,
        [jobId]: { success: false, message: errorDetail(err, 'Job failed') },
      }));
    } finally {
      setRunning((prev) => ({ ...prev, [jobId]: false }));
    }
  };

  return (
    <section className="admin-section" id="scheduled-jobs">
      <h2 className="section-heading">
        Scheduled Jobs
        <SectionLink anchor="scheduled-jobs" title="Scheduled Jobs" />
      </h2>
      {loadError ? (
        <div className="error-message">{loadError}</div>
      ) : jobs === null ? (
        <p>Loading job statuses…</p>
      ) : (
        <div className="scrollable-table-wrapper">
          <table className="audit-log-table">
            <thead>
              <tr>
                <th>Job</th>
                <th>Last Run</th>
                <th>Next Run</th>
                {canRun && (
                  <>
                    <th>Action</th>
                    <th>Result</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {problemsFirst(jobs).map((job) => (
                <tr key={job.id}>
                  <td>
                    {job.name}
                    <div className="staff-admin-job-area">{job.area}</div>
                    {job.failing_since ? (
                      <div className="staff-admin-job-problem">
                        ⚠ Failing since {formatPacific(job.failing_since, DATE_TIME)}
                        {job.failure_reason && <>: {job.failure_reason}</>}
                      </div>
                    ) : (
                      job.overdue && (
                        <div className="staff-admin-job-problem">
                          ⚠ Overdue: it should have run again by now
                        </div>
                      )
                    )}
                  </td>
                  <td className="audit-log-time" title={exactTime(job.last_run_at)}>
                    {formatRelativeTime(job.last_run_at)}
                  </td>
                  <td className="audit-log-time" title={exactTime(job.next_run_at)}>
                    {formatFutureTime(job.next_run_at)}
                  </td>
                  {canRun && (
                    <>
                      <td>
                        {job.can_run ? (
                          <button
                            className="btn-primary btn-small"
                            onClick={() => handleRun(job.id)}
                            disabled={!!running[job.id]}
                          >
                            {running[job.id] ? 'Running…' : 'Run Now'}
                          </button>
                        ) : (
                          <span className="field-hint">Scheduled only</span>
                        )}
                      </td>
                      <td>
                        {results[job.id] && (
                          <span className={results[job.id]!.success ? 'text-success' : 'error-message'}>
                            {results[job.id]!.message}
                          </span>
                        )}
                      </td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

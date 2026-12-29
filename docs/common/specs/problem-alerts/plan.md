# Implementation Plan: Problem Alerts

## Overview

In December 2026 a Spinitron API call failed for 10 days before anyone
noticed. Failures were only written to the backend's log, and KALX Staff Admin
only showed a job's "Last Run" getting older.

The app now emails the webmaster when something starts going wrong, once a day
while it keeps happening, and when it stops. KALX Staff Admin flags jobs that
are failing or overdue.

Agreed and built 2026-12-28.

## Decisions

| # | Question | Decision |
|---|---|---|
| 1 | Where problems are caught | A handler on the root logger, `ProblemHandler`. Every failure already logs an error, so no call site has to remember to report one. New code only needs `logger.error` or `logger.exception`. |
| 2 | What counts | Every ERROR or CRITICAL line. A WARNING counts only when it's logged while handling an outside service's error, because the site often carries on without the service and logs a warning. A 4xx answer other than 401, 403 and 429 doesn't count at WARNING: it's usually "not found". |
| 3 | Grouping | By where the exception was raised (the last frame in `app/`) and its type. With no exception, by where it was logged and the message up to its first variable part. Scheduled jobs log with `extra={"job_id": ...}`, and are grouped by job. A failure logged twice on its way up counts once. |
| 4 | When to email | A bug or a failed nightly job: at the next check. An outside service: only once it has lasted about an hour and failed 3 times (5 for warnings, 2 for hourly jobs), so a brief outage sends nothing. |
| 5 | Reminders and recovery | One reminder a day, listing everything still happening. A job is fixed when it next succeeds. Anything else is fixed after 26 hours without happening, which is longer than a day so that a nightly failure isn't called fixed each day. |
| 6 | How often | `problem_alerts.process` runs every 5 minutes and sends at most one email each time, so many problems at once arrive as one email. |
| 7 | Storage | The handler only counts in memory, since it can run in the middle of a request's transaction. `process` saves to the `problems` table, one row per problem. A restart loses up to 5 minutes of counts; the log still has them. |
| 8 | Overdue jobs | A job is overdue 2 hours after it should have succeeded again: its interval plus 2 hours since its last success (`job_health.py`). This catches a job that stops running without an error. Jobs that aren't set up, or that only run when there's something to do, are never overdue (`AdminJob.expected`). |
| 9 | Privacy | Emails and KALX Staff Admin show only the first line of the message, with email addresses, phone numbers and URL query strings removed. Tracebacks and SQL parameters stay in the log. |
| 10 | Who is emailed | `WEBMASTER_EMAIL`, in both production and staging. With none set, problems are still recorded. Alerts aren't in the audit log; the `problems` table is their record. |
| 11 | When the alerts themselves break | If the email can't be sent, it's tried again at the next check. If the database can't be written, the webmaster is emailed about that directly, at most every 12 hours. |

## What this doesn't catch

If the backend, its scheduler or the server is down, nothing is left running
to send an email. For that, an uptime monitor outside the server (such as
UptimeRobot) can call `GET /api/health`, which is public and answers 503 when
the database isn't working or the problem check hasn't run for 15 minutes.
Setting up the monitor is a manual step. Errors in the browser aren't
reported.

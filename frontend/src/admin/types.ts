// TypeScript types matching the KALX Staff Admin API (backend common/schemas/admin.py).

/** The parts of the app that jobs and audit log entries belong to (backend common/areas.py). */
export const AREAS = ['Common', 'Radio Pass Giveaway', 'KALX Workforms', 'Short Links'];

export interface JobStatus {
  id: string;
  name: string;
  /** Which part of the app the job belongs to, one of AREAS. */
  area: string;
  /** Whether the job can be run by hand (by site admins). */
  can_run: boolean;
  /** When it last ran without failing. */
  last_run_at: string | null;
  next_run_at: string | null;
  /** Set while it's failing: since when, and the latest reason. */
  failing_since: string | null;
  failure_reason: string | null;
  /** Whether it should have succeeded again by now. */
  overdue: boolean;
}

export interface JobRunResult {
  success: boolean;
  message: string;
}

export interface ImpersonateRequest {
  email: string | null;
  is_dj_network: boolean;
  is_station_office_network?: boolean;
}

export interface UserListItem {
  email: string;
  name: string;
  role: 'promotions' | 'staff';
  /** Whether they're a Recruit (in their first 3 months, not yet a Staffer). */
  is_recruit?: boolean;
}

export interface AuditLogItem {
  id: number;
  occurred_at: string;
  event_type: string;
  /** Which part of the app the event belongs to, one of AREAS. */
  area: string;
  actor_email: string | null;
  actor_role: string | null;
  entity_type: string | null;
  entity_id: number | null;
  details: Record<string, unknown> | null;
}

/** The values the audit log filters autocomplete to, from the entries the admin can see. */
export interface AuditLogFilterOptions {
  event_types: string[];
  actor_emails: string[];
  actor_roles: string[];
}

export interface AuditLogFilters {
  event_type?: string;
  area?: string;
  actor_email?: string;
  actor_role?: string;
  since?: string;
  until?: string;
  limit?: number;
  offset?: number;
}

/** A /go/<slug> short link (backend short_links/schemas/short_links.py). */
export interface ShortLink {
  id: number;
  /** Lowercase, as stored. */
  slug: string;
  target_url: string;
  note: string | null;
  created_by_email: string;
  created_at: string;
  updated_at: string;
  /** Redirects in the last 30 days, from KALX Staff Analytics. */
  clicks_30_days?: number;
}

export interface ShortLinkRequest {
  slug: string;
  target_url: string;
  note: string | null;
}

/** When one year's DJ Quiz is due (the last day, Pacific time). */
export interface DjQuizDeadline {
  year: number;
  deadline: string; // "YYYY-MM-DD"
}

/** Caller ID in the DJ studio, as its pages report it (the pass giveaway's studio agent). */
export interface StudioAgentStatus {
  /** Null until a DJ page has reported */
  state: 'ok' | 'agent_unreachable' | 'modem_disconnected' | 'agent_too_old' | null;
  state_label: string | null;
  detail: string | null;
  since: string | null;
  last_report_at: string | null;
  agent_version: string | null;
  expected_version: string;
  update_available: boolean;
}

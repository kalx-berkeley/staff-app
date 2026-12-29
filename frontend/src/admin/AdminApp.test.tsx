import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, screen, within } from '@testing-library/react';
import App from '../App';
import { renderWithAuth } from '../test/render';
import { usersAPI } from '../common/api';
import type { UserResponse } from '../common/types';
import { SUBSITES } from '../subsites';
import { adminAPI } from './api';
import type { AuditLogItem } from './types';

vi.mock('../common/api', () => ({
  AUTH_DIAG_KEY: 'kalx_auth_diag',
  // pass-giveaway/api.ts adds an interceptor to the client when it's imported
  default: { interceptors: { request: { use: vi.fn() } } },
  usersAPI: { getMe: vi.fn() },
  impersonationAPI: { end: vi.fn() },
  handleAPIError: vi.fn(),
}));

vi.mock('./api', () => ({
  adminAPI: {
    getJobStatuses: vi.fn(),
    triggerJob: vi.fn(),
    startImpersonation: vi.fn(),
    listUsers: vi.fn(),
    getAuditLog: vi.fn(),
    getAuditLogFilterOptions: vi.fn(),
    listShortLinks: vi.fn(),
    listDjQuizDeadlines: vi.fn(),
    setDjQuizDeadline: vi.fn(),
    deleteDjQuizDeadline: vi.fn(),
    getStudioAgentStatus: vi.fn().mockResolvedValue({
      state: null,
      state_label: null,
      detail: null,
      since: null,
      last_report_at: null,
      agent_version: null,
      expected_version: '0.1.0',
      update_available: false,
    }),
  },
}));

const user = (overrides: Partial<UserResponse> = {}): UserResponse => ({
  email: 'head@example.com',
  role: 'staff',
  is_dj_network: false,
  is_station_office_network: false,
  is_department_head: true,
  is_site_admin: true,
  directory_enabled: true,
  profile: { id: 1, name: 'Hal Head', phone: '', dj_name: null, is_sublist_dj: false },
  ...overrides,
});

const promotionsAdmin = (overrides: Partial<UserResponse> = {}): UserResponse =>
  user({
    email: 'promo@example.com',
    role: 'promotions',
    is_department_head: false,
    is_site_admin: false,
    is_promotions_admin: true,
    ...overrides,
  });

const auditEntry: AuditLogItem = {
  id: 1,
  occurred_at: '2026-10-17T12:00:00Z',
  event_type: 'workform_decision',
  area: 'KALX Workforms',
  actor_email: 'head@example.com',
  actor_role: 'staff',
  entity_type: null,
  entity_id: null,
  details: null,
};

const renderAdmin = async (me: UserResponse = user()) => {
  window.history.pushState({}, '', '/admin/');
  vi.mocked(usersAPI.getMe).mockResolvedValue(me);
  await renderWithAuth(<App />);
};

describe('KALX Staff Admin', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(adminAPI.getJobStatuses).mockResolvedValue([
      {
        id: 'airtable_user_sync',
        name: 'Sync users from Airtable',
        area: 'Common',
        can_run: true,
        last_run_at: null,
        next_run_at: null,
        failing_since: null,
        failure_reason: null,
        overdue: false,
      },
      {
        id: 'workform_emails',
        name: 'Send workform reminder and review emails',
        area: 'KALX Workforms',
        can_run: false,
        last_run_at: null,
        next_run_at: null,
        failing_since: null,
        failure_reason: null,
        overdue: false,
      },
    ]);
    vi.mocked(adminAPI.listUsers).mockResolvedValue([]);
    vi.mocked(adminAPI.getAuditLogFilterOptions).mockResolvedValue({
      event_types: ['show_created', 'workform_decision'],
      actor_emails: ['head@example.com'],
      actor_roles: ['promotions', 'staff'],
    });
    vi.mocked(adminAPI.listShortLinks).mockResolvedValue([]);
    vi.mocked(adminAPI.listDjQuizDeadlines).mockResolvedValue([
      { year: 2026, deadline: '2026-09-30' },
      { year: 2025, deadline: '2025-07-31' },
    ]);
  });

  afterEach(() => {
    cleanup();
    window.history.pushState({}, '', '/');
  });

  it('gives every section an anchor and a link to it', async () => {
    await renderAdmin(user({ is_staging: true }));
    for (const [title, anchor] of [
      ['Scheduled Jobs', 'scheduled-jobs'],
      ['Studio Caller ID', 'studio-caller-id'],
      ['User Impersonation', 'user-impersonation'],
      ['Short Links', 'short-links'],
      ['DJ Quiz Deadlines', 'dj-quiz-deadlines'],
      ['Audit Log', 'audit-log'],
    ]) {
      const link = await screen.findByRole('link', { name: `Link to "${title}" (copies the link)` });
      expect(link).toHaveAttribute('href', `#${anchor}`);
      expect(link.closest('section')).toHaveAttribute('id', anchor);
    }
  });

  it('is offered only to site admins and promotions admins', () => {
    const admin = SUBSITES.find((subsite) => subsite.basePath === '/admin')!;
    expect(admin.isAvailable(user())).toBe(true);
    expect(admin.isAvailable(user({ is_site_admin: false, is_promotions_admin: true }))).toBe(true);
    expect(admin.isAvailable(user({ is_site_admin: false }))).toBe(false);
    expect(admin.isAvailable(null)).toBe(false);
  });

  it('flags jobs that are failing or overdue', async () => {
    const job = {
      area: 'Common',
      can_run: true,
      last_run_at: '2026-12-18T10:00:00Z',
      next_run_at: null,
      failing_since: null,
      failure_reason: null,
      overdue: false,
    };
    vi.mocked(adminAPI.getJobStatuses).mockResolvedValue([
      { ...job, id: 'fine', name: 'Fine job' },
      { ...job, id: 'late', name: 'Late job', overdue: true },
      {
        ...job,
        id: 'broken',
        name: 'Broken job',
        failing_since: '2026-12-18T20:45:00Z',
        failure_reason: 'Spinitron API error 502',
        overdue: true,
      },
    ]);
    await renderAdmin();

    const row = async (name: RegExp) => screen.findByRole('row', { name });
    expect(await row(/Fine job/)).not.toHaveTextContent('⚠');
    expect(await row(/Late job/)).toHaveTextContent('⚠ Overdue: it should have run again by now');
    const broken = await row(/Broken job/);
    expect(broken).toHaveTextContent(/⚠ Failing since Dec 18, 2026.*12:45 PM: Spinitron API error 502/);
    expect(broken).not.toHaveTextContent('Overdue');
    // The ones with problems are listed first
    const names = screen
      .getAllByText(/^(Fine|Late|Broken) job$/)
      .map((cell) => cell.firstChild?.textContent);
    expect(names).toEqual(['Late job', 'Broken job', 'Fine job']);
  });

  it('shows promotions admins the jobs without a way to run them', async () => {
    await renderAdmin(promotionsAdmin({ is_staging: true }));

    const row = (await screen.findByText('Sync users from Airtable')).closest('tr')!;
    expect(within(row).queryByRole('button', { name: 'Run Now' })).not.toBeInTheDocument();
    expect(screen.queryByRole('columnheader', { name: 'Action' })).not.toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /^User Impersonation/ })).not.toBeInTheDocument();
  });

  it('starts the audit log dates at yesterday and today, in Pacific time', async () => {
    // 11:30pm on March 11 in Pacific time, already March 12 in UTC
    vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-03-12T06:30:00Z') });
    try {
      await renderAdmin();
      await screen.findByText('Sync users from Airtable');

      expect(screen.getByLabelText('From')).toHaveValue('2026-03-10');
      expect(screen.getByLabelText('To')).toHaveValue('2026-03-11');
    } finally {
      vi.useRealTimers();
    }
  });

  it('lets site admins filter the audit log by area', async () => {
    vi.mocked(adminAPI.getAuditLog).mockResolvedValue([auditEntry]);
    await renderAdmin();
    await screen.findByText('Sync users from Airtable');

    fireEvent.change(screen.getByRole('combobox', { name: 'Area' }), {
      target: { value: 'KALX Workforms' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Load' }));

    expect(await screen.findByRole('columnheader', { name: 'Area' })).toBeInTheDocument();
    expect(adminAPI.getAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ area: 'KALX Workforms' }),
    );
  });

  it('filters the audit log by the roles in it', async () => {
    vi.mocked(adminAPI.getAuditLog).mockResolvedValue([auditEntry]);
    await renderAdmin(promotionsAdmin());
    await screen.findByText('Sync users from Airtable');

    const role = screen.getByRole('combobox', { name: 'Role' });
    expect(within(role).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'All roles',
      'promotions',
      'staff',
    ]);
    fireEvent.change(role, { target: { value: 'staff' } });
    fireEvent.click(screen.getByRole('button', { name: 'Load' }));

    expect(await screen.findByRole('columnheader', { name: 'Role' })).toBeInTheDocument();
    expect(adminAPI.getAuditLog).toHaveBeenCalledWith(
      expect.objectContaining({ actor_role: 'staff' }),
    );
  });

  it('suggests the event types and actor emails in the audit log', async () => {
    await renderAdmin();
    await screen.findByText('Sync users from Airtable');

    const eventType = screen.getByRole('combobox', { name: 'Event type' });
    const actorEmail = screen.getByRole('combobox', { name: 'Actor email' });
    const suggestions = (input: HTMLElement) =>
      Array.from(document.getElementById(input.getAttribute('list')!)!.querySelectorAll('option'))
        .map((option) => option.value);
    expect(suggestions(eventType)).toEqual(['show_created', 'workform_decision']);
    expect(suggestions(actorEmail)).toEqual(['head@example.com']);
  });

  it("doesn't show promotions admins the audit log's area", async () => {
    vi.mocked(adminAPI.getAuditLog).mockResolvedValue([
      { ...auditEntry, area: 'Radio Pass Giveaway', event_type: 'show_created' },
    ]);
    await renderAdmin(promotionsAdmin());
    await screen.findByText('Sync users from Airtable');

    expect(screen.queryByRole('combobox', { name: 'Area' })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Load' }));

    expect(await screen.findByText('show_created')).toBeInTheDocument();
    expect(screen.queryByRole('columnheader', { name: 'Area' })).not.toBeInTheDocument();
  });

  it("lists every sub-site's jobs and runs one", async () => {
    vi.mocked(adminAPI.triggerJob).mockResolvedValue({ success: true, message: 'Synced 3 staff' });
    await renderAdmin();

    const row = (await screen.findByText('Sync users from Airtable')).closest('tr')!;
    expect(within(row).getByText('Common')).toBeInTheDocument();
    const emails = screen.getByText('Send workform reminder and review emails').closest('tr')!;
    expect(within(emails).getByText('Scheduled only')).toBeInTheDocument();

    fireEvent.click(within(row).getByRole('button', { name: 'Run Now' }));

    expect(await within(row).findByText('Synced 3 staff')).toBeInTheDocument();
    expect(adminAPI.triggerJob).toHaveBeenCalledWith('airtable_user_sync');
  });

  it('lets site admins set the DJ Quiz deadlines', async () => {
    vi.mocked(adminAPI.setDjQuizDeadline).mockResolvedValue({ year: 2027, deadline: '2027-09-30' });
    await renderAdmin();

    const section = (await screen.findByRole('heading', { name: /^DJ Quiz Deadlines/ })).closest(
      'section',
    )!;
    expect(await within(section).findByText('September 30, 2026')).toBeInTheDocument();
    fireEvent.change(within(section).getByLabelText('Year'), { target: { value: '2027' } });
    fireEvent.change(within(section).getByLabelText('Deadline'), {
      target: { value: '2027-09-30' },
    });
    fireEvent.click(within(section).getByRole('button', { name: 'Set deadline' }));

    expect(await within(section).findByText('September 30, 2027')).toBeInTheDocument();
    expect(adminAPI.setDjQuizDeadline).toHaveBeenCalledWith(2027, '2027-09-30');
    expect(within(section).getAllByRole('row').map((r) => r.firstChild?.textContent)).toEqual([
      'Year',
      '2027',
      '2026',
      '2025',
    ]);
  });

  it('shows the short links only to site admins', async () => {
    await renderAdmin();
    expect(await screen.findByRole('heading', { name: /^Short Links/ })).toBeInTheDocument();
    cleanup();

    await renderAdmin(promotionsAdmin());
    await screen.findByText('Sync users from Airtable');
    expect(screen.queryByRole('heading', { name: /^Short Links/ })).not.toBeInTheDocument();
    expect(adminAPI.listShortLinks).toHaveBeenCalledTimes(1);
  });

  it('offers impersonation only on staging', async () => {
    await renderAdmin();
    await screen.findByText('Sync users from Airtable');
    expect(screen.queryByRole('heading', { name: /^User Impersonation/ })).not.toBeInTheDocument();
    cleanup();

    await renderAdmin(user({ is_staging: true }));
    expect(await screen.findByRole('heading', { name: /^User Impersonation/ })).toBeInTheDocument();
  });

  it('shows who an admin is impersonating, with a way to end it', async () => {
    await renderAdmin(user({ is_staging: true, email: 'amy@example.com', impersonating_email: 'amy@example.com' }));

    expect(await screen.findByText(/Viewing as amy@example.com/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'End impersonation' })).toBeInTheDocument();
  });

  it('marks new students in the list of users to impersonate', async () => {
    vi.mocked(adminAPI.listUsers).mockResolvedValue([
      { email: 'nia@example.com', name: 'Nia New', role: 'staff', is_recruit: true },
    ]);
    await renderAdmin(user({ is_staging: true }));

    const input = await screen.findByRole('textbox', { name: 'User to impersonate' });
    fireEvent.change(input, { target: { value: 'nia' } });

    expect(await screen.findByText('Nia New – Recruit (nia@example.com)')).toBeInTheDocument();
  });

  it('picks the user to impersonate by typing part of their name', async () => {
    vi.mocked(adminAPI.listUsers).mockResolvedValue([
      { email: 'amy@example.com', name: 'Amy Adams', role: 'staff' },
      { email: 'bob@example.com', name: 'Bob Brown', role: 'promotions' },
    ]);
    // Rejecting keeps the component from reloading the page, which jsdom can't do
    vi.mocked(adminAPI.startImpersonation).mockRejectedValue({ detail: 'Stopped for test' });
    await renderAdmin(user({ is_staging: true }));

    const start = screen.getByRole('button', { name: 'Start Impersonation' });
    const input = await screen.findByRole('textbox', { name: 'User to impersonate' });
    fireEvent.change(input, { target: { value: 'amy' } });
    expect(start).toBeDisabled();
    fireEvent.mouseDown(screen.getByText('Amy Adams (amy@example.com)'));
    expect(input).toHaveValue('Amy Adams (amy@example.com)');

    fireEvent.click(start);

    expect(await screen.findByText('Stopped for test')).toBeInTheDocument();
    expect(adminAPI.startImpersonation).toHaveBeenCalledWith({
      email: 'amy@example.com',
      is_dj_network: false,
      is_station_office_network: false,
    });
  });
});

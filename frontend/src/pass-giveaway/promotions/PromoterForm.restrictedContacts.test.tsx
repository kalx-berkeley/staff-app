import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import PromoterForm from './PromoterForm';
import { promotersAPI } from '../api';
import type { PromoterResponse } from '../types';
import { renderAndSettle } from '../../test/render';

// Restricted contacts: see docs/pass-giveaway/specs/restricted-contacts/plan.md

const auth = vi.hoisted(() => ({ seesAsSiteAdmin: false }));

vi.mock('../../common/contexts/authHooks', () => ({
  useAuth: () => ({
    user: { email: 'rep@kalx.berkeley.edu', sees_as_site_admin: auth.seesAsSiteAdmin },
    loading: false,
    error: null,
    refetchUser: vi.fn(),
  }),
}));

vi.mock('../api', () => ({
  promotersAPI: {
    create: vi.fn(),
    update: vi.fn(),
  },
  venuesAPI: {
    listPromotionsStaff: vi.fn().mockResolvedValue([]),
  },
}));

const makePromoter = (overrides: Partial<PromoterResponse> = {}): PromoterResponse => ({
  id: 1,
  name: 'Existing Promoter',
  show_sourcing_instructions: null,
  pass_call_instructions: null,
  requires_phone_number: false,
  email_address_requirement: 'none',
  requires_email_address: false,
  staff_guest_requires_name: false,
  hold_close_notifications: false,
  track_pass_call_in: false,
  expects_band_tags: true,
  win_frequency_days: null,
  default_num_pass_pairs: null,
  default_staff_pass_adjustment: null,
  default_on_air_description: null,
  default_caller_special_instructions: null,
  default_staff_instructions: null,
  default_lottery_enabled: null,
  default_lottery_window_hours: null,
  default_dj_preassign_prohibition_days: null,
  default_close_hours_before_show: null,
  deleted: false,
  owner_emails: [],
  contacts_restricted: false,
  contacts_hidden: false,
  contacts: [],
  ...overrides,
});

const CHECKBOX = /promotions reps and site admins can see these contacts/;
const GM_NOTE = 'Contact the General Manager to restrict or unrestrict these contacts.';

describe('PromoterForm restricted contacts', () => {
  const onClose = vi.fn();
  const onSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    auth.seesAsSiteAdmin = false;
    vi.mocked(promotersAPI.update).mockResolvedValue(makePromoter());
  });

  const update = async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Update Promoter' }));
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
    return vi.mocked(promotersAPI.update).mock.calls[0][1];
  };

  it('lets a site admin restrict the contacts', async () => {
    auth.seesAsSiteAdmin = true;
    await renderAndSettle(
      <PromoterForm promoter={makePromoter()} onClose={onClose} onSuccess={onSuccess} />
    );
    expect(screen.queryByText(GM_NOTE)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('checkbox', { name: CHECKBOX }));
    expect(screen.getByText(/Restricted: only this promoter/)).toBeInTheDocument();

    expect(await update()).toMatchObject({ contacts_restricted: true });
  });

  it('sends everyone else to the General Manager', async () => {
    await renderAndSettle(
      <PromoterForm promoter={makePromoter()} onClose={onClose} onSuccess={onSuccess} />
    );
    expect(screen.getByRole('checkbox', { name: CHECKBOX })).toBeDisabled();
    expect(screen.getByText(GM_NOTE)).toBeInTheDocument();
  });

  it('lets a rep edit restricted contacts', async () => {
    await renderAndSettle(
      <PromoterForm
        promoter={makePromoter({
          contacts_restricted: true,
          owner_emails: ['rep@kalx.berkeley.edu'],
          contacts: [{ id: 1, name: 'Pat', title: null, email: null, phone: null }],
        })}
        onClose={onClose}
        onSuccess={onSuccess}
      />
    );
    expect(screen.getByRole('checkbox', { name: CHECKBOX })).toBeChecked();
    expect(screen.getByPlaceholderText('Name')).toHaveValue('Pat');
    expect(screen.getByPlaceholderText('Add rep by name or email...')).toBeEnabled();

    const saved = await update();
    expect(saved.contacts).toEqual([{ name: 'Pat', title: null, email: null, phone: null }]);
  });

  it('hides the contacts and locks the reps for everyone else', async () => {
    await renderAndSettle(
      <PromoterForm
        promoter={makePromoter({
          contacts_restricted: true,
          contacts_hidden: true,
          owner_emails: ['alex@kalx.berkeley.edu'],
        })}
        onClose={onClose}
        onSuccess={onSuccess}
      />
    );
    expect(screen.queryByPlaceholderText('Name')).not.toBeInTheDocument();
    expect(screen.getByText(/Work with the promoter's promotions rep, /)).toBeInTheDocument();
    expect(screen.getByPlaceholderText('Add rep by name or email...')).toBeDisabled();
    expect(
      screen.getByText(/only its promotions reps and site admins can change its reps/)
    ).toBeInTheDocument();

    const saved = await update();
    expect(saved).not.toHaveProperty('contacts');
    expect(saved).toMatchObject({ contacts_restricted: true, owner_emails: ['alex@kalx.berkeley.edu'] });
  });
});

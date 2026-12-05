import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import PromoterForm from './PromoterForm';
import { promotersAPI } from '../api';
import type { PromoterResponse } from '../types';
import { renderAndSettle } from '../../test/render';

vi.mock('../../common/contexts/authHooks', () => ({
  useAuth: () => ({ user: { email: 'rep@kalx.berkeley.edu' }, loading: false, error: null, refetchUser: vi.fn() }),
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

describe('PromoterForm contacts', () => {
  const onClose = vi.fn();
  const onSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows the first contact's fields with no add button until something is typed", async () => {
    await renderAndSettle(<PromoterForm promoter={null} onClose={onClose} onSuccess={onSuccess} />);

    expect(screen.getAllByPlaceholderText('Name')).toHaveLength(1);
    expect(screen.queryByRole('button', { name: /add another contact/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('Title'), { target: { value: 'Publicist' } });
    fireEvent.click(screen.getByRole('button', { name: '+ Add Another Contact' }));

    expect(screen.getAllByPlaceholderText('Name')).toHaveLength(2);
  });

  it('shows the add button for a promoter that already has contacts', async () => {
    await renderAndSettle(
      <PromoterForm
        promoter={makePromoter({
          contacts: [{ id: 1, name: 'Pat', title: null, email: null, phone: null }],
        })}
        onClose={onClose}
        onSuccess={onSuccess}
      />
    );

    expect(screen.getByPlaceholderText('Name')).toHaveValue('Pat');
    expect(screen.getByRole('button', { name: '+ Add Another Contact' })).toBeInTheDocument();
  });

  it('keeps blank contacts out of what it saves', async () => {
    vi.mocked(promotersAPI.update).mockResolvedValue(makePromoter());

    await renderAndSettle(
      <PromoterForm promoter={makePromoter()} onClose={onClose} onSuccess={onSuccess} />
    );

    fireEvent.click(screen.getByRole('button', { name: 'Update Promoter' }));

    await waitFor(() => {
      expect(promotersAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({ contacts: [] }));
    });
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
  });

  it('leaves empty fields when the only contact is removed', async () => {
    await renderAndSettle(<PromoterForm promoter={null} onClose={onClose} onSuccess={onSuccess} />);

    fireEvent.change(screen.getByPlaceholderText('Email'), { target: { value: 'pat@example.com' } });
    fireEvent.click(screen.getByRole('button', { name: 'Remove' }));

    expect(screen.getByPlaceholderText('Email')).toHaveValue('');
    expect(screen.queryByRole('button', { name: /add another contact/i })).not.toBeInTheDocument();
  });
});

describe('PromoterForm band tag reminder setting', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('is unchecked by default, and checking it turns the reminder off', async () => {
    vi.mocked(promotersAPI.update).mockResolvedValue(makePromoter());
    const onSuccess = vi.fn();
    await renderAndSettle(<PromoterForm promoter={makePromoter()} onClose={vi.fn()} onSuccess={onSuccess} />);

    const checkbox = screen.getByLabelText("This promoter's shows don't typically have taggable bands or artists");
    expect(checkbox).not.toBeChecked();
    fireEvent.click(checkbox);
    fireEvent.click(screen.getByRole('button', { name: 'Update Promoter' }));

    await waitFor(() => {
      expect(promotersAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({ expects_band_tags: false }));
    });
    await waitFor(() => expect(onSuccess).toHaveBeenCalled());
  });

  it('shows a saved promoter with the reminder off as checked', async () => {
    await renderAndSettle(
      <PromoterForm promoter={makePromoter({ expects_band_tags: false })} onClose={vi.fn()} onSuccess={vi.fn()} />
    );

    expect(
      screen.getByLabelText("This promoter's shows don't typically have taggable bands or artists")
    ).toBeChecked();
  });
});

describe('PromoterForm new show defaults and win frequency limit', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  const save = async () => {
    fireEvent.click(screen.getByRole('button', { name: 'Update Promoter' }));
    await waitFor(() => expect(promotersAPI.update).toHaveBeenCalled());
    return vi.mocked(promotersAPI.update).mock.calls[0][1];
  };

  it('saves every blank field as null, to use the venue\'s', async () => {
    vi.mocked(promotersAPI.update).mockResolvedValue(makePromoter());
    await renderAndSettle(<PromoterForm promoter={makePromoter()} onClose={vi.fn()} onSuccess={vi.fn()} />);

    expect(screen.getByRole('group', { name: 'Default Staff Pass Adjustment' })).toHaveTextContent("Venue's");
    expect(await save()).toEqual(
      expect.objectContaining({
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
      })
    );
  });

  it('saves the values entered', async () => {
    vi.mocked(promotersAPI.update).mockResolvedValue(makePromoter());
    await renderAndSettle(<PromoterForm promoter={makePromoter()} onClose={vi.fn()} onSuccess={vi.fn()} />);

    const type = (label: RegExp, value: string) =>
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    type(/Win Frequency Limit/, '45');
    type(/Default On-Air Pass Pairs/, '3');
    fireEvent.click(screen.getByRole('button', { name: 'One fewer default staff pass' }));
    type(/Default On-Air Description/, 'Promoter description');
    type(/Default Caller Special Instructions/, 'Bring ID');
    type(/Default Staff Instructions/, 'Ask for Sam');
    type(/Lottery for new shows/, 'on');
    type(/Default lottery window/, '12');
    type(/Default prohibition window/, '2');
    type(/Hours before show/, '48');

    expect(await save()).toEqual(
      expect.objectContaining({
        win_frequency_days: 45,
        default_num_pass_pairs: 3,
        default_staff_pass_adjustment: -1,
        default_on_air_description: 'Promoter description',
        default_caller_special_instructions: 'Bring ID',
        default_staff_instructions: 'Ask for Sam',
        default_lottery_enabled: true,
        default_lottery_window_hours: 12,
        default_dj_preassign_prohibition_days: 2,
        default_close_hours_before_show: 48,
      })
    );
  });

  it("loads a saved promoter's values, and can go back to the venue's adjustment", async () => {
    vi.mocked(promotersAPI.update).mockResolvedValue(makePromoter());
    await renderAndSettle(
      <PromoterForm
        promoter={makePromoter({
          win_frequency_days: 30,
          default_staff_pass_adjustment: 2,
          default_lottery_enabled: false,
          default_lottery_window_hours: null,
        })}
        onClose={vi.fn()}
        onSuccess={vi.fn()}
      />
    );

    expect(screen.getByLabelText(/Win Frequency Limit/)).toHaveValue(30);
    expect(screen.getByLabelText(/Lottery for new shows/)).toHaveValue('off');
    expect(screen.queryByLabelText(/Default lottery window/)).not.toBeInTheDocument();
    const adjustment = screen.getByRole('group', { name: 'Default Staff Pass Adjustment' });
    expect(adjustment).toHaveTextContent('+2');

    fireEvent.click(screen.getByRole('button', { name: "Use the venue's" }));
    expect(adjustment).toHaveTextContent("Venue's");

    expect(await save()).toEqual(
      expect.objectContaining({
        win_frequency_days: 30,
        default_staff_pass_adjustment: null,
        default_lottery_enabled: false,
        default_lottery_window_hours: null,
      })
    );
  });

  it('rejects out-of-range values before saving', async () => {
    await renderAndSettle(<PromoterForm promoter={makePromoter()} onClose={vi.fn()} onSuccess={vi.fn()} />);

    fireEvent.change(screen.getByLabelText(/Default On-Air Pass Pairs/), { target: { value: '6' } });
    fireEvent.change(screen.getByLabelText(/Win Frequency Limit/), { target: { value: '0' } });
    // Submit the form itself: the browser's own min/max check would stop a click
    fireEvent.submit(screen.getByRole('button', { name: 'Update Promoter' }).closest('form')!);

    expect(await screen.findByText('Must be between 1 and 5')).toBeInTheDocument();
    expect(screen.getByText('Must be a positive number')).toBeInTheDocument();
    expect(promotersAPI.update).not.toHaveBeenCalled();
  });
});

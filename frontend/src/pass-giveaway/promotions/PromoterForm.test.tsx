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
  deleted: false,
  owner_emails: [],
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

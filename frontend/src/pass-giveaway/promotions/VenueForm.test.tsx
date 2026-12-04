import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, act, within } from '@testing-library/react';
import VenueForm from './VenueForm';
import { showsAPI, venuesAPI } from '../api';
import type { VenueResponse } from '../types';

// Mock the API
vi.mock('../../common/contexts/authHooks', () => ({
  useAuth: () => ({ user: { email: 'rep@kalx.berkeley.edu' }, loading: false, error: null, refetchUser: vi.fn() }),
}));

vi.mock('../api', () => ({
  venuesAPI: {
    create: vi.fn(),
    update: vi.fn(),
    listPromotionsStaff: vi.fn().mockResolvedValue([]),
    list: vi.fn().mockResolvedValue([]),
    uploadLogo: vi.fn(),
  },
  promotersAPI: {
    list: vi.fn().mockResolvedValue([]),
  },
  showsAPI: {
    analyzeDescription: vi.fn(),
  },
}));

const makeVenue = (overrides: Partial<VenueResponse> = {}): VenueResponse => ({
  id: 1,
  name: 'Existing Venue',
  address: '456 Old St',
  show_sourcing_instructions: null,
  pass_call_instructions: null,
  win_frequency_days: null,
  default_wheelchair_accessible: null,
  venue_type: 'music', default_age_restriction: null, default_movie_rating: null,
  default_num_pass_pairs: null,
  requires_phone_number: false,
  email_address_requirement: 'none',
  requires_email_address: false,
  staff_guest_requires_name: false, hold_close_notifications: false, track_pass_call_in: false, expects_band_tags: true,
  default_lottery_enabled: false,
  default_lottery_window_hours: 24,
  default_dj_preassign_prohibition_days: null,
  default_close_hours_before_show: null,
  default_on_air_description: null,
  default_caller_special_instructions: null,
  has_logo: false,
  show_name_with_logo: false,
  deleted: false,
  shows_have_external_promoter: false,
  owner_emails: [],
  contacts: [],
  ...overrides,
} as VenueResponse);

describe('VenueForm', () => {
  const mockOnClose = vi.fn();
  const mockOnSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe('Form Validation', () => {
    it('should show validation error when name is empty', async () => {
      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Venue name is required')).toBeInTheDocument();
      });

      expect(venuesAPI.create).not.toHaveBeenCalled();
    });

    it('should show validation error when address is empty', async () => {
      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      fireEvent.change(nameInput, { target: { value: 'Test Venue' } });

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Address is required')).toBeInTheDocument();
      });

      expect(venuesAPI.create).not.toHaveBeenCalled();
    });

    it('should not show validation errors when all required fields are filled', async () => {
      vi.mocked(venuesAPI.create).mockResolvedValue(makeVenue({ name: 'Test Venue', address: '123 Main St' }));

      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      const addressInput = screen.getByLabelText(/^address/i);

      fireEvent.change(nameInput, { target: { value: 'Test Venue' } });
      fireEvent.change(addressInput, { target: { value: '123 Main St' } });

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(venuesAPI.create).toHaveBeenCalled();
      });

      expect(screen.queryByText('Venue name is required')).not.toBeInTheDocument();
      expect(screen.queryByText('Address is required')).not.toBeInTheDocument();
    });
  });

  describe('Button Interactions', () => {
    it('should call onClose when cancel button is clicked', async () => {
      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const cancelButton = screen.getByRole('button', { name: /cancel/i });
      fireEvent.click(cancelButton);

      expect(mockOnClose).toHaveBeenCalledTimes(1);
    });

    it('should disable buttons while submitting', async () => {
      let resolveCreate: (venue: VenueResponse) => void;
      vi.mocked(venuesAPI.create).mockImplementation(
        () => new Promise((resolve) => { resolveCreate = resolve; })
      );

      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      const addressInput = screen.getByLabelText(/^address/i);

      fireEvent.change(nameInput, { target: { value: 'Test Venue' } });
      fireEvent.change(addressInput, { target: { value: '123 Main St' } });

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(submitButton).toBeDisabled();
        expect(screen.getByRole('button', { name: /cancel/i })).toBeDisabled();
      });

      // Resolve and let the submission finish so it doesn't leak into later tests.
      await act(async () => {
        resolveCreate(makeVenue({ name: 'Test Venue', address: '123 Main St' }));
      });
    });

    it('should call onSuccess after successful creation', async () => {
      vi.mocked(venuesAPI.create).mockResolvedValue(makeVenue({ name: 'Test Venue', address: '123 Main St' }));

      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      const addressInput = screen.getByLabelText(/^address/i);

      fireEvent.change(nameInput, { target: { value: 'Test Venue' } });
      fireEvent.change(addressInput, { target: { value: '123 Main St' } });

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(mockOnSuccess).toHaveBeenCalledTimes(1);
      });
    });

    it('should call update API when editing existing venue', async () => {
      const existingVenue = makeVenue();

      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue({ name: 'Updated Venue' }));

      render(
        <VenueForm
          venue={existingVenue}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      fireEvent.change(nameInput, { target: { value: 'Updated Venue' } });

      const submitButton = screen.getByRole('button', { name: /update/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          name: 'Updated Venue',
          address: '456 Old St',
        }));
      });
    });
  });

  describe('Shared win frequency limit', () => {
    const elmwood = makeVenue({ id: 2, name: 'Elmwood', win_frequency_days: 30 });
    const albany = makeVenue({ id: 3, name: 'Albany', parent_venue_id: 2 });

    beforeEach(() => {
      vi.mocked(venuesAPI.list).mockResolvedValue([makeVenue(), elmwood, albany]);
    });

    it('offers venues that do not share another venue\'s limit, minus itself', async () => {
      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      const select = screen.getByLabelText(/shares a win frequency limit with/i);
      const options = within(select).getAllByRole('option').map((o) => o.textContent);
      expect(options).toEqual(['None', 'Elmwood']);
    });

    it('replaces the limit with the parent\'s and saves the parent', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());
      render(
        <VenueForm
          venue={makeVenue({ win_frequency_days: 20 })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      fireEvent.change(screen.getByLabelText(/shares a win frequency limit with/i), {
        target: { value: '2' },
      });
      expect(screen.getByText("Uses Elmwood's limit: 30 days")).toBeInTheDocument();
      expect(screen.queryByRole('spinbutton', { name: /win frequency limit/i })).not.toBeInTheDocument();

      fireEvent.click(screen.getByRole('button', { name: /update/i }));
      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          parent_venue_id: 2,
          win_frequency_days: null,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('says when the parent has no limit', async () => {
      vi.mocked(venuesAPI.list).mockResolvedValue([makeVenue({ id: 2, name: 'Elmwood' })]);
      render(
        <VenueForm
          venue={makeVenue({ parent_venue_id: 2, parent_venue_name: 'Elmwood' })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});
      expect(screen.getByText('Elmwood has no win frequency limit')).toBeInTheDocument();
    });

    it('lists the venues sharing a parent\'s limit and locks its own choice', async () => {
      render(
        <VenueForm
          venue={makeVenue({ id: 2, name: 'Elmwood', children: [{ id: 3, name: 'Albany' }] })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      expect(screen.getByLabelText(/shares a win frequency limit with/i)).toBeDisabled();
      expect(screen.getByRole('link', { name: 'Albany' })).toHaveAttribute(
        'href',
        '/pass-giveaway/promotions/venues/3/edit'
      );
    });
  });

  describe('Close notifications setting', () => {
    it('warns that held emails can leave staff unaware their pass was released', async () => {
      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      expect(screen.getByText(/they lose it when the show closes/i)).toBeInTheDocument();
    });

    it('loads and saves the setting', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(
        <VenueForm
          venue={makeVenue({ hold_close_notifications: true })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const checkbox = screen.getByLabelText(/wait for me to send close notifications/i);
      expect(checkbox).toBeChecked();
      fireEvent.click(checkbox);
      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          hold_close_notifications: false,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });
  });

  describe('Track pass call-ins', () => {
    it('defaults to off and saves when checked', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      const checkbox = screen.getByLabelText(/track when i've called in the passes/i);
      expect(checkbox).not.toBeChecked();
      fireEvent.click(checkbox);
      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          track_pass_call_in: true,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });
  });

  describe('Band tag reminder', () => {
    const label = "Shows here don't typically have taggable bands or artists";

    it('is unchecked by default, and checking it turns the reminder off', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      const checkbox = screen.getByLabelText(label);
      expect(checkbox).not.toBeChecked();
      fireEvent.click(checkbox);
      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          expects_band_tags: false,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('is only offered for music venues', async () => {
      render(<VenueForm venue={makeVenue({ expects_band_tags: false })} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      expect(screen.getByLabelText(label)).toBeChecked();
      fireEvent.change(screen.getByLabelText(/venue type/i), { target: { value: 'movie_theater' } });
      expect(screen.queryByLabelText(label)).not.toBeInTheDocument();
    });
  });

  describe('Staff passes for a different date', () => {
    it('is tucked away under "Rarely used" and blank by default', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      const details = screen
        .getByText('Rarely used: staff passes for a different date')
        .closest('details')!;
      expect(details).not.toHaveAttribute('open');
      expect(details).toHaveTextContent('Leave this blank for almost every venue.');
      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          staff_pass_day_offset: null,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('opens when set and saves a change', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(
        <VenueForm
          venue={makeVenue({ staff_pass_day_offset: 1 })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const details = screen
        .getByText('Rarely used: staff passes for a different date')
        .closest('details')!;
      expect(details).toHaveAttribute('open');
      const field = screen.getByLabelText("Staff show's date, in days after the on-air show");
      expect(field).toHaveValue(1);
      expect(
        screen.getByText("Staff passes will be for the show 1 day after the on-air pass pairs' show.")
      ).toBeInTheDocument();
      fireEvent.change(field, { target: { value: '-2' } });
      expect(
        screen.getByText("Staff passes will be for the show 2 days before the on-air pass pairs' show.")
      ).toBeInTheDocument();
      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          staff_pass_day_offset: -2,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('rejects an offset over 30 days', async () => {
      render(
        <VenueForm
          venue={makeVenue({ staff_pass_day_offset: 1 })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const field = screen.getByLabelText("Staff show's date, in days after the on-air show");
      fireEvent.change(field, { target: { value: '45' } });
      fireEvent.click(screen.getByRole('button', { name: /update/i }));
      await act(async () => {});

      // The browser's own range check stops the save
      expect(field).toBeInvalid();
      expect(venuesAPI.update).not.toHaveBeenCalled();
    });
  });

  describe('Default Staff Instructions', () => {
    it('loads and saves the default, trimming it', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(
        <VenueForm
          venue={makeVenue({ default_staff_instructions: 'Ask for Sam.' })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const field = screen.getByLabelText(/default staff instructions/i);
      expect(field).toHaveValue('Ask for Sam.');
      fireEvent.change(field, { target: { value: '  Will call, bring ID.  ' } });
      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          default_staff_instructions: 'Will call, bring ID.',
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });
  });

  describe('New Show Defaults', () => {
    it('groups the show defaults, but not the guest list requirements', async () => {
      render(<VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      const defaults = screen.getByRole('group', { name: 'New Show Defaults' });
      for (const label of [
        /default promoter/i,
        /default wheelchair accessible/i,
        /default on-air pass pairs/i,
        /default on-air description/i,
        /default staff instructions/i,
        /hours before show/i,
      ]) {
        expect(within(defaults).getByLabelText(label)).toBeInTheDocument();
      }
      expect(within(defaults).getByRole('group', { name: /default staff pass adjustment/i })).toBeInTheDocument();
      const guestList = screen.getByRole('heading', { name: /guest list requirements/i });
      expect(defaults).not.toContainElement(guestList);
    });
  });

  describe('Default Staff Pass Adjustment', () => {
    it('loads, describes and saves the adjustment', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(
        <VenueForm
          venue={makeVenue({ default_num_pass_pairs: 2, default_staff_pass_adjustment: 1 })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      expect(screen.getByRole('status')).toHaveTextContent('+1');
      expect(screen.getByText(/with the default 2 pass pairs, that's 3 staff passes/)).toBeInTheDocument();

      const fewer = screen.getByRole('button', { name: /one fewer default staff pass/i });
      fireEvent.click(fewer);
      expect(screen.getByText(/no adjustment/i)).toBeInTheDocument();
      fireEvent.click(fewer);
      expect(screen.getByRole('status')).toHaveTextContent('−1');
      expect(screen.getByText(/with the default 2 pass pairs, that's 1 staff pass\./)).toBeInTheDocument();

      fireEvent.click(screen.getByRole('button', { name: /update/i }));
      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          default_staff_pass_adjustment: -1,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('stops at the allowed range', async () => {
      render(
        <VenueForm
          venue={makeVenue({ default_staff_pass_adjustment: -5 })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      expect(screen.getByRole('button', { name: /one fewer default staff pass/i })).toBeDisabled();
      expect(screen.getByText(/5 staff passes fewer than one per pass pair, but never fewer than 0/)).toBeInTheDocument();
    });
  });

  describe('Default Wheelchair Accessible', () => {
    it('should load and save Unknown, and clear it with No default', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(
        <VenueForm
          venue={makeVenue({ default_wheelchair_accessible: 'unknown' })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const select = screen.getByLabelText(/default wheelchair accessible/i);
      expect(select).toHaveValue('unknown');

      fireEvent.click(screen.getByRole('button', { name: /update/i }));
      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          default_wheelchair_accessible: 'unknown',
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());

      fireEvent.change(select, { target: { value: '' } });
      fireEvent.click(screen.getByRole('button', { name: /update/i }));
      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenLastCalledWith(1, expect.objectContaining({
          default_wheelchair_accessible: null,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalledTimes(2));
    });
  });

  describe('Show Name With Logo', () => {
    const nameWithLogoLabel = /show the venue name on the dj show page as well as the logo/i;

    it('should not offer the option when the venue has no logo', async () => {
      render(
        <VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      expect(screen.queryByLabelText(nameWithLogoLabel)).not.toBeInTheDocument();
    });

    it('should load and save the option when the venue has a logo', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(
        <VenueForm
          venue={makeVenue({ has_logo: true })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const checkbox = screen.getByLabelText(nameWithLogoLabel);
      expect(checkbox).not.toBeChecked();
      fireEvent.click(checkbox);

      fireEvent.click(screen.getByRole('button', { name: /update/i }));
      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          show_name_with_logo: true,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('should hide the option once the logo is removed', async () => {
      render(
        <VenueForm
          venue={makeVenue({ has_logo: true, show_name_with_logo: true })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      expect(screen.getByLabelText(nameWithLogoLabel)).toBeChecked();
      fireEvent.click(screen.getByRole('button', { name: /remove logo/i }));
      expect(screen.queryByLabelText(nameWithLogoLabel)).not.toBeInTheDocument();
    });
  });

  describe('Logo Size', () => {
    const loadImage = (img: HTMLElement, width: number, height: number) => {
      Object.defineProperty(img, 'naturalWidth', { value: width, configurable: true });
      Object.defineProperty(img, 'naturalHeight', { value: height, configurable: true });
      fireEvent.load(img);
    };

    it('shows the size of the saved logo', async () => {
      render(
        <VenueForm
          venue={makeVenue({ has_logo: true })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      loadImage(screen.getByAltText('Venue logo preview'), 400, 200);
      expect(screen.getByTestId('venue-logo-size')).toHaveTextContent(/^400×200 px$/);
    });

    it('lets a new venue have a logo, shows its size and uploads it after creating the venue', async () => {
      const createObjectURL = vi.fn(() => 'blob:logo');
      vi.stubGlobal('URL', Object.assign(URL, { createObjectURL }));
      vi.mocked(venuesAPI.create).mockResolvedValue(makeVenue({ id: 7 }));
      vi.mocked(venuesAPI.uploadLogo).mockResolvedValue(makeVenue({ id: 7, has_logo: true }));

      const { container } = render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      fireEvent.change(screen.getByLabelText(/venue name/i), { target: { value: 'New Venue' } });
      fireEvent.change(screen.getByLabelText(/^address/i), { target: { value: '1 Main St' } });
      const file = new File(['x'], 'logo.png', { type: 'image/png' });
      fireEvent.change(container.querySelector('input[type="file"]')!, { target: { files: [file] } });

      loadImage(screen.getByAltText('Venue logo preview'), 1600, 400);
      expect(screen.getByTestId('venue-logo-size')).toHaveTextContent(
        '1600×400 px (will be scaled down to fit 800×400 px)'
      );

      fireEvent.click(screen.getByRole('button', { name: /create/i }));
      await waitFor(() => expect(venuesAPI.uploadLogo).toHaveBeenCalledWith(7, file));
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
      vi.unstubAllGlobals();
    });
  });

  describe('Venue Type', () => {
    it('shows Default Movie Rating for a movie theater and saves it', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(
        <VenueForm
          venue={makeVenue({ default_age_restriction: '21+' })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      expect(screen.getByLabelText(/venue type/i)).toHaveValue('music');
      expect(screen.queryByLabelText(/default movie rating/i)).not.toBeInTheDocument();

      fireEvent.change(screen.getByLabelText(/venue type/i), {
        target: { value: 'movie_theater' },
      });
      expect(screen.queryByLabelText(/default age restriction/i)).not.toBeInTheDocument();
      fireEvent.change(screen.getByLabelText(/default movie rating/i), { target: { value: 'G' } });

      fireEvent.click(screen.getByRole('button', { name: /update/i }));
      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          venue_type: 'movie_theater',
          default_movie_rating: 'G',
          default_age_restriction: null,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });
  });

  describe('Show Sourcing Instructions', () => {
    it('should load and save show sourcing instructions', async () => {
      const existingVenue = makeVenue({ show_sourcing_instructions: 'Check in mid-month.' });

      vi.mocked(venuesAPI.update).mockResolvedValue(existingVenue);

      render(
        <VenueForm
          venue={existingVenue}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const sourcingInput = screen.getByLabelText(/show sourcing instructions/i);
      expect(sourcingInput).toHaveValue('Check in mid-month.');
      fireEvent.change(sourcingInput, { target: { value: '  ' } });

      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          show_sourcing_instructions: null,
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });
  });

  describe('Default Show Text', () => {
    it('should load and save the default on-air description and caller instructions', async () => {
      const existingVenue = makeVenue({
        default_on_air_description: 'An evening of jazz.',
        default_caller_special_instructions: 'Bring ID.',
      });

      vi.mocked(venuesAPI.update).mockResolvedValue(existingVenue);

      render(
        <VenueForm
          venue={existingVenue}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const descriptionInput = screen.getByLabelText(/default on-air description/i);
      const instructionsInput = screen.getByLabelText(/default caller special instructions/i);
      expect(descriptionInput).toHaveValue('An evening of jazz.');
      expect(instructionsInput).toHaveValue('Bring ID.');
      fireEvent.change(descriptionInput, { target: { value: '  ' } });
      fireEvent.change(instructionsInput, { target: { value: '21+ only, ID at door.' } });

      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({
          default_on_air_description: null,
          default_caller_special_instructions: '21+ only, ID at door.',
        }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('should check the default on-air description for non-value-neutral language', async () => {
      vi.mocked(showsAPI.analyzeDescription).mockResolvedValue({
        findings: [
          {
            category: 'endorsement',
            severity: 'high',
            phrase: 'legendary',
            start: 4,
            end: 13,
            message: '"legendary" praises the act rather than describing it.',
            suggestion: 'Say what the act is instead of how good it is.',
          },
        ],
        sentiment_compound: 0.6,
        sentiment_positive: 0.3,
        reads_promotional: true,
        summary: '1 phrase may not be value neutral.',
      });

      render(
        <VenueForm
          venue={makeVenue()}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      const descriptionInput = screen.getByLabelText(/default on-air description/i);
      fireEvent.change(descriptionInput, { target: { value: 'The legendary house band.' } });
      fireEvent.blur(descriptionInput);

      expect(
        await screen.findByText('This description may not be value neutral')
      ).toBeInTheDocument();
      expect(showsAPI.analyzeDescription).toHaveBeenCalledWith('The legendary house band.');
      expect(screen.getByText(/stop you from saving the venue/)).toBeInTheDocument();
    });
  });

  describe('Venue Contacts', () => {
    it('shows the first contact\'s fields with no add button until something is typed', async () => {
      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      expect(screen.getAllByPlaceholderText('Name')).toHaveLength(1);
      expect(screen.queryByRole('button', { name: /add another contact/i })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument();

      fireEvent.change(screen.getByPlaceholderText('Name'), { target: { value: 'Pat' } });
      fireEvent.click(screen.getByRole('button', { name: '+ Add Another Contact' }));

      expect(screen.getAllByPlaceholderText('Name')).toHaveLength(2);
    });

    it('shows the add button for a venue that already has contacts', async () => {
      render(
        <VenueForm
          venue={makeVenue({ contacts: [{ id: 1, name: 'Pat', title: null, email: null, phone: null }] })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      expect(screen.getByPlaceholderText('Name')).toHaveValue('Pat');
      expect(screen.getByRole('button', { name: '+ Add Another Contact' })).toBeInTheDocument();
    });

    it("hides the contacts behind a warning for someone who isn't the venue's rep", async () => {
      render(
        <VenueForm
          venue={makeVenue({
            owner_emails: ['alex@kalx.berkeley.edu'],
            owner_details: [{ email: 'alex@kalx.berkeley.edu', name: 'Alex Kim', phone: null }],
            contacts: [{ id: 1, name: 'Pat', title: null, email: null, phone: null }],
          })}
          onClose={mockOnClose}
          onSuccess={mockOnSuccess}
        />
      );
      await act(async () => {});

      expect(screen.getByPlaceholderText('Name')).not.toBeVisible();
      fireEvent.click(screen.getByText('Show venue contacts'));
      expect(screen.getByPlaceholderText('Name')).toBeVisible();
      expect(screen.getByRole('note')).toHaveTextContent('Alex Kim');
    });

    it('keeps blank contacts out of what it saves', async () => {
      vi.mocked(venuesAPI.update).mockResolvedValue(makeVenue());

      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      fireEvent.click(screen.getByRole('button', { name: /update/i }));

      await waitFor(() => {
        expect(venuesAPI.update).toHaveBeenCalledWith(1, expect.objectContaining({ contacts: [] }));
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
    });

    it('leaves empty fields when the only contact is removed', async () => {
      render(<VenueForm venue={makeVenue()} onClose={mockOnClose} onSuccess={mockOnSuccess} />);
      await act(async () => {});

      fireEvent.change(screen.getByPlaceholderText('Email'), { target: { value: 'pat@example.com' } });
      fireEvent.click(screen.getByRole('button', { name: 'Remove' }));

      expect(screen.getByPlaceholderText('Email')).toHaveValue('');
      expect(screen.queryByRole('button', { name: /add another contact/i })).not.toBeInTheDocument();
    });
  });

  describe('Error Display', () => {
    it('should display API error message', async () => {
      vi.mocked(venuesAPI.create).mockRejectedValue({
        detail: 'Venue name already exists',
      });

      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      const addressInput = screen.getByLabelText(/^address/i);

      fireEvent.change(nameInput, { target: { value: 'Test Venue' } });
      fireEvent.change(addressInput, { target: { value: '123 Main St' } });

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Venue name already exists')).toBeInTheDocument();
      });
    });

    it('should display field-specific validation errors from backend', async () => {
      vi.mocked(venuesAPI.create).mockRejectedValue({
        detail: [
          {
            loc: ['body', 'name'],
            msg: 'Name must be at least 3 characters',
            type: 'value_error',
          },
        ],
      });

      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      const addressInput = screen.getByLabelText(/^address/i);

      fireEvent.change(nameInput, { target: { value: 'AB' } });
      fireEvent.change(addressInput, { target: { value: '123 Main St' } });

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(
          screen.getByText('Name must be at least 3 characters')
        ).toBeInTheDocument();
      });
    });

    it('should display generic error for unknown error format', async () => {
      vi.mocked(venuesAPI.create).mockRejectedValue({
        detail: { unknown: 'format' },
      });

      render(
        <VenueForm venue={null} onClose={mockOnClose} onSuccess={mockOnSuccess} />
      );
      await act(async () => {});

      const nameInput = screen.getByLabelText(/venue name/i);
      const addressInput = screen.getByLabelText(/^address/i);

      fireEvent.change(nameInput, { target: { value: 'Test Venue' } });
      fireEvent.change(addressInput, { target: { value: '123 Main St' } });

      const submitButton = screen.getByRole('button', { name: /create/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Failed to save venue')).toBeInTheDocument();
      });
    });
  });
});

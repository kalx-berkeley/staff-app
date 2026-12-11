import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import PassGiveawayForm from './PassGiveawayForm';
import { passesAPI, prohibitedCallersAPI, showsAPI, venuePassesAPI } from '../api';
import type { PassResponse } from '../types';
import { renderAndSettle } from '../../test/render';
import { pageCall, withCallerId } from './callerId/testAgent';

// Mock the API
vi.mock('../api', () => ({
  passesAPI: {
    giveaway: vi.fn(),
  },
  showsAPI: {
    recordAttempt: vi.fn(),
  },
  venuePassesAPI: {
    checkWinner: vi.fn(),
  },
  prohibitedCallersAPI: {
    add: vi.fn(),
  },
}));

describe('PassGiveawayForm', () => {
  const mockPass: PassResponse = {
    id: 1,
    show_id: 1,
    pass_type: 'pair',
    status: 'available',
    recipient_name: null,
    recipient_phone: null,
    recipient_email: null,
    given_away_by_dj: null,
    given_away_at: null,
    staff_id: null,
    staff_name: null,
    staff_phone: null,
    staff_email: null,
    claimed_at: null,
    has_guest: false,
    guest_name: null,
    guest_fallback: 'attend_alone' as const,
    guest_of_pass_id: null,
    preassigned_dj: null,
    preassigned_date: null,
      preassigned_specialty_show_id: null,
      preassigned_specialty_show_name: null,
    show_event_name: null,
    show_date: null,
    show_venue_name: null,
  };

  const mockOnSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
  });

  describe('recent calls (caller ID)', () => {
    it('fills Winner Phone from a tapped call and checks it at once', async () => {
      vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({ eligible: true, reason: null });
      await renderAndSettle(
        withCallerId(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />, {
          calls: [pageCall({ id: 'a', line: 1 })],
        }),
      );
      expect(screen.getByLabelText(/winner phone/i)).toHaveValue('');

      fireEvent.click(screen.getByRole('button', { name: /^Line 1.*\(415\) 555-5555/ }));
      await waitFor(() => expect(screen.getByLabelText(/winner phone/i)).toHaveValue('(415) 555-5555'));
      // The form's own check, which logs a warning, as well as the tray's
      await waitFor(() => expect(venuePassesAPI.checkWinner).toHaveBeenCalledWith(1, '4155555555', 1));
    });

    it('marks a caller as abusive without submitting the winner form', async () => {
      vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({ eligible: true, reason: null });
      vi.mocked(prohibitedCallersAPI.add).mockResolvedValue({
        id: 1, number: '4155555555', created_at: '', removed_at: null, removed_by: null, notes: [],
      });
      await renderAndSettle(
        withCallerId(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />, {
          calls: [pageCall({ id: 'a', line: 1 })],
        }),
      );
      fireEvent.click(screen.getByRole('button', { name: 'Mark (415) 555-5555 as abusive' }));
      const dialog = screen.getByRole('dialog', { name: 'Mark as abusive' });
      fireEvent.change(within(dialog).getByLabelText('Why to avoid this caller'), { target: { value: 'Rude' } });
      fireEvent.click(within(dialog).getByRole('button', { name: 'Mark as abusive' }));
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
      expect(prohibitedCallersAPI.add).toHaveBeenCalledWith('4155555555', 'Rude');
      expect(screen.queryByText('Winner name is required')).not.toBeInTheDocument();
      expect(passesAPI.giveaway).not.toHaveBeenCalled();
    });

    const giveAway = async (calls: ReturnType<typeof pageCall>[], steps: () => void) => {
      vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({ eligible: true, reason: null });
      vi.mocked(passesAPI.giveaway).mockResolvedValue({ ...mockPass, status: 'given_away' });
      await renderAndSettle(
        withCallerId(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />, { calls }),
      );
      fireEvent.change(screen.getByLabelText(/winner name/i), { target: { value: 'Dakota Reyes' } });
      steps();
      fireEvent.click(screen.getByRole('button', { name: 'Give Away' }));
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalled());
      return vi.mocked(passesAPI.giveaway).mock.calls[0][1];
    };

    it('records the call Winner Phone was filled in from, even after editing it', async () => {
      const payload = await giveAway([pageCall({ id: 'a', line: 2, number: '14155555555' })], () => {
        fireEvent.click(screen.getByRole('button', { name: /^Line 2.*\(415\) 555-5555/ }));
        // The winner gave another number
        fireEvent.change(screen.getByLabelText(/winner phone/i), { target: { value: '5105550177' } });
      });
      expect(payload).toMatchObject({
        recipient_phone: '5105550177',
        called_from: '4155555555',
        called_on_line: 2,
        filled_from_caller_id: true,
      });
    });

    it('records a typed number that matches a recent call', async () => {
      const payload = await giveAway(
        [pageCall({ id: 'a', line: 1, number: '5105550177' }), pageCall({ id: 'b', line: 2 })],
        () => fireEvent.change(screen.getByLabelText(/winner phone/i), { target: { value: '5105550177' } }),
      );
      expect(payload).toMatchObject({ called_from: '5105550177', called_on_line: 1, filled_from_caller_id: false });
    });

    it('records no caller ID for a number that did not call', async () => {
      const payload = await giveAway([pageCall({ id: 'a' })], () =>
        fireEvent.change(screen.getByLabelText(/winner phone/i), { target: { value: '5105550177' } }),
      );
      expect(payload).not.toHaveProperty('called_from');
    });

    it('has no recent calls away from the DJ studio', async () => {
      await renderAndSettle(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);
      expect(screen.queryByRole('region', { name: 'Recent calls' })).not.toBeInTheDocument();
    });
  });

  describe('view only away from the DJ studio', () => {
    it('disables every field and button, so nothing can be sent', async () => {
      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} viewOnly />);

      expect(screen.getByLabelText(/winner name/i)).toBeDisabled();
      expect(screen.getByLabelText(/winner phone/i)).toBeDisabled();
      expect(screen.getByRole('button', { name: /give away/i })).toBeDisabled();
      expect(screen.getByRole('button', { name: 'Tried' })).toBeDisabled();

      fireEvent.click(screen.getByRole('button', { name: /give away/i }));
      fireEvent.click(screen.getByRole('button', { name: 'Tried' }));
      await waitFor(() => expect(mockOnSuccess).not.toHaveBeenCalled());
      expect(passesAPI.giveaway).not.toHaveBeenCalled();
      expect(showsAPI.recordAttempt).not.toHaveBeenCalled();
    });
  });

  describe('Giveaway Form Validation', () => {
    it('should show validation error when recipient name is empty', async () => {
      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      const submitButton = screen.getByRole('button', { name: /give away/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Winner name is required')).toBeInTheDocument();
      });

      expect(passesAPI.giveaway).not.toHaveBeenCalled();
    });

    it('should show validation error when recipient phone is empty', async () => {
      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      const nameInput = screen.getByLabelText(/winner name/i);
      fireEvent.change(nameInput, { target: { value: 'John Doe' } });

      const submitButton = screen.getByRole('button', { name: /give away/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Winner phone is required')).toBeInTheDocument();
      });

      expect(passesAPI.giveaway).not.toHaveBeenCalled();
    });

    it('should submit form when all fields are filled', async () => {
      vi.mocked(passesAPI.giveaway).mockResolvedValue({
        ...mockPass,
        status: 'given_away',
        recipient_name: 'John Doe',
        recipient_phone: '555-123-4567',
        given_away_by_dj: 'DJ Mike',
        given_away_at: '2024-01-01T12:00:00',
      });

      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      const nameInput = screen.getByLabelText(/winner name/i);
      const phoneInput = screen.getByLabelText(/winner phone/i);

      fireEvent.change(nameInput, { target: { value: 'John Doe' } });
      fireEvent.change(phoneInput, { target: { value: '555-123-4567' } });

      const submitButton = screen.getByRole('button', { name: /give away/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(passesAPI.giveaway).toHaveBeenCalledWith(1, {
          recipient_name: 'John Doe',
          recipient_phone: '5551234567',
          recipient_email: null,
        });
      });

      expect(mockOnSuccess).toHaveBeenCalledWith('given_away');
    });

    it('records a no-winner (the server credits who is on air)', async () => {
      vi.mocked(showsAPI.recordAttempt).mockResolvedValue({
        id: 1,
        dj_name: 'DJ Mike',
        attempted_at: '2024-01-01T12:00:00',
      });

      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);


      const noWinnerButton = screen.getByRole('button', { name: /tried/i });
      fireEvent.click(noWinnerButton);

      await waitFor(() => {
        expect(showsAPI.recordAttempt).toHaveBeenCalledWith(1, undefined);
      });

      expect(mockOnSuccess).toHaveBeenCalledWith('tried');
    });

    it('sends the giveaway page visit with a no-winner, for KALX Staff Analytics', async () => {
      vi.mocked(showsAPI.recordAttempt).mockResolvedValue({
        id: 1,
        dj_name: 'DJ Mike',
        attempted_at: '2024-01-01T12:00:00',
      });

      render(
        <PassGiveawayForm
          pass={mockPass}
          venueId={1}
          onSuccess={mockOnSuccess}
         
          visitId="visit-123"
        />,
      );
      fireEvent.click(screen.getByRole('button', { name: /tried/i }));

      await waitFor(() => {
        expect(showsAPI.recordAttempt).toHaveBeenCalledWith(1, 'visit-123');
      });
      await waitFor(() => expect(mockOnSuccess).toHaveBeenCalledWith('tried'));
    });
  });

  describe('Layout', () => {
    it('has no DJ name field of its own', () => {
      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      expect(screen.queryByLabelText(/dj name/i)).not.toBeInTheDocument();
    });

    it('keeps the required winner fields with Give Away, apart from Tried', () => {
      render(
        <PassGiveawayForm
          pass={mockPass}
          venueId={1}
          onSuccess={mockOnSuccess}
         
          requiresEmail
        />,
      );

      const callerWon = screen.getByRole('group', { name: /caller won/i });
      expect(within(callerWon).getByLabelText(/winner name \*/i)).toBeInTheDocument();
      expect(within(callerWon).getByLabelText(/winner phone \*/i)).toBeInTheDocument();
      expect(within(callerWon).getByLabelText(/winner email \*/i)).toBeInTheDocument();
      expect(within(callerWon).getByRole('button', { name: /give away/i })).toBeInTheDocument();
      expect(within(callerWon).queryByRole('button', { name: /tried/i })).not.toBeInTheDocument();
      expect(screen.getByRole('button', { name: /tried/i })).toBeInTheDocument();
    });
  });

  describe('Pre-assignment Display', () => {
    it('should display pre-assignment notice when pass is pre-assigned', async () => {
      const preassignedPass: PassResponse = {
        ...mockPass,
        preassigned_dj: 'DJ Mike',
        preassigned_date: '2024-12-31',
      };

      render(<PassGiveawayForm pass={preassignedPass} venueId={1} onSuccess={mockOnSuccess} />);

      expect(screen.getByText(/pre-assigned to:/i)).toBeInTheDocument();
      expect(screen.getByText(/DJ Mike/)).toBeInTheDocument();
      expect(screen.getByText(/on 2024-12-31/)).toBeInTheDocument();
    });

    it('should not display pre-assignment notice when pass is not pre-assigned', async () => {
      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      expect(screen.queryByText(/pre-assigned to:/i)).not.toBeInTheDocument();
    });
  });

  describe('Error Handling', () => {
    it('should display API error message on giveaway failure', async () => {
      vi.mocked(passesAPI.giveaway).mockRejectedValue({
        detail: 'Pass has already been given away',
      });

      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      const nameInput = screen.getByLabelText(/winner name/i);
      const phoneInput = screen.getByLabelText(/winner phone/i);

      fireEvent.change(nameInput, { target: { value: 'John Doe' } });
      fireEvent.change(phoneInput, { target: { value: '555-123-4567' } });

      const submitButton = screen.getByRole('button', { name: /give away/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Pass has already been given away')).toBeInTheDocument();
      });

      expect(mockOnSuccess).not.toHaveBeenCalled();
    });

    it('should display generic error message when API error has no detail', async () => {
      vi.mocked(passesAPI.giveaway).mockRejectedValue({
        detail: [{ loc: ['body'], msg: 'Invalid data', type: 'value_error' }],
      });

      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      const nameInput = screen.getByLabelText(/winner name/i);
      const phoneInput = screen.getByLabelText(/winner phone/i);

      fireEvent.change(nameInput, { target: { value: 'John Doe' } });
      fireEvent.change(phoneInput, { target: { value: '555-123-4567' } });

      const submitButton = screen.getByRole('button', { name: /give away/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByText('Failed to record giveaway')).toBeInTheDocument();
      });
    });

    it('should display API error message on no-winner failure', async () => {
      vi.mocked(showsAPI.recordAttempt).mockRejectedValue({
        detail: 'Show is closed',
      });

      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);


      const noWinnerButton = screen.getByRole('button', { name: /tried/i });
      fireEvent.click(noWinnerButton);

      await waitFor(() => {
        expect(screen.getByText('Show is closed')).toBeInTheDocument();
      });
    });
  });

  describe('Loading States', () => {
    it('should disable buttons while submitting giveaway', async () => {
      vi.mocked(passesAPI.giveaway).mockImplementation(
        () => new Promise((resolve) => setTimeout(resolve, 100))
      );

      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      const nameInput = screen.getByLabelText(/winner name/i);
      const phoneInput = screen.getByLabelText(/winner phone/i);

      fireEvent.change(nameInput, { target: { value: 'John Doe' } });
      fireEvent.change(phoneInput, { target: { value: '555-123-4567' } });

      const submitButton = screen.getByRole('button', { name: /give away/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(screen.getByRole('button', { name: /saving\.\.\./i })).toBeDisabled();
      });
    });

    it('should disable inputs while submitting', async () => {
      vi.mocked(passesAPI.giveaway).mockImplementation(
        () => new Promise((resolve) => setTimeout(resolve, 100))
      );

      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);

      const nameInput = screen.getByLabelText(/winner name/i);
      const phoneInput = screen.getByLabelText(/winner phone/i);

      fireEvent.change(nameInput, { target: { value: 'John Doe' } });
      fireEvent.change(phoneInput, { target: { value: '555-123-4567' } });

      const submitButton = screen.getByRole('button', { name: /give away/i });
      fireEvent.click(submitButton);

      await waitFor(() => {
        expect(nameInput).toBeDisabled();
        expect(phoneInput).toBeDisabled();
      });
    });
  });

  describe('shared win frequency limits', () => {
    it('names the sister venues in the limit notice', () => {
      render(
        <PassGiveawayForm
          pass={mockPass}
          venueId={1}
          onSuccess={mockOnSuccess}
         
          winFrequencyDays={30}
          winFrequencySharedWith={['Albany', 'Elmwood']}
        />
      );
      expect(screen.getByText(/limits winners to once every/i)).toHaveTextContent(
        'This venue limits winners to once every 30 days (shared with Albany and Elmwood).'
      );
    });

    it('warns the DJ not to hang up before entering the phone number', () => {
      render(
        <PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} winFrequencyDays={30} />
      );
      expect(screen.getByRole('note')).toHaveTextContent(
        "Don't hang up until you've entered the caller's phone number."
      );
    });

    it('has no warning when the venue has no limit', () => {
      render(<PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} />);
      expect(screen.queryByRole('note')).not.toBeInTheDocument();
    });

    it('asks for the phone number before the name', () => {
      render(
        <PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} winFrequencyDays={30} requiresEmail />
      );
      const phone = screen.getByLabelText(/winner phone/i);
      const name = screen.getByLabelText(/winner name/i);
      const email = screen.getByLabelText(/winner email/i);
      expect(phone.compareDocumentPosition(name) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
      expect(name.compareDocumentPosition(email) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });

    it('checks the number as soon as the 10th digit is entered, without leaving the field', async () => {
      vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({ eligible: true, reason: null });
      render(
        <PassGiveawayForm pass={mockPass} venueId={2} onSuccess={mockOnSuccess} winFrequencyDays={30} />
      );
      const phone = screen.getByLabelText(/winner phone/i);
      fireEvent.change(phone, { target: { value: '510555010' } });
      expect(venuePassesAPI.checkWinner).not.toHaveBeenCalled();
      fireEvent.change(phone, { target: { value: '5105550100' } });
      await waitFor(() => expect(venuePassesAPI.checkWinner).toHaveBeenCalledWith(2, '5105550100', 1));
    });

    it('ignores a check that finishes after the number was edited', async () => {
      let finish: (value: Awaited<ReturnType<typeof venuePassesAPI.checkWinner>>) => void = () => {};
      vi.mocked(venuePassesAPI.checkWinner).mockReturnValue(new Promise((resolve) => { finish = resolve; }));
      render(
        <PassGiveawayForm pass={mockPass} venueId={2} onSuccess={mockOnSuccess} winFrequencyDays={30} />
      );
      const phone = screen.getByLabelText(/winner phone/i);
      fireEvent.change(phone, { target: { value: '5105550100' } });
      // A digit deleted before the check comes back
      fireEvent.change(phone, { target: { value: '510555010' } });
      await act(async () => {
        finish({
          eligible: false,
          last_win_show: 'Elmwood Show',
          last_win_date: '2026-06-01',
          last_win_venue: 'Elmwood',
          days_since: 19,
          required_days: 30,
        });
      });
      expect(screen.queryByText(/already won passes to/i)).not.toBeInTheDocument();
    });

    it('leaves the notice alone when the limit is the venue\'s own', () => {
      render(
        <PassGiveawayForm pass={mockPass} venueId={1} onSuccess={mockOnSuccess} winFrequencyDays={30} />
      );
      expect(screen.getByText(/limits winners to once every/i)).not.toHaveTextContent('shared with');
    });

    it('names the venue of the earlier win in the warning', async () => {
      vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({
        eligible: false,
        last_win_show: 'Elmwood Show',
        last_win_date: '2026-06-01',
        last_win_venue: 'Elmwood',
        days_since: 19,
        required_days: 30,
      });
      render(
        <PassGiveawayForm pass={mockPass} venueId={2} onSuccess={mockOnSuccess} winFrequencyDays={30} />
      );
      const phone = screen.getByLabelText(/winner phone/i);
      fireEvent.change(phone, { target: { value: '5105550100' } });

      const warning = await screen.findByText(/already won passes to/i);
      expect(warning).toHaveTextContent('already won passes to Elmwood Show at Elmwood (show date: 2026-06-01)');
    });

    it('says when the earlier win was under a linked number, without showing it', async () => {
      vi.mocked(venuePassesAPI.checkWinner).mockResolvedValue({
        eligible: false,
        last_win_show: 'Radiohead',
        last_win_date: '2026-06-15',
        last_win_venue: 'The Arena',
        days_since: 5,
        required_days: 30,
        linked_number: true,
      });
      render(
        <PassGiveawayForm pass={mockPass} venueId={2} onSuccess={mockOnSuccess} winFrequencyDays={30} />
      );
      const phone = screen.getByLabelText(/winner phone/i);
      fireEvent.change(phone, { target: { value: '2128888888' } });

      const warning = await screen.findByText(/already won passes to/i);
      expect(warning).toHaveTextContent(
        'That win was under another phone number linked to this caller.'
      );
    });
  });
});

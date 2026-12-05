import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import RepOnlyContacts from './RepOnlyContacts';
import { venueReps } from './formValues';
import { useAuth } from '../../../common/contexts/authHooks';

vi.mock('../../../common/contexts/authHooks', () => ({
  useAuth: vi.fn(),
}));

const signInAs = (email: string | null) => {
  vi.mocked(useAuth).mockReturnValue({
    user: email ? { email } : null,
    loading: false,
    error: null,
    refetchUser: vi.fn(),
  } as unknown as ReturnType<typeof useAuth>);
};

const reps = [
  { email: 'alex@kalx.berkeley.edu', name: 'Alex Kim' },
  { email: 'sam@kalx.berkeley.edu', name: null },
];

const renderContacts = (repList = reps) =>
  render(
    <RepOnlyContacts noun="venue" reps={repList}>
      <p>Pat Booker, pat@venue.example</p>
    </RepOnlyContacts>,
  );

describe('RepOnlyContacts', () => {
  beforeEach(() => {
    signInAs('alex@kalx.berkeley.edu');
  });

  it("shows a rep the contacts with no warning", () => {
    renderContacts();
    expect(screen.getByText('Pat Booker, pat@venue.example')).toBeVisible();
    expect(screen.queryByText(/show venue contacts/i)).not.toBeInTheDocument();
    expect(screen.queryByRole('note')).not.toBeInTheDocument();
  });

  it('hides the contacts from other reps behind a warning naming the reps', () => {
    signInAs('other@kalx.berkeley.edu');
    renderContacts();
    expect(screen.getByText('Pat Booker, pat@venue.example')).not.toBeVisible();

    fireEvent.click(screen.getByText('Show venue contacts'));

    expect(screen.getByText('Pat Booker, pat@venue.example')).toBeVisible();
    const warning = screen.getByRole('note');
    expect(warning).toHaveTextContent("You aren't a KALX promotions rep for this venue");
    expect(warning).toHaveTextContent("Work with the venue's promotions reps, Alex Kim or sam@kalx.berkeley.edu");
  });

  it('shows the contacts as is when the venue has no reps', () => {
    signInAs('other@kalx.berkeley.edu');
    renderContacts([]);
    expect(screen.getByText('Pat Booker, pat@venue.example')).toBeVisible();
    expect(screen.queryByRole('note')).not.toBeInTheDocument();
  });
});

describe('RepOnlyContacts when restricted', () => {
  beforeEach(() => {
    signInAs('alex@kalx.berkeley.edu');
  });

  const renderRestricted = (hidden: boolean, repList = reps) =>
    render(
      <RepOnlyContacts noun="venue" reps={repList} restricted hidden={hidden}>
        <p>Pat Booker, pat@venue.example</p>
      </RepOnlyContacts>,
    );

  it('tells someone who cannot see the contacts whom to work with', () => {
    signInAs('other@kalx.berkeley.edu');
    renderRestricted(true);
    expect(screen.queryByText('Pat Booker, pat@venue.example')).not.toBeInTheDocument();
    const note = screen.getByRole('note');
    expect(note).toHaveTextContent(
      "Only this venue's KALX promotions reps and site admins can see its contacts.",
    );
    expect(note).toHaveTextContent(
      "Work with the venue's promotions reps, Alex Kim or sam@kalx.berkeley.edu, or a site admin.",
    );
  });

  it('sends them to a site admin when there are no reps', () => {
    signInAs('other@kalx.berkeley.edu');
    renderRestricted(true, []);
    expect(screen.getByRole('note')).toHaveTextContent('Work with a site admin.');
  });

  it('tells a rep who else can see the contacts', () => {
    renderRestricted(false);
    expect(screen.getByText('Pat Booker, pat@venue.example')).toBeVisible();
    expect(screen.getByRole('note')).toHaveTextContent(
      "Restricted: only this venue's promotions reps and site admins can see these contacts.",
    );
  });

  it('keeps the rep warning for a site admin who is not a rep', () => {
    signInAs('admin@kalx.berkeley.edu');
    renderRestricted(false);
    fireEvent.click(screen.getByText('Show venue contacts'));
    expect(screen.getByText('Pat Booker, pat@venue.example')).toBeVisible();
    expect(screen.getByText(/Restricted: only this venue/)).toBeVisible();
  });
});

describe('venueReps', () => {
  it('lists every owner, named where the venue has their details', () => {
    expect(
      venueReps({
        owner_emails: ['alex@kalx.berkeley.edu', 'gone@kalx.berkeley.edu'],
        owner_details: [{ email: 'alex@kalx.berkeley.edu', name: 'Alex Kim', phone: null }],
      }),
    ).toEqual([
      { email: 'alex@kalx.berkeley.edu', name: 'Alex Kim' },
      { email: 'gone@kalx.berkeley.edu', name: undefined },
    ]);
  });
});

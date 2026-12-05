/** The values behind the form fields that venues and promoters share. */
import type { EmailAddressRequirement, VenueResponse } from '../../types';

/** The guest list settings that venues and promoters both have. */
export interface GuestListRequirements {
  requires_phone_number: boolean;
  email_address_requirement: EmailAddressRequirement;
  staff_guest_requires_name: boolean;
  hold_close_notifications: boolean;
  track_pass_call_in: boolean;
}

export const DEFAULT_GUEST_LIST_REQUIREMENTS: GuestListRequirements = {
  requires_phone_number: false,
  email_address_requirement: 'none',
  staff_guest_requires_name: false,
  hold_close_notifications: false,
  track_pass_call_in: false,
};

/** Reads the guest list settings from a saved venue or promoter. */
export const guestListRequirementsFrom = (
  saved: Partial<GuestListRequirements>
): GuestListRequirements => ({
  requires_phone_number: saved.requires_phone_number ?? false,
  email_address_requirement: saved.email_address_requirement ?? 'none',
  staff_guest_requires_name: saved.staff_guest_requires_name ?? false,
  hold_close_notifications: saved.hold_close_notifications ?? false,
  track_pass_call_in: saved.track_pass_call_in ?? false,
});

/** A contact person at a venue or promoter. */
export interface ContactInput {
  name?: string | null;
  title?: string | null;
  email?: string | null;
  phone?: string | null;
}

export const emptyContact = (): ContactInput => ({ name: null, title: null, email: null, phone: null });

export const contactHasText = (c: ContactInput) =>
  [c.name, c.title, c.email, c.phone].some((v) => (v ?? '').trim() !== '');

/** The rows to show for saved contacts: always at least one, for typing in. */
export const contactRowsFrom = (saved: ContactInput[]): ContactInput[] =>
  saved.length > 0
    ? saved.map((c) => ({
        name: c.name ?? null,
        title: c.title ?? null,
        email: c.email ?? null,
        phone: c.phone ?? null,
      }))
    : [emptyContact()];

/** The contacts to save: every row with something typed in it. */
export const contactsToSave = (rows: ContactInput[]): ContactInput[] => rows.filter(contactHasText);

export const NEW_CONTACT_ROWS: ContactInput[] = [emptyContact()];

/** A KALX promotions rep of a venue or promoter. */
export interface ContactsRep {
  email: string;
  name?: string | null;
}

/** A venue's reps: its owners, named where they have a staff record. */
/**
 * Why the reps field is locked for this user, or undefined if it isn't: while
 * the contacts are restricted, only the reps and site admins (who are the
 * people the backend sends the contacts to) can change the reps.
 */
export const repsLockedNote = (
  noun: 'venue' | 'promoter',
  saved: { contacts_hidden?: boolean } | null | undefined,
): string | undefined =>
  saved?.contacts_hidden
    ? `This ${noun}'s contacts are restricted, so only its promotions reps and site admins can change its reps.`
    : undefined;

export const venueReps = (venue: Pick<VenueResponse, 'owner_emails' | 'owner_details'>): ContactsRep[] =>
  venue.owner_emails.map((email) => ({
    email,
    name: venue.owner_details?.find((o) => o.email === email)?.name,
  }));

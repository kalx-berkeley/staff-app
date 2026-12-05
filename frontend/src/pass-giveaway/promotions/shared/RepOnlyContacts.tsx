import type { ReactNode } from 'react';
import { useAuth } from '../../../common/contexts/authHooks';

import type { ContactsRep } from './formValues';

interface RepOnlyContactsProps {
  /** "venue" or "promoter", for the warning and the toggle. */
  noun: 'venue' | 'promoter';
  /** The saved KALX promotions reps of the venue or promoter. */
  reps: ContactsRep[];
  /** The contacts themselves (a list, or the contacts form field). */
  children: ReactNode;
  /** A site admin restricted the contacts to the reps and site admins. */
  restricted?: boolean;
  /** The contacts are restricted and the backend left them out for this user. */
  hidden?: boolean;
}

const repNames = (reps: ContactsRep[]) => {
  const names = reps.map((r) => r.name || r.email);
  if (names.length <= 1) return names.join('');
  return `${names.slice(0, -1).join(', ')} or ${names[names.length - 1]}`;
};

/**
 * Venue and promoter contacts are for that venue's or promoter's KALX
 * promotions reps. Anyone else sees them only after opening a section that
 * asks them to work with the reps instead of contacting the people directly.
 * With no reps yet there's nobody to work with, so the contacts show as is.
 *
 * A site admin can restrict the contacts, so that only the reps and site
 * admins get them at all. Everyone else gets a note naming whom to work with
 * instead (contacts_visibility.py on the backend).
 */
const RepOnlyContacts = ({ noun, reps, children, restricted, hidden }: RepOnlyContactsProps) => {
  const { user } = useAuth();
  const isRep = !!user?.email && reps.some((r) => r.email === user.email);

  if (hidden) {
    return (
      <p className="field-warning" role="note">
        Only this {noun}&apos;s KALX promotions reps and site admins can see its contacts.{' '}
        {reps.length > 0 ? (
          <>
            Work with the {noun}&apos;s promotions rep{reps.length > 1 ? 's' : ''},{' '}
            <strong>{repNames(reps)}</strong>, or a site admin.
          </>
        ) : (
          <>Work with a site admin.</>
        )}
      </p>
    );
  }

  const restrictedNote = restricted && (
    <p className="field-hint" role="note">
      Restricted: only this {noun}&apos;s promotions reps and site admins can see these contacts.
    </p>
  );
  if (isRep || reps.length === 0) {
    return (
      <>
        {restrictedNote}
        {children}
      </>
    );
  }

  return (
    <details className="rep-only-contacts">
      <summary style={{ cursor: 'pointer', fontWeight: 500 }}>
        Show {noun} contacts
      </summary>
      <p className="field-warning" role="note">
        You aren't a KALX promotions rep for this {noun}. Please don't contact these people
        yourself. Work with the {noun}'s promotions rep{reps.length > 1 ? 's' : ''},{' '}
        <strong>{repNames(reps)}</strong>, so the {noun} keeps hearing from the same person at
        KALX.
      </p>
      {restrictedNote}
      {children}
    </details>
  );
};

export default RepOnlyContacts;

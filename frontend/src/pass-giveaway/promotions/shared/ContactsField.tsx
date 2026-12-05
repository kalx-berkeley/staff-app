import { useAuth } from '../../../common/contexts/authHooks';
import RepOnlyContacts from './RepOnlyContacts';
import { emptyContact, contactHasText } from './formValues';
import type { ContactInput, ContactsRep } from './formValues';

const FIELDS: { field: keyof ContactInput; type: string; placeholder: string }[] = [
  { field: 'name', type: 'text', placeholder: 'Name' },
  { field: 'title', type: 'text', placeholder: 'Title' },
  { field: 'email', type: 'email', placeholder: 'Email' },
  { field: 'phone', type: 'tel', placeholder: 'Phone' },
];

interface ContactsFieldProps {
  /** "venue" or "promoter" */
  noun: 'venue' | 'promoter';
  title: string;
  hint: string;
  /** The saved KALX promotions reps of the venue or promoter. */
  reps: ContactsRep[];
  contacts: ContactInput[];
  onChange: (contacts: ContactInput[]) => void;
  /** Whether the contacts are restricted (the checkbox's value). */
  restricted: boolean;
  onRestrictedChange: (restricted: boolean) => void;
  /** The contacts are restricted and the backend left them out for this user. */
  hidden: boolean;
  disabled: boolean;
}

/**
 * The contact people on the venue and promoter forms, with the site admins'
 * setting that restricts them to the reps and site admins.
 */
const ContactsField = ({
  noun,
  title,
  hint,
  reps,
  contacts,
  onChange,
  restricted,
  onRestrictedChange,
  hidden,
  disabled,
}: ContactsFieldProps) => {
  const { user } = useAuth();
  // The impersonated user's, so staging shows exactly what they'd see
  const canRestrict = !!user?.sees_as_site_admin;
  const handleChange = (idx: number, field: keyof ContactInput, value: string) => {
    onChange(contacts.map((c, i) => (i === idx ? { ...c, [field]: value || null } : c)));
  };

  const handleRemove = (idx: number) => {
    const remaining = contacts.filter((_, i) => i !== idx);
    onChange(remaining.length > 0 ? remaining : [emptyContact()]);
  };

  return (
    <div className="form-section">
      <h4>{title}</h4>
      <p className="field-hint">{hint}</p>
      <div className="form-group form-group-checkbox">
        <label>
          <input
            type="checkbox"
            checked={restricted}
            onChange={(e) => onRestrictedChange(e.target.checked)}
            disabled={disabled || !canRestrict}
          />
          {' '}Only this {noun}&apos;s promotions reps and site admins can see these contacts
        </label>
        {!canRestrict && (
          <p className="field-hint">
            Contact the General Manager to restrict or unrestrict these contacts.
          </p>
        )}
      </div>
      <RepOnlyContacts noun={noun} reps={reps} restricted={restricted} hidden={hidden}>
        {contacts.map((contact, idx) => (
          <div key={idx} className="contact-row">
            <div className="contact-fields">
              {FIELDS.map(({ field, type, placeholder }) => (
                <input
                  key={field}
                  type={type}
                  placeholder={placeholder}
                  value={contact[field] ?? ''}
                  onChange={(e) => handleChange(idx, field, e.target.value)}
                  disabled={disabled}
                />
              ))}
            </div>
            {(contacts.length > 1 || contactHasText(contact)) && (
              <button
                type="button"
                onClick={() => handleRemove(idx)}
                className="btn-secondary btn-small"
                disabled={disabled}
              >
                Remove
              </button>
            )}
          </div>
        ))}
        {contactHasText(contacts[0]) && (
          <button
            type="button"
            onClick={() => onChange([...contacts, emptyContact()])}
            className="btn-secondary btn-small"
            disabled={disabled}
          >
            + Add Another Contact
          </button>
        )}
      </RepOnlyContacts>
    </div>
  );
};

export default ContactsField;

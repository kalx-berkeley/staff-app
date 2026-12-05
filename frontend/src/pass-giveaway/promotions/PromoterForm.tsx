import { useState, useEffect } from 'react';
import { promotersAPI } from '../api';
import { Tooltip, DescriptionCheckFeedback, useDescriptionCheck } from '../components';
import type { PromoterResponse, PromoterCreate } from '../types';
import type { APIError, ValidationError } from '../../common/types';
import EntityFormPage from './shared/EntityFormPage';
import GuestListRequirementsFields from './shared/GuestListRequirementsFields';
import BandTagReminderField from './shared/BandTagReminderField';
import PromotionsRepsField from './shared/PromotionsRepsField';
import ContactsField from './shared/ContactsField';
import {
  DEFAULT_GUEST_LIST_REQUIREMENTS,
  NEW_CONTACT_ROWS,
  contactRowsFrom,
  contactsToSave,
  guestListRequirementsFrom,
  repsLockedNote,
} from './shared/formValues';

// The range the backend allows (schemas/promoter.py DefaultStaffPassAdjustment)
const MIN_DEFAULT_STAFF_PASS_ADJUSTMENT = -5;
const MAX_DEFAULT_STAFF_PASS_ADJUSTMENT = 10;

// The promoter's lottery default: blank uses the venue's
type LotteryDefault = '' | 'on' | 'off';

const numberText = (value: number | null | undefined) => (value != null ? String(value) : '');
const numberOrNull = (text: string) => (text.trim() ? Number(text) : null);
const isWholeNumberIn = (text: string, min: number, max = Infinity) => {
  const n = Number(text.trim());
  return Number.isInteger(n) && n >= min && n <= max;
};

interface PromoterFormProps {
  promoter: PromoterResponse | null;
  onClose: () => void;
  onSuccess: () => void;
  onDelete?: () => void;
}

const PromoterForm = ({ promoter, onClose, onSuccess, onDelete }: PromoterFormProps) => {
  const [name, setName] = useState('');
  const [showSourcingInstructions, setShowSourcingInstructions] = useState('');
  const [passCallInstructions, setPassCallInstructions] = useState('');
  const [guestList, setGuestList] = useState(DEFAULT_GUEST_LIST_REQUIREMENTS);
  const [expectsBandTags, setExpectsBandTags] = useState(true);
  const [ownerEmails, setOwnerEmails] = useState<string[]>([]);
  const [contacts, setContacts] = useState(NEW_CONTACT_ROWS);
  const [contactsRestricted, setContactsRestricted] = useState(false);
  const [winFrequencyDays, setWinFrequencyDays] = useState('');
  const [defaultNumPassPairs, setDefaultNumPassPairs] = useState('');
  // null uses the venue's adjustment
  const [defaultStaffPassAdjustment, setDefaultStaffPassAdjustment] = useState<number | null>(null);
  const [defaultOnAirDescription, setDefaultOnAirDescription] = useState('');
  const [defaultCallerSpecialInstructions, setDefaultCallerSpecialInstructions] = useState('');
  const [defaultStaffInstructions, setDefaultStaffInstructions] = useState('');
  const [defaultLottery, setDefaultLottery] = useState<LotteryDefault>('');
  const [defaultLotteryWindowHours, setDefaultLotteryWindowHours] = useState('24');
  const [defaultDjPreassignProhibitionDays, setDefaultDjPreassignProhibitionDays] = useState('');
  const [defaultCloseHoursBeforeShow, setDefaultCloseHoursBeforeShow] = useState('');
  const descriptionCheck = useDescriptionCheck();
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  useEffect(() => {
    if (promoter) {
      setName(promoter.name);
      setShowSourcingInstructions(promoter.show_sourcing_instructions || '');
      setPassCallInstructions(promoter.pass_call_instructions || '');
      setGuestList(guestListRequirementsFrom(promoter));
      setExpectsBandTags(promoter.expects_band_tags ?? true);
      setOwnerEmails(promoter.owner_emails || []);
      setContacts(contactRowsFrom(promoter.contacts));
      setContactsRestricted(promoter.contacts_restricted ?? false);
      setWinFrequencyDays(numberText(promoter.win_frequency_days));
      setDefaultNumPassPairs(numberText(promoter.default_num_pass_pairs));
      setDefaultStaffPassAdjustment(promoter.default_staff_pass_adjustment ?? null);
      setDefaultOnAirDescription(promoter.default_on_air_description || '');
      setDefaultCallerSpecialInstructions(promoter.default_caller_special_instructions || '');
      setDefaultStaffInstructions(promoter.default_staff_instructions || '');
      setDefaultLottery(
        promoter.default_lottery_enabled == null ? '' : promoter.default_lottery_enabled ? 'on' : 'off'
      );
      setDefaultLotteryWindowHours(String(promoter.default_lottery_window_hours ?? 24));
      setDefaultDjPreassignProhibitionDays(numberText(promoter.default_dj_preassign_prohibition_days));
      setDefaultCloseHoursBeforeShow(numberText(promoter.default_close_hours_before_show));
    }
  }, [promoter]);

  const defaultPairs =
    defaultNumPassPairs.trim() && isWholeNumberIn(defaultNumPassPairs, 1, 5)
      ? Number(defaultNumPassPairs)
      : null;
  const defaultStaffPassAdjustmentHint = (() => {
    if (defaultStaffPassAdjustment === null) {
      return "No default: new shows with this promoter start with the venue's adjustment.";
    }
    if (defaultStaffPassAdjustment === 0) {
      return "No adjustment: new shows with this promoter get the standard one staff pass per pass pair, whatever the venue's adjustment.";
    }
    const n = Math.abs(defaultStaffPassAdjustment);
    const moreOrFewer = defaultStaffPassAdjustment > 0 ? 'more' : 'fewer';
    const base = `New shows with this promoter get ${n} staff pass${n === 1 ? '' : 'es'} ${moreOrFewer} than one per pass pair`;
    if (defaultPairs == null) return `${base}, but never fewer than 0.`;
    const total = Math.max(defaultPairs + defaultStaffPassAdjustment, 0);
    return `${base}: with the default ${defaultPairs} pass pair${defaultPairs === 1 ? '' : 's'}, that's ${total} staff pass${total === 1 ? '' : 'es'}.`;
  })();
  const changeDefaultStaffPassAdjustment = (step: number) =>
    setDefaultStaffPassAdjustment((current) => (current ?? 0) + step);

  const validateForm = (): boolean => {
    const newErrors: Record<string, string> = {};
    if (!name.trim()) newErrors.name = 'Promoter name is required';
    if (winFrequencyDays.trim() && !isWholeNumberIn(winFrequencyDays, 1)) {
      newErrors.win_frequency_days = 'Must be a positive number';
    }
    if (defaultNumPassPairs.trim() && !isWholeNumberIn(defaultNumPassPairs, 1, 5)) {
      newErrors.default_num_pass_pairs = 'Must be between 1 and 5';
    }
    if (defaultLottery === 'on' && !isWholeNumberIn(defaultLotteryWindowHours, 1, 168)) {
      newErrors.default_lottery_window_hours = 'Must be between 1 and 168 hours';
    }
    if (defaultDjPreassignProhibitionDays.trim() && !isWholeNumberIn(defaultDjPreassignProhibitionDays, 1)) {
      newErrors.default_dj_preassign_prohibition_days = 'Must be a positive number';
    }
    if (defaultCloseHoursBeforeShow.trim() && !isWholeNumberIn(defaultCloseHoursBeforeShow, 1)) {
      newErrors.default_close_hours_before_show = 'Must be a positive number';
    }
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setApiError(null);
    if (!validateForm()) return;
    setSubmitting(true);

    try {
      const data: PromoterCreate = {
        name: name.trim(),
        show_sourcing_instructions: showSourcingInstructions.trim() || null,
        pass_call_instructions: passCallInstructions.trim() || null,
        ...guestList,
        expects_band_tags: expectsBandTags,
        win_frequency_days: numberOrNull(winFrequencyDays),
        default_num_pass_pairs: numberOrNull(defaultNumPassPairs),
        default_staff_pass_adjustment: defaultStaffPassAdjustment,
        default_on_air_description: defaultOnAirDescription.trim() || null,
        default_caller_special_instructions: defaultCallerSpecialInstructions.trim() || null,
        default_staff_instructions: defaultStaffInstructions.trim() || null,
        default_lottery_enabled: defaultLottery === '' ? null : defaultLottery === 'on',
        default_lottery_window_hours:
          defaultLottery === 'on' ? Number(defaultLotteryWindowHours) : null,
        default_dj_preassign_prohibition_days: numberOrNull(defaultDjPreassignProhibitionDays),
        default_close_hours_before_show: numberOrNull(defaultCloseHoursBeforeShow),
        owner_emails: ownerEmails,
        contacts_restricted: contactsRestricted,
        // Hidden contacts came back empty; leave the saved ones alone
        ...(promoter?.contacts_hidden ? {} : { contacts: contactsToSave(contacts) }),
      };
      if (promoter) {
        await promotersAPI.update(promoter.id, data);
      } else {
        await promotersAPI.create(data);
      }
      onSuccess();
    } catch (err) {
      const error = err as APIError;
      if (typeof error.detail === 'string') {
        setApiError(error.detail);
      } else if (Array.isArray(error.detail)) {
        const fieldErrors: Record<string, string> = {};
        error.detail.forEach((validationError: ValidationError) => {
          const field = validationError.loc[validationError.loc.length - 1];
          fieldErrors[field.toString()] = validationError.msg;
        });
        setErrors(fieldErrors);
      } else {
        setApiError('Failed to save promoter');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <EntityFormPage
      noun="Promoter"
      savedName={promoter?.name ?? null}
      apiError={apiError}
      submitting={submitting}
      onSubmit={handleSubmit}
      onCancel={onClose}
      onDelete={
        promoter
          ? async () => {
              await promotersAPI.delete(promoter.id);
              onDelete?.();
            }
          : undefined
      }
    >
      <div className="form-group">
        <label htmlFor="promoter-name">
          Promoter Name <span className="required">*</span>
        </label>
        <input
          type="text"
          id="promoter-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          className={errors.name ? 'input-error' : ''}
          disabled={submitting}
        />
        {errors.name && <span className="field-error">{errors.name}</span>}
      </div>

      <BandTagReminderField
        id="promoter-expects-band-tags"
        label="This promoter's shows don't typically have taggable bands or artists"
        expectsBandTags={expectsBandTags}
        onChange={setExpectsBandTags}
        disabled={submitting}
      />

      <div className="form-group">
        <div className="label-with-help">
          <label htmlFor="promoter-sourcing-instructions">Promoter Show Sourcing Instructions</label>
          <Tooltip text="How the KALX promotions rep decides which of this promoter's shows KALX will promote. For example, we may be free to pick any shows we like, or the promoter may email the rep a month ahead with the shows they want promoted. Include when to check, where to look and who to ask." />
        </div>
        <textarea
          id="promoter-sourcing-instructions"
          value={showSourcingInstructions}
          onChange={(e) => setShowSourcingInstructions(e.target.value)}
          disabled={submitting}
          rows={3}
          placeholder="e.g. We can pick any shows we want, or the promoter emails us a month ahead with the shows to promote..."
        />
      </div>

      <div className="form-group">
        <div className="label-with-help">
          <label htmlFor="promoter-pass-instructions">Promoter Call-In Instructions</label>
          <Tooltip text="Notes for promotions staff on how to call in the guest list to this promoter. Shown only on this form." />
        </div>
        <textarea
          id="promoter-pass-instructions"
          value={passCallInstructions}
          onChange={(e) => setPassCallInstructions(e.target.value)}
          disabled={submitting}
          rows={3}
          placeholder="How to call in the guest list to this promoter..."
        />
      </div>

      <div className="form-group">
        <div className="label-with-help">
          <label htmlFor="promoter-win-frequency">Win Frequency Limit (days)</label>
          <Tooltip text="Stops the same listener from winning on-air passes to this promoter's shows too often. For a show with this promoter, this limit replaces the venue's: when a DJ records a winner, the caller's phone number is checked against earlier on-air winners at the show's venue and any venues sharing its limit, and if their last win was for a show fewer than this many days from this show's date, the DJ sees a warning. The DJ can still override the warning, and each override is recorded in the audit log. The days count between show dates. Staff passes don't count. Leave blank to use the venue's limit." />
        </div>
        <input
          type="number"
          id="promoter-win-frequency"
          value={winFrequencyDays}
          onChange={(e) => setWinFrequencyDays(e.target.value)}
          className={errors.win_frequency_days ? 'input-error' : ''}
          disabled={submitting}
          min="1"
          placeholder="e.g. 30 (leave blank to use the venue's limit)"
        />
        {errors.win_frequency_days && (
          <span className="field-error">{errors.win_frequency_days}</span>
        )}
        <span className="field-hint">
          Minimum days between wins for the same phone number at the show&apos;s venue, for shows
          with this promoter. Replaces the venue&apos;s limit.
        </span>
      </div>

      <fieldset className="form-fieldset show-defaults-fieldset">
        <legend>New Show Defaults</legend>
        <p className="field-hint">
          These fill in the show form when someone creates a new show with this promoter, at any
          venue. Each one you fill in replaces the venue&apos;s default; leave it blank to use the
          venue&apos;s. They can still be changed on each show. Changing them here doesn&apos;t
          change shows that already exist.
        </p>

        <div className="form-group">
          <div className="label-with-help">
            <label htmlFor="promoter-default-num-pass-pairs">Default On-Air Pass Pairs</label>
            <Tooltip text="How many on-air pass pairs a new show with this promoter starts with, in place of the venue's default. Each pair admits 2 people. A new show also gets one individual staff pass for each on-air pass pair, so this sets the number of staff passes too. Each staff pass admits 1 person." />
          </div>
          <input
            type="number"
            id="promoter-default-num-pass-pairs"
            value={defaultNumPassPairs}
            onChange={(e) => setDefaultNumPassPairs(e.target.value)}
            className={errors.default_num_pass_pairs ? 'input-error' : ''}
            disabled={submitting}
            min="1"
            max="5"
            placeholder="e.g. 2 (leave blank to use the venue's)"
          />
          {errors.default_num_pass_pairs && (
            <span className="field-error">{errors.default_num_pass_pairs}</span>
          )}
          <span className="field-hint">
            Default number of on-air pass pairs pre-filled when creating a new show with this
            promoter (1–5).
          </span>
        </div>

        <div className="form-group">
          <div className="label-with-help">
            <label id="promoter-default-staff-pass-adjustment-label">Default Staff Pass Adjustment</label>
            <Tooltip text="Every show gets the standard one staff pass per on-air pass pair. Only change this when the promoter always gives us more or fewer staff passes than that. New shows with this promoter start with this Staff Pass Adjustment in place of the venue's, and it can still be changed on each show." />
          </div>
          <div
            role="group"
            aria-labelledby="promoter-default-staff-pass-adjustment-label"
            style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}
          >
            <button
              type="button"
              className="btn-small btn-secondary"
              aria-label="One fewer default staff pass"
              onClick={() => changeDefaultStaffPassAdjustment(-1)}
              disabled={
                submitting ||
                (defaultStaffPassAdjustment ?? 0) <= MIN_DEFAULT_STAFF_PASS_ADJUSTMENT
              }
            >
              −
            </button>
            <output
              style={{
                minWidth: '2rem',
                textAlign: 'center',
                fontWeight: defaultStaffPassAdjustment ? 'bold' : undefined,
              }}
            >
              {defaultStaffPassAdjustment === null
                ? "Venue's"
                : defaultStaffPassAdjustment > 0
                  ? `+${defaultStaffPassAdjustment}`
                  : defaultStaffPassAdjustment < 0
                    ? `−${-defaultStaffPassAdjustment}`
                    : '0'}
            </output>
            <button
              type="button"
              className="btn-small btn-secondary"
              aria-label="One more default staff pass"
              onClick={() => changeDefaultStaffPassAdjustment(1)}
              disabled={
                submitting ||
                (defaultStaffPassAdjustment ?? 0) >= MAX_DEFAULT_STAFF_PASS_ADJUSTMENT
              }
            >
              +
            </button>
            {defaultStaffPassAdjustment !== null && (
              <button
                type="button"
                className="btn-small btn-secondary"
                onClick={() => setDefaultStaffPassAdjustment(null)}
                disabled={submitting}
              >
                Use the venue&apos;s
              </button>
            )}
          </div>
          <span className="field-hint" style={{ display: 'block', marginTop: '0.25rem' }}>
            {defaultStaffPassAdjustmentHint}
          </span>
        </div>

        <div className="form-group">
          <div className="label-with-help">
            <label htmlFor="promoter-default-on-air-description">Default On-Air Description</label>
            <Tooltip text="Pre-filled as the On-Air Description when creating a new show with this promoter, in place of the venue's default. Shown to DJs on the show detail page while they are on-air. Describe the show in a factual, value-neutral way. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
          </div>
          <textarea
            id="promoter-default-on-air-description"
            value={defaultOnAirDescription}
            onChange={(e) => setDefaultOnAirDescription(e.target.value)}
            onBlur={() => descriptionCheck.check(defaultOnAirDescription)}
            disabled={submitting}
            rows={3}
            placeholder="Optional on-air description of the show (leave blank to use the venue's)..."
          />
          <DescriptionCheckFeedback check={descriptionCheck} savedItem="promoter" />
        </div>

        <div className="form-group">
          <div className="label-with-help">
            <label htmlFor="promoter-default-caller-instructions">Default Caller Special Instructions</label>
            <Tooltip text="Pre-filled as the Caller Special Instructions when creating a new show with this promoter, in place of the venue's default. Shown to DJs on the give away page when recording a winner — e.g. age requirements, ID at door, or parking info. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
          </div>
          <textarea
            id="promoter-default-caller-instructions"
            value={defaultCallerSpecialInstructions}
            onChange={(e) => setDefaultCallerSpecialInstructions(e.target.value)}
            disabled={submitting}
            rows={3}
            placeholder="Optional instructions for DJs when recording the winner (leave blank to use the venue's)..."
          />
        </div>

        <div className="form-group">
          <div className="label-with-help">
            <label htmlFor="promoter-default-staff-instructions">Default Staff Instructions</label>
            <Tooltip text="Pre-filled as the Staff Instructions when creating a new show with this promoter, in place of the venue's default. Shown only to staff on the staff show page, never to DJs in the DJ view — e.g. where to pick up passes or who to ask for at the door. Supports Markdown formatting: headers, paragraphs, lists, blockquotes, bold/italic, and inline or block code. Links and images are not supported." />
          </div>
          <textarea
            id="promoter-default-staff-instructions"
            value={defaultStaffInstructions}
            onChange={(e) => setDefaultStaffInstructions(e.target.value)}
            disabled={submitting}
            rows={3}
            maxLength={2000}
            placeholder="Optional instructions only staff will see (leave blank to use the venue's)..."
          />
        </div>

        <div className="form-section">
          <h4>Lottery</h4>
          <p className="field-hint">
            When on, new shows with this promoter will use a lottery window during which staff and
            DJ entries are held and randomly drawn instead of first-come first-served.
          </p>
          <div className="form-group">
            <label htmlFor="promoter-default-lottery">Lottery for new shows</label>
            <select
              id="promoter-default-lottery"
              value={defaultLottery}
              onChange={(e) => setDefaultLottery(e.target.value as LotteryDefault)}
              disabled={submitting}
            >
              <option value="">Use the venue&apos;s setting</option>
              <option value="on">On</option>
              <option value="off">Off</option>
            </select>
          </div>
          {defaultLottery === 'on' && (
            <div className="form-group">
              <label htmlFor="promoter-default-lottery-window-hours">Default lottery window (hours)</label>
              <input
                id="promoter-default-lottery-window-hours"
                type="number"
                min="1"
                max="168"
                value={defaultLotteryWindowHours}
                onChange={(e) => setDefaultLotteryWindowHours(e.target.value)}
                className={errors.default_lottery_window_hours ? 'input-error' : ''}
                disabled={submitting}
                style={{ width: '6rem' }}
              />
              {errors.default_lottery_window_hours && (
                <span className="field-error">{errors.default_lottery_window_hours}</span>
              )}
              <span className="field-hint">
                How many hours after publication the lottery window stays open (default: 24).
              </span>
            </div>
          )}
        </div>

        <div className="form-section">
          <h4>DJ Self-Assignment Restriction</h4>
          <p className="field-hint">
            Prevents DJs from reserving passes for shifts that are too close to the planned close
            date — ensuring there is enough time for another DJ to succeed if they fail.
          </p>
          <div className="form-group">
            <label htmlFor="promoter-dj-preassign-prohibition-days">
              Default prohibition window (days before close date)
            </label>
            <input
              type="number"
              id="promoter-dj-preassign-prohibition-days"
              value={defaultDjPreassignProhibitionDays}
              onChange={(e) => setDefaultDjPreassignProhibitionDays(e.target.value)}
              className={errors.default_dj_preassign_prohibition_days ? 'input-error' : ''}
              disabled={submitting}
              min="1"
              placeholder="e.g. 2 (leave blank to use the venue's)"
            />
            {errors.default_dj_preassign_prohibition_days && (
              <span className="field-error">{errors.default_dj_preassign_prohibition_days}</span>
            )}
            <span className="field-hint">
              When set, DJs cannot reserve passes for shifts within this many days of the
              show&apos;s planned close date. Leave blank to use the venue&apos;s restriction.
            </span>
          </div>
        </div>

        <div className="form-section">
          <h4>Planned Close</h4>
          <p className="field-hint">
            When set, new shows with this promoter will have their planned close date and time
            automatically pre-filled when the show date and time are entered.
          </p>
          <div className="form-group">
            <label htmlFor="promoter-default-close-hours-before-show">
              Hours before show date/time
            </label>
            <input
              type="number"
              id="promoter-default-close-hours-before-show"
              value={defaultCloseHoursBeforeShow}
              onChange={(e) => setDefaultCloseHoursBeforeShow(e.target.value)}
              className={errors.default_close_hours_before_show ? 'input-error' : ''}
              disabled={submitting}
              min="1"
              placeholder="e.g. 48 (leave blank to use the venue's)"
            />
            {errors.default_close_hours_before_show && (
              <span className="field-error">{errors.default_close_hours_before_show}</span>
            )}
            <span className="field-hint">
              The planned close date/time will be pre-filled this many hours before the show when
              creating a new show. Leave blank to use the venue&apos;s default.
            </span>
          </div>
        </div>
      </fieldset>

      <GuestListRequirementsFields
        idPrefix="promoter"
        intro={
          <>
            These settings control what information appears in the guest list when a show with this
            promoter closes. They're all optional. Leave every box unchecked if the promoter doesn't
            need any of them.
          </>
        }
        value={guestList}
        onChange={setGuestList}
        disabled={submitting}
      />

      <PromotionsRepsField
        hint="Promotions staff members who own the relationship with this promoter and receive pass winner notifications for their shows. Type a name or email address."
        ownerEmails={ownerEmails}
        onChange={setOwnerEmails}
        disabled={submitting}
        lockedNote={repsLockedNote('promoter', promoter)}
      />

      <ContactsField
        noun="promoter"
        title="Contacts"
        hint="Contact people at this promoter (for reference)."
        reps={(promoter?.owner_emails ?? []).map((email) => ({ email }))}
        contacts={contacts}
        onChange={setContacts}
        restricted={contactsRestricted}
        onRestrictedChange={setContactsRestricted}
        hidden={!!promoter?.contacts_hidden}
        disabled={submitting}
      />
    </EntityFormPage>
  );
};

export default PromoterForm;

interface BandTagReminderProps {
  /** The show's own promoter's name, when it has one; it decides the reminder. */
  promoterName: string | null;
  venueName: string;
  /** "form" when the event name can be tagged on this page, "detail" when it can't. */
  where: 'form' | 'detail';
  confirmLabel: string;
  onConfirm: () => void;
  disabled?: boolean;
}

/**
 * The reminder shown when someone publishes a show with no bands tagged in its
 * event name. See docs/pass-giveaway/specs/band-tag-reminder/plan.md.
 */
const BandTagReminder = ({
  promoterName,
  venueName,
  where,
  confirmLabel,
  onConfirm,
  disabled,
}: BandTagReminderProps) => (
  <div className="band-tag-reminder" role="alert">
    <p>
      <strong>No bands or artists are tagged in the event name.</strong>{' '}
      {where === 'form' ? (
        <>To tag one, select its name above and choose <em>Tag &ldquo;…&rdquo; as an artist</em>.</>
      ) : (
        <>To tag one, edit the show and select its name in the event name.</>
      )}{' '}
      If the event name doesn&apos;t contain any band or artist names, you can publish anyway.
    </p>
    <p>
      If {promoterName ?? venueName} never has taggable bands or artists, a promotions rep can turn
      off this reminder on the {promoterName ? 'promoter' : 'venue'}&apos;s edit page.
    </p>
    <button type="button" className="btn-primary btn-small" onClick={onConfirm} disabled={disabled}>
      {confirmLabel}
    </button>
  </div>
);

export default BandTagReminder;

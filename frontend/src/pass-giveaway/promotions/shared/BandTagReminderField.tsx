interface BandTagReminderFieldProps {
  id: string;
  /** What doesn't have bands, e.g. "Shows here". */
  label: string;
  /** The saved setting. The checkbox is its inverse: checked turns the reminder off. */
  expectsBandTags: boolean;
  onChange: (expectsBandTags: boolean) => void;
  disabled: boolean;
}

/** The venue and promoter setting that turns off the band tag reminder on publish. */
const BandTagReminderField = ({ id, label, expectsBandTags, onChange, disabled }: BandTagReminderFieldProps) => (
  <div className="form-group form-group-checkbox">
    <label htmlFor={id}>
      <input
        type="checkbox"
        id={id}
        checked={!expectsBandTags}
        onChange={(e) => onChange(!e.target.checked)}
        disabled={disabled}
      />
      {' '}{label}
    </label>
    <span className="field-hint">
      Don&apos;t remind people to tag band names in the event name when they publish a show.
    </span>
  </div>
);

export default BandTagReminderField;

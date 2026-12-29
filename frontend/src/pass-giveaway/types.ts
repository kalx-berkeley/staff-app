// TypeScript types matching backend Pydantic schemas for the Radio Pass Giveaway sub-site.

// What happens to a +1 guest, and their staff host, if the guest has no pass.
export type GuestFallback = 'attend_alone' | 'release' | 'wait' | 'wait_then_release';

// Specialty show types. The specialty_shows table holds both kinds of show:
// Specialty Music Shows ('music', with DJ members) and Talk & Info Shows
// ('talk', with staff members).
export type SpecialtyShowCategory = 'music' | 'talk';

export interface SpecialtyShowCreate {
  name: string;
  // Can't change once the show exists; defaults to 'music'
  category?: SpecialtyShowCategory;
  owner_emails?: string[];
  // Spinitron show or playlist links; a show needs at least one
  spinitron_urls: string[];
}

export interface SpecialtyShowUpdate {
  name?: string;
  owner_emails?: string[] | null;
  // Music shows only: the DJs' Spinitron persona IDs
  dj_persona_ids?: number[] | null;
  // Talk shows only
  staff_member_emails?: string[] | null;
  // Replaces the show's Spinitron shows (null = no change)
  spinitron_urls?: string[] | null;
}

/** One of a specialty show's Spinitron shows. */
export interface SpinitronShowInfo {
  id: number;
  title: string | null;
  url: string;
}

/** One DJ of a Specialty Music Show: a persona and its current name. */
export interface SpecialtyShowDJInfo {
  persona_id: number;
  name: string;
}

/**
 * Who a pass pair can be pre-assigned to: a Spinitron persona (of a current
 * staff member), or a Specialty Music Show or Talk & Info Show.
 */
export interface Identity {
  name: string;
  kind: 'persona' | SpecialtyShowCategory;
  persona_id: number | null;
  specialty_show_id: number | null;
  // Personas: the staff member who holds it
  staff_name?: string | null;
}

/** When an identity is on air in the next ~8 weeks (YYYY-MM-DD dates). */
export interface IdentitySchedule {
  dates: string[];
  // Personas only: days it hosts a Talk & Info Show instead, by show name
  talk_show_dates: Record<string, string>;
}

/** One of the signed-in staff member's identities, with its schedule. */
export type MyIdentity = Identity &
  IdentitySchedule & {
    /** False when the schedule wasn't asked for or Spinitron is down: empty dates mean nothing. */
    schedule_known: boolean;
  };

/** A persona or a show: exactly one of the two IDs is set. */
export interface IdentityChoice {
  persona_id?: number | null;
  specialty_show_id?: number | null;
}

export interface SpecialtyShowOwnerInfo {
  email: string;
  name: string | null;
}

export interface SpecialtyShowResponse {
  id: number;
  name: string;
  category: SpecialtyShowCategory;
  deleted: boolean;
  // Retired shows ran and ended: kept, but no longer offered for passes
  retired: boolean;
  spinitron_shows: SpinitronShowInfo[];
  owner_emails: string[];
  owner_details: SpecialtyShowOwnerInfo[];
  // Music shows' DJs (personas), with their current names
  djs: SpecialtyShowDJInfo[];
  // Talk shows' staff members
  staff_member_emails: string[];
  staff_member_details: SpecialtyShowOwnerInfo[];
}

export interface MySpecialtyShowResponse extends SpecialtyShowResponse {
  is_owner: boolean;
  // A DJ member of a music show
  is_dj: boolean;
  // A staff member of a talk show
  is_staff_member: boolean;
}

// Promoter types
export interface PromoterContactCreate {
  name?: string | null;
  title?: string | null;
  email?: string | null;
  phone?: string | null;
}

export interface PromoterContactResponse extends PromoterContactCreate {
  id: number;
}

// Which winners' email addresses the guest list needs. Staff claimants'
// addresses are already known; "all" also has DJs collect one from every
// on-air winner.
export type EmailAddressRequirement = 'none' | 'staff_passes' | 'all';

// The guest list settings of the show's promoter or, when it has none, its venue
export interface GuestListRequirements {
  requires_phone_number: boolean;
  email_address_requirement: EmailAddressRequirement;
  // DJs must collect an email address from on-air winners
  requires_email_address: boolean;
  staff_guest_requires_name: boolean;
}

// A promoter's win frequency limit and new show defaults. Each, when set,
// replaces the venue's for shows with the promoter; null uses the venue's.
// The defaults only pre-fill the show form for a new show.
export interface PromoterDefaults {
  win_frequency_days: number | null;
  default_num_pass_pairs: number | null;
  default_staff_pass_adjustment: number | null;
  default_on_air_description: string | null;
  default_caller_special_instructions: string | null;
  default_staff_instructions: string | null;
  // true or false replaces the venue's lottery default
  default_lottery_enabled: boolean | null;
  // Only used when default_lottery_enabled is true
  default_lottery_window_hours: number | null;
  default_dj_preassign_prohibition_days: number | null;
  default_close_hours_before_show: number | null;
}

export interface PromoterCreate extends Partial<PromoterDefaults> {
  name: string;
  show_sourcing_instructions?: string | null;
  pass_call_instructions?: string | null;
  requires_phone_number?: boolean;
  email_address_requirement?: EmailAddressRequirement;
  staff_guest_requires_name?: boolean;
  hold_close_notifications?: boolean;
  track_pass_call_in?: boolean;
  expects_band_tags?: boolean;
  owner_emails?: string[];
  // Site admins only
  contacts_restricted?: boolean;
  contacts?: PromoterContactCreate[];
}

export interface PromoterUpdate extends Partial<PromoterDefaults> {
  name?: string;
  show_sourcing_instructions?: string | null;
  pass_call_instructions?: string | null;
  requires_phone_number?: boolean;
  email_address_requirement?: EmailAddressRequirement;
  staff_guest_requires_name?: boolean;
  hold_close_notifications?: boolean;
  track_pass_call_in?: boolean;
  expects_band_tags?: boolean;
  owner_emails?: string[];
  // Site admins only
  contacts_restricted?: boolean;
  contacts?: PromoterContactCreate[];
}

export interface PromoterResponse extends PromoterDefaults {
  id: number;
  name: string;
  show_sourcing_instructions: string | null;
  pass_call_instructions: string | null;
  requires_phone_number: boolean;
  email_address_requirement: EmailAddressRequirement;
  // Derived: DJs must collect an email address from on-air winners
  requires_email_address: boolean;
  staff_guest_requires_name: boolean;
  hold_close_notifications: boolean;
  track_pass_call_in: boolean;
  expects_band_tags: boolean;
  deleted: boolean;
  owner_emails: string[];
  // Only site admins and the owners (reps) can see restricted contacts. For
  // everyone else the backend empties contacts and sets contacts_hidden.
  contacts_restricted: boolean;
  contacts_hidden: boolean;
  contacts: PromoterContactResponse[];
}

// Venue types
export interface VenueContactCreate {
  name?: string | null;
  title?: string | null;
  email?: string | null;
  phone?: string | null;
}

/** A KALX promotions rep who owns a venue. */
export interface VenueOwnerInfo {
  email: string;
  name: string | null;
  phone: string | null;
}

export interface VenueContactResponse extends VenueContactCreate {
  id: number;
}

export interface VenueRef {
  id: number;
  name: string;
}

export interface VenueCreate {
  name: string;
  address: string;
  show_sourcing_instructions?: string | null;
  pass_call_instructions?: string | null;
  win_frequency_days?: number | null;
  /** The venue whose win frequency limit this one shares (venues owned by the same company). Not a room inside a venue; nothing else is inherited. */
  parent_venue_id?: number | null;
  venue_type?: VenueType;
  default_wheelchair_accessible?: WheelchairAccessible | null;
  default_age_restriction?: AgeRestriction | null;
  default_movie_rating?: MovieRating | null;
  default_num_pass_pairs?: number | null;
  /** Staff passes above (or, negative, below) one per pass pair that new shows start with. */
  default_staff_pass_adjustment?: number;
  requires_phone_number?: boolean;
  email_address_requirement?: EmailAddressRequirement;
  staff_guest_requires_name?: boolean;
  hold_close_notifications?: boolean;
  track_pass_call_in?: boolean;
  expects_band_tags?: boolean;
  default_lottery_enabled?: boolean;
  default_lottery_window_hours?: number;
  default_dj_preassign_prohibition_days?: number | null;
  default_close_hours_before_show?: number | null;
  /** Rare: days from the on-air show to the staff show. Null for almost every venue. */
  staff_pass_day_offset?: number | null;
  default_on_air_description?: string | null;
  default_caller_special_instructions?: string | null;
  default_staff_instructions?: string | null;
  promoter_id?: number | null;
  shows_have_external_promoter?: boolean;
  show_name_with_logo?: boolean;
  owner_emails?: string[];
  // Site admins only
  contacts_restricted?: boolean;
  contacts?: VenueContactCreate[];
}

export interface VenueUpdate {
  name?: string;
  address?: string;
  show_sourcing_instructions?: string | null;
  pass_call_instructions?: string | null;
  win_frequency_days?: number | null;
  /** The venue whose win frequency limit this one shares (venues owned by the same company). Not a room inside a venue; nothing else is inherited. */
  parent_venue_id?: number | null;
  venue_type?: VenueType;
  default_wheelchair_accessible?: WheelchairAccessible | null;
  default_age_restriction?: AgeRestriction | null;
  default_movie_rating?: MovieRating | null;
  default_num_pass_pairs?: number | null;
  /** Staff passes above (or, negative, below) one per pass pair that new shows start with. */
  default_staff_pass_adjustment?: number;
  requires_phone_number?: boolean;
  email_address_requirement?: EmailAddressRequirement;
  staff_guest_requires_name?: boolean;
  hold_close_notifications?: boolean;
  track_pass_call_in?: boolean;
  expects_band_tags?: boolean;
  default_lottery_enabled?: boolean;
  default_lottery_window_hours?: number;
  default_dj_preassign_prohibition_days?: number | null;
  default_close_hours_before_show?: number | null;
  /** Rare: days from the on-air show to the staff show. Null for almost every venue. */
  staff_pass_day_offset?: number | null;
  default_on_air_description?: string | null;
  default_caller_special_instructions?: string | null;
  default_staff_instructions?: string | null;
  promoter_id?: number | null;
  shows_have_external_promoter?: boolean;
  show_name_with_logo?: boolean;
  owner_emails?: string[];
  // Site admins only
  contacts_restricted?: boolean;
  contacts?: VenueContactCreate[];
}

export interface VenueResponse {
  id: number;
  name: string;
  address: string;
  show_sourcing_instructions: string | null;
  pass_call_instructions: string | null;
  win_frequency_days: number | null;
  // The venue whose win frequency limit this venue shares, if any
  /** The venue whose win frequency limit this one shares (venues owned by the same company). Not a room inside a venue; nothing else is inherited. */
  parent_venue_id?: number | null;
  parent_venue_name?: string | null;
  // The venues that share this venue's limit
  children?: VenueRef[];
  // The limit that applies to this venue's shows: the parent's, or its own.
  // In a show's venue, win_frequency_days is this limit too.
  effective_win_frequency_days?: number | null;
  // The other venues that limit applies to, when there is one
  win_frequency_shared_with?: string[];
  venue_type: VenueType;
  default_wheelchair_accessible: WheelchairAccessible | null;
  default_age_restriction: AgeRestriction | null;
  default_movie_rating: MovieRating | null;
  default_num_pass_pairs: number | null;
  /** Staff passes above (or, negative, below) one per pass pair that new shows start with. */
  default_staff_pass_adjustment?: number;
  requires_phone_number: boolean;
  email_address_requirement: EmailAddressRequirement;
  // Derived: DJs must collect an email address from on-air winners
  requires_email_address: boolean;
  staff_guest_requires_name: boolean;
  hold_close_notifications: boolean;
  track_pass_call_in: boolean;
  expects_band_tags: boolean;
  default_lottery_enabled: boolean;
  default_lottery_window_hours: number;
  default_dj_preassign_prohibition_days: number | null;
  default_close_hours_before_show: number | null;
  /**
   * Rare: the venue gives staff passes for a show this many days after
   * (negative: before) the on-air pass pairs' show, so new shows are created
   * as two shows. Null for almost every venue.
   */
  staff_pass_day_offset?: number | null;
  default_on_air_description: string | null;
  default_caller_special_instructions: string | null;
  default_staff_instructions: string | null;
  has_logo: boolean;
  show_name_with_logo: boolean;
  deleted: boolean;
  promoter_id?: number | null;
  promoter?: PromoterResponse | null;
  shows_have_external_promoter: boolean;
  owner_emails: string[];
  // The venue's KALX promotions reps
  owner_details: VenueOwnerInfo[];
  // Only site admins and the owners (reps) can see restricted contacts. For
  // everyone else the backend empties contacts and sets contacts_hidden.
  contacts_restricted: boolean;
  contacts_hidden: boolean;
  contacts: VenueContactResponse[];
}

// MusicBrainz types
export interface MusicBrainzArtist {
  id: string;
  name: string;
  type?: string | null;
  country?: string | null;
  disambiguation?: string | null;
  score?: number;
  tags?: string[];
}

/** A MusicBrainz artist URL relation type shown in the band popup. */
export type ArtistLinkType =
  | 'official homepage'
  | 'bandcamp'
  | 'discogs'
  | 'lyrics'
  | 'free streaming'
  | 'soundcloud';

export interface ArtistLink {
  type: ArtistLinkType;
  url: string;
}

/** What the band popup shows about a MusicBrainz artist. */
export interface ArtistInfo {
  extract: string | null;
  wikipedia_url: string | null;
  links: ArtistLink[];
}

export interface ShowBandCreate {
  musicbrainz_id: string | null;
  band_name: string;
  start_pos: number;
  end_pos: number;
  artist_type?: string | null;
  artist_country?: string | null;
  artist_disambiguation?: string | null;
  artist_tags?: string[] | null;
}

export interface ShowBand extends ShowBandCreate {
  id: number;
  show_id: number;
}

// Feature bin (KALX music library new arrivals) types
export type FeatureBinDot = 'RED' | 'YLW' | 'GRN' | 'G2R';

export interface FeatureBinMatch {
  artist: string;
  album: string;
  added_date: string | null;
  dot: FeatureBinDot | null;
  media_url: string | null;
}

// KALX Live! (weekly in-studio live band performance) types
export interface KalxLiveAppearance {
  band_name: string;
  event_date: string;
}

// Show types
// Shows at a movie theater have a movie rating instead of an age restriction
export type VenueType = 'music' | 'movie_theater';
export type AgeRestriction = 'all_ages' | '18+' | '21+';
// 'NR' is Not Rated
export type MovieRating = 'G' | 'PG' | 'PG-13' | 'R' | 'NC-17' | 'NR';
// 'unknown' when nobody has found out whether the venue is wheelchair accessible
export type WheelchairAccessible = 'yes' | 'no' | 'unknown';
export type ShowStatus = 'draft' | 'published' | 'closed' | 'deleted';

// A winner a promotions rep enters on the show form (see the preassigned-winners spec)
export interface EnteredOnAirWinner {
  recipient_name: string;
  recipient_phone: string;
  recipient_email?: string | null;
  // Who it's credited to, from the picker; neither leaves it unattributed
  persona_id?: number | null;
  specialty_show_id?: number | null;
}

// A staff member a promotions rep gives a staff pass on the show form
export interface EnteredStaffWinner {
  staff_id: number;
  has_guest: boolean;
  guest_name?: string | null;
}

// A Staffer who can get a staff pass, for the show form's picker
export interface StaffPassClaimant {
  id: number;
  name: string | null;
  email: string;
  /** Whether their Airtable Status includes "Student", for students-only tabler passes. */
  is_student?: boolean;
}

export interface ShowCreate {
  event_name: string;
  genre: string[];
  venue_id: number;
  promoter_id?: number | null;
  show_date: string; // ISO date string (end date for multi-day shows)
  show_time?: string | null; // HH:MM format; omit for multi-day shows
  show_start_date?: string | null; // ISO date string; set for multi-day shows
  on_air_description?: string | null;
  caller_special_instructions?: string | null;
  staff_instructions?: string | null;
  age_restriction?: AgeRestriction | null;
  movie_rating?: MovieRating | null;
  wheelchair_accessible: WheelchairAccessible;
  num_pass_pairs: number; // 0-5; 0 only for a show with staff passes
  staff_pass_adjustment?: number; // staff passes above or below one per pair, for 0 to 15 staff passes; defaults to 0
  planned_close_date?: string | null;
  planned_close_time?: string | null;
  auto_close?: boolean;
  co_announce?: boolean;
  /** Staff passes set aside for Publicity at the KALX Co-Announce Table. */
  num_tabler_passes?: number;
  /** Days before the planned close that tabler passes open to all Staffers. */
  tabler_open_days?: number;
  /** Whether only students can hold the tabler passes. */
  students_only_tablers?: boolean;
  lottery_enabled?: boolean;
  lottery_window_hours?: number;
  dj_preassign_prohibition_days?: number | null;
  bands?: ShowBandCreate[];
  on_air_winners?: EnteredOnAirWinner[];
  staff_winners?: EnteredStaffWinner[];
}

/**
 * A new show at a venue that gives staff passes for a different date. It's
 * the show as entered, with all its passes, plus the staff show's date, time
 * and close. The backend creates it as two shows.
 */
export interface ShowSplitCreate extends ShowCreate {
  staff_show_date: string;
  staff_show_time: string;
  staff_planned_close_date: string | null;
  staff_planned_close_time: string | null;
}

export interface SplitShowsResponse {
  on_air_show: ShowResponse;
  staff_show: ShowResponse;
}

export interface ShowUpdate {
  event_name?: string;
  genre?: string[];
  venue_id?: number;
  promoter_id?: number | null;
  show_date?: string;
  show_time?: string | null;
  show_start_date?: string | null;
  on_air_description?: string | null;
  caller_special_instructions?: string | null;
  staff_instructions?: string | null;
  age_restriction?: AgeRestriction | null;
  movie_rating?: MovieRating | null;
  wheelchair_accessible?: WheelchairAccessible;
  num_pass_pairs?: number;
  staff_pass_adjustment?: number;
  planned_close_date?: string | null;
  planned_close_time?: string | null;
  auto_close?: boolean;
  co_announce?: boolean;
  num_tabler_passes?: number;
  tabler_open_days?: number;
  students_only_tablers?: boolean;
  /** Confirms a save that releases claimed tabler passes. */
  confirm_release_tablers?: boolean;
  lottery_enabled?: boolean;
  lottery_window_hours?: number;
  dj_preassign_prohibition_days?: number | null;
  bands?: ShowBandCreate[] | null;
  on_air_winners?: EnteredOnAirWinner[];
  staff_winners?: EnteredStaffWinner[];
}

export interface PromotionsContact {
  email: string;
  name: string;
  phone: string;
}

export interface ShowAttempt {
  id: number;
  dj_name: string;
  attempted_at: string; // ISO datetime string
}

export type DescriptionFindingCategory =
  | 'terminology'
  | 'call_to_action'
  | 'comparative'
  | 'endorsement'
  | 'hype'
  | 'emphasis'
  | 'subjective';

export type DescriptionFindingSeverity = 'high' | 'medium' | 'low';

/** One phrase in an on-air description that may not be value neutral. */
export interface DescriptionFinding {
  category: DescriptionFindingCategory;
  severity: DescriptionFindingSeverity;
  phrase: string;
  start: number;
  end: number;
  message: string;
  suggestion: string;
}

/** Result of analyzing an on-air description for non-value-neutral language. */
export interface DescriptionAnalysis {
  findings: DescriptionFinding[];
  sentiment_compound: number;
  sentiment_positive: number;
  reads_promotional: boolean;
  summary: string;
}

export interface LotteryEntryResponse {
  id: number;
  show_id: number;
  entry_type: string;
  staff_id: number | null;
  staff_name?: string | null;
  dj_name: string | null;
  persona_id?: number | null;
  specialty_show_id?: number | null;
  assignment_date: string | null;
  has_guest: boolean;
  guest_name: string | null;
  guest_fallback: GuestFallback;
  status: string;
  entered_at: string;
}

export interface LotteryStatus {
  is_active: boolean;
  deadline: string | null;
  staff_entry_count: number;
  dj_entry_count: number;
  my_staff_entry: LotteryEntryResponse | null;
  my_dj_entry: LotteryEntryResponse | null;
  all_staff_entries?: LotteryEntryResponse[] | null;
  all_dj_entries?: LotteryEntryResponse[] | null;
}

export interface MyLotteryEntryResponse extends LotteryEntryResponse {
  show_event_name: string | null;
  show_date: string | null; // ISO date string
  show_venue_name: string | null;
  specialty_show_name: string | null;
}

/** One waiting entry in a show's staff-pass alternate queue. */
export interface AlternateEntry {
  id: number;
  show_id: number;
  staff_id: number;
  staff_name: string | null;
  /** Only sent to promotions staff. */
  staff_phone: string | null;
  /** Only sent to promotions staff. */
  staff_email: string | null;
  position: number;
  has_guest: boolean;
  guest_name: string | null;
  guest_fallback: GuestFallback;
  source: string;
  priority_at: string;
}

/** A show's alternate queue as seen by the current user. */
/** A staff member's +1 guest waiting on the alternate list. */
export interface WaitingGuest {
  pass_id: number;
  position: number;
  guest_name: string | null;
  host_staff_id: number | null;
  host_name: string | null;
  is_mine: boolean;
}

export interface AlternateQueue {
  queue_open: boolean;
  entries: AlternateEntry[];
  waiting_guests?: WaitingGuest[];
  my_entry_id: number | null;
  /** Who would get the current user's pass if they released it now. */
  next_candidate_staff_id: number | null;
  next_candidate_name: string | null;
  /** The current user was on the list at close and hasn't been told the outcome. */
  my_outcome_pending: boolean;
}

export interface MyAlternateEntry extends AlternateEntry {
  /** The show closed, and the email with the outcome is being held. */
  outcome_pending: boolean;
  show_event_name: string | null;
  show_date: string | null; // ISO date string
  show_venue_name: string | null;
}

export interface AlternateJoinRequest {
  has_guest: boolean;
  guest_name: string | null;
  guest_fallback: GuestFallback;
}

export interface LotteryScheduleItem {
  show_id: number;
  event_name: string;
  venue_name: string;
  lottery_deadline: string;
  staff_entry_count: number;
  dj_entry_count: number;
  show_status: string;
  schedule_status: 'scheduled' | 'past' | 'executed';
}

/** A given-away pass pair and who it's credited to, for re-crediting (Promotions → Admin). */
export interface GiveawayCreditItem {
  pass_id: number;
  show_id: number;
  event_name: string;
  venue_name: string;
  show_date: string;
  recipient_name: string | null;
  given_away_at: string | null;
  /** The persona's or show's current name, or "Unattributed". */
  credited_to: string;
  persona_id: number | null;
  specialty_show_id: number | null;
}

export interface StaffLotteryEntryCreate {
  has_guest?: boolean;
  guest_name?: string | null;
  guest_fallback?: GuestFallback;
}

export interface DJLotteryEntryCreate {
  assignment_date: string;
  specialty_show_id?: number | null;
  // One of your own personas, when not entering for a show
  persona_id?: number | null;
}

export interface AffectedStaffMember {
  name: string;
  phone: string | null;
  email: string | null;
}

export interface PassAdjustmentResult {
  affected_djs: string[];
  affected_staff: AffectedStaffMember[];
}

/** Someone holding a tabler pass for the KALX Co-Announce Table. */
export interface Tabler {
  pass_id: number;
  staff_id: number | null;
  staff_name: string | null;
  claimed_at: string | null;
}

export interface ShowResponse {
  id: number;
  event_name: string;
  genre: string[] | null;
  venue: VenueResponse;
  promoter_id?: number | null;
  show_date: string;
  show_time: string | null;
  show_start_date: string | null;
  on_air_description: string | null;
  caller_special_instructions: string | null;
  // Shown only to staff, never in the DJ view.
  staff_instructions: string | null;
  age_restriction: AgeRestriction | null;
  movie_rating: MovieRating | null;
  wheelchair_accessible: WheelchairAccessible;
  num_pass_pairs: number;
  staff_pass_adjustment: number;
  /** All staff passes, including the tabler passes. */
  num_staff_passes: number;
  /** How many of the staff passes are tabler passes for the KALX Co-Announce Table. */
  num_tabler_passes: number;
  available_tabler_count: number;
  /** Days before the planned close that tabler passes open to all Staffers. */
  tabler_open_days: number;
  /** When tabler passes open to all Staffers, not only Publicity (UTC). */
  tabler_open_to_all_at: string | null;
  /** Whether only students can hold the tabler passes. */
  students_only_tablers: boolean;
  tablers: Tabler[];
  promotions_contacts: PromotionsContact[];
  guest_list_requirements: GuestListRequirements;
  status: ShowStatus;
  passes: PassResponse[];
  attempts: ShowAttempt[];
  available_pair_count: number;
  available_staff_count: number;
  planned_close_date: string | null;
  planned_close_time: string | null;
  /** The planned close time has passed, so passes can't be claimed or given away. */
  planned_close_passed: boolean;
  auto_close: boolean;
  /** The close emails to staff and alternates are held, waiting for the button. */
  close_notifications_pending: boolean;
  close_notifications_sent_at: string | null;
  close_notifications_sent_by: string | null;
  /** The show's promoter (or, with none, venue) tracks pass call-ins. */
  track_pass_call_in: boolean;
  /** The show's promoter (or, with none, venue) wants band tag reminders on publish. */
  expects_band_tags: boolean;
  /** The show's own promoter's name, if it has one. */
  promoter_name: string | null;
  passes_called_in_at: string | null;
  passes_called_in_by: string | null;
  co_announce: boolean;
  lottery_enabled: boolean;
  lottery_window_hours: number;
  dj_preassign_prohibition_days: number | null;
  published_at: string | null;
  pass_adjustment?: PassAdjustmentResult | null;
  bands: ShowBand[];
  is_mine: boolean;
  in_feature_bin: boolean;
  feature_bin_releases: FeatureBinMatch[];
  on_kalx_live: boolean;
  kalx_live_appearances: KalxLiveAppearance[];
}

export interface VenueShowSummary {
  id: number;
  name: string;
  venue_type: VenueType;
}

export interface ShowSummary {
  id: number;
  event_name: string;
  genre: string[] | null;
  venue: VenueShowSummary;
  show_date: string;
  show_time: string | null;
  show_start_date: string | null;
  caller_special_instructions: string | null;
  age_restriction: AgeRestriction | null;
  movie_rating: MovieRating | null;
  wheelchair_accessible: WheelchairAccessible;
  status: ShowStatus;
  num_pass_pairs: number;
  staff_pass_adjustment: number;
  num_staff_passes: number;
  num_tabler_passes: number;
  available_pair_count: number;
  available_staff_count: number;
  guest_hold_staff_count: number;
  /** Available pass pairs not pre-assigned to any DJ, so any DJ can give them away. */
  unassigned_pair_count: number;
  /** Whether a DJ can Clothespin (reserve for today) a pass pair from the DJ view. */
  clothespin_available: boolean;
  planned_close_date: string | null;
  planned_close_time: string | null;
  /** The planned close time has passed: no claims or giveaways, even before the show is closed. */
  planned_close_passed: boolean;
  /** Announced on air: a pass pair was given away, or a DJ clicked Tried. */
  announced: boolean;
  co_announce: boolean;
  published_at: string | null;
  bands: ShowBand[];
  is_mine: boolean;
  in_feature_bin: boolean;
  feature_bin_releases: FeatureBinMatch[];
  on_kalx_live: boolean;
  kalx_live_appearances: KalxLiveAppearance[];
}

// Pass types
/** A tabler pass is a staff pass set aside for the KALX Co-Announce Table. */
export type PassType = 'pair' | 'staff' | 'tabler';
export type PassStatus = 'available' | 'given_away' | 'claimed';

/** A giveaway; the server credits it to whoever is on air. */
export interface GiveawayData {
  recipient_name: string;
  recipient_phone: string;
  recipient_email?: string | null;
  /** The giveaway page visit, for KALX Staff Analytics. */
  visit_id?: string | null;
  /** Caller ID: the number the winner called the studio from, and its line */
  called_from?: string | null;
  called_on_line?: number | null;
  /** Whether Winner Phone was filled in from the recent calls */
  filled_from_caller_id?: boolean;
}

/** Corrected details for an on-air winner (only who is on air may correct their own). */
export interface WinnerUpdateData {
  recipient_name: string;
  recipient_phone: string;
  recipient_email: string | null;
}

/**
 * Whether the signed-in staff member is too young for a 21+ show, going by
 * their birth year: "under_21" (they can't get a pass) or "maybe_under_21"
 * (they're warned). The birth year itself is never sent.
 */
export type AgeCheck = 'under_21' | 'maybe_under_21';

export interface PassResponse {
  id: number;
  show_id: number;
  pass_type: PassType;
  status: PassStatus;

  // For pass pairs given away on-air
  recipient_name: string | null;
  recipient_phone: string | null;
  recipient_email: string | null;
  /** Who it's credited to, by current name ("Unattributed" for no one). */
  given_away_by_dj: string | null;
  given_away_persona_id?: number | null;
  given_away_specialty_show_id?: number | null;
  given_away_at: string | null; // ISO datetime string

  // For staff passes claimed
  staff_id: number | null;
  staff_name: string | null;
  staff_phone: string | null;
  staff_email: string | null;
  claimed_at: string | null; // ISO datetime string
  // Set when the claimant's leave of absence covers the whole show
  staff_on_leave?: boolean;
  /** Only in the response to promotions assigning a tabler pass. */
  staff_age_check?: AgeCheck | null;
  staff_loa_start?: string | null;
  staff_loa_end?: string | null;

  // Staff +1 guest fields
  has_guest: boolean;
  guest_name: string | null;
  guest_fallback: GuestFallback;
  guest_of_pass_id: number | null;
  /** The guest has no pass and is on the alternate list, at this position. */
  guest_waiting?: boolean;
  guest_position?: number | null;

  // For pre-assigned pairs
  // The persona's or show's name
  preassigned_dj: string | null;
  preassigned_persona_id?: number | null;
  preassigned_date: string | null; // ISO date string
  preassigned_specialty_show_id: number | null;
  preassigned_specialty_show_name: string | null;

  // Show details (for DJ history view)
  show_event_name: string | null;
  show_date: string | null;
  show_venue_name: string | null;
  show_status?: string | null;
}

export interface ClaimData {
  has_guest?: boolean;
  guest_name?: string | null;
  guest_fallback?: GuestFallback;
}

export interface PreAssignmentData extends IdentityChoice {
  assignment_date: string; // ISO date string
}

export interface SelfPreAssignmentData {
  assignment_date: string; // ISO date string
  specialty_show_id?: number | null;
  // One of your own personas, when not reserving for a show
  persona_id?: number | null;
}

export interface WinnerReleaseData {
  reason: string;
  releasing_name?: string;
  releasing_email?: string;
}

// Search types
export interface ShowListParams {
  date_from?: string;
  date_to?: string;
}

export interface ShowSearchParams extends ShowListParams {
  freetext?: string;
  venue_id?: number;
  artist?: string;
  genre?: string;
}

// Result of running a lottery draw now
export interface JobRunResult {
  success: boolean;
  message: string;
}

export interface AutoCloseScheduleItem {
  show_id: number;
  event_name: string;
  venue_name: string;
  planned_close_date: string;
  planned_close_time: string;
  show_status: string;
  schedule_status: 'scheduled' | 'past' | 'executed';
}

// Staging seed result types
export interface SeedResult {
  venues_added: number;
  venues_skipped: number;
  shows_added: number;
  shows_skipped: number;
  errors: string[];
}

// Winner eligibility check
export interface WinnerEligibility {
  eligible: boolean;
  last_win_show?: string;
  last_win_date?: string;
  // The venue of the earlier win, which may be a venue sharing this one's limit
  last_win_venue?: string | null;
  /** The name the earlier winner gave */
  last_winner_name?: string;
  days_since?: number;
  required_days?: number;
  reason?: string | null;
  /** The earlier win was under another phone number linked to this caller. */
  linked_number?: boolean;
}

// Linked callers (Promotions → Admin;
// docs/pass-giveaway/specs/linked-callers/plan.md)

export type CallerSuggestionStatus =
  | 'linked'
  | 'partly_linked'
  | 'dismissed'
  | 'common'
  | 'unreviewed';

export interface CallerPhone {
  /** Digits only, as stored on the winner. */
  phone: string;
  /** Each spelling it won under, latest first. */
  names: string[];
  wins: number;
  last_won_at: string | null;
  caller_id: number | null;
}

export interface CallerSuggestionWin {
  pass_id: number;
  won_at: string;
  name: string;
  phone: string;
  email: string | null;
  show_id: number;
  show: string;
  show_date: string | null;
  venue: string;
  /** The number they called the studio from (caller ID), when it was recorded */
  called_from: string | null;
}

/** Why a group is suggested */
export type CallerSuggestionReason = 'similar_name' | 'same_caller_id';

export interface CallerSuggestion {
  key: string;
  name: string;
  spellings: string[];
  status: CallerSuggestionStatus;
  status_label: string;
  /** Two of its numbers won within a venue's win limit. */
  flagged: boolean;
  /** Its spellings marked too common. */
  common_names: string[];
  reasons: CallerSuggestionReason[];
  /** The numbers its winners called the studio from (caller ID). */
  called_from: string[];
  phones: CallerPhone[];
  /** Latest first. */
  wins: CallerSuggestionWin[];
}

export interface LinkedCaller {
  id: number;
  note: string | null;
  created_at: string;
  updated_at: string;
  phones: CallerPhone[];
}

export interface CallerLinkPreview {
  /** Every number that would end up together. */
  phones: string[];
  /** The callers it would merge or add to. */
  caller_ids: number[];
  already_linked: boolean;
}

/** An earlier win too close to a corrected one, under its corrected number. */
export interface WinLimitConflict {
  last_winner_name: string;
  last_win_show: string;
  last_win_date: string;
  last_win_venue: string | null;
  days_since_last_win: number;
  required_days: number;
  /** Whether it was under another number linked to the corrected one */
  linked_number: boolean;
}

/** A win whose name or phone a promotions admin corrected. */
export interface WinnerFixResult {
  pass_id: number;
  name: string;
  phone: string;
  email: string | null;
  show: string;
  win_limit_conflict: WinLimitConflict | null;
}

export interface CommonCallerName {
  name: string;
  marked_by: string | null;
  marked_at: string;
}

// Notification preferences
export interface NotificationPreferences {
  email_enabled: boolean;
}

// Genre preferences
export interface GenrePreferences {
  genres: string[];
}

// DJ pre-assignment suggestions
export interface DjSuggestion {
  name: string;
  persona_id?: number | null;
  specialty_show_id?: number | null;
  // A Specialty Music Show or Talk & Info Show rather than a DJ
  is_specialty: boolean;
  specialty_category?: SpecialtyShowCategory | null;
  matched_genres: string[];
  // Genre suggestions only: the DJ's leave of absence overlaps the time until the show
  on_leave?: boolean;
  loa_start?: string | null;
  loa_end?: string | null;
}

// A DJ's current or upcoming leave of absence (YYYY-MM-DD); either may be null
export interface DjLeave {
  loa_start: string | null;
  loa_end: string | null;
}

// Promotions staff option, for owner-picker autocompletes
export interface PromotionsStaffOption {
  id: number;
  name: string;
  email: string;
}

// On-air DJ schedule
/**
 * Who is on air: a Spinitron persona, or a Specialty Music Show (with its
 * slot's DJ persona) or Talk & Info Show. The server works it out from the
 * Spinitron schedule and recent spins.
 */
export interface OnAirIdentity {
  kind: 'persona' | 'music' | 'talk';
  /** The show's name, or the persona's. */
  name: string;
  persona_id: number | null;
  persona_name: string | null;
  specialty_show_id: number | null;
}

/** Who is on air now and next (GET /api/dj/on-air). */
export interface OnAirInfo {
  /** Who giveaways are credited to now; null for no one. */
  current: OnAirIdentity | null;
  /** Spinitron's title for the current slot, which names a slot that is no one (e.g. OVERNIGHTS). */
  current_title: string | null;
  /** When the current slot ends (ISO), so the page can look again then. */
  current_ends_at: string | null;
  next: OnAirIdentity | null;
  next_starts_at: string | null;
  /** Whether to offer "I'm <next> — switch now" (the last 10 minutes before it). */
  can_switch_early: boolean;
}

// Spinitron spin matches (played songs matching a show with passes to give away)
export interface SpinMatchShow {
  id: number;
  event_name: string;
  venue_name: string;
  show_date: string;
}

/** A current staff member calling the studio (caller ID): names only. */
export interface StaffCaller {
  name: string;
  dj_names: string[];
}

/** A dated note on why to avoid a prohibited caller. */
export interface ProhibitedCallerNote {
  id: number;
  text: string;
  created_at: string;
  updated_at: string;
  /** Who wrote it: a persona, a show, an admin's name, or "DJ studio" */
  author: string;
  /** Whether whoever asked may edit or delete it */
  can_edit: boolean;
}

/** An abusive caller's number, which the DJ studio is warned about when it rings. */
export interface ProhibitedCaller {
  id: number;
  /** Digits only; a US number as 10 digits */
  number: string;
  created_at: string;
  removed_at: string | null;
  removed_by: string | null;
  /** Newest first */
  notes: ProhibitedCallerNote[];
  /** Its calls to the studio in the call log, and when the latest started (in lists) */
  call_count?: number | null;
  last_called_at?: string | null;
}

export interface CallerLookup {
  staff: StaffCaller[];
}

export interface SpinMatch {
  spin_id: number;
  artist: string;
  song: string;
  image: string | null;
  show: SpinMatchShow;
}

export type StationIdVoteKind = 'same' | 'different' | 'not_artist';

/** A recently played artist we have station IDs from (DJ pages). */
export interface StationIdMatch {
  spin_id: number;
  spin_artist: string;
  spin_song: string;
  artist_id: number;
  /** The band the station IDs are from. */
  artist_name: string;
  /** The member the spin matched through ("Andy Bell of Ride"), if any. */
  member_name: string | null;
  /** Legal first. */
  recordings: { title: string; length_seconds: number; is_legal: boolean }[];
  /** Whether to ask if it's the same band as the candidate. */
  ambiguous: boolean;
  candidate_name: string | null;
  candidate_disambiguation: string | null;
  /** This studio's earlier vote on it, if any. */
  vote: StationIdVoteKind | null;
}

// Station IDs (Promotions → Admin → Station IDs)

export interface StationIdCandidate {
  id: string;
  name: string;
  disambiguation: string;
}

export interface StationIdRecording {
  id: number;
  title: string;
  length_seconds: number;
  is_legal: boolean;
  /** The artists it's linked to, by name. */
  artists: string[];
  /** Its title correction, if it has one. */
  correction_id: number | null;
}

export interface StationIdArtist {
  id: number;
  name: string;
  active: boolean;
  lookup_status: 'pending' | 'done';
  looked_up_at: string | null;
  /** The effective result; null while waiting for the lookup. */
  is_artist: boolean | null;
  musicbrainz_id: string | null;
  source: 'lookup' | 'correction' | 'votes' | 'pending';
  /** Distinct voters who said same band, different band, or not an artist. */
  votes: { same: number; different: number; not_artist: number };
  artist_confidence: number | null;
  identity_confidence: number | null;
  candidates: StationIdCandidate[];
  possible_misspelling: StationIdCandidate | null;
  reasons: string | null;
  split_into: string[] | null;
  override_is_artist: boolean | null;
  override_musicbrainz_id: string | null;
  aliases: { id: number; name: string; musicbrainz_id: string | null; active: boolean }[];
  recordings: StationIdRecording[];
}

export type StationIdFilter = 'all' | 'misspellings' | 'pending' | 'not_artist' | 'corrected';

export interface StationIdArtistList {
  total: number;
  artists: StationIdArtist[];
  /** Names waiting for the nightly lookup. */
  waiting: number;
  recordings: number;
}

export interface StationIdUploadSummary {
  recordings: number;
  added_titles: string[];
  removed_titles: string[];
  new_names: string[];
  inactive_names: string[];
  orphaned_corrections: string[];
  errors: string[];
  imported_enriched: boolean;
}

export interface StationIdTitleCorrection {
  id: number;
  title: string;
  artist_names: string[];
  orphaned: boolean;
  created_by: string | null;
  updated_at: string;
}

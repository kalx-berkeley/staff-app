// TypeScript types matching backend Pydantic schemas: identity and errors shared by every sub-site.

// Profile types
export interface PromotionsStaffProfile {
  id: number;
  name: string;
  phone: string;
  dj_name?: string | null;
  // Spinitron persona IDs linked in Airtable
  spinitron_ids?: number[] | null;
  is_sublist_dj: boolean;
  // Leave of absence (YYYY-MM-DD, inclusive); either may be null
  loa_start?: string | null;
  loa_end?: string | null;
}

export interface StaffProfile {
  id: number;
  name: string;
  phone: string;
  dj_name: string | null;
  // Spinitron persona IDs linked in Airtable
  spinitron_ids?: number[] | null;
  is_sublist_dj: boolean;
  // Leave of absence (YYYY-MM-DD, inclusive); either may be null
  loa_start?: string | null;
  loa_end?: string | null;
}

// User types
export type UserRole = 'promotions' | 'staff' | 'dj' | 'unauthorized';

export interface UserResponse {
  email: string | null;
  real_email?: string | null;
  real_name?: string | null;
  role: UserRole;
  is_dj_network: boolean;
  is_station_office_network: boolean;
  is_staging?: boolean;
  workforms_enabled?: boolean;
  /** Whether the DJ pages connect to the studio agent (CALLER_ID_ENABLED) */
  caller_id_enabled?: boolean;
  directory_enabled?: boolean;
  impersonating_email?: string | null;
  is_impersonating_dj_network?: boolean;
  is_impersonating_station_office_network?: boolean;
  /** Whether the user heads a department, and so can review KALX Workforms. */
  is_department_head?: boolean;
  /**
   * Whether the user can claim staff passes, enter the staff pass lottery and
   * join the alternate list. Staffers can; Recruits can't.
   */
  can_claim_staff_passes?: boolean;
  /**
   * Whether the user can claim tabler passes for the KALX Co-Announce Table:
   * current staff (Recruit or Staffer) in the Publicity department.
   */
  can_claim_tabler_passes?: boolean;
  /**
   * Whether the user's Airtable Status includes "Student", so they can hold a
   * tabler pass on a students-only co-announce show.
   */
  is_student?: boolean;
  /**
   * Whether the signed-in user is a site admin, who can use all of KALX Staff
   * Admin. Describes the real user, not anyone they're impersonating.
   */
  is_site_admin?: boolean;
  /**
   * Whether the signed-in user is a promotions admin, who can see KALX Staff
   * Admin's jobs and the pass giveaway's audit log entries. Describes the real
   * user, not anyone they're impersonating.
   */
  is_promotions_admin?: boolean;
  /**
   * Whether the user, or whoever they're impersonating, is a site admin. For
   * the few pages that show exactly what the impersonated person sees, such as
   * who can restrict venue and promoter contacts.
   */
  sees_as_site_admin?: boolean;
  profile?: PromotionsStaffProfile | StaffProfile | null;
}

// API Error types
export interface APIError {
  detail: string | ValidationError[];
  retry_after?: number;
}

export interface ValidationError {
  loc: (string | number)[];
  msg: string;
  type: string;
}

// Sync result types
export interface SyncResult {
  promotions_upserted: string[];
  staff_upserted: string[];
  deactivated: string[];
  errors: string[];
}

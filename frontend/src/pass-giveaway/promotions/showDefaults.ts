import type { PromoterResponse, VenueResponse } from '../types';

/**
 * What a new show's form is pre-filled with from its venue and promoter. The
 * venue-only defaults (wheelchair access, age restriction, movie rating) are
 * read from the venue directly.
 */
export interface ShowDefaults {
  numPassPairs: number | null;
  staffPassAdjustment: number;
  onAirDescription: string;
  callerSpecialInstructions: string;
  staffInstructions: string;
  lotteryEnabled: boolean;
  lotteryWindowHours: number;
  djPreassignProhibitionDays: number | null;
  closeHoursBeforeShow: number | null;
}

const DEFAULT_LOTTERY_WINDOW_HOURS = 24;

/**
 * The defaults for a new show at venue with promoter. Each of the promoter's
 * defaults, when set, replaces the venue's.
 */
export const showDefaults = (
  venue: VenueResponse | undefined,
  promoter: PromoterResponse | undefined
): ShowDefaults => {
  const text = (fromPromoter?: string | null, fromVenue?: string | null) =>
    fromPromoter?.trim() ? fromPromoter : (fromVenue ?? '');
  const promoterLottery = promoter?.default_lottery_enabled ?? null;
  return {
    numPassPairs: promoter?.default_num_pass_pairs ?? venue?.default_num_pass_pairs ?? null,
    staffPassAdjustment:
      promoter?.default_staff_pass_adjustment ?? venue?.default_staff_pass_adjustment ?? 0,
    onAirDescription: text(promoter?.default_on_air_description, venue?.default_on_air_description),
    callerSpecialInstructions: text(
      promoter?.default_caller_special_instructions,
      venue?.default_caller_special_instructions
    ),
    staffInstructions: text(promoter?.default_staff_instructions, venue?.default_staff_instructions),
    ...(promoterLottery !== null
      ? {
          lotteryEnabled: promoterLottery,
          lotteryWindowHours: promoter?.default_lottery_window_hours ?? DEFAULT_LOTTERY_WINDOW_HOURS,
        }
      : {
          lotteryEnabled: venue?.default_lottery_enabled ?? false,
          lotteryWindowHours: venue?.default_lottery_window_hours ?? DEFAULT_LOTTERY_WINDOW_HOURS,
        }),
    djPreassignProhibitionDays:
      promoter?.default_dj_preassign_prohibition_days ??
      venue?.default_dj_preassign_prohibition_days ??
      null,
    closeHoursBeforeShow:
      promoter?.default_close_hours_before_show ?? venue?.default_close_hours_before_show ?? null,
  };
};

import { describe, it, expect } from 'vitest';
import { showDefaults } from './showDefaults';
import type { PromoterResponse, VenueResponse } from '../types';

const venue = {
  default_num_pass_pairs: 2,
  default_staff_pass_adjustment: 1,
  default_on_air_description: 'Venue description',
  default_caller_special_instructions: 'Venue caller',
  default_staff_instructions: 'Venue staff',
  default_lottery_enabled: true,
  default_lottery_window_hours: 48,
  default_dj_preassign_prohibition_days: 3,
  default_close_hours_before_show: 24,
} as VenueResponse;

const noDefaults = {
  win_frequency_days: null,
  default_num_pass_pairs: null,
  default_staff_pass_adjustment: null,
  default_on_air_description: null,
  default_caller_special_instructions: null,
  default_staff_instructions: null,
  default_lottery_enabled: null,
  default_lottery_window_hours: null,
  default_dj_preassign_prohibition_days: null,
  default_close_hours_before_show: null,
} as PromoterResponse;

const venueDefaults = {
  numPassPairs: 2,
  staffPassAdjustment: 1,
  onAirDescription: 'Venue description',
  callerSpecialInstructions: 'Venue caller',
  staffInstructions: 'Venue staff',
  lotteryEnabled: true,
  lotteryWindowHours: 48,
  djPreassignProhibitionDays: 3,
  closeHoursBeforeShow: 24,
};

describe('showDefaults', () => {
  it("uses the venue's defaults with no promoter", () => {
    expect(showDefaults(venue, undefined)).toEqual(venueDefaults);
  });

  it("uses the venue's defaults where the promoter has none", () => {
    expect(showDefaults(venue, noDefaults)).toEqual(venueDefaults);
  });

  it("replaces each venue default the promoter sets", () => {
    const promoter = {
      ...noDefaults,
      default_num_pass_pairs: 4,
      default_staff_pass_adjustment: 0,
      default_on_air_description: 'Promoter description',
      default_caller_special_instructions: 'Promoter caller',
      default_staff_instructions: 'Promoter staff',
      default_lottery_enabled: true,
      default_lottery_window_hours: 6,
      default_dj_preassign_prohibition_days: 1,
      default_close_hours_before_show: 72,
    };
    expect(showDefaults(venue, promoter)).toEqual({
      numPassPairs: 4,
      staffPassAdjustment: 0,
      onAirDescription: 'Promoter description',
      callerSpecialInstructions: 'Promoter caller',
      staffInstructions: 'Promoter staff',
      lotteryEnabled: true,
      lotteryWindowHours: 6,
      djPreassignProhibitionDays: 1,
      closeHoursBeforeShow: 72,
    });
  });

  it("turns the venue's lottery off when the promoter's is off", () => {
    const d = showDefaults(venue, { ...noDefaults, default_lottery_enabled: false });
    expect(d.lotteryEnabled).toBe(false);
  });

  it("turns the lottery on with a 24-hour window when the promoter's is on with no window", () => {
    const d = showDefaults(
      { ...venue, default_lottery_enabled: false },
      { ...noDefaults, default_lottery_enabled: true }
    );
    expect(d.lotteryEnabled).toBe(true);
    expect(d.lotteryWindowHours).toBe(24);
  });

  it('has empty defaults with neither', () => {
    expect(showDefaults(undefined, undefined)).toEqual({
      numPassPairs: null,
      staffPassAdjustment: 0,
      onAirDescription: '',
      callerSpecialInstructions: '',
      staffInstructions: '',
      lotteryEnabled: false,
      lotteryWindowHours: 24,
      djPreassignProhibitionDays: null,
      closeHoursBeforeShow: null,
    });
  });
});

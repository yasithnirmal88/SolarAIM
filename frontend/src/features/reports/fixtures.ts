import type { PerformanceReport } from './performance.ts'

const plantId = '11111111-1111-4111-8111-111111111111'

/** Two days: one fully computed day with one low string, one day with no baseline. */
export function performanceFixture(overrides: Partial<PerformanceReport> = {}): PerformanceReport {
  const tariff = overrides.tariff_lkr_per_kwh === undefined ? null : overrides.tariff_lkr_per_kwh
  const capacity = overrides.dc_capacity_kwp === undefined ? null : overrides.dc_capacity_kwp
  return {
    plant_id: plantId,
    plant_name: 'Colombo Rooftop',
    timezone: 'Asia/Colombo',
    first_day: '2026-10-19',
    end_day: '2026-10-21',
    low_current_ratio: 0.6,
    tariff_lkr_per_kwh: tariff,
    dc_capacity_kwp: capacity,
    days: [
      {
        date: '2026-10-19',
        yield_kwh: 4000,
        insolation_kwh_m2: 5,
        pr: capacity === null ? null : 4000 / (capacity * 5),
        pr_note: capacity === null ? 'capacity_unset' : null,
        expected_kwh: 900,
        lost_kwh: 12.5,
        lost_lkr: tariff === null ? null : 12.5 * tariff,
        loss_note: null,
        judged_readings: 300,
        string_readings: 400,
        strings: [
          {
            string_id: 's-low',
            string_code: 'pv-07',
            inverter_code: 'inv-01',
            lost_kwh: 12.5,
            low_minutes: 240,
            worst_ratio: 0.1,
            lost_lkr: tariff === null ? null : 12.5 * tariff,
          },
        ],
      },
      {
        date: '2026-10-20',
        yield_kwh: 3500,
        insolation_kwh_m2: 4.5,
        pr: capacity === null ? null : 3500 / (capacity * 4.5),
        pr_note: capacity === null ? 'capacity_unset' : null,
        expected_kwh: null,
        lost_kwh: null,
        lost_lkr: null,
        loss_note: 'no_baseline',
        judged_readings: 0,
        string_readings: 400,
        strings: [],
      },
    ],
    ...overrides,
  }
}

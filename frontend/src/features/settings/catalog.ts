export const configurationCategories = [
  'detection',
  'baseline',
  'ingestion',
  'notifications',
  'economics',
] as const

export type ConfigurationCategoryName = (typeof configurationCategories)[number]

/** Help text quotes the provisional defaults. Live numbers come from GET. */
const configurationDefaults: Record<string, string> = {
  stale_tolerance_minutes: 'Default 15',
  environment_match_tolerance_minutes: 'Default 10',
  eval_min_irradiance_w_m2: 'Default 200',
  zero_current_a: 'Default 0.2',
  zero_current_sibling_min_a: 'Default 1.0',
  low_current_ratio: 'Default 0.60',
  high_current_ratio: 'Default 1.40',
  low_current_high_severity_ratio: 'Default 0.50',
  cycle_interval_minutes: 'Default 10',
  baseline_irradiance_bucket_w_m2: 'Default 100',
  baseline_min_samples: 'Default 12',
  baseline_min_irradiance_w_m2: 'Default 50',
  baseline_window_days: 'Default 60',
  baseline_rebuild_hour_local: 'Default 2',
  inverter_status_map: 'Default is a JSON object',
  max_string_current_a: 'Default 30',
  max_string_voltage_v: 'Default 1500',
  recipients: 'JSON array of email addresses. Default []',
  min_severity: 'low, medium, or high. Default low',
  notify_recovery: 'true or false. Recovery email is not sent. Default false',
  delivery_mode:
    'immediate (one email per confirmed alert) or hourly_digest (one email per hour listing the alerts confirmed in the previous hour, shelved alerts left out). Default immediate',
  tariff_lkr_per_kwh: 'LKR per kWh, used to value lost energy. Leave empty for not set. Default not set',
  dc_capacity_kwp: 'Plant DC capacity in kWp, needed for the performance ratio. Leave empty for not set. Default not set',
}

export function categoryTitle(category: string): string {
  if (category === 'detection') {
    return 'Detection'
  }
  if (category === 'baseline') {
    return 'Baseline'
  }
  if (category === 'ingestion') {
    return 'Ingestion'
  }
  if (category === 'notifications') {
    return 'Notifications'
  }
  if (category === 'economics') {
    return 'Economics'
  }
  return category
}

export function settingHelp(key: string): string | undefined {
  return configurationDefaults[key]
}

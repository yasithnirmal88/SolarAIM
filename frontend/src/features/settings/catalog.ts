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

const categoryDescriptions: Record<string, string> = {
  detection: 'Thresholds and ratios used when comparing strings against the plant baseline.',
  baseline: 'How reference values are sampled, rebuilt, and refreshed.',
  ingestion: 'How source readings are normalised and validated before storage.',
  notifications: 'Who receives alerts and how delivery is batched.',
  economics: 'Tariff and capacity inputs used to value lost energy.',
}

/** Human labels for the configuration keys the backend currently exposes. */
const configurationLabels: Record<string, string> = {
  stale_tolerance_minutes: 'Stale reading tolerance',
  environment_match_tolerance_minutes: 'Environment match tolerance',
  eval_min_irradiance_w_m2: 'Minimum evaluation irradiance',
  zero_current_a: 'Zero current threshold',
  zero_current_sibling_min_a: 'Sibling zero current threshold',
  low_current_ratio: 'Low current ratio',
  high_current_ratio: 'High current ratio',
  low_current_high_severity_ratio: 'High severity low ratio',
  cycle_interval_minutes: 'Cycle interval',
  baseline_irradiance_bucket_w_m2: 'Irradiance bucket width',
  baseline_min_samples: 'Minimum baseline samples',
  baseline_min_irradiance_w_m2: 'Minimum baseline irradiance',
  baseline_window_days: 'Baseline window',
  baseline_rebuild_hour_local: 'Baseline rebuild hour',
  inverter_status_map: 'Inverter status map',
  max_string_current_a: 'Maximum string current',
  max_string_voltage_v: 'Maximum string voltage',
  recipients: 'Recipients',
  min_severity: 'Minimum severity',
  notify_recovery: 'Recovery emails',
  delivery_mode: 'Delivery mode',
  tariff_lkr_per_kwh: 'Tariff',
  dc_capacity_kwp: 'DC capacity',
}

const configurationUnits: Record<string, string> = {
  stale_tolerance_minutes: 'minutes',
  environment_match_tolerance_minutes: 'minutes',
  eval_min_irradiance_w_m2: 'W/m²',
  zero_current_a: 'A',
  zero_current_sibling_min_a: 'A',
  low_current_ratio: 'ratio',
  high_current_ratio: 'ratio',
  low_current_high_severity_ratio: 'ratio',
  cycle_interval_minutes: 'minutes',
  baseline_irradiance_bucket_w_m2: 'W/m²',
  baseline_min_samples: 'samples',
  baseline_min_irradiance_w_m2: 'W/m²',
  baseline_window_days: 'days',
  baseline_rebuild_hour_local: 'hour',
  max_string_current_a: 'A',
  max_string_voltage_v: 'V',
  tariff_lkr_per_kwh: 'LKR/kWh',
  dc_capacity_kwp: 'kWp',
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

export function categoryDescription(category: string): string | undefined {
  return categoryDescriptions[category]
}

export function settingLabel(key: string): string {
  return configurationLabels[key] ?? key
}

export function settingUnit(key: string): string | undefined {
  return configurationUnits[key]
}

export function settingHelp(key: string): string | undefined {
  return configurationDefaults[key]
}

const numberText = /^-?(?:\d+\.?\d*|\.\d+)$/

export function formatSettingValue(value: unknown): string {
  if (typeof value === 'string') {
    return value
  }
  if (typeof value === 'number' || typeof value === 'boolean') {
    return String(value)
  }
  if (value === null || value === undefined) {
    return ''
  }
  return JSON.stringify(value, null, 2)
}

export function isJsonSetting(key: string, saved: string): boolean {
  if (key === 'inverter_status_map') {
    return true
  }
  const trimmed = saved.trim()
  return trimmed.startsWith('{') || trimmed.startsWith('[')
}

export function parseSettingValue(key: string, draft: string): unknown {
  const trimmed = draft.trim()
  if (key === 'notify_recovery') {
    if (trimmed === 'true') {
      return true
    }
    if (trimmed === 'false') {
      return false
    }
    throw new Error('Value must be true or false')
  }
  if (key === 'inverter_status_map' || trimmed.startsWith('{') || trimmed.startsWith('[')) {
    let parsed: unknown
    try {
      parsed = JSON.parse(trimmed)
    } catch {
      throw new Error('Value must be JSON')
    }
    if (key === 'inverter_status_map' && !isJsonObject(parsed)) {
      throw new Error('Value must be a JSON object')
    }
    return parsed
  }
  if (numberText.test(trimmed)) {
    return Number(trimmed)
  }
  return trimmed
}

function isJsonObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

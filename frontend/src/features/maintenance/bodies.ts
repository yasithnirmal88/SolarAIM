export type AssetType = 'plant' | 'inverter' | 'string' | 'panel'

export interface AlertMaintenanceCreate {
  alert_id: string
  title: string
  description?: string
  assignee?: string
  due_date?: string
}

export interface AssetMaintenanceCreate {
  asset_type: AssetType
  asset_id: string
  title: string
  description?: string
  assignee?: string
  due_date?: string
}

export type MaintenanceCreateBody = AlertMaintenanceCreate | AssetMaintenanceCreate

interface CreateInput {
  readonly alertId: string | null
  readonly assetType: AssetType
  readonly assetId: string
  readonly title: string
  readonly description: string
  readonly assignee: string
  /** yyyy-mm-dd from a date input, or empty. */
  readonly dueDate?: string
}

export function maintenanceCreateBody(input: CreateInput): MaintenanceCreateBody | null {
  const title = input.title.trim()
  if (title === '') {
    return null
  }
  const extras: { description?: string; assignee?: string; due_date?: string } = {}
  const description = input.description.trim()
  const assignee = input.assignee.trim()
  if (description !== '') {
    extras.description = description
  }
  if (assignee !== '') {
    extras.assignee = assignee
  }
  const dueDate = input.dueDate?.trim() ?? ''
  if (/^\d{4}-\d{2}-\d{2}$/.test(dueDate)) {
    extras.due_date = dueDate
  }
  const alertId = input.alertId?.trim() ?? ''
  if (alertId !== '') {
    return { alert_id: alertId, title, ...extras }
  }
  const assetId = input.assetId.trim()
  if (assetId === '') {
    return null
  }
  return { asset_type: input.assetType, asset_id: assetId, title, ...extras }
}

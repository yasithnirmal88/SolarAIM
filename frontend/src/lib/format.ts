const numberFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })

export function formatPowerKw(value: number): string {
  return `${numberFormat.format(value)} kW`
}

export function formatIrradiance(value: number): string {
  return `${numberFormat.format(value)} W/m²`
}

export function formatEnergyKwh(value: number): string {
  return `${numberFormat.format(value)} kWh`
}

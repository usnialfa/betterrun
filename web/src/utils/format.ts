const MONTHS_ID = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'Mei',
  'Jun',
  'Jul',
  'Agu',
  'Sep',
  'Okt',
  'Nov',
  'Des',
] as const

const DAYS_ID = ['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min'] as const

export function formatPace(secPerKm?: number | null): string {
  if (secPerKm == null || !Number.isFinite(secPerKm) || secPerKm <= 0) {
    return '—'
  }
  const totalSec = Math.round(secPerKm)
  const min = Math.floor(totalSec / 60)
  const sec = totalSec % 60
  return `${min}:${sec.toString().padStart(2, '0')}/km`
}

export function formatDuration(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) {
    return '—'
  }
  const totalMin = Math.round(sec / 60)
  if (totalMin < 1) {
    return `${Math.max(1, Math.round(sec))}d`
  }
  const hours = Math.floor(totalMin / 60)
  const mins = totalMin % 60
  if (hours === 0) {
    return `${mins}m`
  }
  if (mins === 0) {
    return `${hours}j`
  }
  return `${hours}j ${mins}m`
}

export function formatDateId(dateStr: string): string {
  if (!dateStr) return '—'
  const pureDate = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr.trim())
  if (pureDate) {
    const year = Number(pureDate[1])
    const monthIdx = Number(pureDate[2]) - 1
    const day = Number(pureDate[3])
    const monthName = MONTHS_ID[monthIdx]
    if (monthName) {
      return `${day} ${monthName} ${year}`
    }
  }
  const parsed = new Date(dateStr)
  if (Number.isNaN(parsed.getTime())) {
    return dateStr
  }
  const day = parsed.getDate()
  const monthName = MONTHS_ID[parsed.getMonth()] ?? ''
  const year = parsed.getFullYear()
  return `${day} ${monthName} ${year}`
}

export function formatShortDateId(dateStr: string): string {
  if (!dateStr) return '—'
  const pureDate = /^(\d{4})-(\d{2})-(\d{2})/.exec(dateStr.trim())
  if (pureDate) {
    const monthIdx = Number(pureDate[2]) - 1
    const day = Number(pureDate[3])
    const monthName = MONTHS_ID[monthIdx]
    if (monthName) {
      return `${day} ${monthName}`
    }
  }
  const parsed = new Date(dateStr)
  if (Number.isNaN(parsed.getTime())) {
    return dateStr
  }
  return `${parsed.getDate()} ${MONTHS_ID[parsed.getMonth()] ?? ''}`
}

export function formatDateTimeId(dateStr?: string | null): string {
  if (!dateStr) return '—'
  const parsed = new Date(dateStr)
  if (Number.isNaN(parsed.getTime())) {
    return dateStr
  }
  const day = parsed.getDate()
  const monthName = MONTHS_ID[parsed.getMonth()] ?? ''
  const year = parsed.getFullYear()
  const hh = parsed.getHours().toString().padStart(2, '0')
  const mm = parsed.getMinutes().toString().padStart(2, '0')
  return `${day} ${monthName} ${year}, ${hh}:${mm}`
}

export function dayNameId(dow: number): string {
  if (!Number.isFinite(dow)) return 'Sen'
  const normalized = ((Math.trunc(dow) % 7) + 7) % 7
  return DAYS_ID[normalized] ?? 'Sen'
}

export function formatDistanceKm(meters?: number | null): string {
  if (meters == null || !Number.isFinite(meters)) {
    return '—'
  }
  if (meters <= 0) {
    return '0.0 km'
  }
  const km = meters / 1000
  if (km >= 100) {
    return `${km.toFixed(0)} km`
  }
  const roundedTwo = Number(km.toFixed(2))
  if (Number.isInteger(roundedTwo * 10)) {
    return `${km.toFixed(1)} km`
  }
  return `${km.toFixed(2)} km`
}

export function formatNumberId(value?: number | null, decimals = 0): string {
  if (value == null || !Number.isFinite(value)) return '—'
  return value.toLocaleString('id-ID', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
}

export function toLocalDateTimeInput(date = new Date()): string {
  const pad = (n: number) => n.toString().padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

import { useId } from 'react'

export interface ReadinessSubMetric {
  label: string
  value: string
  tone?: 'emerald' | 'amber' | 'rose' | 'cyan' | 'slate'
}

interface ReadinessGaugeProps {
  score?: number | null
  factors?: Record<string, number | string | null>
  subMetrics?: ReadinessSubMetric[]
  title?: string
  subtitle?: string
}

const FACTOR_LABELS: Record<string, string> = {
  sleep: 'Tidur',
  sleep_score: 'Skor Tidur',
  hrv: 'HRV',
  hrv_ratio: 'Rasio HRV',
  body_battery: 'Body Battery',
  tsb: 'Form (TSB)',
  acwr: 'ACWR',
  stress: 'Stres',
  resting_hr: 'Resting HR',
}

function getToneClasses(tone?: ReadinessSubMetric['tone']): string {
  switch (tone) {
    case 'emerald':
      return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
    case 'amber':
      return 'border-amber-500/30 bg-amber-500/10 text-amber-300'
    case 'rose':
      return 'border-rose-500/30 bg-rose-500/10 text-rose-300'
    case 'cyan':
      return 'border-cyan-500/30 bg-cyan-500/10 text-cyan-300'
    default:
      return 'border-slate-700/80 bg-slate-800/70 text-slate-200'
  }
}

export function ReadinessGauge({
  score,
  factors,
  subMetrics,
  title = 'Kesiapan Latihan',
  subtitle = 'Skor Readiness Harian',
}: ReadinessGaugeProps) {
  const gradId = useId().replace(/:/g, '')
  const validScore =
    score != null && Number.isFinite(score) ? Math.max(0, Math.min(100, Math.round(score))) : null

  const tier =
    validScore == null
      ? 'none'
      : validScore >= 75
        ? 'high'
        : validScore >= 55
          ? 'mid'
          : 'low'

  const gradientColors =
    tier === 'high'
      ? { start: '#10b981', end: '#34d399', glow: 'rgba(16, 185, 129, 0.35)' }
      : tier === 'mid'
        ? { start: '#f59e0b', end: '#fbbf24', glow: 'rgba(245, 158, 11, 0.35)' }
        : tier === 'low'
          ? { start: '#f43f5e', end: '#fb7185', glow: 'rgba(244, 63, 94, 0.35)' }
          : { start: '#475569', end: '#64748b', glow: 'rgba(100, 116, 139, 0.2)' }

  const statusBadge =
    tier === 'high'
      ? { label: 'Optimal · Siap Gas', cls: 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300' }
      : tier === 'mid'
        ? { label: 'Moderat · Kontrol Intensitas', cls: 'border-amber-500/35 bg-amber-500/15 text-amber-300' }
        : tier === 'low'
          ? { label: 'Rendah · Fokus Pemulihan', cls: 'border-rose-500/35 bg-rose-500/15 text-rose-300' }
          : { label: 'Menunggu Data Kesehatan', cls: 'border-slate-700 bg-slate-800 text-slate-300' }

  const radius = 64
  const circumference = 2 * Math.PI * radius
  const arcFraction = 0.78
  const arcLength = circumference * arcFraction
  const filledLength = validScore != null ? (arcLength * validScore) / 100 : 0

  const derivedPills: ReadinessSubMetric[] =
    subMetrics && subMetrics.length > 0
      ? subMetrics
      : Object.entries(factors ?? {})
          .filter(([, val]) => val != null && val !== '')
          .slice(0, 6)
          .map(([key, val]) => ({
            label: FACTOR_LABELS[key] ?? key.replace(/_/g, ' '),
            value: typeof val === 'number' ? String(Number(val.toFixed(1))) : String(val),
            tone: 'slate',
          }))

  return (
    <div className="flex flex-col items-center justify-between rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
      <div className="w-full text-left">
        <div className="text-xs font-medium uppercase tracking-wider text-slate-400">{subtitle}</div>
        <h2 className="mt-0.5 text-base font-bold text-slate-100">{title}</h2>
      </div>

      <div className="relative my-3 flex h-44 w-44 items-center justify-center">
        <svg viewBox="0 0 160 160" className="h-full w-full -rotate-[230deg] overflow-visible">
          <defs>
            <linearGradient id={`readiness-${gradId}`} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor={gradientColors.start} />
              <stop offset="100%" stopColor={gradientColors.end} />
            </linearGradient>
          </defs>

          <circle
            cx="80"
            cy="80"
            r={radius}
            fill="none"
            stroke="#1e293b"
            strokeWidth="12"
            strokeDasharray={`${arcLength} ${circumference}`}
            strokeLinecap="round"
          />

          <circle
            cx="80"
            cy="80"
            r={radius}
            fill="none"
            stroke={`url(#readiness-${gradId})`}
            strokeWidth="12"
            strokeDasharray={`${filledLength} ${circumference}`}
            strokeLinecap="round"
            style={{
              filter: `drop-shadow(0 0 8px ${gradientColors.glow})`,
              transition: 'stroke-dasharray 0.6s ease',
            }}
          />
        </svg>

        <div className="absolute inset-0 flex flex-col items-center justify-center pt-1">
          <span
            className={`text-4xl font-extrabold tracking-tight tabular-nums ${
              tier === 'high'
                ? 'text-emerald-400'
                : tier === 'mid'
                  ? 'text-amber-400'
                  : tier === 'low'
                    ? 'text-rose-400'
                    : 'text-slate-400'
            }`}
          >
            {validScore ?? '—'}
          </span>
          <span className="text-[11px] font-medium text-slate-400">dari 100</span>
        </div>
      </div>

      <div className={`rounded-full border px-3 py-1 text-xs font-semibold ${statusBadge.cls}`}>
        {statusBadge.label}
      </div>

      {derivedPills.length > 0 && (
        <div className="mt-4 grid w-full grid-cols-2 gap-2">
          {derivedPills.map((item, idx) => (
            <div
              key={`${item.label}-${idx}`}
              className={`flex items-center justify-between rounded-xl border px-2.5 py-1.5 text-xs ${getToneClasses(item.tone)}`}
            >
              <span className="truncate text-slate-400">{item.label}</span>
              <span className="ml-2 font-semibold tabular-nums">{item.value}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default ReadinessGauge

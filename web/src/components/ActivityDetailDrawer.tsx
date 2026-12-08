import { useCallback, useEffect, useState } from 'react'
import {
  Activity as ActivityIcon,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Droplets,
  Dumbbell,
  Flame,
  Footprints,
  Gauge,
  HeartPulse,
  Moon,
  RefreshCw,
  Sparkles,
  Thermometer,
  TrendingUp,
  X,
  Zap,
} from 'lucide-react'
import { api } from '../api/client'
import type { ActivityDetail, ActivityEvaluation } from '../types/api'
import {
  formatDateTimeId,
  formatDistanceKm,
  formatDuration,
  formatNumberId,
  formatPace,
} from '../utils/format'
import { SupervisorBadge } from './SupervisorBadge'

interface ActivityDetailDrawerProps {
  activityId: number | null
  onClose: () => void
}

const RATING_BADGE: Record<
  ActivityEvaluation['performance_rating'],
  { label: string; cls: string }
> = {
  excellent: {
    label: 'Excellent',
    cls: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  },
  solid: {
    label: 'Solid',
    cls: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300',
  },
  moderate: {
    label: 'Moderate',
    cls: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  },
  fatigued: {
    label: 'Fatigued',
    cls: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  },
}

const ZONE_COLOR: Record<string, string> = {
  Z1: 'bg-slate-400',
  Z2: 'bg-emerald-400',
  Z3: 'bg-cyan-400',
  Z4: 'bg-amber-400',
  Z5: 'bg-rose-500',
}

function formatSplitDuration(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return '—'
  const total = Math.round(sec)
  const hrs = Math.floor(total / 3600)
  const mins = Math.floor((total % 3600) / 60)
  const rem = total % 60
  if (hrs > 0) {
    return `${hrs}:${mins.toString().padStart(2, '0')}:${rem.toString().padStart(2, '0')}`
  }
  return `${mins}:${rem.toString().padStart(2, '0')}`
}

export function ActivityDetailDrawer({ activityId, onClose }: ActivityDetailDrawerProps) {
  const [detail, setDetail] = useState<ActivityDetail | null>(null)
  const [evaluation, setEvaluation] = useState<ActivityEvaluation | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [loadingEval, setLoadingEval] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadAll = useCallback(async (id: number) => {
    setLoadingDetail(true)
    setLoadingEval(true)
    setError(null)
    setDetail(null)
    setEvaluation(null)

    const detailPromise = api
      .getActivityDetail(id)
      .then((res) => {
        setDetail(res)
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Gagal memuat detail aktivitas.')
      })
      .finally(() => setLoadingDetail(false))

    const evalPromise = api
      .evaluateActivity(id)
      .then((res) => {
        setEvaluation(res)
      })
      .catch(() => {
        // Detail tetap dapat tampil jika evaluasi gagal
      })
      .finally(() => setLoadingEval(false))

    await Promise.all([detailPromise, evalPromise])
  }, [])

  useEffect(() => {
    if (activityId == null) return
    void loadAll(activityId)
  }, [activityId, loadAll])

  useEffect(() => {
    if (activityId == null) return
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [activityId, onClose])

  if (activityId == null) return null

  const handleReEvaluate = async () => {
    setLoadingEval(true)
    try {
      const res = await api.evaluateActivity(activityId)
      setEvaluation(res)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal mengevaluasi ulang aktivitas.')
    } finally {
      setLoadingEval(false)
    }
  }

  const isStrength = detail?.category === 'strength'
  const isRunning = detail?.category === 'running'
  const dyn = detail?.running_dynamics ?? {}
  const numDyn = (key: string): number | null => {
    const val = dyn[key]
    return typeof val === 'number' && Number.isFinite(val) ? val : null
  }
  const strDyn = (key: string): string | null => {
    const val = dyn[key]
    return typeof val === 'string' && val ? val : null
  }

  const ratingBadge = evaluation ? RATING_BADGE[evaluation.performance_rating] : null

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/80 backdrop-blur-sm">
      <div className="flex-1" onClick={onClose} />
      <aside className="flex h-full w-full max-w-2xl flex-col border-l border-slate-800 bg-slate-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              {detail && (
                <>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase ${
                      detail.source === 'garmin'
                        ? 'border-cyan-500/35 bg-cyan-500/15 text-cyan-300'
                        : 'border-violet-500/35 bg-violet-500/15 text-violet-300'
                    }`}
                  >
                    {isStrength ? (
                      <Dumbbell className="h-3 w-3" />
                    ) : isRunning ? (
                      <Footprints className="h-3 w-3" />
                    ) : (
                      <ActivityIcon className="h-3 w-3" />
                    )}
                    {detail.source === 'garmin' ? 'Garmin Sync' : 'Manual Log'}
                  </span>
                  <span className="rounded-full border border-slate-700 bg-slate-800 px-2.5 py-0.5 text-[11px] text-slate-300">
                    {detail.sport_type}
                  </span>
                </>
              )}
              {ratingBadge && (
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase ${ratingBadge.cls}`}
                >
                  Rating: {ratingBadge.label}
                </span>
              )}
            </div>

            <h3 className="text-lg font-bold text-slate-100">
              {detail?.name ?? 'Memuat Detail Aktivitas...'}
            </h3>
            {detail && (
              <p className="text-xs text-slate-400">
                {formatDateTimeId(detail.start_time)}
                {detail.day_context.matched_planned_title
                  ? ` · Cocok dengan jadwal: ${detail.day_context.matched_planned_title}`
                  : ''}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-800 bg-slate-950 p-2 text-slate-400 transition hover:bg-slate-800 hover:text-slate-100"
            aria-label="Tutup"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
              {error}
            </div>
          )}

          {loadingDetail && !detail ? (
            <div className="space-y-3">
              <div className="h-28 animate-pulse rounded-2xl border border-slate-800 bg-slate-950/70" />
              <div className="h-44 animate-pulse rounded-2xl border border-slate-800 bg-slate-950/70" />
              <div className="h-52 animate-pulse rounded-2xl border border-slate-800 bg-slate-950/70" />
            </div>
          ) : (
            detail && (
              <>
                {/* Core Metrics Grid */}
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {!isStrength && detail.distance_m > 0 && (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                      <div className="text-[11px] text-slate-400">Jarak</div>
                      <div className="mt-1 text-base font-bold text-emerald-400 tabular-nums">
                        {formatDistanceKm(detail.distance_m)}
                      </div>
                    </div>
                  )}

                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                    <div className="text-[11px] text-slate-400">Durasi</div>
                    <div className="mt-1 text-base font-bold text-slate-100 tabular-nums">
                      {formatDuration(detail.duration_sec)}
                    </div>
                    {detail.moving_time_sec != null &&
                      detail.moving_time_sec !== detail.duration_sec && (
                        <div className="text-[10px] text-slate-500">
                          Gerak: {formatDuration(detail.moving_time_sec)}
                        </div>
                      )}
                  </div>

                  {!isStrength && detail.avg_pace_sec_km != null && detail.avg_pace_sec_km > 0 && (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                      <div className="text-[11px] text-slate-400">Pace Rata-rata</div>
                      <div className="mt-1 text-base font-bold text-cyan-300 tabular-nums">
                        {formatPace(detail.avg_pace_sec_km)}
                      </div>
                    </div>
                  )}

                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                    <div className="text-[11px] text-slate-400">Detak Jantung</div>
                    <div className="mt-1 text-base font-bold text-rose-300 tabular-nums">
                      {detail.avg_hr != null ? `${Math.round(detail.avg_hr)} bpm` : '—'}
                    </div>
                    {detail.max_hr != null && (
                      <div className="text-[10px] text-slate-500">Max: {detail.max_hr} bpm</div>
                    )}
                  </div>

                  {detail.calories != null && (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center gap-1 text-[11px] text-slate-400">
                        <Flame className="h-3 w-3 text-amber-400" />
                        Kalori
                      </div>
                      <div className="mt-1 text-base font-bold text-amber-300 tabular-nums">
                        {formatNumberId(detail.calories, 0)} kkal
                      </div>
                    </div>
                  )}

                  {(detail.training_effect_aerobic != null ||
                    detail.training_effect_anaerobic != null) && (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                      <div className="flex items-center gap-1 text-[11px] text-slate-400">
                        <Zap className="h-3 w-3 text-emerald-400" />
                        Training Effect
                      </div>
                      <div className="mt-1 text-sm font-bold text-slate-100 tabular-nums">
                        Aero {detail.training_effect_aerobic?.toFixed(1) ?? '—'} · Anaero{' '}
                        {detail.training_effect_anaerobic?.toFixed(1) ?? '—'}
                      </div>
                      {strDyn('training_effect_label') && (
                        <div className="truncate text-[10px] text-cyan-400">
                          {strDyn('training_effect_label')?.replace(/_/g, ' ')}
                        </div>
                      )}
                    </div>
                  )}

                  {detail.elevation_gain_m != null && detail.elevation_gain_m > 0 && (
                    <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                      <div className="text-[11px] text-slate-400">Elevasi</div>
                      <div className="mt-1 text-sm font-bold text-slate-100 tabular-nums">
                        +{Math.round(detail.elevation_gain_m)} m
                        {numDyn('elevation_loss_m') != null
                          ? ` / -${Math.round(numDyn('elevation_loss_m')!)} m`
                          : ''}
                      </div>
                    </div>
                  )}

                  {isStrength && (
                    <div className="rounded-xl border border-violet-500/30 bg-violet-500/10 p-3">
                      <div className="text-[11px] text-violet-300">Volume Strength</div>
                      <div className="mt-1 text-sm font-bold text-violet-100 tabular-nums">
                        {detail.total_sets} set · {detail.total_reps} reps
                      </div>
                      {detail.total_tonnage_kg > 0 && (
                        <div className="text-[10px] text-amber-300">
                          Tonase: {formatNumberId(detail.total_tonnage_kg, 0)} kg
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* HR Zone Distribution */}
                {detail.hr_zone_distribution.length > 0 && (
                  <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-rose-400">
                        <HeartPulse className="h-3.5 w-3.5" />
                        Distribusi Zona Detak Jantung
                      </div>
                      {detail.aerobic_efficiency != null && (
                        <span className="text-[11px] text-slate-400 tabular-nums">
                          EF: <strong className="text-emerald-300">{detail.aerobic_efficiency.toFixed(3)}</strong>
                          {detail.baseline_aerobic_efficiency != null
                            ? ` (base ${detail.baseline_aerobic_efficiency.toFixed(3)})`
                            : ''}
                        </span>
                      )}
                    </div>

                    {/* Stacked Progress Bar */}
                    <div className="mt-3 flex h-3 w-full overflow-hidden rounded-full bg-slate-900">
                      {detail.hr_zone_distribution.map((z) => (
                        <div
                          key={z.zone}
                          style={{ width: `${Math.max(z.pct, 0)}%` }}
                          className={ZONE_COLOR[z.zone] ?? 'bg-slate-500'}
                          title={`${z.zone} (${z.label}): ${z.pct}%`}
                        />
                      ))}
                    </div>

                    <div className="mt-3 grid grid-cols-5 gap-2 text-center text-[11px] tabular-nums">
                      {detail.hr_zone_distribution.map((z) => (
                        <div
                          key={z.zone}
                          className="rounded-xl border border-slate-800/80 bg-slate-900/70 px-1.5 py-2"
                        >
                          <div className="flex items-center justify-center gap-1 font-bold text-slate-200">
                            <span
                              className={`h-2 w-2 rounded-full ${ZONE_COLOR[z.zone] ?? 'bg-slate-400'}`}
                            />
                            {z.zone}
                          </div>
                          <div className="mt-0.5 font-semibold text-slate-100">{z.pct}%</div>
                          <div className="text-[10px] text-slate-500">
                            {Math.round(z.seconds / 60)}m
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Running Dynamics & Environment */}
                {isRunning &&
                  (numDyn('cadence_spm') != null ||
                    numDyn('ground_contact_time_ms') != null ||
                    numDyn('avg_power_w') != null ||
                    numDyn('max_temp_c') != null ||
                    detail.fastest_splits.split_1k_sec != null) && (
                    <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
                      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
                        <Gauge className="h-3.5 w-3.5" />
                        Dinamika Lari, Splits &amp; Kondisi Lingkungan
                      </div>

                      <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-3 tabular-nums">
                        {numDyn('cadence_spm') != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="text-[10px] text-slate-400">Cadence</div>
                            <div className="font-bold text-slate-100">
                              {Math.round(numDyn('cadence_spm')!)} spm
                            </div>
                          </div>
                        )}
                        {numDyn('stride_length_cm') != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="text-[10px] text-slate-400">Stride Length</div>
                            <div className="font-bold text-slate-100">
                              {numDyn('stride_length_cm')!.toFixed(0)} cm
                            </div>
                          </div>
                        )}
                        {numDyn('ground_contact_time_ms') != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="text-[10px] text-slate-400">Ground Contact</div>
                            <div className="font-bold text-slate-100">
                              {numDyn('ground_contact_time_ms')!.toFixed(0)} ms
                            </div>
                          </div>
                        )}
                        {numDyn('vertical_oscillation_cm') != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="text-[10px] text-slate-400">Vertical Osc.</div>
                            <div className="font-bold text-slate-100">
                              {numDyn('vertical_oscillation_cm')!.toFixed(1)} cm
                            </div>
                          </div>
                        )}
                        {numDyn('avg_power_w') != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="text-[10px] text-slate-400">Running Power</div>
                            <div className="font-bold text-emerald-300">
                              {Math.round(numDyn('avg_power_w')!)} W
                              {numDyn('norm_power_w') != null
                                ? ` (NP ${Math.round(numDyn('norm_power_w')!)} W)`
                                : ''}
                            </div>
                          </div>
                        )}
                        {numDyn('max_temp_c') != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="flex items-center gap-1 text-[10px] text-slate-400">
                              <Thermometer className="h-3 w-3 text-amber-400" />
                              Suhu
                            </div>
                            <div className="font-bold text-amber-300">
                              {numDyn('min_temp_c') != null
                                ? `${numDyn('min_temp_c')!.toFixed(0)}–${numDyn('max_temp_c')!.toFixed(0)}°C`
                                : `${numDyn('max_temp_c')!.toFixed(0)}°C`}
                            </div>
                          </div>
                        )}
                        {numDyn('water_loss_ml') != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="flex items-center gap-1 text-[10px] text-slate-400">
                              <Droplets className="h-3 w-3 text-cyan-400" />
                              Estimasi Keringat
                            </div>
                            <div className="font-bold text-cyan-300">
                              {Math.round(numDyn('water_loss_ml')!)} ml
                            </div>
                          </div>
                        )}
                        {detail.fastest_splits.split_1k_sec != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="text-[10px] text-slate-400">1K Tercepat</div>
                            <div className="font-bold text-emerald-300">
                              {formatSplitDuration(detail.fastest_splits.split_1k_sec)}
                            </div>
                          </div>
                        )}
                        {detail.fastest_splits.split_5k_sec != null && (
                          <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                            <div className="text-[10px] text-slate-400">5K Tercepat</div>
                            <div className="font-bold text-emerald-300">
                              {formatSplitDuration(detail.fastest_splits.split_5k_sec)}
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                  )}

                {/* Strength Breakdown (Manual sets OR Garmin summarizedExerciseSets) */}
                {detail.strength_exercises && detail.strength_exercises.length > 0 && (
                  <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
                    <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-violet-400">
                      <Dumbbell className="h-3.5 w-3.5" />
                      Rincian Gerakan Strength (Manual Log)
                    </div>
                    <div className="mt-3 space-y-2.5">
                      {detail.strength_exercises.map((ex, i) => (
                        <div
                          key={`${ex.exercise_name}-${i}`}
                          className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-xs"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-bold text-violet-200">{ex.exercise_name}</span>
                            <span className="text-amber-300 tabular-nums">
                              1RM {ex.estimated_1rm_kg.toFixed(1)} kg · Vol{' '}
                              {formatNumberId(ex.tonnage_kg, 0)} kg
                            </span>
                          </div>
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {ex.sets.map((s) => (
                              <span
                                key={s.set_no}
                                className="rounded-lg border border-slate-800 bg-slate-950 px-2 py-1 text-[11px] text-slate-200 tabular-nums"
                              >
                                #{s.set_no}: {s.reps}×{s.weight_kg} kg
                                {s.rpe != null ? ` @${s.rpe}` : ''}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {(!detail.strength_exercises || detail.strength_exercises.length === 0) &&
                  detail.garmin_exercise_sets.length > 0 && (
                    <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
                      <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-violet-400">
                        <Dumbbell className="h-3.5 w-3.5" />
                        Ringkasan Gerakan Strength (Garmin)
                      </div>
                      <div className="mt-3 grid gap-2 sm:grid-cols-2">
                        {detail.garmin_exercise_sets.map((gex, idx) => (
                          <div
                            key={`${gex.category}-${idx}`}
                            className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs"
                          >
                            <div>
                              <div className="font-semibold text-violet-200">{gex.category}</div>
                              {gex.duration_sec != null && (
                                <div className="text-[10px] text-slate-500">
                                  Durasi aktif: {formatDuration(gex.duration_sec)}
                                </div>
                              )}
                            </div>
                            <div className="text-right tabular-nums">
                              <div className="font-bold text-slate-100">
                                {gex.sets} set · {gex.reps} rep
                              </div>
                              {gex.max_weight > 0 && (
                                <div className="text-[10px] text-amber-300">
                                  Max {gex.max_weight} kg
                                </div>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                {/* Same-day Health & Load Context */}
                <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-400">
                    <Moon className="h-3.5 w-3.5" />
                    Konteks Pemulihan &amp; Beban pada {detail.day_context.activity_date ?? 'Hari Sesi'}
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2.5 text-xs sm:grid-cols-4 tabular-nums">
                    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] text-slate-400">Tidur / Skor</div>
                      <div className="font-bold text-slate-100">
                        {detail.day_context.sleep_hours != null
                          ? `${detail.day_context.sleep_hours.toFixed(1)}j`
                          : '—'}{' '}
                        {detail.day_context.sleep_score != null
                          ? `(${detail.day_context.sleep_score})`
                          : ''}
                      </div>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] text-slate-400">HRV / RHR</div>
                      <div className="font-bold text-cyan-300">
                        {detail.day_context.hrv_ms != null
                          ? `${detail.day_context.hrv_ms.toFixed(0)} ms`
                          : '—'}{' '}
                        · {detail.day_context.resting_hr ?? '—'} bpm
                      </div>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] text-slate-400">Readiness</div>
                      <div className="font-bold text-emerald-300">
                        {detail.day_context.readiness_score != null
                          ? `${detail.day_context.readiness_score}/100`
                          : '—'}
                      </div>
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-2.5">
                      <div className="text-[10px] text-slate-400">CTL / TSB / ACWR</div>
                      <div className="font-bold text-slate-100">
                        {detail.day_context.ctl?.toFixed(0) ?? '—'} /{' '}
                        {detail.day_context.tsb != null
                          ? detail.day_context.tsb.toFixed(0)
                          : '—'}{' '}
                        / {detail.day_context.acwr?.toFixed(2) ?? '—'}
                      </div>
                    </div>
                  </div>
                </div>

                {/* Quick Deterministic Insights */}
                {detail.quick_insights.length > 0 && (
                  <div className="space-y-2">
                    <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-400">
                      <TrendingUp className="h-3.5 w-3.5" />
                      Insight Otomatis Sesi Ini
                    </div>
                    <div className="space-y-2">
                      {detail.quick_insights.map((ins, i) => (
                        <div
                          key={`${ins.category}-${i}`}
                          className={`rounded-xl border p-3 text-xs ${
                            ins.severity === 'positive'
                              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-100'
                              : ins.severity === 'caution'
                                ? 'border-amber-500/35 bg-amber-500/10 text-amber-100'
                                : 'border-cyan-500/30 bg-cyan-500/10 text-cyan-100'
                          }`}
                        >
                          <div className="flex items-center gap-1.5 font-bold">
                            {ins.severity === 'caution' ? (
                              <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                            ) : (
                              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                            )}
                            {ins.title}
                          </div>
                          <p className="mt-1 leading-relaxed opacity-90">{ins.detail}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* AI Coach Evaluation Card */}
                <div className="rounded-2xl border border-cyan-500/30 bg-gradient-to-br from-slate-950 via-slate-900 to-violet-950/30 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <div className="flex h-8 w-8 items-center justify-center rounded-xl border border-cyan-500/35 bg-cyan-500/15 text-cyan-300">
                        <Bot className="h-4 w-4" />
                      </div>
                      <div>
                        <div className="text-xs font-bold text-cyan-200">
                          Evaluasi AI Coach (Gemini Neon → Claude Supervisor)
                        </div>
                        <div className="text-[11px] text-slate-400">
                          Analisis eksekusi, dampak fisiologis, &amp; langkah pemulihan berikutnya
                        </div>
                      </div>
                    </div>

                    <button
                      type="button"
                      disabled={loadingEval}
                      onClick={handleReEvaluate}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/35 bg-cyan-500/10 px-3 py-1.5 text-[11px] font-semibold text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3 w-3 ${loadingEval ? 'animate-spin' : ''}`} />
                      {loadingEval ? 'Mengevaluasi...' : 'Evaluasi Ulang'}
                    </button>
                  </div>

                  {loadingEval && !evaluation ? (
                    <div className="space-y-2 py-2">
                      <div className="h-5 w-2/3 animate-pulse rounded bg-slate-800" />
                      <div className="h-16 animate-pulse rounded-xl bg-slate-800/70" />
                    </div>
                  ) : (
                    evaluation && (
                      <div className="space-y-3 text-xs">
                        <div className="flex items-center gap-2 text-sm font-bold text-slate-100">
                          <Sparkles className="h-4 w-4 shrink-0 text-amber-400" />
                          {evaluation.headline}
                        </div>

                        <p className="leading-relaxed text-slate-200">
                          {evaluation.execution_summary}
                        </p>

                        <div className="grid gap-2.5 sm:grid-cols-2">
                          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                            <div className="text-[10px] font-semibold uppercase tracking-wider text-emerald-400">
                              Dampak Fisiologis
                            </div>
                            <p className="mt-1 leading-relaxed text-slate-300">
                              {evaluation.physiological_impact}
                            </p>
                          </div>
                          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                            <div className="text-[10px] font-semibold uppercase tracking-wider text-cyan-400">
                              Biomekanik / Catatan Strength
                            </div>
                            <p className="mt-1 leading-relaxed text-slate-300">
                              {evaluation.biomechanics_or_strength_notes}
                            </p>
                          </div>
                        </div>

                        <div className="grid gap-2.5 sm:grid-cols-2">
                          <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-3">
                            <div className="font-bold text-emerald-300">Poin Kuat</div>
                            <ul className="mt-1.5 space-y-1 text-slate-300">
                              {evaluation.strengths.map((s, idx) => (
                                <li key={idx}>• {s}</li>
                              ))}
                            </ul>
                          </div>
                          <div className="rounded-xl border border-amber-500/25 bg-amber-500/5 p-3">
                            <div className="font-bold text-amber-300">Peluang Optimasi</div>
                            <ul className="mt-1.5 space-y-1 text-slate-300">
                              {evaluation.improvements.map((imp, idx) => (
                                <li key={idx}>• {imp}</li>
                              ))}
                            </ul>
                          </div>
                        </div>

                        <div className="rounded-xl border border-violet-500/30 bg-violet-500/10 p-3 text-violet-100">
                          <div className="font-bold text-violet-200">
                            Rekomendasi Pemulihan &amp; Sesi Berikutnya
                          </div>
                          <p className="mt-1 leading-relaxed">{evaluation.recovery_and_next_step}</p>
                        </div>

                        <SupervisorBadge review={evaluation.supervisor_review} compact />
                      </div>
                    )
                  )}
                </div>
              </>
            )
          )}
        </div>
      </aside>
    </div>
  )
}

export default ActivityDetailDrawer

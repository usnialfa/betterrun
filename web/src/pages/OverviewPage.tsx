import { useCallback, useEffect, useState } from 'react'
import {
  Activity as ActivityIcon,
  ArrowRight,
  Bot,
  CalendarCheck2,
  CheckCircle2,
  Clock,
  Dumbbell,
  Footprints,
  HeartPulse,
  Moon,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from 'lucide-react'
import { api } from '../api/client'
import { ReadinessGauge, type ReadinessSubMetric } from '../components/ReadinessGauge'
import { ActivityDetailDrawer } from '../components/ActivityDetailDrawer'
import { SupervisorBadge } from '../components/SupervisorBadge'
import { WorkoutDetailDrawer } from '../components/WorkoutDetailDrawer'
import type {
  DashboardOverview,
  PlannedWorkout,
  TodayAdaptation,
} from '../types/api'
import {
  formatDateId,
  formatDateTimeId,
  formatDistanceKm,
  formatDuration,
  formatNumberId,
  formatPace,
} from '../utils/format'

interface OverviewPageProps {
  onNavigate: (tab: string) => void
  onOpenLogModal: () => void
  refreshKey?: number
}

const ADAPT_STATUS_STYLE: Record<TodayAdaptation['status'], { label: string; cls: string }> = {
  go: {
    label: 'Lanjut Sesuai Rencana',
    cls: 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300',
  },
  caution: {
    label: 'Kontrol Intensitas',
    cls: 'border-amber-500/35 bg-amber-500/15 text-amber-300',
  },
  adapt: {
    label: 'Menu Diadaptasi',
    cls: 'border-cyan-500/35 bg-cyan-500/15 text-cyan-300',
  },
}

const WORKOUT_STATUS_LABEL: Record<PlannedWorkout['status'], string> = {
  planned: 'Terjadwal',
  completed: 'Selesai',
  skipped: 'Dilewati',
  adapted: 'Diadaptasi',
}

export function OverviewPage({ onNavigate, onOpenLogModal, refreshKey = 0 }: OverviewPageProps) {
  const [overview, setOverview] = useState<DashboardOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [adapting, setAdapting] = useState(false)
  const [adaptError, setAdaptError] = useState<string | null>(null)
  const [adaptation, setAdaptation] = useState<TodayAdaptation | null>(null)
  const [syncing, setSyncing] = useState(false)
  const [syncNotice, setSyncNotice] = useState<string | null>(null)
  const [selectedWorkout, setSelectedWorkout] = useState<PlannedWorkout | null>(null)
  const [selectedActivityId, setSelectedActivityId] = useState<number | null>(null)

  const loadOverview = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.getOverview()
      setOverview(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat ringkasan dasbor.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadOverview()
  }, [loadOverview, refreshKey])

  const handleAdaptToday = async () => {
    setAdapting(true)
    setAdaptError(null)
    try {
      const res = await api.adaptToday()
      setAdaptation(res)
      if (res.adapted_workouts.length > 0) {
        setOverview((prev) =>
          prev
            ? {
                ...prev,
                today_workouts: res.adapted_workouts,
                readiness_score: res.readiness_score ?? prev.readiness_score,
              }
            : prev,
        )
      } else {
        await loadOverview()
      }
    } catch (err) {
      setAdaptError(err instanceof Error ? err.message : 'Gagal mengadaptasi menu hari ini.')
    } finally {
      setAdapting(false)
    }
  }

  const handleQuickSync = async () => {
    if (!overview?.garmin_status.has_garmin_key) {
      onNavigate('settings')
      return
    }
    setSyncing(true)
    setSyncNotice(null)
    try {
      const res = await api.syncGarmin(14)
      setSyncNotice(res.message || `Sinkronisasi selesai (${res.activities} aktivitas).`)
      await loadOverview()
    } catch (err) {
      setSyncNotice(err instanceof Error ? err.message : 'Gagal sinkronisasi Garmin.')
    } finally {
      setSyncing(false)
    }
  }

  const handleWorkoutUpdated = (updated: PlannedWorkout) => {
    setSelectedWorkout(updated)
    setOverview((prev) =>
      prev
        ? {
            ...prev,
            today_workouts: prev.today_workouts.map((w) => (w.id === updated.id ? updated : w)),
          }
        : prev,
    )
  }

  if (loading && !overview) {
    return (
      <div className="space-y-6">
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="h-80 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60 lg:col-span-4" />
          <div className="h-80 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60 lg:col-span-8" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div
              key={i}
              className="h-28 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60"
            />
          ))}
        </div>
      </div>
    )
  }

  if (error && !overview) {
    return (
      <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-6 text-center">
        <p className="text-sm font-medium text-rose-200">{error}</p>
        <button
          type="button"
          onClick={() => void loadOverview()}
          className="mt-3 inline-flex items-center gap-2 rounded-xl bg-rose-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-rose-400"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Coba Lagi
        </button>
      </div>
    )
  }

  if (!overview) return null

  const { latest_health: health, latest_load: load, profile, compliance, garmin_status } = overview
  const todayWorkouts = overview.today_workouts ?? []

  const sleepHours =
    health?.sleep_duration_sec != null ? (health.sleep_duration_sec / 3600).toFixed(1) : null
  const subMetrics: ReadinessSubMetric[] = [
    {
      label: 'Tidur',
      value:
        sleepHours != null
          ? `${sleepHours}j (${health?.sleep_score ?? '—'})`
          : health?.sleep_score != null
            ? `Skor ${health.sleep_score}`
            : '—',
      tone:
        (health?.sleep_score ?? 0) >= 75
          ? 'emerald'
          : (health?.sleep_score ?? 0) >= 55
            ? 'amber'
            : 'slate',
    },
    {
      label: 'HRV',
      value: health?.hrv_overnight_ms != null ? `${Math.round(health.hrv_overnight_ms)} ms` : '—',
      tone: 'cyan',
    },
    {
      label: 'Body Battery',
      value:
        health?.body_battery_highest != null
          ? `${health.body_battery_highest}`
          : overview.readiness_factors.body_battery != null
            ? String(overview.readiness_factors.body_battery)
            : '—',
      tone: 'emerald',
    },
    {
      label: 'TSB / ACWR',
      value:
        load != null
          ? `${load.tsb >= 0 ? '+' : ''}${load.tsb.toFixed(1)} · ${load.acwr != null ? load.acwr.toFixed(2) : '—'}`
          : '—',
      tone:
        load?.acwr != null && load.acwr > 1.5
          ? 'rose'
          : load?.acwr != null && load.acwr >= 0.8 && load.acwr <= 1.3
            ? 'emerald'
            : 'amber',
    },
  ]

  const acwrVal = load?.acwr
  const acwrState =
    acwrVal == null
      ? { label: '—', cls: 'text-slate-400' }
      : acwrVal > 1.5
        ? { label: 'Tinggi (>1.5)', cls: 'text-rose-400' }
        : acwrVal >= 0.8 && acwrVal <= 1.3
          ? { label: 'Sweet Spot', cls: 'text-emerald-400' }
          : { label: 'Di Bawah Optimal', cls: 'text-amber-400' }

  return (
    <div className="space-y-6">
      {/* Hero Row */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <ReadinessGauge
            score={overview.readiness_score}
            factors={overview.readiness_factors}
            subMetrics={subMetrics}
            title={`Halo, ${profile.name}`}
            subtitle="Kesiapan Hybrid Hari Ini"
          />
        </div>

        {/* Menu Hybrid Hari Ini */}
        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/80 p-5 lg:col-span-8">
          <div className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-emerald-400">
                  <CalendarCheck2 className="h-3.5 w-3.5" />
                  Menu Hybrid Hari Ini
                </div>
                <h2 className="mt-0.5 text-lg font-bold text-slate-100">
                  {todayWorkouts.length > 0
                    ? `${todayWorkouts.length} Sesi Terjadwal Hari Ini`
                    : 'Hari Pemulihan / Belum Ada Jadwal'}
                </h2>
              </div>

              <button
                type="button"
                disabled={adapting}
                onClick={handleAdaptToday}
                className="inline-flex items-center gap-2 rounded-xl border border-cyan-500/40 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/25 disabled:opacity-50"
              >
                <Bot className={`h-4 w-4 text-cyan-400 ${adapting ? 'animate-spin' : ''}`} />
                {adapting
                  ? 'Menyesuaikan Menu...'
                  : 'Adaptasi Menu Hari Ini (Gemini Neon -> Claude)'}
              </button>
            </div>

            {adaptError && (
              <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-300">
                {adaptError}
              </div>
            )}

            {todayWorkouts.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-950/60 p-6 text-center">
                <p className="text-sm font-medium text-slate-300">
                  Rest Day atau belum ada program hybrid aktif untuk hari ini.
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Buat program periodisasi Lari + Strength di Coach Studio atau catat latihan manual.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2.5">
                  <button
                    type="button"
                    onClick={() => onNavigate('coach')}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Buka AI Coach Studio
                  </button>
                  <button
                    type="button"
                    onClick={onOpenLogModal}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-700"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Catat Latihan
                  </button>
                </div>
              </div>
            ) : (
              <div className="grid gap-3 md:grid-cols-2">
                {todayWorkouts.map((w) => {
                  const isStrength = w.domain === 'strength'
                  const isRunning = w.domain === 'running'
                  return (
                    <button
                      key={w.id}
                      type="button"
                      onClick={() => setSelectedWorkout(w)}
                      className={`group flex flex-col justify-between rounded-2xl border p-4 text-left transition ${
                        isStrength
                          ? 'border-violet-500/30 bg-violet-500/5 hover:border-violet-400/50 hover:bg-violet-500/10'
                          : isRunning
                            ? 'border-emerald-500/30 bg-emerald-500/5 hover:border-emerald-400/50 hover:bg-emerald-500/10'
                            : 'border-slate-800 bg-slate-950/70 hover:border-slate-700'
                      }`}
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                              isStrength
                                ? 'border-violet-500/35 bg-violet-500/15 text-violet-300'
                                : isRunning
                                  ? 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                                  : 'border-cyan-500/35 bg-cyan-500/15 text-cyan-300'
                            }`}
                          >
                            {isStrength ? (
                              <Dumbbell className="h-3 w-3" />
                            ) : (
                              <Footprints className="h-3 w-3" />
                            )}
                            {isStrength ? 'Strength' : isRunning ? 'Lari' : w.domain}
                          </span>
                          <span className="text-[11px] font-medium text-slate-400">
                            {WORKOUT_STATUS_LABEL[w.status] ?? w.status}
                          </span>
                        </div>

                        <h3 className="mt-2 text-sm font-bold text-slate-100 group-hover:text-white">
                          {w.title}
                        </h3>
                        <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-400">
                          {w.description}
                        </p>
                      </div>

                      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-2.5 text-[11px] text-slate-300">
                        {w.target_distance_km != null && (
                          <span className="rounded-md bg-slate-950 px-2 py-0.5 font-semibold text-emerald-300 tabular-nums">
                            {w.target_distance_km} km
                          </span>
                        )}
                        {w.target_duration_min != null && (
                          <span className="rounded-md bg-slate-950 px-2 py-0.5 font-semibold tabular-nums">
                            {w.target_duration_min} mnt
                          </span>
                        )}
                        {w.target_pace_min_sec_km != null && (
                          <span className="rounded-md bg-slate-950 px-2 py-0.5 font-semibold text-cyan-300 tabular-nums">
                            {formatPace(w.target_pace_min_sec_km)}
                          </span>
                        )}
                        {w.strength_prescription && w.strength_prescription.length > 0 && (
                          <span className="rounded-md bg-slate-950 px-2 py-0.5 font-semibold text-violet-300">
                            {w.strength_prescription.length} gerakan
                          </span>
                        )}
                        <span className="ml-auto inline-flex items-center gap-1 text-slate-400 group-hover:text-slate-200">
                          Detail <ArrowRight className="h-3 w-3" />
                        </span>
                      </div>
                    </button>
                  )
                })}
              </div>
            )}

            {/* Today Adaptation Output */}
            {adaptation && (
              <div className="space-y-3 rounded-2xl border border-cyan-500/30 bg-slate-950/80 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                        ADAPT_STATUS_STYLE[adaptation.status].cls
                      }`}
                    >
                      {ADAPT_STATUS_STYLE[adaptation.status].label}
                    </span>
                    <span className="text-sm font-bold text-slate-100">{adaptation.headline}</span>
                  </div>
                </div>
                <p className="text-xs leading-relaxed text-slate-300">{adaptation.advice}</p>
                <SupervisorBadge review={adaptation.supervisor_review} compact />
              </div>
            )}
          </div>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Volume Lari 7 Hari</span>
            <Footprints className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-emerald-400 tabular-nums">
            {load ? `${load.weekly_run_km.toFixed(1)} km` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Baseline mingguan: {profile.baseline_weekly_km.toFixed(1)} km
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Tonnage & Sesi Strength 7 Hari</span>
            <Dumbbell className="h-4 w-4 text-violet-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-violet-300 tabular-nums">
            {load ? `${formatNumberId(load.weekly_tonnage_kg, 0)} kg` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {load ? `${load.weekly_strength_sessions} sesi strength minggu ini` : 'Belum ada data'}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Fitness (CTL) / Form (TSB) / ACWR</span>
            <TrendingUp className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 tabular-nums">
            <span className="text-2xl font-extrabold text-cyan-300">
              {load ? load.ctl.toFixed(0) : '—'}
            </span>
            <span className="text-sm font-semibold text-slate-300">
              / {load ? `${load.tsb >= 0 ? '+' : ''}${load.tsb.toFixed(1)}` : '—'}
            </span>
            <span className={`ml-auto text-sm font-bold ${acwrState.cls}`}>
              {acwrVal != null ? acwrVal.toFixed(2) : '—'}
            </span>
          </div>
          <div className="mt-1 text-xs text-slate-400">
            Status ACWR: <span className={acwrState.cls}>{acwrState.label}</span>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>HRV Semalam & Sleep Score</span>
            <Moon className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 flex items-baseline gap-2 tabular-nums">
            <span className="text-2xl font-extrabold text-slate-100">
              {health?.hrv_overnight_ms != null ? `${Math.round(health.hrv_overnight_ms)} ms` : '—'}
            </span>
            <span className="ml-auto rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-xs font-semibold text-emerald-300">
              Skor {health?.sleep_score ?? '—'}
            </span>
          </div>
          <div className="mt-1 flex items-center gap-2 text-xs text-slate-400">
            <HeartPulse className="h-3.5 w-3.5 text-rose-400" />
            <span>RHR: {health?.resting_hr ?? profile.resting_hr} bpm</span>
            {health?.hrv_status && <span>· {health.hrv_status}</span>}
          </div>
        </div>
      </div>

      {/* Bottom Grid: Compliance + Recent Activities + Quick Actions */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left 8 cols */}
        <div className="space-y-5 lg:col-span-8">
          {/* Compliance & Baseline */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-bold text-slate-100">
                  Kepatuhan Program & Baseline Garmin
                </h3>
                <p className="text-xs text-slate-400">
                  {compliance ? compliance.plan_name : 'Ringkasan baseline fisiologis dari riwayat aktivitas'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('evaluation')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 hover:text-emerald-300"
              >
                Analisis PMC & Evaluasi
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            {compliance && (
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Sesi Lari</span>
                    <span className="font-bold text-emerald-400 tabular-nums">
                      {compliance.run_compliance_pct.toFixed(0)}%
                    </span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-emerald-400"
                      style={{ width: `${Math.min(100, compliance.run_compliance_pct)}%` }}
                    />
                  </div>
                  <div className="mt-1.5 text-[11px] text-slate-400 tabular-nums">
                    {compliance.completed_runs} / {compliance.planned_runs} sesi
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Volume Lari</span>
                    <span className="font-bold text-cyan-400 tabular-nums">
                      {compliance.km_compliance_pct.toFixed(0)}%
                    </span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-cyan-400"
                      style={{ width: `${Math.min(100, compliance.km_compliance_pct)}%` }}
                    />
                  </div>
                  <div className="mt-1.5 text-[11px] text-slate-400 tabular-nums">
                    {compliance.actual_run_km.toFixed(1)} / {compliance.planned_run_km.toFixed(1)} km
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                  <div className="flex items-center justify-between text-xs text-slate-400">
                    <span>Sesi Strength</span>
                    <span className="font-bold text-violet-400 tabular-nums">
                      {compliance.strength_compliance_pct.toFixed(0)}%
                    </span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full rounded-full bg-violet-400"
                      style={{ width: `${Math.min(100, compliance.strength_compliance_pct)}%` }}
                    />
                  </div>
                  <div className="mt-1.5 text-[11px] text-slate-400 tabular-nums">
                    {compliance.completed_strength_sessions} / {compliance.planned_strength_sessions}{' '}
                    sesi
                  </div>
                </div>
              </div>
            )}

            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-3">
                <div className="text-[11px] text-slate-400">Estimasi VDOT</div>
                <div className="mt-1 text-base font-bold text-emerald-300 tabular-nums">
                  {profile.vdot_estimate.toFixed(1)}
                </div>
              </div>
              <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-3">
                <div className="text-[11px] text-slate-400">VO2max</div>
                <div className="mt-1 text-base font-bold text-cyan-300 tabular-nums">
                  {profile.vo2max != null ? profile.vo2max.toFixed(1) : '—'}
                </div>
              </div>
              <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-3">
                <div className="text-[11px] text-slate-400">Long Run Terpanjang</div>
                <div className="mt-1 text-base font-bold text-slate-100 tabular-nums">
                  {profile.longest_recent_run_km.toFixed(1)} km
                </div>
              </div>
              <div className="rounded-xl border border-slate-800/80 bg-slate-950/50 p-3">
                <div className="text-[11px] text-slate-400">HRV Baseline</div>
                <div className="mt-1 text-base font-bold text-slate-100 tabular-nums">
                  {profile.hrv_baseline_ms != null ? `${Math.round(profile.hrv_baseline_ms)} ms` : '—'}
                </div>
              </div>
            </div>
          </div>

          {/* Recent Activities */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-100">Aktivitas Terbaru</h3>
              <button
                type="button"
                onClick={() => onNavigate('activities')}
                className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 hover:text-emerald-300"
              >
                Lihat Semua
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            {overview.recent_activities.length === 0 ? (
              <p className="mt-4 text-xs text-slate-400">
                Belum ada aktivitas tercatat. Catat latihan manual atau muat data simulasi di Pengaturan Garmin.
              </p>
            ) : (
              <div className="mt-3 divide-y divide-slate-800/80">
                {overview.recent_activities.slice(0, 6).map((act) => {
                  const isStr = act.category === 'strength'
                  return (
                    <div
                      key={act.id}
                      role="button"
                      tabIndex={0}
                      onClick={() => setSelectedActivityId(act.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          setSelectedActivityId(act.id)
                        }
                      }}
                      className="flex cursor-pointer flex-wrap items-center justify-between gap-3 rounded-xl px-2 py-3 transition first:pt-2 last:pb-2 hover:bg-slate-800/40"
                    >
                      <div className="flex items-center gap-3">
                        <div
                          className={`flex h-9 w-9 items-center justify-center rounded-xl border ${
                            isStr
                              ? 'border-violet-500/30 bg-violet-500/15 text-violet-300'
                              : act.category === 'running'
                                ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300'
                                : 'border-cyan-500/30 bg-cyan-500/15 text-cyan-300'
                          }`}
                        >
                          {isStr ? (
                            <Dumbbell className="h-4 w-4" />
                          ) : act.category === 'running' ? (
                            <Footprints className="h-4 w-4" />
                          ) : (
                            <ActivityIcon className="h-4 w-4" />
                          )}
                        </div>
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-sm font-semibold text-slate-100">{act.name}</span>
                            <span
                              className={`rounded-full px-1.5 py-0.5 text-[10px] font-semibold uppercase ${
                                act.source === 'garmin'
                                  ? 'bg-cyan-500/15 text-cyan-300'
                                  : 'bg-slate-800 text-slate-300'
                              }`}
                            >
                              {act.source}
                            </span>
                          </div>
                          <div className="text-xs text-slate-400">
                            {formatDateId(act.start_time)} · {formatDuration(act.duration_sec)}
                          </div>
                        </div>
                      </div>

                      <div className="text-right text-xs tabular-nums">
                        {isStr ? (
                          <>
                            <div className="font-bold text-violet-300">
                              {formatNumberId(act.total_tonnage_kg, 0)} kg tonnage
                            </div>
                            <div className="text-slate-400">
                              {act.total_sets} set · {act.total_reps} reps
                            </div>
                          </>
                        ) : (
                          <>
                            <div className="font-bold text-emerald-300">
                              {formatDistanceKm(act.distance_m)}
                            </div>
                            <div className="text-slate-400">
                              {act.avg_pace_sec_km ? formatPace(act.avg_pace_sec_km) : ''}
                              {act.avg_hr ? ` · ${Math.round(act.avg_hr)} bpm` : ''}
                            </div>
                          </>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right 4 cols: Quick Actions & Supervisor Logs */}
        <div className="space-y-5 lg:col-span-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
            <h3 className="text-base font-bold text-slate-100">Aksi Cepat</h3>
            <div className="mt-3 space-y-2.5">
              <button
                type="button"
                onClick={onOpenLogModal}
                className="flex w-full items-center justify-between rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-bold text-slate-950 transition hover:bg-emerald-400"
              >
                <span className="inline-flex items-center gap-2">
                  <Plus className="h-4 w-4" />
                  + Catat Latihan
                </span>
                <ArrowRight className="h-4 w-4" />
              </button>

              <button
                type="button"
                disabled={syncing}
                onClick={handleQuickSync}
                className="flex w-full items-center justify-between rounded-xl border border-cyan-500/35 bg-cyan-500/10 px-4 py-2.5 text-sm font-semibold text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-50"
              >
                <span className="inline-flex items-center gap-2">
                  <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
                  {syncing ? 'Menyinkronkan Garmin...' : 'Sync Garmin'}
                </span>
                <span className="text-[11px] text-cyan-400">
                  {garmin_status.is_connected ? '14 Hari' : 'Setup'}
                </span>
              </button>

              <button
                type="button"
                onClick={() => onNavigate('coach')}
                className="flex w-full items-center justify-between rounded-xl border border-violet-500/35 bg-violet-500/10 px-4 py-2.5 text-sm font-semibold text-violet-200 transition hover:bg-violet-500/20"
              >
                <span className="inline-flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-amber-400" />
                  Buka AI Coach
                </span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>

            {syncNotice && (
              <div className="mt-3 rounded-xl border border-cyan-500/30 bg-cyan-500/10 px-3 py-2 text-xs text-cyan-200">
                {syncNotice}
              </div>
            )}

            <div className="mt-4 flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2
                  className={`h-3.5 w-3.5 ${
                    garmin_status.is_connected ? 'text-emerald-400' : 'text-slate-500'
                  }`}
                />
                {garmin_status.is_connected ? 'Garmin Terhubung' : 'Mode Simulasi / Offline'}
              </span>
              <span className="inline-flex items-center gap-1 text-[11px]">
                <Clock className="h-3 w-3" />
                {garmin_status.last_synced_at
                  ? formatDateTimeId(garmin_status.last_synced_at)
                  : 'Belum sync'}
              </span>
            </div>
          </div>

          {/* Recent Multi-Agent Audit Trail */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-amber-400" />
                <h3 className="text-sm font-bold text-slate-100">Audit Multi-Agent Terbaru</h3>
              </div>
              <button
                type="button"
                onClick={() => onNavigate('coach')}
                className="text-xs font-semibold text-violet-300 hover:text-violet-200"
              >
                Log Lengkap
              </button>
            </div>

            {overview.recent_agent_logs.length === 0 ? (
              <p className="mt-3 text-xs text-slate-400">
                Belum ada log eksekusi AI Coach. Coba adaptasi menu atau buat program hybrid.
              </p>
            ) : (
              <div className="mt-3 space-y-2.5">
                {overview.recent_agent_logs.slice(0, 3).map((log) => (
                  <div
                    key={log.id}
                    className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-slate-200">{log.task_name}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          log.verdict === 'approved'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : 'bg-amber-500/15 text-amber-300'
                        }`}
                      >
                        {log.verdict === 'approved' ? 'Approved' : 'Revised'}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-1.5 text-[11px] text-slate-400">
                      <span className="text-cyan-300">{log.worker_model}</span>
                      <span>→</span>
                      <span className="text-violet-300">Claude Manager</span>
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-[11px] text-slate-400">
                      {log.supervisor_notes}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <WorkoutDetailDrawer
        workout={selectedWorkout}
        onClose={() => setSelectedWorkout(null)}
        onUpdated={handleWorkoutUpdated}
      />

      <ActivityDetailDrawer
        activityId={selectedActivityId}
        onClose={() => setSelectedActivityId(null)}
      />
    </div>
  )
}

export default OverviewPage

import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity as ActivityIcon,
  ChevronDown,
  ChevronUp,
  Dumbbell,
  Footprints,
  Plus,
  Trash2,
  Trophy,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import { ActivityDetailDrawer } from '../components/ActivityDetailDrawer'
import type { Activity, StrengthAnalytics } from '../types/api'
import {
  formatDateTimeId,
  formatDistanceKm,
  formatDuration,
  formatNumberId,
  formatPace,
} from '../utils/format'

interface ActivitiesStrengthPageProps {
  onOpenLogModal: () => void
  refreshKey: number
}

type CategoryFilter = 'all' | 'running' | 'strength' | 'other'
type RangeDays = 30 | 60 | 90

const FILTER_TABS: Array<{ id: CategoryFilter; label: string }> = [
  { id: 'all', label: 'Semua' },
  { id: 'running', label: 'Lari' },
  { id: 'strength', label: 'Strength' },
  { id: 'other', label: 'Lainnya' },
]

const RANGE_OPTIONS: Array<{ days: RangeDays; label: string }> = [
  { days: 30, label: '30H' },
  { days: 60, label: '60H' },
  { days: 90, label: '90H' },
]

export function ActivitiesStrengthPage({
  onOpenLogModal,
  refreshKey,
}: ActivitiesStrengthPageProps) {
  const [filter, setFilter] = useState<CategoryFilter>('all')
  const [days, setDays] = useState<RangeDays>(60)
  const [activities, setActivities] = useState<Activity[]>([])
  const [strengthStats, setStrengthStats] = useState<StrengthAnalytics | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [expandedStrengthIds, setExpandedStrengthIds] = useState<Record<number, boolean>>({})
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [selectedActivityId, setSelectedActivityId] = useState<number | null>(null)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const apiCategory = filter === 'running' || filter === 'strength' ? filter : 'all'
      const [acts, str] = await Promise.all([
        api.getActivities({ category: apiCategory, days }),
        api.getStrengthAnalytics(days),
      ])
      setActivities(acts)
      setStrengthStats(str)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat aktivitas & analitik strength.')
    } finally {
      setLoading(false)
    }
  }, [filter, days])

  useEffect(() => {
    void loadData()
  }, [loadData, refreshKey])

  const displayedActivities = useMemo(() => {
    if (filter === 'other') {
      return activities.filter((a) => a.category !== 'running' && a.category !== 'strength')
    }
    return activities
  }, [activities, filter])

  const toggleExpandStrength = (id: number) => {
    setExpandedStrengthIds((prev) => ({ ...prev, [id]: !prev[id] }))
  }

  const handleDelete = async (id: number) => {
    setDeletingId(id)
    try {
      await api.deleteActivity(id)
      setConfirmDeleteId(null)
      await loadData()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal menghapus aktivitas.')
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100">Aktivitas & Strength Log</h2>
          <p className="text-xs text-slate-400">
            Riwayat sesi Garmin & manual beserta analitik beban otot dan estimasi 1RM
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex rounded-xl border border-slate-800 bg-slate-950 p-1">
            {FILTER_TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  filter === tab.id
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <div className="flex rounded-xl border border-slate-800 bg-slate-950 p-1">
            {RANGE_OPTIONS.map((opt) => (
              <button
                key={opt.days}
                type="button"
                onClick={() => setDays(opt.days)}
                className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                  days === opt.days
                    ? 'bg-cyan-500/20 text-cyan-300'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onOpenLogModal}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-bold text-slate-950 transition hover:bg-emerald-400"
          >
            <Plus className="h-4 w-4" />
            + Catat Latihan / Strength
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Strength Analytics Panel */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-violet-400">
                <Dumbbell className="h-3.5 w-3.5" />
                Analitik Tonnage Strength
              </div>
              <h3 className="mt-0.5 text-base font-bold text-slate-100">
                Volume Beban Mingguan ({days} Hari)
              </h3>
            </div>
            {strengthStats && (
              <div className="flex gap-3 text-xs tabular-nums">
                <span className="rounded-full border border-violet-500/30 bg-violet-500/10 px-3 py-1 font-semibold text-violet-300">
                  {strengthStats.total_sessions} Sesi
                </span>
                <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 font-semibold text-amber-300">
                  {formatNumberId(strengthStats.total_tonnage_kg, 0)} kg Total
                </span>
              </div>
            )}
          </div>

          <div className="mt-4 h-64 w-full">
            {strengthStats && strengthStats.weekly_tonnage.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={strengthStats.weekly_tonnage}
                  margin={{ top: 8, right: 8, left: -10, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                  <XAxis
                    dataKey="week_label"
                    stroke="#64748b"
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis
                    stroke="#64748b"
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={(v: number) => `${v}kg`}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '12px',
                      fontSize: '12px',
                      color: '#f1f5f9',
                    }}
                    formatter={(value, name) => {
                      const num = typeof value === 'number' ? value : Number(value ?? 0)
                      if (name === 'tonnage_kg') {
                        return [`${formatNumberId(num, 0)} kg`, 'Tonnage']
                      }
                      return [`${num} sesi`, 'Sesi']
                    }}
                  />
                  <Bar
                    dataKey="tonnage_kg"
                    name="tonnage_kg"
                    fill="#a78bfa"
                    radius={[6, 6, 0, 0]}
                    maxBarSize={44}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-950/50 text-xs text-slate-500">
                Belum ada data tonnage strength pada rentang waktu ini.
              </div>
            )}
          </div>
        </div>

        {/* Exercise PR Cards */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5 lg:col-span-5">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-400">
            <Trophy className="h-3.5 w-3.5" />
            Rekor Pribadi Gerakan (PR)
          </div>
          <h3 className="mt-0.5 text-base font-bold text-slate-100">
            Estimasi 1RM & Beban Puncak
          </h3>

          {!strengthStats || strengthStats.exercise_prs.length === 0 ? (
            <div className="mt-4 flex h-52 items-center justify-center rounded-xl border border-dashed border-slate-800 bg-slate-950/50 p-4 text-center text-xs text-slate-500">
              Catat sesi strength untuk melihat perhitungan estimasi 1RM dan rekor beban terbaik.
            </div>
          ) : (
            <div className="mt-4 max-h-64 space-y-2.5 overflow-y-auto pr-1">
              {strengthStats.exercise_prs.map((pr, idx) => (
                <div
                  key={`${pr.exercise_name}-${idx}`}
                  className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-bold text-slate-100">{pr.exercise_name}</div>
                      <div className="text-[11px] uppercase tracking-wider text-slate-400">
                        {pr.muscle_group.replace(/_/g, ' ')}
                      </div>
                    </div>
                    <div className="text-right tabular-nums">
                      <div className="text-sm font-extrabold text-amber-300">
                        1RM {pr.best_1rm_kg.toFixed(1)} kg
                      </div>
                      <div className="text-[11px] text-slate-400">
                        Top: {pr.best_weight_kg.toFixed(1)} kg · Total{' '}
                        {formatNumberId(pr.total_tonnage_kg, 0)} kg
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Activity Feed */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-slate-100">
            Daftar Aktivitas ({displayedActivities.length})
          </h3>
        </div>

        {loading && displayedActivities.length === 0 ? (
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <div
                key={i}
                className="h-24 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60"
              />
            ))}
          </div>
        ) : displayedActivities.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-800 bg-slate-900/50 p-8 text-center">
            <p className="text-sm font-medium text-slate-300">
              Tidak ada aktivitas pada filter & rentang waktu ini.
            </p>
            <button
              type="button"
              onClick={onOpenLogModal}
              className="mt-3 inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400"
            >
              <Plus className="h-4 w-4" />
              Catat Latihan Baru
            </button>
          </div>
        ) : (
          displayedActivities.map((act) => {
            const isStrength = act.category === 'strength'
            const isRunning = act.category === 'running'
            const hasSets = Boolean(act.strength_exercises && act.strength_exercises.length > 0)
            const isExpanded = Boolean(expandedStrengthIds[act.id])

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
                className="group cursor-pointer rounded-2xl border border-slate-800 bg-slate-900/80 p-4 transition hover:border-cyan-500/45 hover:bg-slate-900"
              >
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="flex items-start gap-3">
                    <div
                      className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${
                        isStrength
                          ? 'border-violet-500/35 bg-violet-500/15 text-violet-300'
                          : isRunning
                            ? 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                            : 'border-cyan-500/35 bg-cyan-500/15 text-cyan-300'
                      }`}
                    >
                      {isStrength ? (
                        <Dumbbell className="h-5 w-5" />
                      ) : isRunning ? (
                        <Footprints className="h-5 w-5" />
                      ) : (
                        <ActivityIcon className="h-5 w-5" />
                      )}
                    </div>

                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <h4 className="text-sm font-bold text-slate-100">{act.name}</h4>
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                            act.source === 'garmin'
                              ? 'border-cyan-500/30 bg-cyan-500/10 text-cyan-300'
                              : 'border-violet-500/30 bg-violet-500/10 text-violet-300'
                          }`}
                        >
                          {act.source === 'garmin' ? 'Garmin Sync' : 'Manual Log'}
                        </span>
                        <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] text-slate-300">
                          {act.sport_type}
                        </span>
                        <span className="rounded-full border border-cyan-500/20 bg-cyan-500/5 px-2 py-0.5 text-[10px] font-medium text-cyan-300 opacity-80 transition group-hover:opacity-100">
                          Detail &amp; Evaluasi →
                        </span>
                      </div>

                      <div className="mt-1 text-xs text-slate-400">
                        {formatDateTimeId(act.start_time)}
                        {act.notes && <span className="text-slate-500"> · {act.notes}</span>}
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-4">
                    <div className="flex flex-wrap gap-3 text-xs tabular-nums">
                      {!isStrength && act.distance_m > 0 && (
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-1.5">
                          <div className="text-[10px] text-slate-400">Jarak</div>
                          <div className="font-bold text-emerald-400">
                            {formatDistanceKm(act.distance_m)}
                          </div>
                        </div>
                      )}
                      <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-1.5">
                        <div className="text-[10px] text-slate-400">Durasi</div>
                        <div className="font-bold text-slate-100">
                          {formatDuration(act.duration_sec)}
                        </div>
                      </div>
                      {!isStrength && act.avg_pace_sec_km != null && act.avg_pace_sec_km > 0 && (
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-1.5">
                          <div className="text-[10px] text-slate-400">Pace</div>
                          <div className="font-bold text-cyan-300">
                            {formatPace(act.avg_pace_sec_km)}
                          </div>
                        </div>
                      )}
                      {act.avg_hr != null && (
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-1.5">
                          <div className="text-[10px] text-slate-400">Avg HR</div>
                          <div className="font-bold text-rose-300">{Math.round(act.avg_hr)} bpm</div>
                        </div>
                      )}
                      {isStrength && (
                        <div className="rounded-xl border border-violet-500/30 bg-violet-500/10 px-3 py-1.5">
                          <div className="text-[10px] text-violet-300">Tonnage / Sets</div>
                          <div className="font-bold text-violet-200">
                            {formatNumberId(act.total_tonnage_kg, 0)} kg · {act.total_sets} set
                          </div>
                        </div>
                      )}
                      {act.rpe != null && (
                        <div className="rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-1.5">
                          <div className="text-[10px] text-slate-400">RPE</div>
                          <div className="font-bold text-amber-300">{act.rpe}/10</div>
                        </div>
                      )}
                    </div>

                    <div className="flex items-center gap-1.5" onClick={(e) => e.stopPropagation()}>
                      {hasSets && (
                        <button
                          type="button"
                          onClick={() => toggleExpandStrength(act.id)}
                          className="inline-flex items-center gap-1 rounded-xl border border-violet-500/30 bg-violet-500/10 px-2.5 py-1.5 text-xs font-semibold text-violet-200 hover:bg-violet-500/20"
                        >
                          <span>Rincian Set</span>
                          {isExpanded ? (
                            <ChevronUp className="h-3.5 w-3.5" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5" />
                          )}
                        </button>
                      )}

                      {confirmDeleteId === act.id ? (
                        <div className="flex items-center gap-1">
                          <button
                            type="button"
                            disabled={deletingId === act.id}
                            onClick={() => handleDelete(act.id)}
                            className="rounded-lg bg-rose-500 px-2.5 py-1.5 text-xs font-bold text-slate-950 hover:bg-rose-400 disabled:opacity-50"
                          >
                            {deletingId === act.id ? '...' : 'Hapus'}
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            className="rounded-lg border border-slate-700 bg-slate-800 px-2 py-1.5 text-xs text-slate-300"
                          >
                            Batal
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setConfirmDeleteId(act.id)}
                          className="rounded-xl border border-slate-800 bg-slate-950 p-2 text-slate-400 transition hover:border-rose-500/40 hover:text-rose-400"
                          title="Hapus aktivitas"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      )}
                    </div>
                  </div>
                </div>

                {/* Expandable Strength Sets */}
                {hasSets && isExpanded && act.strength_exercises && (
                  <div className="mt-4 grid gap-3 border-t border-slate-800 pt-3 md:grid-cols-2">
                    {act.strength_exercises.map((ex, idx) => (
                      <div
                        key={`${ex.exercise_name}-${idx}`}
                        className="rounded-xl border border-slate-800 bg-slate-950/70 p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <div>
                            <div className="text-xs font-bold text-violet-200">
                              {ex.exercise_name}
                            </div>
                            <div className="text-[10px] uppercase text-slate-500">
                              {ex.muscle_group.replace(/_/g, ' ')}
                            </div>
                          </div>
                          <div className="text-right text-[11px] tabular-nums">
                            <span className="font-semibold text-amber-300">
                              1RM: {ex.estimated_1rm_kg.toFixed(1)} kg
                            </span>
                            <span className="ml-2 text-slate-400">
                              Vol: {formatNumberId(ex.tonnage_kg, 0)} kg
                            </span>
                          </div>
                        </div>

                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {ex.sets.map((s) => (
                            <span
                              key={s.set_no}
                              className={`rounded-lg border px-2 py-1 text-[11px] tabular-nums ${
                                s.is_warmup
                                  ? 'border-amber-500/25 bg-amber-500/10 text-amber-300'
                                  : 'border-slate-800 bg-slate-900 text-slate-200'
                              }`}
                            >
                              #{s.set_no}: {s.reps} × {s.weight_kg} kg
                              {s.rpe != null ? ` @${s.rpe}` : ''}
                              {s.is_warmup ? ' (W)' : ''}
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })
        )}
      </div>

      <ActivityDetailDrawer
        activityId={selectedActivityId}
        onClose={() => setSelectedActivityId(null)}
      />
    </div>
  )
}

export default ActivitiesStrengthPage

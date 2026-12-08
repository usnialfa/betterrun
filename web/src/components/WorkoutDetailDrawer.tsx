import { useEffect, useState } from 'react'
import {
  Activity as ActivityIcon,
  Calendar,
  CheckCircle2,
  Clock,
  Dumbbell,
  Footprints,
  HeartPulse,
  RotateCcw,
  SkipForward,
  Sparkles,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import type { PlannedWorkout } from '../types/api'
import { dayNameId, formatDateId, formatPace } from '../utils/format'

interface WorkoutDetailDrawerProps {
  workout: PlannedWorkout | null
  onClose: () => void
  onUpdated: (updated: PlannedWorkout) => void
}

const STATUS_BADGE: Record<PlannedWorkout['status'], { label: string; cls: string }> = {
  planned: { label: 'Terjadwal', cls: 'border-slate-700 bg-slate-800 text-slate-200' },
  completed: { label: 'Selesai', cls: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300' },
  skipped: { label: 'Dilewati', cls: 'border-rose-500/40 bg-rose-500/15 text-rose-300' },
  adapted: { label: 'Diadaptasi AI', cls: 'border-amber-500/40 bg-amber-500/15 text-amber-300' },
}

export function WorkoutDetailDrawer({ workout, onClose, onUpdated }: WorkoutDetailDrawerProps) {
  const [updating, setUpdating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setError(null)
  }, [workout?.id])

  useEffect(() => {
    if (!workout) return
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [workout, onClose])

  if (!workout) return null

  const isStrength = workout.domain === 'strength'
  const isRunning = workout.domain === 'running'
  const statusInfo = STATUS_BADGE[workout.status] ?? STATUS_BADGE.planned

  const handleStatusChange = async (status: 'completed' | 'skipped' | 'planned') => {
    setUpdating(true)
    setError(null)
    try {
      const updated = await api.updateWorkout(workout.id, { status })
      onUpdated(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memperbarui status sesi.')
    } finally {
      setUpdating(false)
    }
  }

  const paceDisplay =
    workout.target_pace_min_sec_km || workout.target_pace_max_sec_km
      ? `${formatPace(workout.target_pace_min_sec_km)} – ${formatPace(workout.target_pace_max_sec_km)}`
      : '—'

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/75 backdrop-blur-sm">
      <div className="flex-1" onClick={onClose} />
      <aside className="flex h-full w-full max-w-xl flex-col border-l border-slate-800 bg-slate-900 shadow-2xl">
        {/* Drawer Header */}
        <div className="flex items-start justify-between gap-3 border-b border-slate-800 px-5 py-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                  isStrength
                    ? 'border-violet-500/35 bg-violet-500/15 text-violet-300'
                    : isRunning
                      ? 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                      : 'border-cyan-500/35 bg-cyan-500/15 text-cyan-300'
                }`}
              >
                {isStrength ? (
                  <Dumbbell className="h-3.5 w-3.5" />
                ) : (
                  <Footprints className="h-3.5 w-3.5" />
                )}
                {isStrength ? 'Strength Training' : isRunning ? 'Lari' : workout.domain}
              </span>

              <span className="rounded-full border border-slate-700 bg-slate-800/80 px-2.5 py-0.5 text-xs font-medium text-slate-300">
                Minggu {workout.week_number} · Fase {workout.phase}
              </span>

              <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${statusInfo.cls}`}>
                {statusInfo.label}
              </span>
            </div>

            <h3 className="text-lg font-bold text-slate-100">{workout.title}</h3>

            <div className="flex items-center gap-1.5 text-xs text-slate-400">
              <Calendar className="h-3.5 w-3.5" />
              <span>
                {dayNameId(workout.day_of_week)}, {formatDateId(workout.workout_date)}
              </span>
              <span className="text-slate-600">·</span>
              <span className="uppercase tracking-wide text-slate-400">{workout.workout_type}</span>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-800 bg-slate-950 p-2 text-slate-400 transition hover:border-slate-700 hover:text-white"
            aria-label="Tutup detail latihan"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Drawer Body */}
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-300">
              {error}
            </div>
          )}

          {/* Description */}
          <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Instruksi Sesi
            </div>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-200">{workout.description}</p>
          </div>

          {/* Target Parameters */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-[11px] text-slate-400">Target Jarak</div>
              <div className="mt-1 text-base font-bold text-emerald-400 tabular-nums">
                {workout.target_distance_km != null ? `${workout.target_distance_km} km` : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center gap-1 text-[11px] text-slate-400">
                <Clock className="h-3 w-3" />
                Target Durasi
              </div>
              <div className="mt-1 text-base font-bold text-slate-100 tabular-nums">
                {workout.target_duration_min != null ? `${workout.target_duration_min} menit` : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="text-[11px] text-slate-400">Target Pace</div>
              <div className="mt-1 text-sm font-bold text-cyan-300 tabular-nums">{paceDisplay}</div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center gap-1 text-[11px] text-slate-400">
                <HeartPulse className="h-3 w-3" />
                Zona HR
              </div>
              <div className="mt-1 text-sm font-bold text-slate-100">
                {workout.target_hr_zone || '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex items-center gap-1 text-[11px] text-slate-400">
                <ActivityIcon className="h-3 w-3" />
                Target RPE
              </div>
              <div className="mt-1 text-base font-bold text-amber-300 tabular-nums">
                {workout.target_rpe != null ? `${workout.target_rpe} / 10` : '—'}
              </div>
            </div>
            {(workout.actual_distance_km != null ||
              workout.actual_duration_min != null ||
              workout.actual_tonnage_kg != null) && (
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3">
                <div className="text-[11px] text-emerald-300">Aktual Tercatat</div>
                <div className="mt-1 text-xs font-bold text-emerald-200 tabular-nums">
                  {workout.actual_distance_km != null ? `${workout.actual_distance_km} km ` : ''}
                  {workout.actual_duration_min != null ? `· ${workout.actual_duration_min}m ` : ''}
                  {workout.actual_tonnage_kg != null ? `· ${workout.actual_tonnage_kg} kg` : ''}
                </div>
              </div>
            )}
          </div>

          {/* Coach Adaptation Note */}
          {workout.coach_adaptation_note && (
            <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-300">
                <Sparkles className="h-3.5 w-3.5" />
                Catatan Adaptasi AI Coach
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-amber-100">
                {workout.coach_adaptation_note}
              </p>
            </div>
          )}

          {/* Run Segments */}
          {workout.run_segments && workout.run_segments.length > 0 && (
            <div className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Struktur Segmen Lari
              </h4>
              <div className="space-y-2">
                {workout.run_segments.map((seg, idx) => (
                  <div
                    key={`${seg.stage}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/70 px-3.5 py-2.5"
                  >
                    <div>
                      <div className="text-xs font-bold text-emerald-300">{seg.stage}</div>
                      <div className="text-xs text-slate-300">{seg.detail}</div>
                    </div>
                    <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-semibold text-cyan-300 tabular-nums">
                      {seg.pace}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Strength Prescription Table */}
          {workout.strength_prescription && workout.strength_prescription.length > 0 && (
            <div className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Preskripsi Strength Training
              </h4>
              <div className="overflow-x-auto rounded-2xl border border-slate-800 bg-slate-950/70">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 bg-slate-900/90 text-[11px] uppercase text-slate-400">
                    <tr>
                      <th className="px-3 py-2.5">Gerakan</th>
                      <th className="px-3 py-2.5">Set × Reps</th>
                      <th className="px-3 py-2.5">Beban</th>
                      <th className="px-3 py-2.5">Rest</th>
                      <th className="px-3 py-2.5">Cue</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {workout.strength_prescription.map((item, idx) => (
                      <tr key={`${item.exercise_name}-${idx}`} className="align-top">
                        <td className="px-3 py-2.5 font-semibold text-violet-200">
                          {item.exercise_name}
                        </td>
                        <td className="whitespace-nowrap px-3 py-2.5 font-medium text-slate-200 tabular-nums">
                          {item.sets} × {item.reps}
                        </td>
                        <td className="px-3 py-2.5 text-amber-300">{item.load_guidance}</td>
                        <td className="whitespace-nowrap px-3 py-2.5 text-slate-300 tabular-nums">
                          {item.rest_sec}d
                        </td>
                        <td className="px-3 py-2.5 text-slate-400">{item.cue}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Drawer Actions */}
        <div className="border-t border-slate-800 bg-slate-950/80 px-5 py-4">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={updating}
              onClick={() => handleStatusChange('completed')}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2.5 text-xs font-bold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" />
              Tandai Selesai
            </button>
            <button
              type="button"
              disabled={updating}
              onClick={() => handleStatusChange('skipped')}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-rose-500/35 bg-rose-500/10 px-3.5 py-2.5 text-xs font-semibold text-rose-300 transition hover:bg-rose-500/20 disabled:opacity-50"
            >
              <SkipForward className="h-4 w-4" />
              Lewati
            </button>
            <button
              type="button"
              disabled={updating}
              onClick={() => handleStatusChange('planned')}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
            >
              <RotateCcw className="h-4 w-4" />
              Reset Planned
            </button>
          </div>
        </div>
      </aside>
    </div>
  )
}

export default WorkoutDetailDrawer

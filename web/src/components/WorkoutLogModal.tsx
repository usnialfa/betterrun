import { useMemo, useState } from 'react'
import { Dumbbell, Footprints, Plus, Trash2, X } from 'lucide-react'
import { api } from '../api/client'
import type { Activity, StrengthExercise, StrengthSet } from '../types/api'
import { formatPace, toLocalDateTimeInput } from '../utils/format'

interface WorkoutLogModalProps {
  isOpen?: boolean
  onClose: () => void
  onCreated: (activity?: Activity) => void
  initialTab?: 'cardio' | 'strength'
}

interface RunnerPreset {
  name: string
  muscleGroup: string
  defaultSets: number
  defaultReps: number
  defaultWeightKg: number
}

const RUNNER_PRESETS: RunnerPreset[] = [
  { name: 'Back Squat', muscleGroup: 'legs', defaultSets: 4, defaultReps: 6, defaultWeightKg: 70 },
  { name: 'Romanian Deadlift', muscleGroup: 'posterior_chain', defaultSets: 3, defaultReps: 8, defaultWeightKg: 65 },
  { name: 'Bulgarian Split Squat', muscleGroup: 'single_leg', defaultSets: 3, defaultReps: 8, defaultWeightKg: 24 },
  { name: 'Single-Leg Calf Raise', muscleGroup: 'calves', defaultSets: 3, defaultReps: 15, defaultWeightKg: 16 },
  { name: 'Weighted Pull-Up', muscleGroup: 'upper_body', defaultSets: 3, defaultReps: 6, defaultWeightKg: 10 },
  { name: 'Plank / Core', muscleGroup: 'core', defaultSets: 3, defaultReps: 12, defaultWeightKg: 0 },
]

const MUSCLE_GROUPS = [
  { value: 'legs', label: 'Kaki (Quads & Glutes)' },
  { value: 'posterior_chain', label: 'Posterior Chain / Hamstring' },
  { value: 'single_leg', label: 'Single-Leg / Stabilitas' },
  { value: 'calves', label: 'Betis & Pergelangan Kaki' },
  { value: 'core', label: 'Core & Pinggul' },
  { value: 'upper_body', label: 'Upper Body' },
  { value: 'full_body', label: 'Full Body' },
]

const CARDIO_CATEGORIES: Array<{
  value: 'running' | 'cycling' | 'mobility' | 'other'
  label: string
  defaultName: string
}> = [
  { value: 'running', label: 'Lari', defaultName: 'Easy Run Harian' },
  { value: 'cycling', label: 'Sepeda', defaultName: 'Cross-Training Bersepeda' },
  { value: 'mobility', label: 'Mobilitas', defaultName: 'Mobilitas & Recovery Flow' },
  { value: 'other', label: 'Lainnya', defaultName: 'Sesi Kardio Tambahan' },
]

function calcExerciseStats(sets: StrengthSet[]): { estimated_1rm_kg: number; tonnage_kg: number } {
  let tonnage = 0
  let best1rm = 0
  for (const s of sets) {
    if (s.is_warmup) continue
    const reps = Math.max(0, s.reps)
    const w = Math.max(0, s.weight_kg)
    tonnage += reps * w
    if (w > 0 && reps > 0) {
      const est = reps === 1 ? w : w * (1 + reps / 30)
      if (est > best1rm) best1rm = est
    }
  }
  return {
    estimated_1rm_kg: Number(best1rm.toFixed(1)),
    tonnage_kg: Number(tonnage.toFixed(1)),
  }
}

function buildSets(count: number, reps: number, weightKg: number): StrengthSet[] {
  return Array.from({ length: count }, (_, idx) => ({
    set_no: idx + 1,
    reps,
    weight_kg: weightKg,
    rpe: 7.5,
    is_warmup: false,
  }))
}

export function WorkoutLogModal({
  isOpen = true,
  onClose,
  onCreated,
  initialTab = 'cardio',
}: WorkoutLogModalProps) {
  const [activeTab, setActiveTab] = useState<'cardio' | 'strength'>(initialTab)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Cardio state
  const [cardioName, setCardioName] = useState('Easy Run Harian')
  const [cardioCategory, setCardioCategory] = useState<'running' | 'cycling' | 'mobility' | 'other'>('running')
  const [cardioStartTime, setCardioStartTime] = useState(() => toLocalDateTimeInput())
  const [cardioDurationMin, setCardioDurationMin] = useState('45')
  const [cardioDistanceKm, setCardioDistanceKm] = useState('7.5')
  const [cardioAvgHr, setCardioAvgHr] = useState('')
  const [cardioRpe, setCardioRpe] = useState('6')
  const [cardioNotes, setCardioNotes] = useState('')

  // Strength state
  const [strengthName, setStrengthName] = useState('Strength Pelari — Power & Stabilitas')
  const [strengthStartTime, setStrengthStartTime] = useState(() => toLocalDateTimeInput())
  const [strengthDurationMin, setStrengthDurationMin] = useState('50')
  const [strengthRpe, setStrengthRpe] = useState('7')
  const [strengthNotes, setStrengthNotes] = useState('')
  const [customExerciseName, setCustomExerciseName] = useState('')
  const [customMuscleGroup, setCustomMuscleGroup] = useState('legs')
  const [exercises, setExercises] = useState<StrengthExercise[]>(() => {
    const first = RUNNER_PRESETS[0]
    const sets = buildSets(first.defaultSets, first.defaultReps, first.defaultWeightKg)
    const stats = calcExerciseStats(sets)
    return [
      {
        exercise_name: first.name,
        muscle_group: first.muscleGroup,
        sets,
        ...stats,
      },
    ]
  })

  const estimatedPaceSecKm = useMemo(() => {
    const dist = Number(cardioDistanceKm)
    const dur = Number(cardioDurationMin)
    if (cardioCategory !== 'running' || !Number.isFinite(dist) || dist <= 0 || !Number.isFinite(dur) || dur <= 0) {
      return null
    }
    return (dur * 60) / dist
  }, [cardioCategory, cardioDistanceKm, cardioDurationMin])

  const totalStrengthSummary = useMemo(() => {
    let tonnage = 0
    let workingSets = 0
    let totalReps = 0
    let max1rm = 0
    for (const ex of exercises) {
      tonnage += ex.tonnage_kg
      if (ex.estimated_1rm_kg > max1rm) max1rm = ex.estimated_1rm_kg
      for (const s of ex.sets) {
        if (!s.is_warmup) {
          workingSets += 1
          totalReps += s.reps
        }
      }
    }
    return {
      tonnage: Number(tonnage.toFixed(1)),
      workingSets,
      totalReps,
      max1rm: Number(max1rm.toFixed(1)),
    }
  }, [exercises])

  if (!isOpen) return null

  const addPresetExercise = (preset: RunnerPreset) => {
    const sets = buildSets(preset.defaultSets, preset.defaultReps, preset.defaultWeightKg)
    const stats = calcExerciseStats(sets)
    setExercises((prev) => [
      ...prev,
      {
        exercise_name: preset.name,
        muscle_group: preset.muscleGroup,
        sets,
        ...stats,
      },
    ])
  }

  const addCustomExercise = () => {
    const trimmed = customExerciseName.trim()
    if (!trimmed) return
    const sets = buildSets(3, 10, 20)
    const stats = calcExerciseStats(sets)
    setExercises((prev) => [
      ...prev,
      {
        exercise_name: trimmed,
        muscle_group: customMuscleGroup,
        sets,
        ...stats,
      },
    ])
    setCustomExerciseName('')
  }

  const updateExerciseField = (
    exIdx: number,
    patch: Partial<Pick<StrengthExercise, 'exercise_name' | 'muscle_group'>>,
  ) => {
    setExercises((prev) =>
      prev.map((ex, idx) => (idx === exIdx ? { ...ex, ...patch } : ex)),
    )
  }

  const removeExercise = (exIdx: number) => {
    setExercises((prev) => prev.filter((_, idx) => idx !== exIdx))
  }

  const addSetToExercise = (exIdx: number) => {
    setExercises((prev) =>
      prev.map((ex, idx) => {
        if (idx !== exIdx) return ex
        const last = ex.sets[ex.sets.length - 1]
        const nextSets: StrengthSet[] = [
          ...ex.sets,
          {
            set_no: ex.sets.length + 1,
            reps: last?.reps ?? 8,
            weight_kg: last?.weight_kg ?? 20,
            rpe: last?.rpe ?? 7.5,
            is_warmup: false,
          },
        ]
        return { ...ex, sets: nextSets, ...calcExerciseStats(nextSets) }
      }),
    )
  }

  const updateSetField = (exIdx: number, setIdx: number, patch: Partial<StrengthSet>) => {
    setExercises((prev) =>
      prev.map((ex, idx) => {
        if (idx !== exIdx) return ex
        const nextSets = ex.sets.map((s, sIdx) => (sIdx === setIdx ? { ...s, ...patch } : s))
        return { ...ex, sets: nextSets, ...calcExerciseStats(nextSets) }
      }),
    )
  }

  const removeSetFromExercise = (exIdx: number, setIdx: number) => {
    setExercises((prev) =>
      prev.map((ex, idx) => {
        if (idx !== exIdx) return ex
        const nextSets = ex.sets
          .filter((_, sIdx) => sIdx !== setIdx)
          .map((s, i) => ({ ...s, set_no: i + 1 }))
        return { ...ex, sets: nextSets, ...calcExerciseStats(nextSets) }
      }),
    )
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)

    if (activeTab === 'cardio') {
      const durationMin = Number(cardioDurationMin)
      const distanceKm = Number(cardioDistanceKm || '0')
      if (!cardioName.trim()) {
        setError('Nama aktivitas wajib diisi.')
        return
      }
      if (!Number.isFinite(durationMin) || durationMin <= 0) {
        setError('Durasi harus lebih dari 0 menit.')
        return
      }
      const parsedStart = new Date(cardioStartTime)
      if (Number.isNaN(parsedStart.getTime())) {
        setError('Format tanggal & waktu tidak valid.')
        return
      }

      setSubmitting(true)
      try {
        const created = await api.createActivity({
          category: cardioCategory,
          sport_type: cardioCategory === 'other' ? 'cardio' : cardioCategory,
          name: cardioName.trim(),
          start_time: parsedStart.toISOString(),
          duration_sec: Math.round(durationMin * 60),
          distance_m: Math.max(0, Number.isFinite(distanceKm) ? distanceKm * 1000 : 0),
          avg_hr: cardioAvgHr ? Number(cardioAvgHr) : null,
          rpe: cardioRpe ? Number(cardioRpe) : null,
          notes: cardioNotes.trim() || null,
        })
        onCreated(created)
        onClose()
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Gagal menyimpan aktivitas.')
      } finally {
        setSubmitting(false)
      }
      return
    }

    // Strength submission
    const durationMin = Number(strengthDurationMin)
    if (!strengthName.trim()) {
      setError('Nama sesi strength wajib diisi.')
      return
    }
    if (!Number.isFinite(durationMin) || durationMin <= 0) {
      setError('Durasi harus lebih dari 0 menit.')
      return
    }
    if (exercises.length === 0) {
      setError('Tambahkan minimal 1 latihan strength.')
      return
    }
    const validExercises = exercises
      .map((ex) => {
        const cleanSets = ex.sets.filter((s) => s.reps > 0)
        const stats = calcExerciseStats(cleanSets)
        return {
          ...ex,
          exercise_name: ex.exercise_name.trim(),
          sets: cleanSets.map((s, i) => ({ ...s, set_no: i + 1 })),
          ...stats,
        }
      })
      .filter((ex) => ex.exercise_name && ex.sets.length > 0)

    if (validExercises.length === 0) {
      setError('Setiap latihan harus memiliki minimal 1 set dengan reps > 0.')
      return
    }

    const parsedStart = new Date(strengthStartTime)
    if (Number.isNaN(parsedStart.getTime())) {
      setError('Format tanggal & waktu tidak valid.')
      return
    }

    setSubmitting(true)
    try {
      const created = await api.createActivity({
        category: 'strength',
        sport_type: 'strength_training',
        name: strengthName.trim(),
        start_time: parsedStart.toISOString(),
        duration_sec: Math.round(durationMin * 60),
        distance_m: 0,
        rpe: strengthRpe ? Number(strengthRpe) : null,
        notes: strengthNotes.trim() || null,
        strength_exercises: validExercises,
      })
      onCreated(created)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal menyimpan sesi strength.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
      <div className="flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div>
            <h2 className="text-lg font-bold text-slate-100">Catat Latihan Manual</h2>
            <p className="text-xs text-slate-400">
              Rekam sesi lari, kardio, atau strength training lengkap dengan set & beban
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-800 bg-slate-950 p-2 text-slate-400 transition hover:border-slate-700 hover:text-white"
            aria-label="Tutup modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Tabs */}
        <div className="grid grid-cols-2 gap-2 border-b border-slate-800 bg-slate-950/50 p-3">
          <button
            type="button"
            onClick={() => {
              setActiveTab('cardio')
              setError(null)
            }}
            className={`flex items-center justify-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-semibold transition ${
              activeTab === 'cardio'
                ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                : 'border-slate-800 bg-slate-900/60 text-slate-400 hover:text-slate-200'
            }`}
          >
            <Footprints className="h-4 w-4" />
            Lari / Kardio
          </button>
          <button
            type="button"
            onClick={() => {
              setActiveTab('strength')
              setError(null)
            }}
            className={`flex items-center justify-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-semibold transition ${
              activeTab === 'strength'
                ? 'border-violet-500/40 bg-violet-500/15 text-violet-300'
                : 'border-slate-800 bg-slate-900/60 text-slate-400 hover:text-slate-200'
            }`}
          >
            <Dumbbell className="h-4 w-4" />
            Strength Training
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="flex-1 space-y-4 overflow-y-auto p-5">
          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs font-medium text-rose-300">
              {error}
            </div>
          )}

          {activeTab === 'cardio' ? (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Kategori Aktivitas
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    {CARDIO_CATEGORIES.map((cat) => (
                      <button
                        key={cat.value}
                        type="button"
                        onClick={() => {
                          setCardioCategory(cat.value)
                          setCardioName(cat.defaultName)
                          if (cat.value === 'mobility') setCardioDistanceKm('0')
                        }}
                        className={`rounded-xl border px-3 py-2 text-xs font-semibold transition ${
                          cardioCategory === cat.value
                            ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300'
                            : 'border-slate-800 bg-slate-950 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                        }`}
                      >
                        {cat.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Nama Sesi
                  </label>
                  <input
                    type="text"
                    value={cardioName}
                    onChange={(e) => setCardioName(e.target.value)}
                    placeholder="Contoh: Tempo Run 8 km"
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
                    required
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Tanggal & Waktu
                  </label>
                  <input
                    type="datetime-local"
                    value={cardioStartTime}
                    onChange={(e) => setCardioStartTime(e.target.value)}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Durasi (menit)
                  </label>
                  <input
                    type="number"
                    min="1"
                    step="1"
                    value={cardioDurationMin}
                    onChange={(e) => setCardioDurationMin(e.target.value)}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Jarak (km)
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.01"
                    value={cardioDistanceKm}
                    onChange={(e) => setCardioDistanceKm(e.target.value)}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Avg Heart Rate (bpm)
                  </label>
                  <input
                    type="number"
                    min="40"
                    max="230"
                    value={cardioAvgHr}
                    onChange={(e) => setCardioAvgHr(e.target.value)}
                    placeholder="Opsional (mis. 148)"
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    RPE (1–10): <span className="font-bold text-emerald-400">{cardioRpe}</span>
                  </label>
                  <input
                    type="range"
                    min="1"
                    max="10"
                    step="0.5"
                    value={cardioRpe}
                    onChange={(e) => setCardioRpe(e.target.value)}
                    className="mt-2 w-full accent-emerald-500"
                  />
                </div>

                <div className="flex flex-col justify-center rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-2">
                  <span className="text-[11px] text-slate-400">Estimasi Pace Rata-rata</span>
                  <span className="text-sm font-bold text-emerald-400 tabular-nums">
                    {formatPace(estimatedPaceSecKm)}
                  </span>
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Catatan Sesi (Opsional)
                </label>
                <textarea
                  rows={2}
                  value={cardioNotes}
                  onChange={(e) => setCardioNotes(e.target.value)}
                  placeholder="Sensasi kaki, cuaca, hidrasi, atau evaluasi pace..."
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
                />
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Nama Sesi Strength
                  </label>
                  <input
                    type="text"
                    value={strengthName}
                    onChange={(e) => setStrengthName(e.target.value)}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-violet-500"
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Tanggal & Waktu
                  </label>
                  <input
                    type="datetime-local"
                    value={strengthStartTime}
                    onChange={(e) => setStrengthStartTime(e.target.value)}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-violet-500"
                    required
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    Durasi (menit)
                  </label>
                  <input
                    type="number"
                    min="5"
                    value={strengthDurationMin}
                    onChange={(e) => setStrengthDurationMin(e.target.value)}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-violet-500"
                    required
                  />
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-300">
                    RPE Sesi (1–10):{' '}
                    <span className="font-bold text-violet-400">{strengthRpe}</span>
                  </label>
                  <input
                    type="range"
                    min="1"
                    max="10"
                    step="0.5"
                    value={strengthRpe}
                    onChange={(e) => setStrengthRpe(e.target.value)}
                    className="mt-2 w-full accent-violet-500"
                  />
                </div>

                <div className="flex flex-col justify-center rounded-xl border border-violet-500/25 bg-violet-500/10 px-3 py-2">
                  <span className="text-[11px] text-violet-300">Total Tonnage & Set Kerja</span>
                  <span className="text-sm font-bold text-white tabular-nums">
                    {totalStrengthSummary.tonnage.toLocaleString('id-ID')} kg ·{' '}
                    {totalStrengthSummary.workingSets} set
                  </span>
                </div>
              </div>

              {/* Preset Runner Exercises */}
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
                <div className="mb-2 text-xs font-semibold text-slate-300">
                  Preset Latihan Pelari (Klik untuk Tambah)
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {RUNNER_PRESETS.map((preset) => (
                    <button
                      key={preset.name}
                      type="button"
                      onClick={() => addPresetExercise(preset)}
                      className="inline-flex items-center gap-1 rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-1 text-xs font-medium text-violet-200 transition hover:border-violet-400 hover:bg-violet-500/20"
                    >
                      <Plus className="h-3 w-3" />
                      {preset.name}
                    </button>
                  ))}
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  <input
                    type="text"
                    value={customExerciseName}
                    onChange={(e) => setCustomExerciseName(e.target.value)}
                    placeholder="Atau nama gerakan kustom (mis. Hip Thrust)..."
                    className="min-w-[200px] flex-1 rounded-xl border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-100 outline-none focus:border-violet-500"
                  />
                  <select
                    value={customMuscleGroup}
                    onChange={(e) => setCustomMuscleGroup(e.target.value)}
                    className="rounded-xl border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200 outline-none focus:border-violet-500"
                  >
                    {MUSCLE_GROUPS.map((mg) => (
                      <option key={mg.value} value={mg.value}>
                        {mg.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={addCustomExercise}
                    className="inline-flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-slate-100 transition hover:bg-slate-700"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Tambah Gerakan
                  </button>
                </div>
              </div>

              {/* Exercise Builder List */}
              <div className="space-y-3">
                {exercises.map((ex, exIdx) => (
                  <div
                    key={`${ex.exercise_name}-${exIdx}`}
                    className="rounded-2xl border border-slate-800 bg-slate-950/70 p-3.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="text"
                          value={ex.exercise_name}
                          onChange={(e) =>
                            updateExerciseField(exIdx, { exercise_name: e.target.value })
                          }
                          className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-sm font-semibold text-slate-100 outline-none focus:border-violet-500"
                        />
                        <select
                          value={ex.muscle_group}
                          onChange={(e) =>
                            updateExerciseField(exIdx, { muscle_group: e.target.value })
                          }
                          className="rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-xs text-slate-300 outline-none focus:border-violet-500"
                        >
                          {MUSCLE_GROUPS.map((mg) => (
                            <option key={mg.value} value={mg.value}>
                              {mg.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="flex items-center gap-2 text-xs">
                        <span className="rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 font-semibold text-violet-300 tabular-nums">
                          Tonnage: {ex.tonnage_kg} kg
                        </span>
                        <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-0.5 font-semibold text-amber-300 tabular-nums">
                          Est. 1RM: {ex.estimated_1rm_kg} kg
                        </span>
                        <button
                          type="button"
                          onClick={() => removeExercise(exIdx)}
                          className="rounded-lg p-1.5 text-slate-500 transition hover:bg-rose-500/10 hover:text-rose-400"
                          title="Hapus latihan"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="mt-2.5 space-y-2">
                      <div className="grid grid-cols-12 gap-2 px-1 text-[11px] font-medium text-slate-400">
                        <div className="col-span-2">Set</div>
                        <div className="col-span-3">Reps</div>
                        <div className="col-span-3">Beban (kg)</div>
                        <div className="col-span-2">RPE</div>
                        <div className="col-span-2 text-right">Warmup</div>
                      </div>

                      {ex.sets.map((s, sIdx) => (
                        <div key={sIdx} className="grid grid-cols-12 items-center gap-2">
                          <div className="col-span-2 flex items-center gap-1.5 text-xs font-semibold text-slate-300">
                            <span>#{s.set_no}</span>
                            {ex.sets.length > 1 && (
                              <button
                                type="button"
                                onClick={() => removeSetFromExercise(exIdx, sIdx)}
                                className="text-slate-500 hover:text-rose-400"
                                title="Hapus set"
                              >
                                <X className="h-3 w-3" />
                              </button>
                            )}
                          </div>
                          <div className="col-span-3">
                            <input
                              type="number"
                              min="1"
                              max="200"
                              value={s.reps}
                              onChange={(e) =>
                                updateSetField(exIdx, sIdx, {
                                  reps: Math.max(1, Number(e.target.value) || 1),
                                })
                              }
                              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-xs text-slate-100 tabular-nums outline-none focus:border-violet-500"
                            />
                          </div>
                          <div className="col-span-3">
                            <input
                              type="number"
                              min="0"
                              step="0.5"
                              value={s.weight_kg}
                              onChange={(e) =>
                                updateSetField(exIdx, sIdx, {
                                  weight_kg: Math.max(0, Number(e.target.value) || 0),
                                })
                              }
                              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-xs text-slate-100 tabular-nums outline-none focus:border-violet-500"
                            />
                          </div>
                          <div className="col-span-2">
                            <input
                              type="number"
                              min="1"
                              max="10"
                              step="0.5"
                              value={s.rpe ?? ''}
                              onChange={(e) =>
                                updateSetField(exIdx, sIdx, {
                                  rpe: e.target.value === '' ? null : Number(e.target.value),
                                })
                              }
                              placeholder="7.5"
                              className="w-full rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-xs text-slate-100 tabular-nums outline-none focus:border-violet-500"
                            />
                          </div>
                          <div className="col-span-2 flex justify-end">
                            <input
                              type="checkbox"
                              checked={Boolean(s.is_warmup)}
                              onChange={(e) =>
                                updateSetField(exIdx, sIdx, { is_warmup: e.target.checked })
                              }
                              className="h-4 w-4 rounded border-slate-700 bg-slate-900 accent-amber-500"
                            />
                          </div>
                        </div>
                      ))}

                      <button
                        type="button"
                        onClick={() => addSetToExercise(exIdx)}
                        className="mt-1 inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-300 transition hover:border-violet-500/40 hover:text-violet-300"
                      >
                        <Plus className="h-3 w-3" />
                        Tambah Set
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Catatan Strength (Opsional)
                </label>
                <textarea
                  rows={2}
                  value={strengthNotes}
                  onChange={(e) => setStrengthNotes(e.target.value)}
                  placeholder="Kedalaman squat, keseimbangan kanan-kiri, atau catatan progres beban..."
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-violet-500"
                />
              </div>
            </div>
          )}

          <div className="flex items-center justify-end gap-3 border-t border-slate-800 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-700 bg-slate-800/80 px-4 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800"
            >
              Batal
            </button>
            <button
              type="submit"
              disabled={submitting}
              className={`rounded-xl px-5 py-2 text-sm font-semibold text-slate-950 transition disabled:opacity-50 ${
                activeTab === 'cardio'
                  ? 'bg-emerald-400 hover:bg-emerald-300'
                  : 'bg-violet-400 hover:bg-violet-300'
              }`}
            >
              {submitting ? 'Menyimpan...' : 'Simpan Latihan'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export default WorkoutLogModal

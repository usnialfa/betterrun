import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Bot,
  Calendar,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Copy,
  Download,
  Dumbbell,
  FileText,
  Flag,
  Footprints,
  MessageSquare,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
  Trophy,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import { SupervisorBadge } from '../components/SupervisorBadge'
import { WorkoutDetailDrawer } from '../components/WorkoutDetailDrawer'
import type {
  AgentExecutionLog,
  AthleteProfile,
  CoachMessage,
  PlannedWorkout,
  TrainingPlan,
  TrainingPlanCreateRequest,
  WeeklySummaryReport,
} from '../types/api'
import {
  dayNameId,
  formatDateId,
  formatDateTimeId,
  formatNumberId,
  formatPace,
} from '../utils/format'

const GOAL_OPTIONS: Array<{ value: TrainingPlanCreateRequest['goal_type']; label: string }> = [
  { value: '5k', label: '5K Speed' },
  { value: '10k', label: '10K Performance' },
  { value: 'half_marathon', label: 'Half Marathon (21.1 km)' },
  { value: 'marathon', label: 'Marathon (42.2 km)' },
  { value: 'hybrid_fitness', label: 'Hybrid Athlete (Run + Strength)' },
]

const WORKOUT_STATUS_STYLES: Record<PlannedWorkout['status'], { label: string; cls: string }> = {
  planned: { label: 'Planned', cls: 'bg-slate-800 text-slate-300' },
  completed: { label: 'Selesai', cls: 'bg-emerald-500/20 text-emerald-300' },
  skipped: { label: 'Lewat', cls: 'bg-rose-500/20 text-rose-300' },
  adapted: { label: 'Adaptasi', cls: 'bg-amber-500/20 text-amber-300' },
}

const CHAT_SUGGESTIONS = [
  'Apakah saya aman latihan interval besok melihat HRV & ACWR saat ini?',
  'Bagaimana cara mengatur jarak antara sesi Heavy Squat dan Long Run?',
  'Apa target pace Threshold dan Easy Run ideal untuk VDOT saya sekarang?',
]

export function CoachStudioPage() {
  const [activePlan, setActivePlan] = useState<TrainingPlan | null>(null)
  const [profile, setProfile] = useState<AthleteProfile | null>(null)
  const [chatMessages, setChatMessages] = useState<CoachMessage[]>([])
  const [agentLogs, setAgentLogs] = useState<AgentExecutionLog[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Plan generator form
  const [showBuilder, setShowBuilder] = useState(false)
  const [goalType, setGoalType] = useState<TrainingPlanCreateRequest['goal_type']>('half_marathon')
  const [targetTimeMin, setTargetTimeMin] = useState('115')
  const [durationMode, setDurationMode] = useState<'date' | 'weeks'>('date')
  const [targetDateInput, setTargetDateInput] = useState(() => {
    const d = new Date()
    d.setDate(d.getDate() + 84)
    return d.toISOString().slice(0, 10)
  })
  const [weeks, setWeeks] = useState(12)
  const [runDays, setRunDays] = useState(4)
  const [strengthDays, setStrengthDays] = useState(2)
  const [longRunDay, setLongRunDay] = useState(6)
  const [restDays, setRestDays] = useState<number[]>([])
  const [equipment, setEquipment] =
    useState<TrainingPlanCreateRequest['equipment_access']>('full_gym')
  const [experience, setExperience] =
    useState<TrainingPlanCreateRequest['experience_level']>('intermediate')
  const [planNotes, setPlanNotes] = useState('')
  const [generatingPlan, setGeneratingPlan] = useState(false)
  const [planError, setPlanError] = useState<string | null>(null)

  // Intermediate Race (B/C) Manager
  const [showAddRace, setShowAddRace] = useState(false)
  const [raceName, setRaceName] = useState('')
  const [raceDateInput, setRaceDateInput] = useState('')
  const [raceDistanceKm, setRaceDistanceKm] = useState('10')
  const [racePriority, setRacePriority] = useState<'B' | 'C'>('B')
  const [savingRace, setSavingRace] = useState(false)
  const [raceError, setRaceError] = useState<string | null>(null)

  // Calendar & Drawer
  const [selectedWeek, setSelectedWeek] = useState(1)
  const [selectedWorkout, setSelectedWorkout] = useState<PlannedWorkout | null>(null)

  // Export Weekly Summary Modal
  const [summaryLoading, setSummaryLoading] = useState(false)
  const [weeklySummary, setWeeklySummary] = useState<WeeklySummaryReport | null>(null)
  const [copiedSummary, setCopiedSummary] = useState(false)

  // Chat & Supervisor Logs tab
  const [coachTab, setCoachTab] = useState<'chat' | 'logs'>('chat')
  const [chatInput, setChatInput] = useState('')
  const [sendingChat, setSendingChat] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const [expandedLogIds, setExpandedLogIds] = useState<Record<number, boolean>>({})

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [planRes, profileRes, msgsRes, logsRes] = await Promise.all([
        api.getActivePlan(),
        api.getProfile(),
        api.getChatMessages(),
        api.getAgentLogs(),
      ])
      setActivePlan(planRes)
      setProfile(profileRes)
      setChatMessages(msgsRes)
      setAgentLogs(logsRes)
      if (!planRes) {
        setShowBuilder(true)
      }
      if (profileRes) {
        setEquipment(profileRes.equipment_access)
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat AI Coach Studio.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const paceZonesList = useMemo(() => {
    const zones = activePlan?.pace_zones ?? profile?.pace_zones
    if (!zones) return []
    return Object.entries(zones).map(([key, info]) => ({ key, ...info }))
  }, [activePlan?.pace_zones, profile?.pace_zones])

  const week1Monday = useMemo(() => {
    if (!activePlan) return null
    const start = new Date(`${activePlan.start_date}T00:00:00`)
    const daysSinceMonday = (start.getDay() + 6) % 7
    start.setDate(start.getDate() - daysSinceMonday)
    return start
  }, [activePlan])

  const getCalendarWeekForDate = useCallback(
    (dateStr: string): number => {
      if (!week1Monday) return 1
      const target = new Date(`${dateStr}T00:00:00`)
      const diffDays = Math.floor((target.getTime() - week1Monday.getTime()) / 86400000)
      return Math.max(1, Math.floor(diffDays / 7) + 1)
    },
    [week1Monday],
  )

  const totalCalendarWeeks = useMemo(() => {
    if (!activePlan) return 1
    let maxWk = activePlan.weeks
    for (const w of activePlan.workouts) {
      const wk = getCalendarWeekForDate(w.workout_date)
      if (wk > maxWk) maxWk = wk
    }
    return maxWk
  }, [activePlan, getCalendarWeekForDate])

  const weekNumbers = useMemo(() => {
    return Array.from({ length: totalCalendarWeeks }, (_, i) => i + 1)
  }, [totalCalendarWeeks])

  const currentWeekWorkouts = useMemo(() => {
    if (!activePlan) return []
    return activePlan.workouts.filter((w) => getCalendarWeekForDate(w.workout_date) === selectedWeek)
  }, [activePlan, selectedWeek, getCalendarWeekForDate])

  const currentWeekPhase = useMemo(() => {
    return currentWeekWorkouts[0]?.phase ?? 'Base'
  }, [currentWeekWorkouts])

  const currentWeekRunKm = useMemo(() => {
    return currentWeekWorkouts
      .filter((w) => w.domain === 'running')
      .reduce((acc, w) => acc + (w.target_distance_km ?? 0), 0)
  }, [currentWeekWorkouts])

  const workoutsByDow = useMemo(() => {
    const map: Record<number, PlannedWorkout[]> = { 0: [], 1: [], 2: [], 3: [], 4: [], 5: [], 6: [] }
    for (const w of currentWeekWorkouts) {
      const dow = ((w.day_of_week % 7) + 7) % 7
      map[dow].push(w)
    }
    for (const dow of Object.keys(map)) {
      map[Number(dow)].sort((a, b) => a.session_order - b.session_order)
    }
    return map
  }, [currentWeekWorkouts])

  const selectedWeekDates = useMemo(() => {
    if (!week1Monday) return [] as string[]
    return [0, 1, 2, 3, 4, 5, 6].map((dow) => {
      const d = new Date(week1Monday)
      d.setDate(week1Monday.getDate() + (selectedWeek - 1) * 7 + dow)
      const yyyy = d.getFullYear()
      const mm = String(d.getMonth() + 1).padStart(2, '0')
      const dd = String(d.getDate()).padStart(2, '0')
      return `${yyyy}-${mm}-${dd}`
    })
  }, [week1Monday, selectedWeek])

  const estimatedWeeksFromDate = useMemo(() => {
    if (!targetDateInput) return null
    const target = new Date(`${targetDateInput}T00:00:00`)
    const today = new Date()
    today.setHours(0, 0, 0, 0)
    const diffDays = Math.round((target.getTime() - today.getTime()) / 86400000) + 1
    if (diffDays < 1) return 0
    return Math.ceil(diffDays / 7)
  }, [targetDateInput])

  const weekMetaMap = useMemo(() => {
    const map: Record<number, { phase: string; startDate?: string }> = {}
    if (!activePlan || !week1Monday) return map
    for (let wk = 1; wk <= totalCalendarWeeks; wk++) {
      const d = new Date(week1Monday)
      d.setDate(week1Monday.getDate() + (wk - 1) * 7)
      const yyyy = d.getFullYear()
      const mm = String(d.getMonth() + 1).padStart(2, '0')
      const dd = String(d.getDate()).padStart(2, '0')
      map[wk] = { phase: 'Base', startDate: `${yyyy}-${mm}-${dd}` }
    }
    for (const w of activePlan.workouts) {
      const wk = getCalendarWeekForDate(w.workout_date)
      if (map[wk]) {
        map[wk].phase = w.phase
      }
    }
    return map
  }, [activePlan, week1Monday, totalCalendarWeeks, getCalendarWeekForDate])

  const currentCalendarWeek = useMemo(() => {
    if (!week1Monday) return 1
    const today = new Date()
    today.setHours(0, 0, 0, 0)
    const diffDays = Math.floor((today.getTime() - week1Monday.getTime()) / 86400000)
    return Math.max(1, Math.min(totalCalendarWeeks, Math.floor(diffDays / 7) + 1))
  }, [week1Monday, totalCalendarWeeks])

  const weekForDate = useCallback(
    (dateStr: string): number => {
      return Math.max(1, Math.min(totalCalendarWeeks, getCalendarWeekForDate(dateStr)))
    },
    [totalCalendarWeeks, getCalendarWeekForDate],
  )

  const handleGeneratePlan = async (e: React.FormEvent) => {
    e.preventDefault()
    setGeneratingPlan(true)
    setPlanError(null)
    try {
      const parsedMin = Number(targetTimeMin)
      const created = await api.generatePlan({
        goal_type: goalType,
        target_time_sec:
          Number.isFinite(parsedMin) && parsedMin > 0 ? Math.round(parsedMin * 60) : null,
        weeks: durationMode === 'weeks' ? weeks : null,
        target_date: durationMode === 'date' ? targetDateInput : null,
        run_days_per_week: runDays,
        strength_days_per_week: strengthDays,
        long_run_day: longRunDay,
        rest_days: restDays,
        equipment_access: equipment,
        experience_level: experience,
        notes: planNotes.trim() || null,
      })
      setActivePlan(created)
      setSelectedWeek(1)
      setShowBuilder(false)
      const logs = await api.getAgentLogs()
      setAgentLogs(logs)
    } catch (err) {
      setPlanError(err instanceof Error ? err.message : 'Gagal membuat program latihan hybrid.')
    } finally {
      setGeneratingPlan(false)
    }
  }

  const handleAddIntermediateRace = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!activePlan) return
    setSavingRace(true)
    setRaceError(null)
    try {
      const updated = await api.addPlanRace(activePlan.id, {
        name: raceName.trim(),
        race_date: raceDateInput,
        distance_km: Number(raceDistanceKm) || 10,
        priority: racePriority,
      })
      setActivePlan(updated)
      setSelectedWeek(weekForDate(raceDateInput))
      setRaceName('')
      setShowAddRace(false)
      const logs = await api.getAgentLogs()
      setAgentLogs(logs)
    } catch (err) {
      setRaceError(err instanceof Error ? err.message : 'Gagal menambahkan race antara.')
    } finally {
      setSavingRace(false)
    }
  }

  const handleDeleteRace = async (raceId: number) => {
    if (!activePlan) return
    setSavingRace(true)
    setRaceError(null)
    try {
      const updated = await api.deletePlanRace(activePlan.id, raceId)
      setActivePlan(updated)
      const logs = await api.getAgentLogs()
      setAgentLogs(logs)
    } catch (err) {
      setRaceError(err instanceof Error ? err.message : 'Gagal menghapus race antara.')
    } finally {
      setSavingRace(false)
    }
  }

  const handleWorkoutUpdated = (updated: PlannedWorkout) => {
    setSelectedWorkout(updated)
    setActivePlan((prev) =>
      prev
        ? {
            ...prev,
            workouts: prev.workouts.map((w) => (w.id === updated.id ? updated : w)),
          }
        : prev,
    )
  }

  const handleOpenSummary = async () => {
    setSummaryLoading(true)
    try {
      const report = await api.getWeeklySummary()
      setWeeklySummary(report)
      setCopiedSummary(false)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal mengambil ringkasan mingguan.')
    } finally {
      setSummaryLoading(false)
    }
  }

  const handleCopyMarkdown = async () => {
    if (!weeklySummary) return
    try {
      await navigator.clipboard.writeText(weeklySummary.markdown)
      setCopiedSummary(true)
      setTimeout(() => setCopiedSummary(false), 2000)
    } catch {
      setCopiedSummary(false)
    }
  }

  const handleSendChat = async (text?: string) => {
    const msg = (text ?? chatInput).trim()
    if (!msg || sendingChat) return
    setSendingChat(true)
    setChatError(null)
    if (!text) setChatInput('')

    const optimisticUser: CoachMessage = {
      id: Date.now(),
      role: 'user',
      content: msg,
      task_tier: 'small',
      created_at: new Date().toISOString(),
    }
    setChatMessages((prev) => [...prev, optimisticUser])

    try {
      const reply = await api.sendChatMessage(msg)
      const [freshMsgs, freshLogs] = await Promise.all([
        api.getChatMessages(),
        api.getAgentLogs(),
      ])
      setChatMessages(freshMsgs.length > 0 ? freshMsgs : [...chatMessages, optimisticUser, reply])
      setAgentLogs(freshLogs)
    } catch (err) {
      setChatError(err instanceof Error ? err.message : 'Gagal mengirim pesan ke AI Coach.')
    } finally {
      setSendingChat(false)
    }
  }

  if (loading && !profile) {
    return (
      <div className="space-y-5">
        <div className="h-32 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60" />
        <div className="h-96 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-2xl border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Athlete Baseline & 6 VDOT Pace Zones Strip */}
      {profile && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
                Baseline Historis Garmin & Zona VDOT
              </div>
              <h2 className="mt-0.5 text-lg font-bold text-slate-100">
                {profile.name} · VDOT {profile.vdot_estimate.toFixed(1)}
              </h2>
            </div>

            <div className="flex flex-wrap gap-2 text-xs tabular-nums">
              <span className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-slate-300">
                Baseline:{' '}
                <strong className="text-emerald-400">
                  {profile.baseline_weekly_km.toFixed(1)} km/mgg
                </strong>
              </span>
              <span className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-slate-300">
                Long Run:{' '}
                <strong className="text-cyan-300">
                  {profile.longest_recent_run_km.toFixed(1)} km
                </strong>
              </span>
              <span className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-slate-300">
                VO2max:{' '}
                <strong className="text-slate-100">
                  {profile.vo2max != null ? profile.vo2max.toFixed(1) : '—'}
                </strong>
              </span>
              <span className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-1.5 text-slate-300">
                HRV Baseline:{' '}
                <strong className="text-cyan-300">
                  {profile.hrv_baseline_ms != null ? `${Math.round(profile.hrv_baseline_ms)} ms` : '—'}
                </strong>
              </span>
            </div>
          </div>

          {paceZonesList.length > 0 && (
            <div className="mt-4 grid gap-2 sm:grid-cols-3 lg:grid-cols-6">
              {paceZonesList.slice(0, 6).map((z) => (
                <div
                  key={z.key}
                  className="rounded-xl border border-slate-800 bg-slate-950/75 px-3 py-2"
                >
                  <div className="text-[11px] font-semibold text-slate-400">{z.label}</div>
                  <div className="mt-0.5 text-xs font-bold text-emerald-300 tabular-nums">
                    {z.display || `${formatPace(z.min_sec_km)}–${formatPace(z.max_sec_km)}`}
                  </div>
                  <div className="text-[10px] text-cyan-400/90">{z.hr_zone}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Collapsible Hybrid Program Builder */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-cyan-500/35 bg-cyan-500/15 text-cyan-300">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-100">
                Buat Program Hybrid Baru (Gemini Carbon + Claude Manager)
              </h3>
              <p className="text-xs text-slate-400">
                Arsitektur periodisasi Lari + Strength disesuaikan dengan baseline Garmin & alat gym
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setShowBuilder((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-700"
          >
            {showBuilder ? 'Tutup Form' : 'Buat Program Baru'}
            {showBuilder ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>
        </div>

        {showBuilder && (
          <form onSubmit={handleGeneratePlan} className="mt-5 space-y-4 border-t border-slate-800 pt-4">
            {planError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 text-xs text-rose-300">
                {planError}
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Target Race / Tujuan
                </label>
                <select
                  value={goalType}
                  onChange={(e) =>
                    setGoalType(e.target.value as TrainingPlanCreateRequest['goal_type'])
                  }
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                >
                  {GOAL_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Target Waktu (menit, opsional)
                </label>
                <input
                  type="number"
                  min="15"
                  max="600"
                  value={targetTimeMin}
                  onChange={(e) => setTargetTimeMin(e.target.value)}
                  placeholder="Mis. 115 untuk HM"
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                />
              </div>

              <div className="sm:col-span-2 lg:col-span-1">
                <div className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-300">
                  <span>{durationMode === 'date' ? 'Tanggal Target Race' : 'Durasi (4–78 Minggu)'}</span>
                  <button
                    type="button"
                    onClick={() =>
                      setDurationMode((m) => (m === 'date' ? 'weeks' : 'date'))
                    }
                    className="text-[11px] font-semibold text-cyan-300 hover:text-cyan-200"
                  >
                    {durationMode === 'date' ? 'Ubah ke Minggu' : 'Pilih Tanggal Race'}
                  </button>
                </div>
                {durationMode === 'date' ? (
                  <div className="space-y-1">
                    <input
                      type="date"
                      value={targetDateInput}
                      onChange={(e) => setTargetDateInput(e.target.value)}
                      required
                      className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                    />
                    {estimatedWeeksFromDate != null && (
                      <div className="text-[11px] text-slate-400">
                        {estimatedWeeksFromDate < 3
                          ? 'Minimal 3 minggu ke depan'
                          : estimatedWeeksFromDate > 78
                            ? 'Maksimal 78 minggu (~18 bulan)'
                            : `≈ ${estimatedWeeksFromDate} minggu${
                                estimatedWeeksFromDate > 20 ? ' (Multi-Macrocycle)' : ''
                              }`}
                      </div>
                    )}
                  </div>
                ) : (
                  <input
                    type="number"
                    min={4}
                    max={78}
                    value={weeks}
                    onChange={(e) => setWeeks(Math.min(78, Math.max(4, Number(e.target.value) || 8)))}
                    className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                  />
                )}
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Hari Long Run
                </label>
                <select
                  value={longRunDay}
                  onChange={(e) => {
                    const nextLong = Number(e.target.value)
                    setLongRunDay(nextLong)
                    setRestDays((prev) => prev.filter((d) => d !== nextLong))
                  }}
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                >
                  {[0, 1, 2, 3, 4, 5, 6].map((d) => (
                    <option key={d} value={d}>
                      {dayNameId(d)}
                    </option>
                  ))}
                </select>
              </div>

              <div className="sm:col-span-2 lg:col-span-3">
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <label className="text-xs font-medium text-slate-300">
                    Pilih Hari Rest Wajib (Opsional)
                  </label>
                  <span className="text-[11px] text-slate-400">
                    Sisa hari aktif: {7 - restDays.length} hari/minggu
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {[0, 1, 2, 3, 4, 5, 6].map((d) => {
                    const isLongRun = d === longRunDay
                    const isSelected = restDays.includes(d)
                    return (
                      <button
                        key={d}
                        type="button"
                        disabled={isLongRun}
                        onClick={() => {
                          setRestDays((prev) => {
                            const next = prev.includes(d)
                              ? prev.filter((x) => x !== d)
                              : [...prev, d].sort((a, b) => a - b)
                            const maxActive = Math.max(2, 7 - next.length)
                            if (runDays > maxActive) setRunDays(maxActive)
                            if (strengthDays > maxActive) setStrengthDays(maxActive)
                            return next
                          })
                        }}
                        title={
                          isLongRun
                            ? 'Hari Long Run tidak bisa dijadikan hari Rest'
                            : isSelected
                              ? 'Klik untuk hapus dari hari Rest'
                              : 'Klik untuk tandai sebagai hari Rest total'
                        }
                        className={`rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                          isLongRun
                            ? 'border-cyan-500/30 bg-cyan-500/10 text-cyan-300/60 cursor-not-allowed'
                            : isSelected
                              ? 'border-amber-500/50 bg-amber-500/20 text-amber-200 cursor-pointer'
                              : 'border-slate-800 bg-slate-950 text-slate-400 hover:border-slate-700 hover:text-slate-200 cursor-pointer'
                        }`}
                      >
                        {dayNameId(d)}
                        {isLongRun ? ' (Long Run)' : isSelected ? ' • Rest' : ''}
                      </button>
                    )
                  })}
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Hari Lari / Minggu (2–6)
                </label>
                <input
                  type="number"
                  min={2}
                  max={6}
                  value={runDays}
                  onChange={(e) => setRunDays(Math.min(6, Math.max(2, Number(e.target.value) || 4)))}
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Hari Strength / Minggu (1–4)
                </label>
                <input
                  type="number"
                  min={1}
                  max={4}
                  value={strengthDays}
                  onChange={(e) =>
                    setStrengthDays(Math.min(4, Math.max(1, Number(e.target.value) || 2)))
                  }
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Akses Peralatan Gym
                </label>
                <select
                  value={equipment}
                  onChange={(e) =>
                    setEquipment(e.target.value as TrainingPlanCreateRequest['equipment_access'])
                  }
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                >
                  <option value="full_gym">Full Gym (Barbell, Rack, Kabel)</option>
                  <option value="dumbbell_home">Home Gym (Dumbbell / Kettlebell)</option>
                  <option value="bodyweight">Bodyweight Saja</option>
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-300">
                  Level Pengalaman
                </label>
                <select
                  value={experience}
                  onChange={(e) =>
                    setExperience(e.target.value as TrainingPlanCreateRequest['experience_level'])
                  }
                  className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
                >
                  <option value="beginner">Pemula (Beginner)</option>
                  <option value="intermediate">Menengah (Intermediate)</option>
                  <option value="advanced">Mahir (Advanced)</option>
                </select>
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-300">
                Catatan Tambahan untuk AI Coach (Opsional)
              </label>
              <input
                type="text"
                value={planNotes}
                onChange={(e) => setPlanNotes(e.target.value)}
                placeholder="Mis. fokus penguatan betis & hamstring, hindari lari berat di hari kerja..."
                className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-cyan-500"
              />
            </div>

            <div className="flex justify-end">
              <button
                type="submit"
                disabled={generatingPlan}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-400 to-emerald-400 px-5 py-2.5 text-xs font-bold text-slate-950 transition hover:brightness-110 disabled:opacity-50"
              >
                <Sparkles className={`h-4 w-4 ${generatingPlan ? 'animate-spin' : ''}`} />
                {generatingPlan
                  ? 'Gemini Carbon Menyusun & Claude Mengaudit...'
                  : 'Generate Program Hybrid Sekarang'}
              </button>
            </div>
          </form>
        )}
      </div>

      {/* Active Plan Calendar & Export Toolbar */}
      {activePlan && (
        <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full border border-emerald-500/35 bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-300">
                  Program Aktif
                </span>
                <span className="text-xs text-slate-400">
                  {formatDateId(activePlan.start_date)} – {formatDateId(activePlan.target_date)} ·{' '}
                  {activePlan.weeks} Minggu
                </span>
              </div>
              <h3 className="mt-1.5 text-lg font-bold text-slate-100">{activePlan.name}</h3>
              <p className="mt-0.5 text-xs text-slate-400">
                Progresi Volume: {activePlan.current_weekly_km.toFixed(1)} km → Puncak{' '}
                {activePlan.peak_weekly_km.toFixed(1)} km/minggu
              </p>
            </div>

            {/* Export Toolbar */}
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={api.getPlanIcsUrl(selectedWeek)}
                download={`garmin-coach-week-${selectedWeek}.ics`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/35 bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20"
              >
                <Download className="h-3.5 w-3.5" />
                Unduh Jadwal (.ics)
              </a>
              <a
                href={api.getPlanIcsUrl()}
                download="garmin-coach-full-plan.ics"
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-700"
              >
                <Calendar className="h-3.5 w-3.5" />
                Full Plan .ics
              </a>
              <button
                type="button"
                disabled={summaryLoading}
                onClick={handleOpenSummary}
                className="inline-flex items-center gap-1.5 rounded-xl border border-violet-500/35 bg-violet-500/10 px-3 py-2 text-xs font-semibold text-violet-200 transition hover:bg-violet-500/20 disabled:opacity-50"
              >
                <FileText className="h-3.5 w-3.5" />
                {summaryLoading ? 'Menyiapkan...' : 'Ringkasan Mingguan (.md)'}
              </button>
            </div>
          </div>

          {activePlan.coach_rationale && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs leading-relaxed text-slate-300">
              <span className="mr-1.5 font-semibold text-emerald-300">Rasional Periodisasi:</span>
              {activePlan.coach_rationale}
            </div>
          )}

          {activePlan.supervisor_review && (
            <SupervisorBadge review={activePlan.supervisor_review} />
          )}

          {/* Kalender Race (Main A-Race + Intermediate B/C Races) */}
          <div className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Trophy className="h-4 w-4 text-amber-400" />
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-amber-300">
                    Kalender Race &amp; Penyesuaian Otomatis
                  </h4>
                  <p className="text-[11px] text-slate-400">
                    Tambahkan race antara (Prioritas B/C) di tengah program — mini-taper &amp; pemulihan pasca-race diatur otomatis
                  </p>
                </div>
              </div>

              <button
                type="button"
                onClick={() => {
                  setShowAddRace((prev) => !prev)
                  setRaceError(null)
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-amber-500/40 bg-amber-500/15 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-500/25"
              >
                <Plus className="h-3.5 w-3.5" />
                {showAddRace ? 'Tutup' : 'Tambah Race Antara (B/C)'}
              </button>
            </div>

            {raceError && (
              <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {raceError}
              </div>
            )}

            {showAddRace && (
              <form
                onSubmit={handleAddIntermediateRace}
                className="grid gap-3 rounded-xl border border-slate-800 bg-slate-900/80 p-3 sm:grid-cols-2 lg:grid-cols-5"
              >
                <input
                  type="text"
                  required
                  value={raceName}
                  onChange={(e) => setRaceName(e.target.value)}
                  placeholder="Nama race (mis. HM Jakarta)"
                  className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-amber-500"
                />
                <input
                  type="date"
                  required
                  min={activePlan.start_date}
                  max={activePlan.target_date}
                  value={raceDateInput}
                  onChange={(e) => setRaceDateInput(e.target.value)}
                  className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-amber-500"
                />
                <input
                  type="number"
                  step="0.1"
                  min="1"
                  max="200"
                  required
                  value={raceDistanceKm}
                  onChange={(e) => setRaceDistanceKm(e.target.value)}
                  placeholder="Jarak (km)"
                  className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-amber-500"
                />
                <select
                  value={racePriority}
                  onChange={(e) => setRacePriority(e.target.value as 'B' | 'C')}
                  className="rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-amber-500"
                >
                  <option value="B">Prioritas B (Tune-Up · Mini-Taper 5H)</option>
                  <option value="C">Prioritas C (Train-Through · Taper 2H)</option>
                </select>
                <button
                  type="submit"
                  disabled={savingRace}
                  className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-amber-400 px-3 py-2 text-xs font-bold text-slate-950 transition hover:bg-amber-300 disabled:opacity-50"
                >
                  <Flag className="h-3.5 w-3.5" />
                  {savingRace ? 'Menyesuaikan...' : 'Simpan & Sesuaikan'}
                </button>
              </form>
            )}

            <div className="flex flex-wrap gap-2">
              {(activePlan.races && activePlan.races.length > 0
                ? activePlan.races
                : [
                    {
                      id: 0,
                      plan_id: activePlan.id,
                      name: activePlan.name,
                      race_date: activePlan.target_date,
                      distance_km: activePlan.target_distance_km,
                      priority: 'A',
                    },
                  ]
              ).map((r) => {
                const wk = weekForDate(r.race_date)
                const isMain = r.priority === 'A'
                return (
                  <div
                    key={`${r.id}-${r.race_date}`}
                    className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs ${
                      isMain
                        ? 'border-amber-500/45 bg-amber-500/10 text-amber-100'
                        : 'border-cyan-500/35 bg-cyan-500/10 text-cyan-100'
                    }`}
                  >
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] font-extrabold ${
                        isMain
                          ? 'bg-amber-400 text-slate-950'
                          : 'bg-cyan-400 text-slate-950'
                      }`}
                    >
                      Race {r.priority}
                    </span>
                    <div>
                      <div className="font-bold">{r.name}</div>
                      <div className="text-[10px] text-slate-300">
                        {formatDateId(r.race_date)} · {r.distance_km} km · Minggu {wk}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setSelectedWeek(wk)}
                      className="ml-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[10px] font-semibold text-slate-200 hover:bg-slate-800"
                    >
                      Lihat
                    </button>
                    {!isMain && r.id > 0 && (
                      <button
                        type="button"
                        disabled={savingRace}
                        onClick={() => void handleDeleteRace(r.id)}
                        className="rounded-lg border border-slate-800 bg-slate-950 p-1 text-slate-400 hover:border-rose-500/40 hover:text-rose-400"
                        title="Hapus race antara"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
          </div>

          {/* Scalable Week Selector (Supports 4-78 Week Plans) */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={selectedWeek <= 1}
                onClick={() => setSelectedWeek((w) => Math.max(1, w - 1))}
                className="rounded-xl border border-slate-800 bg-slate-950 p-2 text-slate-300 hover:border-slate-700 disabled:opacity-40"
                aria-label="Minggu sebelumnya"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>

              <select
                value={selectedWeek}
                onChange={(e) => setSelectedWeek(Number(e.target.value))}
                className="rounded-xl border border-emerald-500/40 bg-slate-950 px-3 py-1.5 text-xs font-semibold text-emerald-300 outline-none"
              >
                {weekNumbers.map((wk) => {
                  const meta = weekMetaMap[wk]
                  return (
                    <option key={wk} value={wk}>
                      Minggu {wk} / {totalCalendarWeeks} · {meta?.phase ?? 'Base'}
                      {meta?.startDate ? ` (${formatDateId(meta.startDate)})` : ''}
                    </option>
                  )
                })}
              </select>

              <button
                type="button"
                disabled={selectedWeek >= totalCalendarWeeks}
                onClick={() => setSelectedWeek((w) => Math.min(totalCalendarWeeks, w + 1))}
                className="rounded-xl border border-slate-800 bg-slate-950 p-2 text-slate-300 hover:border-slate-700 disabled:opacity-40"
                aria-label="Minggu berikutnya"
              >
                <ChevronRight className="h-4 w-4" />
              </button>

              <button
                type="button"
                onClick={() => setSelectedWeek(currentCalendarWeek)}
                className={`rounded-xl border px-2.5 py-1.5 text-xs font-semibold transition ${
                  selectedWeek === currentCalendarWeek
                    ? 'border-emerald-500/40 bg-emerald-500/20 text-emerald-300'
                    : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
                }`}
              >
                Minggu Ini ({currentCalendarWeek})
              </button>
            </div>

            <div className="flex items-center gap-2 text-xs">
              <span className="rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 font-semibold text-violet-300">
                Fase: {currentWeekPhase}
              </span>
              <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-semibold text-emerald-300 tabular-nums">
                Target Lari: {currentWeekRunKm.toFixed(1)} km
              </span>
            </div>
          </div>

          {/* 7-Day Calendar Grid (Strictly Senin -> Minggu, chronological dates) */}
          <div className="grid gap-3 md:grid-cols-7">
            {[0, 1, 2, 3, 4, 5, 6].map((dow) => {
              const items = workoutsByDow[dow] ?? []
              const colDate = items[0]?.workout_date || selectedWeekDates[dow]
              return (
                <div
                  key={dow}
                  className="flex min-h-[160px] flex-col rounded-2xl border border-slate-800 bg-slate-950/60 p-2.5"
                >
                  <div className="mb-2 flex items-center justify-between border-b border-slate-800/80 pb-1.5">
                    <span className="text-xs font-bold text-slate-200">{dayNameId(dow)}</span>
                    {colDate && (
                      <span className="text-[10px] text-slate-500">
                        {formatDateId(colDate).split(' ').slice(0, 2).join(' ')}
                      </span>
                    )}
                  </div>

                  <div className="flex flex-1 flex-col gap-2">
                    {items.length === 0 ? (
                      <div className="flex flex-1 items-center justify-center text-[11px] text-slate-600">
                        Rest
                      </div>
                    ) : (
                      items.map((w) => {
                        const isStr = w.domain === 'strength'
                        const isRun = w.domain === 'running'
                        const isRace = w.workout_type === 'race'
                        const st = WORKOUT_STATUS_STYLES[w.status] ?? WORKOUT_STATUS_STYLES.planned
                        return (
                          <button
                            key={w.id}
                            type="button"
                            onClick={() => setSelectedWorkout(w)}
                            className={`flex flex-col justify-between rounded-xl border p-2.5 text-left transition ${
                              isRace
                                ? 'border-amber-400/60 bg-amber-500/15 hover:border-amber-300'
                                : isStr
                                  ? 'border-violet-500/30 bg-violet-500/10 hover:border-violet-400/60'
                                  : isRun
                                    ? 'border-emerald-500/30 bg-emerald-500/10 hover:border-emerald-400/60'
                                    : 'border-slate-800 bg-slate-900/90 hover:border-slate-700'
                            }`}
                          >
                            <div>
                              <div className="flex items-center justify-between gap-1">
                                <span
                                  className={`inline-flex items-center gap-1 text-[10px] font-bold uppercase ${
                                    isRace
                                      ? 'text-amber-300'
                                      : isStr
                                        ? 'text-violet-300'
                                        : isRun
                                          ? 'text-emerald-300'
                                          : 'text-cyan-300'
                                  }`}
                                >
                                  {isRace ? (
                                    <Trophy className="h-3 w-3" />
                                  ) : isStr ? (
                                    <Dumbbell className="h-3 w-3" />
                                  ) : (
                                    <Footprints className="h-3 w-3" />
                                  )}
                                  {isRace ? 'Race Day' : isStr ? 'Strength' : isRun ? 'Run' : w.domain}
                                </span>
                                <span className={`rounded px-1.5 py-0.5 text-[9px] font-semibold ${st.cls}`}>
                                  {st.label}
                                </span>
                              </div>
                              <div className="mt-1.5 line-clamp-2 text-xs font-bold text-slate-100">
                                {w.title}
                              </div>
                            </div>

                            <div className="mt-2 flex flex-wrap gap-1 text-[10px] text-slate-300 tabular-nums">
                              {w.target_distance_km != null && (
                                <span className="rounded bg-slate-950/80 px-1.5 py-0.5 text-emerald-300">
                                  {w.target_distance_km} km
                                </span>
                              )}
                              {w.target_duration_min != null && (
                                <span className="rounded bg-slate-950/80 px-1.5 py-0.5">
                                  {w.target_duration_min}m
                                </span>
                              )}
                              {w.strength_prescription && w.strength_prescription.length > 0 && (
                                <span className="rounded bg-slate-950/80 px-1.5 py-0.5 text-violet-300">
                                  {w.strength_prescription.length} gerakan
                                </span>
                              )}
                            </div>
                          </button>
                        )
                      })
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Multi-Agent Chat & Supervisor Logs Panel */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setCoachTab('chat')}
              className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                coachTab === 'chat'
                  ? 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200'
                  : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
              }`}
            >
              <MessageSquare className="h-4 w-4" />
              Chat Konsultasi Coach
            </button>
            <button
              type="button"
              onClick={() => setCoachTab('logs')}
              className={`inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                coachTab === 'logs'
                  ? 'border-violet-500/40 bg-violet-500/15 text-violet-200'
                  : 'border-slate-800 bg-slate-950 text-slate-400 hover:text-slate-200'
              }`}
            >
              <ShieldCheck className="h-4 w-4 text-amber-400" />
              Log Supervisi Multi-Agent ({agentLogs.length})
            </button>
          </div>

          <div className="text-[11px] text-slate-400">
            Routing Otomatis: <span className="text-cyan-300">Gemini Neon</span> (cepat) /{' '}
            <span className="text-cyan-200">Gemini Carbon</span> (mendalam) →{' '}
            <span className="text-violet-300">Claude Manager</span>
          </div>
        </div>

        {coachTab === 'chat' ? (
          <div className="mt-4 space-y-4">
            {/* Suggested Prompts */}
            <div className="flex flex-wrap gap-2">
              {CHAT_SUGGESTIONS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void handleSendChat(prompt)}
                  className="rounded-full border border-slate-800 bg-slate-950 px-3 py-1.5 text-[11px] text-slate-300 transition hover:border-cyan-500/40 hover:text-cyan-200"
                >
                  {prompt}
                </button>
              ))}
            </div>

            {/* Messages */}
            <div className="max-h-96 space-y-3 overflow-y-auto rounded-2xl border border-slate-800 bg-slate-950/60 p-4">
              {chatMessages.length === 0 ? (
                <div className="py-8 text-center text-xs text-slate-500">
                  Tanyakan apa saja soal pacing, HRV, modifikasi sesi hari ini, atau program strength
                  pelari.
                </div>
              ) : (
                chatMessages.map((msg) => {
                  const isUser = msg.role === 'user'
                  const isLarge = msg.task_tier === 'large'
                  return (
                    <div
                      key={msg.id}
                      className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}
                    >
                      <div
                        className={`max-w-[85%] rounded-2xl border px-4 py-3 text-xs leading-relaxed ${
                          isUser
                            ? 'border-emerald-500/35 bg-emerald-500/15 text-emerald-50'
                            : 'border-slate-800 bg-slate-900 text-slate-200'
                        }`}
                      >
                        {!isUser && (
                          <div className="mb-2 flex flex-wrap items-center gap-1.5">
                            <span className="inline-flex items-center gap-1 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[10px] font-semibold text-cyan-300">
                              <Bot className="h-3 w-3" />
                              {msg.worker_model ||
                                (isLarge ? 'gemini-4-carbon' : 'gemini-4-neon')}
                            </span>
                            <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 text-[10px] uppercase text-slate-300">
                              {isLarge ? 'Large' : 'Small'}
                            </span>
                            {msg.manager_model && (
                              <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/30 bg-violet-500/15 px-2 py-0.5 text-[10px] font-semibold text-violet-200">
                                <ShieldCheck className="h-3 w-3 text-amber-400" />
                                Claude Manager
                              </span>
                            )}
                            {msg.supervisor_verdict && (
                              <span
                                className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                  msg.supervisor_verdict === 'approved'
                                    ? 'bg-emerald-500/15 text-emerald-300'
                                    : 'bg-amber-500/15 text-amber-300'
                                }`}
                              >
                                {msg.supervisor_verdict === 'approved' ? 'Approved' : 'Revised'}
                              </span>
                            )}
                          </div>
                        )}

                        <div className="whitespace-pre-wrap">{msg.content}</div>

                        {!isUser && msg.supervisor_notes && (
                          <div className="mt-2 border-t border-slate-800 pt-1.5 text-[11px] text-violet-300/90">
                            Audit Supervisor: {msg.supervisor_notes}
                          </div>
                        )}
                      </div>
                      <span className="mt-1 px-1 text-[10px] text-slate-500">
                        {formatDateTimeId(msg.created_at)}
                      </span>
                    </div>
                  )
                })
              )}
            </div>

            {chatError && (
              <div className="rounded-xl border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {chatError}
              </div>
            )}

            {/* Chat Input */}
            <form
              onSubmit={(e) => {
                e.preventDefault()
                void handleSendChat()
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                placeholder="Tulis pertanyaan ke AI Hybrid Coach..."
                className="flex-1 rounded-xl border border-slate-800 bg-slate-950 px-4 py-2.5 text-sm text-slate-100 outline-none focus:border-cyan-500"
              />
              <button
                type="submit"
                disabled={sendingChat || !chatInput.trim()}
                className="inline-flex items-center gap-2 rounded-xl bg-cyan-400 px-4 py-2.5 text-xs font-bold text-slate-950 transition hover:bg-cyan-300 disabled:opacity-50"
              >
                <Send className="h-4 w-4" />
                {sendingChat ? 'Mengirim...' : 'Kirim'}
              </button>
            </form>
          </div>
        ) : (
          <div className="mt-4 space-y-3">
            {agentLogs.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-800 bg-slate-950/60 p-8 text-center text-xs text-slate-500">
                Belum ada log supervisi multi-agent yang terekam.
              </div>
            ) : (
              agentLogs.map((log) => {
                const expanded = Boolean(expandedLogIds[log.id])
                return (
                  <div
                    key={log.id}
                    className="rounded-2xl border border-slate-800 bg-slate-950/70 p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-bold text-slate-100">{log.task_name}</span>
                        <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2 py-0.5 text-[11px] font-semibold text-cyan-300">
                          {log.worker_model} ({log.task_tier})
                        </span>
                        <span className="text-xs text-slate-500">→</span>
                        <span className="rounded-full border border-violet-500/30 bg-violet-500/15 px-2 py-0.5 text-[11px] font-semibold text-violet-200">
                          {log.manager_model}
                        </span>
                      </div>

                      <div className="flex items-center gap-2 text-xs">
                        <span
                          className={`rounded-full px-2.5 py-0.5 font-semibold ${
                            log.verdict === 'approved'
                              ? 'bg-emerald-500/15 text-emerald-300'
                              : 'bg-amber-500/15 text-amber-300'
                          }`}
                        >
                          {log.verdict === 'approved' ? 'Approved' : 'Revised'}
                        </span>
                        <span className="text-slate-500 tabular-nums">{log.latency_ms} ms</span>
                      </div>
                    </div>

                    <p className="mt-2 text-xs text-slate-300">{log.worker_summary}</p>
                    <div className="mt-2 rounded-xl border border-slate-800 bg-slate-900/70 px-3 py-2 text-xs text-violet-200">
                      <span className="font-semibold text-amber-300">Supervisor Notes: </span>
                      {log.supervisor_notes}
                    </div>

                    <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
                      <span>{formatDateTimeId(log.created_at)}</span>
                      {log.audit_checks && log.audit_checks.length > 0 && (
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedLogIds((prev) => ({ ...prev, [log.id]: !prev[log.id] }))
                          }
                          className="inline-flex items-center gap-1 font-semibold text-cyan-300 hover:text-cyan-200"
                        >
                          {expanded ? 'Sembunyikan Checks' : `Lihat ${log.audit_checks.length} Checks`}
                          {expanded ? (
                            <ChevronUp className="h-3 w-3" />
                          ) : (
                            <ChevronDown className="h-3 w-3" />
                          )}
                        </button>
                      )}
                    </div>

                    {expanded && log.audit_checks && (
                      <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
                        {log.audit_checks.map((c, idx) => (
                          <div
                            key={idx}
                            className={`rounded-xl border px-3 py-2 text-xs ${
                              c.passed
                                ? 'border-emerald-500/25 bg-emerald-500/5 text-emerald-100'
                                : 'border-amber-500/30 bg-amber-500/10 text-amber-100'
                            }`}
                          >
                            <div className="font-semibold">{c.check}</div>
                            <div className="text-[11px] text-slate-400">{c.detail}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>
        )}
      </div>

      {/* Weekly Summary Markdown Modal */}
      {weeklySummary && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
          <div className="flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
              <div>
                <h3 className="text-base font-bold text-slate-100">Ringkasan Mingguan (.md)</h3>
                <p className="text-xs text-slate-400">
                  {formatDateId(weeklySummary.week_start)} – {formatDateId(weeklySummary.week_end)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setWeeklySummary(null)}
                className="rounded-xl border border-slate-800 bg-slate-950 p-2 text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5">
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
                  <div className="text-slate-400">Lari Selesai</div>
                  <div className="mt-1 font-bold text-emerald-400 tabular-nums">
                    {weeklySummary.summary.runs_completed}x ·{' '}
                    {weeklySummary.summary.total_run_km.toFixed(1)} km
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
                  <div className="text-slate-400">Strength</div>
                  <div className="mt-1 font-bold text-violet-300 tabular-nums">
                    {weeklySummary.summary.strength_sessions}x ·{' '}
                    {formatNumberId(weeklySummary.summary.total_tonnage_kg, 0)} kg
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
                  <div className="text-slate-400">Rata-rata Tidur</div>
                  <div className="mt-1 font-bold text-cyan-300 tabular-nums">
                    {weeklySummary.summary.avg_sleep_hours != null
                      ? `${weeklySummary.summary.avg_sleep_hours.toFixed(1)} jam`
                      : '—'}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
                  <div className="text-slate-400">Rata-rata HRV</div>
                  <div className="mt-1 font-bold text-amber-300 tabular-nums">
                    {weeklySummary.summary.avg_hrv_ms != null
                      ? `${Math.round(weeklySummary.summary.avg_hrv_ms)} ms`
                      : '—'}
                  </div>
                </div>
              </div>

              <pre className="overflow-x-auto whitespace-pre-wrap rounded-2xl border border-slate-800 bg-slate-950 p-4 font-mono text-xs leading-relaxed text-slate-200">
                {weeklySummary.markdown}
              </pre>
            </div>

            <div className="flex justify-end gap-2 border-t border-slate-800 px-5 py-3.5">
              <button
                type="button"
                onClick={handleCopyMarkdown}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-emerald-400"
              >
                {copiedSummary ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
                {copiedSummary ? 'Tersalin!' : 'Salin Markdown'}
              </button>
            </div>
          </div>
        </div>
      )}

      <WorkoutDetailDrawer
        workout={selectedWorkout}
        onClose={() => setSelectedWorkout(null)}
        onUpdated={handleWorkoutUpdated}
      />
    </div>
  )
}

export default CoachStudioPage

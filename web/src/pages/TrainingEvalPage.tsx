import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Dumbbell,
  Footprints,
  HeartPulse,
  ShieldAlert,
  Sparkles,
  TrendingUp,
} from 'lucide-react'
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import { SupervisorBadge } from '../components/SupervisorBadge'
import type { CoachEvaluation, PlanCompliance, TrainingLoadDaily } from '../types/api'
import { formatShortDateId } from '../utils/format'

const EVAL_STATUS_META: Record<
  CoachEvaluation['overall_status'],
  { label: string; cls: string }
> = {
  optimal: {
    label: 'Optimal · Siap Progresi',
    cls: 'border-emerald-500/40 bg-emerald-500/15 text-emerald-300',
  },
  productive: {
    label: 'Produktif · Adaptasi Baik',
    cls: 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300',
  },
  caution: {
    label: 'Waspada · Pantau Kelelahan',
    cls: 'border-amber-500/40 bg-amber-500/15 text-amber-300',
  },
  overreaching: {
    label: 'Overreaching · Butuh Deload',
    cls: 'border-rose-500/40 bg-rose-500/15 text-rose-300',
  },
}

export function TrainingEvalPage() {
  const [pmcDays, setPmcDays] = useState<30 | 60 | 90>(60)
  const [pmc, setPmc] = useState<TrainingLoadDaily[]>([])
  const [compliance, setCompliance] = useState<PlanCompliance | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [evaluating, setEvaluating] = useState(false)
  const [evalError, setEvalError] = useState<string | null>(null)
  const [evaluation, setEvaluation] = useState<CoachEvaluation | null>(null)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [pmcRes, compRes] = await Promise.all([api.getPmc(pmcDays), api.getCompliance()])
      setPmc(pmcRes)
      setCompliance(compRes)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat analitik PMC & kepatuhan.')
    } finally {
      setLoading(false)
    }
  }, [pmcDays])

  useEffect(() => {
    void loadData()
  }, [loadData])

  const chronologicalPmc = useMemo(
    () =>
      [...pmc]
        .sort((a, b) => a.metric_date.localeCompare(b.metric_date))
        .map((row) => ({
          ...row,
          dateLabel: formatShortDateId(row.metric_date),
          ctlRounded: Number(row.ctl.toFixed(1)),
          atlRounded: Number(row.atl.toFixed(1)),
          tsbRounded: Number(row.tsb.toFixed(1)),
          acwrRounded: row.acwr != null ? Number(row.acwr.toFixed(2)) : null,
          runLoadRounded: Number(row.run_load.toFixed(1)),
          strengthLoadRounded: Number(row.strength_load.toFixed(1)),
        })),
    [pmc],
  )

  const latestPmc = chronologicalPmc[chronologicalPmc.length - 1] ?? null

  const handleEvaluate = async () => {
    setEvaluating(true)
    setEvalError(null)
    try {
      const res = await api.evaluateBlock(28)
      setEvaluation(res)
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : 'Gagal menjalankan evaluasi AI Coach.')
    } finally {
      setEvaluating(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header & Deep AI Evaluation CTA */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100">
            Evaluasi Latihan, PMC & Kepatuhan Hybrid
          </h2>
          <p className="text-xs text-slate-400">
            Analisis beban kronis vs akut (CTL/ATL/TSB/ACWR), kepatuhan program, dan audit 28 hari
            oleh Gemini Carbon + Claude Manager
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex rounded-xl border border-slate-800 bg-slate-950 p-1">
            {([30, 60, 90] as const).map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setPmcDays(d)}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  pmcDays === d
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {d}H
              </button>
            ))}
          </div>

          <button
            type="button"
            disabled={evaluating}
            onClick={handleEvaluate}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-400 to-emerald-400 px-4 py-2 text-xs font-bold text-slate-950 shadow-sm transition hover:brightness-110 disabled:opacity-50"
          >
            <Sparkles className={`h-4 w-4 ${evaluating ? 'animate-spin' : ''}`} />
            {evaluating ? 'Menganalisis Blok 28 Hari...' : 'Evaluasi Mendalam AI Coach'}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {evalError && (
        <div className="rounded-2xl border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {evalError}
        </div>
      )}

      {/* AI Coach Deep Block Evaluation Output */}
      {evaluation && (
        <div className="space-y-4 rounded-2xl border border-cyan-500/35 bg-slate-900/90 p-5 shadow-lg">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-full border px-3 py-0.5 text-xs font-semibold ${
                    EVAL_STATUS_META[evaluation.overall_status].cls
                  }`}
                >
                  {EVAL_STATUS_META[evaluation.overall_status].label}
                </span>
                <span className="text-xs text-slate-400">Evaluasi Blok 28 Hari</span>
              </div>
              <h3 className="mt-2 text-lg font-bold text-slate-100">{evaluation.headline}</h3>
            </div>
          </div>

          <div className="grid gap-3 md:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-cyan-300">
                <TrendingUp className="h-3.5 w-3.5" />
                Tren Kebugaran & Beban
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                {evaluation.fitness_trend_summary}
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                <HeartPulse className="h-3.5 w-3.5" />
                Pemulihan & Kesehatan
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                {evaluation.recovery_health_summary}
              </p>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-violet-300">
                <Dumbbell className="h-3.5 w-3.5" />
                Keseimbangan Strength
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                {evaluation.strength_balance_summary}
              </p>
            </div>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-amber-300">
                <AlertTriangle className="h-3.5 w-3.5" />
                Temuan Utama
              </div>
              <ul className="mt-2.5 space-y-2 text-xs text-slate-300">
                {evaluation.key_findings.map((finding, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" />
                    <span>{finding}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4">
              <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                Rekomendasi Minggu Depan
              </div>
              <ol className="mt-2.5 space-y-2 text-xs text-slate-300">
                {evaluation.next_week_recommendations.map((rec, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-500/20 text-[10px] font-bold text-emerald-300">
                      {idx + 1}
                    </span>
                    <span>{rec}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>

          <SupervisorBadge review={evaluation.supervisor_review} defaultExpanded />
        </div>
      )}

      {/* PMC Summary Strip */}
      {latestPmc && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
            <div className="text-xs text-slate-400">Fitness Kronis (CTL)</div>
            <div className="mt-1 text-2xl font-extrabold text-cyan-300 tabular-nums">
              {latestPmc.ctl.toFixed(1)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">Rata-rata beban 42 hari</div>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
            <div className="text-xs text-slate-400">Kelelahan Akut (ATL)</div>
            <div className="mt-1 text-2xl font-extrabold text-amber-300 tabular-nums">
              {latestPmc.atl.toFixed(1)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">Rata-rata beban 7 hari</div>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
            <div className="text-xs text-slate-400">Form Kesiapan (TSB)</div>
            <div
              className={`mt-1 text-2xl font-extrabold tabular-nums ${
                latestPmc.tsb >= 0 ? 'text-emerald-400' : 'text-rose-400'
              }`}
            >
              {latestPmc.tsb >= 0 ? '+' : ''}
              {latestPmc.tsb.toFixed(1)}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">CTL minus ATL</div>
          </div>
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
            <div className="text-xs text-slate-400">ACWR Terkini</div>
            <div
              className={`mt-1 text-2xl font-extrabold tabular-nums ${
                latestPmc.acwr != null && latestPmc.acwr > 1.5
                  ? 'text-rose-400'
                  : latestPmc.acwr != null && latestPmc.acwr >= 0.8 && latestPmc.acwr <= 1.3
                    ? 'text-emerald-400'
                    : 'text-amber-300'
              }`}
            >
              {latestPmc.acwr != null ? latestPmc.acwr.toFixed(2) : '—'}
            </div>
            <div className="mt-0.5 text-[11px] text-slate-500">Zona aman: 0.80 – 1.30</div>
          </div>
        </div>
      )}

      {/* PMC Chart & ACWR Chart */}
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Performance Management Chart */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-bold text-slate-100">
                Performance Management Chart (CTL, ATL, TSB)
              </h3>
              <p className="text-xs text-slate-400">
                Kurva Fitness/Fatigue/Form dengan batang beban harian Lari vs Strength
              </p>
            </div>
            <div className="flex flex-wrap gap-3 text-[11px] text-slate-300">
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-cyan-400" /> CTL
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-amber-400" /> ATL
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-emerald-400" /> TSB
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500/50" /> Run Load
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-violet-500/60" /> Strength Load
              </span>
            </div>
          </div>

          <div className="mt-4 h-72 w-full">
            {loading && chronologicalPmc.length === 0 ? (
              <div className="h-full animate-pulse rounded-xl bg-slate-950/60" />
            ) : chronologicalPmc.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={chronologicalPmc}
                  margin={{ top: 10, right: 10, left: -12, bottom: 0 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                  <XAxis
                    dataKey="dateLabel"
                    stroke="#64748b"
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis
                    yAxisId="pmc"
                    stroke="#64748b"
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
                  />
                  <YAxis
                    yAxisId="daily"
                    orientation="right"
                    stroke="#475569"
                    fontSize={11}
                    tickLine={false}
                    axisLine={false}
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
                      const map: Record<string, string> = {
                        ctlRounded: 'Fitness (CTL)',
                        atlRounded: 'Fatigue (ATL)',
                        tsbRounded: 'Form (TSB)',
                        runLoadRounded: 'Beban Lari',
                        strengthLoadRounded: 'Beban Strength',
                      }
                      return [num.toFixed(1), map[String(name)] ?? String(name)]
                    }}
                  />
                  <ReferenceLine yAxisId="pmc" y={0} stroke="#475569" strokeDasharray="3 3" />
                  <Bar
                    yAxisId="daily"
                    dataKey="runLoadRounded"
                    stackId="load"
                    fill="#10b981"
                    fillOpacity={0.35}
                  />
                  <Bar
                    yAxisId="daily"
                    dataKey="strengthLoadRounded"
                    stackId="load"
                    fill="#8b5cf6"
                    fillOpacity={0.45}
                    radius={[3, 3, 0, 0]}
                  />
                  <Line
                    yAxisId="pmc"
                    type="monotone"
                    dataKey="ctlRounded"
                    stroke="#22d3ee"
                    strokeWidth={2.4}
                    dot={false}
                  />
                  <Line
                    yAxisId="pmc"
                    type="monotone"
                    dataKey="atlRounded"
                    stroke="#fbbf24"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    yAxisId="pmc"
                    type="monotone"
                    dataKey="tsbRounded"
                    stroke="#34d399"
                    strokeWidth={2}
                    dot={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-slate-500">
                Belum ada data beban latihan PMC.
              </div>
            )}
          </div>
        </div>

        {/* ACWR Chart */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5 lg:col-span-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-400">
                <ShieldAlert className="h-3.5 w-3.5" />
                Rasio Beban Akut:Kronis
              </div>
              <h3 className="mt-0.5 text-base font-bold text-slate-100">
                ACWR & Zona Aman Cedera
              </h3>
            </div>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-300">
              Sweet Spot: 0.8 – 1.3
            </span>
          </div>

          <div className="mt-4 h-72 w-full">
            {chronologicalPmc.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={chronologicalPmc}
                  margin={{ top: 10, right: 10, left: -14, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="acwrFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#34d399" stopOpacity={0.35} />
                      <stop offset="95%" stopColor="#34d399" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                  <XAxis
                    dataKey="dateLabel"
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
                    domain={[0, 1.9]}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0f172a',
                      borderColor: '#334155',
                      borderRadius: '12px',
                      fontSize: '12px',
                      color: '#f1f5f9',
                    }}
                    formatter={(value) => {
                      const num = typeof value === 'number' ? value : Number(value ?? 0)
                      return [num.toFixed(2), 'ACWR']
                    }}
                  />
                  <ReferenceArea
                    y1={0.8}
                    y2={1.3}
                    fill="#10b981"
                    fillOpacity={0.12}
                    strokeOpacity={0}
                  />
                  <ReferenceLine
                    y={1.5}
                    stroke="#f43f5e"
                    strokeDasharray="4 4"
                    label={{
                      value: 'Bahaya >1.5',
                      position: 'insideTopRight',
                      fill: '#fb7185',
                      fontSize: 10,
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="acwrRounded"
                    stroke="#34d399"
                    strokeWidth={2.2}
                    fill="url(#acwrFill)"
                    connectNulls
                  />
                </ComposedChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center text-xs text-slate-500">
                Belum ada data ACWR.
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Plan vs Actual Compliance Panel */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-cyan-400">
              <ClipboardCheck className="h-3.5 w-3.5" />
              Kepatuhan Rencana vs Aktual
            </div>
            <h3 className="mt-0.5 text-base font-bold text-slate-100">
              {compliance ? compliance.plan_name : 'Program Latihan Aktif'}
            </h3>
          </div>
        </div>

        {!compliance ? (
          <div className="mt-4 rounded-xl border border-dashed border-slate-800 bg-slate-950/60 p-6 text-center text-xs text-slate-400">
            Belum ada program hybrid aktif. Buat program baru di tab AI Coach Studio untuk
            melacak kepatuhan mingguan.
          </div>
        ) : (
          <div className="mt-4 grid gap-5 lg:grid-cols-12">
            <div className="space-y-3 lg:col-span-4">
              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="inline-flex items-center gap-1.5 text-slate-300">
                    <Footprints className="h-3.5 w-3.5 text-emerald-400" />
                    Kepatuhan Sesi Lari
                  </span>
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
                  {compliance.completed_runs} dari {compliance.planned_runs} sesi selesai
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-300">Realisasi Volume Lari (km)</span>
                  <span className="font-bold text-cyan-300 tabular-nums">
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
                  {compliance.actual_run_km.toFixed(1)} km / {compliance.planned_run_km.toFixed(1)}{' '}
                  km terencana
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="inline-flex items-center gap-1.5 text-slate-300">
                    <Dumbbell className="h-3.5 w-3.5 text-violet-400" />
                    Kepatuhan Sesi Strength
                  </span>
                  <span className="font-bold text-violet-300 tabular-nums">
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
                  {compliance.completed_strength_sessions} dari{' '}
                  {compliance.planned_strength_sessions} sesi strength selesai
                </div>
              </div>
            </div>

            <div className="h-64 w-full lg:col-span-8">
              {compliance.weekly_breakdown.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={compliance.weekly_breakdown.map((w) => ({
                      ...w,
                      weekLabel: `M${w.week_number} (${w.phase})`,
                    }))}
                    margin={{ top: 10, right: 10, left: -12, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                    <XAxis
                      dataKey="weekLabel"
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
                      tickFormatter={(v: number) => `${v}km`}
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
                        return [
                          `${num.toFixed(1)} km`,
                          name === 'planned_km' ? 'Target Lari' : 'Aktual Lari',
                        ]
                      }}
                    />
                    <Bar
                      dataKey="planned_km"
                      name="planned_km"
                      fill="#334155"
                      radius={[6, 6, 0, 0]}
                    />
                    <Bar
                      dataKey="actual_km"
                      name="actual_km"
                      fill="#10b981"
                      radius={[6, 6, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-slate-500">
                  Belum ada rincian mingguan.
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

export default TrainingEvalPage

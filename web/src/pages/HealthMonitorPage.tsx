import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  BatteryCharging,
  Droplets,
  Flame,
  Footprints,
  HeartPulse,
  Moon,
  Wind,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import type { DailyHealthMetric } from '../types/api'
import { formatDateId, formatDuration, formatNumberId, formatShortDateId } from '../utils/format'

type HealthRange = 14 | 30 | 60

const RANGE_OPTIONS: Array<{ days: HealthRange; label: string }> = [
  { days: 14, label: '14 Hari' },
  { days: 30, label: '30 Hari' },
  { days: 60, label: '60 Hari' },
]

export function HealthMonitorPage() {
  const [days, setDays] = useState<HealthRange>(30)
  const [rows, setRows] = useState<DailyHealthMetric[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadHealth = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await api.getHealthDaily(days)
      setRows(data)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat metrik kesehatan harian.')
    } finally {
      setLoading(false)
    }
  }, [days])

  useEffect(() => {
    void loadHealth()
  }, [loadHealth])

  const chronological = useMemo(
    () => [...rows].sort((a, b) => a.metric_date.localeCompare(b.metric_date)),
    [rows],
  )

  const recentDescending = useMemo(() => [...chronological].reverse(), [chronological])

  const sleepChartData = useMemo(
    () =>
      chronological.map((d) => ({
        dateLabel: formatShortDateId(d.metric_date),
        deepHours: Number(((d.sleep_deep_sec ?? 0) / 3600).toFixed(2)),
        lightHours: Number(((d.sleep_light_sec ?? 0) / 3600).toFixed(2)),
        remHours: Number(((d.sleep_rem_sec ?? 0) / 3600).toFixed(2)),
        awakeHours: Number(((d.sleep_awake_sec ?? 0) / 3600).toFixed(2)),
        sleepScore: d.sleep_score ?? null,
      })),
    [chronological],
  )

  const hrvChartData = useMemo(
    () =>
      chronological.map((d) => ({
        dateLabel: formatShortDateId(d.metric_date),
        hrv: d.hrv_overnight_ms ?? null,
      })),
    [chronological],
  )

  const hrBatteryChartData = useMemo(
    () =>
      chronological.map((d) => ({
        dateLabel: formatShortDateId(d.metric_date),
        restingHr: d.resting_hr ?? null,
        bbHighest: d.body_battery_highest ?? null,
        bbLowest: d.body_battery_lowest ?? null,
      })),
    [chronological],
  )

  const summary = useMemo(() => {
    const avgOf = (getter: (r: DailyHealthMetric) => number | null | undefined): number | null => {
      const vals = chronological.map(getter).filter((v): v is number => v != null && Number.isFinite(v))
      if (vals.length === 0) return null
      return vals.reduce((acc, v) => acc + v, 0) / vals.length
    }
    const latest = recentDescending[0] ?? null
    const latestVo2 =
      recentDescending.find((r) => r.vo2max != null)?.vo2max ?? latest?.vo2max ?? null

    return {
      avgSleepHrs: avgOf((r) => (r.sleep_duration_sec != null ? r.sleep_duration_sec / 3600 : null)),
      avgSleepScore: avgOf((r) => r.sleep_score),
      avgHrv: avgOf((r) => r.hrv_overnight_ms),
      avgRhr: avgOf((r) => r.resting_hr),
      avgStress: avgOf((r) => r.stress_avg),
      maxStress: latest?.stress_max ?? null,
      latestVo2,
      avgHydrationMl: avgOf((r) => r.hydration_ml),
      avgSteps: avgOf((r) => r.steps),
      avgSpo2: avgOf((r) => r.avg_spo2),
    }
  }, [chronological, recentDescending])

  return (
    <div className="space-y-6">
      {/* Header & Range Selector */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
        <div>
          <h2 className="text-lg font-bold text-slate-100">Monitor Kesehatan & Pemulihan Garmin</h2>
          <p className="text-xs text-slate-400">
            Pantau tahapan tidur, HRV semalam, resting heart rate, Body Battery, stres, dan VO2max
          </p>
        </div>

        <div className="flex rounded-xl border border-slate-800 bg-slate-950 p-1">
          {RANGE_OPTIONS.map((opt) => (
            <button
              key={opt.days}
              type="button"
              onClick={() => setDays(opt.days)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                days === opt.days
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-2xl border border-rose-500/35 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Summary Cards: Stress, VO2max, Hydration, Sleep/HRV */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Rata-rata Tidur & Skor</span>
            <Moon className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-slate-100 tabular-nums">
            {summary.avgSleepHrs != null ? `${summary.avgSleepHrs.toFixed(1)} jam` : '—'}
          </div>
          <div className="mt-1 text-xs text-emerald-400 tabular-nums">
            Skor tidur rata-rata: {summary.avgSleepScore != null ? summary.avgSleepScore.toFixed(0) : '—'}/100
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Stres Harian Rata-rata</span>
            <Flame className="h-4 w-4 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-amber-300 tabular-nums">
            {summary.avgStress != null ? `${summary.avgStress.toFixed(0)}` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-400 tabular-nums">
            Puncak terakhir: {summary.maxStress ?? '—'} · RHR rata-rata:{' '}
            {summary.avgRhr != null ? `${summary.avgRhr.toFixed(0)} bpm` : '—'}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>VO2max & SpO2</span>
            <Wind className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-emerald-400 tabular-nums">
            {summary.latestVo2 != null ? summary.latestVo2.toFixed(1) : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-400 tabular-nums">
            SpO2 rata-rata: {summary.avgSpo2 != null ? `${summary.avgSpo2.toFixed(1)}%` : '—'} · HRV:{' '}
            {summary.avgHrv != null ? `${summary.avgHrv.toFixed(0)} ms` : '—'}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Hidrasi & Langkah Harian</span>
            <Droplets className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="mt-2 text-2xl font-extrabold text-cyan-300 tabular-nums">
            {summary.avgHydrationMl != null
              ? `${(summary.avgHydrationMl / 1000).toFixed(2)} L`
              : '—'}
          </div>
          <div className="mt-1 flex items-center gap-1.5 text-xs text-slate-400 tabular-nums">
            <Footprints className="h-3.5 w-3.5 text-slate-500" />
            <span>
              {summary.avgSteps != null
                ? `${formatNumberId(summary.avgSteps, 0)} langkah/hari`
                : 'Belum ada data langkah'}
            </span>
          </div>
        </div>
      </div>

      {loading && rows.length === 0 ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <div className="h-80 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60" />
          <div className="h-80 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60" />
        </div>
      ) : (
        <>
          {/* Sleep Stages Stacked BarChart + Sleep Score Overlay */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-bold text-slate-100">
                  Tahapan Tidur (Deep, Light, REM, Awake) & Skor Tidur
                </h3>
                <p className="text-xs text-slate-400">
                  Durasi per fase tidur (jam) dengan garis overlay Skor Tidur Garmin (0–100)
                </p>
              </div>
              <div className="flex flex-wrap gap-3 text-[11px] text-slate-300">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-indigo-500" /> Deep
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-cyan-500" /> Light
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-violet-400" /> REM
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> Awake
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-0.5 w-3 bg-emerald-400" /> Skor Tidur
                </span>
              </div>
            </div>

            <div className="mt-4 h-72 w-full">
              {sleepChartData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={sleepChartData}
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
                      yAxisId="hours"
                      stroke="#64748b"
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                      tickFormatter={(v: number) => `${v}j`}
                    />
                    <YAxis
                      yAxisId="score"
                      orientation="right"
                      domain={[0, 100]}
                      stroke="#34d399"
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
                        if (name === 'sleepScore') return [`${Math.round(num)}/100`, 'Skor Tidur']
                        const labelMap: Record<string, string> = {
                          deepHours: 'Deep',
                          lightHours: 'Light',
                          remHours: 'REM',
                          awakeHours: 'Awake',
                        }
                        return [`${num.toFixed(2)} jam`, labelMap[String(name)] ?? String(name)]
                      }}
                    />
                    <Bar yAxisId="hours" dataKey="deepHours" stackId="sleep" fill="#6366f1" />
                    <Bar yAxisId="hours" dataKey="lightHours" stackId="sleep" fill="#06b6d4" />
                    <Bar yAxisId="hours" dataKey="remHours" stackId="sleep" fill="#a78bfa" />
                    <Bar
                      yAxisId="hours"
                      dataKey="awakeHours"
                      stackId="sleep"
                      fill="#f59e0b"
                      radius={[4, 4, 0, 0]}
                    />
                    <Line
                      yAxisId="score"
                      type="monotone"
                      dataKey="sleepScore"
                      stroke="#34d399"
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-slate-500">
                  Belum ada data tidur pada rentang ini.
                </div>
              )}
            </div>
          </div>

          {/* HRV + Resting HR & Body Battery Charts */}
          <div className="grid gap-5 lg:grid-cols-2">
            {/* HRV Overnight */}
            <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
              <div className="flex items-center justify-between">
                <div>
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
                    <Activity className="h-3.5 w-3.5" />
                    HRV Overnight (ms)
                  </div>
                  <h3 className="mt-0.5 text-base font-bold text-slate-100">
                    Tren Variabilitas Detak Jantung
                  </h3>
                </div>
                {summary.avgHrv != null && (
                  <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-xs font-semibold text-cyan-300 tabular-nums">
                    Rata-rata: {summary.avgHrv.toFixed(0)} ms
                  </span>
                )}
              </div>

              <div className="mt-4 h-64 w-full">
                {hrvChartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={hrvChartData}
                      margin={{ top: 10, right: 8, left: -12, bottom: 0 }}
                    >
                      <defs>
                        <linearGradient id="hrvFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.02} />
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
                        domain={['auto', 'auto']}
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
                          return [`${num.toFixed(1)} ms`, 'HRV Semalam']
                        }}
                      />
                      {summary.avgHrv != null && (
                        <ReferenceLine
                          y={summary.avgHrv}
                          stroke="#10b981"
                          strokeDasharray="4 4"
                        />
                      )}
                      <Area
                        type="monotone"
                        dataKey="hrv"
                        stroke="#22d3ee"
                        strokeWidth={2.2}
                        fill="url(#hrvFill)"
                        connectNulls
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    Belum ada data HRV.
                  </div>
                )}
              </div>
            </div>

            {/* Resting HR & Body Battery */}
            <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-400">
                    <BatteryCharging className="h-3.5 w-3.5" />
                    Body Battery & Resting HR
                  </div>
                  <h3 className="mt-0.5 text-base font-bold text-slate-100">
                    Energi Harian vs Denyut Istirahat
                  </h3>
                </div>
                <div className="flex gap-3 text-[11px] text-slate-300">
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-emerald-400" /> BB Max
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-amber-400" /> BB Min
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <span className="h-2 w-2 rounded-full bg-rose-400" /> RHR
                  </span>
                </div>
              </div>

              <div className="mt-4 h-64 w-full">
                {hrBatteryChartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart
                      data={hrBatteryChartData}
                      margin={{ top: 10, right: 8, left: -12, bottom: 0 }}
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
                        yAxisId="bb"
                        domain={[0, 100]}
                        stroke="#64748b"
                        fontSize={11}
                        tickLine={false}
                        axisLine={false}
                      />
                      <YAxis
                        yAxisId="rhr"
                        orientation="right"
                        domain={['auto', 'auto']}
                        stroke="#fb7185"
                        fontSize={11}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={(v: number) => `${v}`}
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
                          if (name === 'restingHr') return [`${Math.round(num)} bpm`, 'Resting HR']
                          if (name === 'bbHighest') return [`${Math.round(num)}`, 'BB Tertinggi']
                          return [`${Math.round(num)}`, 'BB Terendah']
                        }}
                      />
                      <Line
                        yAxisId="bb"
                        type="monotone"
                        dataKey="bbHighest"
                        stroke="#34d399"
                        strokeWidth={2}
                        dot={false}
                        connectNulls
                      />
                      <Line
                        yAxisId="bb"
                        type="monotone"
                        dataKey="bbLowest"
                        stroke="#fbbf24"
                        strokeWidth={1.8}
                        strokeDasharray="4 4"
                        dot={false}
                        connectNulls
                      />
                      <Line
                        yAxisId="rhr"
                        type="monotone"
                        dataKey="restingHr"
                        stroke="#fb7185"
                        strokeWidth={2.2}
                        dot={false}
                        connectNulls
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    Belum ada data Body Battery / RHR.
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Recent Days Table */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <HeartPulse className="h-4 w-4 text-emerald-400" />
                <h3 className="text-base font-bold text-slate-100">
                  Tabel Metrik Kesehatan Harian
                </h3>
              </div>
              <span className="text-xs text-slate-400">
                Menampilkan {Math.min(14, recentDescending.length)} hari terakhir
              </span>
            </div>

            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <tr>
                    <th className="py-2.5 pr-3">Tanggal</th>
                    <th className="px-3 py-2.5">Durasi Tidur</th>
                    <th className="px-3 py-2.5">Skor</th>
                    <th className="px-3 py-2.5">HRV</th>
                    <th className="px-3 py-2.5">RHR</th>
                    <th className="px-3 py-2.5">Body Battery</th>
                    <th className="px-3 py-2.5">Stres</th>
                    <th className="px-3 py-2.5">Langkah</th>
                    <th className="pl-3 py-2.5">VO2max</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 tabular-nums">
                  {recentDescending.slice(0, 14).map((d) => (
                    <tr key={d.id} className="hover:bg-slate-800/30">
                      <td className="whitespace-nowrap py-2.5 pr-3 font-medium text-slate-200">
                        {formatDateId(d.metric_date)}
                      </td>
                      <td className="px-3 py-2.5 text-slate-300">
                        {formatDuration(d.sleep_duration_sec)}
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`font-semibold ${
                            (d.sleep_score ?? 0) >= 75
                              ? 'text-emerald-400'
                              : (d.sleep_score ?? 0) >= 55
                                ? 'text-amber-300'
                                : 'text-rose-400'
                          }`}
                        >
                          {d.sleep_score ?? '—'}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 font-semibold text-cyan-300">
                        {d.hrv_overnight_ms != null ? `${Math.round(d.hrv_overnight_ms)} ms` : '—'}
                      </td>
                      <td className="px-3 py-2.5 text-rose-300">
                        {d.resting_hr != null ? `${d.resting_hr} bpm` : '—'}
                      </td>
                      <td className="px-3 py-2.5 text-slate-300">
                        {d.body_battery_lowest ?? '—'} →{' '}
                        <span className="font-semibold text-emerald-300">
                          {d.body_battery_highest ?? '—'}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-amber-300">{d.stress_avg ?? '—'}</td>
                      <td className="px-3 py-2.5 text-slate-300">
                        {d.steps != null ? formatNumberId(d.steps, 0) : '—'}
                      </td>
                      <td className="pl-3 py-2.5 font-semibold text-emerald-300">
                        {d.vo2max != null ? d.vo2max.toFixed(1) : '—'}
                      </td>
                    </tr>
                  ))}
                  {recentDescending.length === 0 && (
                    <tr>
                      <td colSpan={9} className="py-6 text-center text-slate-500">
                        Belum ada metrik kesehatan harian yang tersimpan.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

export default HealthMonitorPage

import { useCallback, useEffect, useState } from 'react'
import {
  Bot,
  CheckCircle2,
  Cpu,
  Database,
  KeyRound,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
  UserCheck,
} from 'lucide-react'
import { api } from '../api/client'
import type { AthleteProfile, GarminStatus } from '../types/api'
import { formatDateId, formatDateTimeId } from '../utils/format'

interface GarminSettingsPageProps {
  onDataChanged: () => void
}

export function GarminSettingsPage({ onDataChanged }: GarminSettingsPageProps) {
  const [status, setStatus] = useState<GarminStatus | null>(null)
  const [profile, setProfile] = useState<AthleteProfile | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // Keys form
  const [garminKey, setGarminKey] = useState('')
  const [geminiKey, setGeminiKey] = useState('')
  const [anthropicKey, setAnthropicKey] = useState('')
  const [savingKeys, setSavingKeys] = useState(false)

  // Sync & Seed state
  const [syncingDays, setSyncingDays] = useState<number | null>(null)
  const [seeding, setSeeding] = useState(false)

  // Profile form
  const [name, setName] = useState('')
  const [maxHr, setMaxHr] = useState('190')
  const [restingHr, setRestingHr] = useState('52')
  const [lthr, setLthr] = useState('')
  const [weightKg, setWeightKg] = useState('')
  const [equipmentAccess, setEquipmentAccess] =
    useState<AthleteProfile['equipment_access']>('full_gym')
  const [injuryNotes, setInjuryNotes] = useState('')
  const [savingProfile, setSavingProfile] = useState(false)

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [statusRes, profileRes] = await Promise.all([api.getGarminStatus(), api.getProfile()])
      setStatus(statusRes)
      setProfile(profileRes)

      setName(profileRes.name)
      setMaxHr(String(profileRes.max_hr))
      setRestingHr(String(profileRes.resting_hr))
      setLthr(profileRes.lthr != null ? String(profileRes.lthr) : '')
      setWeightKg(profileRes.weight_kg != null ? String(profileRes.weight_kg) : '')
      setEquipmentAccess(profileRes.equipment_access)
      setInjuryNotes(profileRes.injury_notes ?? '')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat pengaturan Garmin & profil.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadAll()
  }, [loadAll])

  const handleSaveKeys = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingKeys(true)
    setError(null)
    setNotice(null)
    try {
      const payload: {
        garmin_personal_api_key?: string | null
        gemini_api_key?: string | null
        anthropic_api_key?: string | null
      } = {}
      if (garminKey.trim()) payload.garmin_personal_api_key = garminKey.trim()
      if (geminiKey.trim()) payload.gemini_api_key = geminiKey.trim()
      if (anthropicKey.trim()) payload.anthropic_api_key = anthropicKey.trim()

      const updated = await api.connectKeys(payload)
      setStatus(updated)
      setGarminKey('')
      setGeminiKey('')
      setAnthropicKey('')
      setNotice('Konfigurasi API key berhasil disimpan.')
      onDataChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal menyimpan API key.')
    } finally {
      setSavingKeys(false)
    }
  }

  const handleSync = async (days: number) => {
    setSyncingDays(days)
    setError(null)
    setNotice(null)
    try {
      const res = await api.syncGarmin(days)
      setNotice(
        res.message ||
          `Sinkronisasi ${days} hari selesai: ${res.health_days} hari kesehatan & ${res.activities} aktivitas.`,
      )
      await loadAll()
      onDataChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : `Gagal sinkronisasi Garmin (${days} hari).`)
    } finally {
      setSyncingDays(null)
    }
  }

  const handleSeedDemo = async () => {
    setSeeding(true)
    setError(null)
    setNotice(null)
    try {
      const res = await api.seedDemo()
      setNotice(
        res.message ||
          `Data simulasi 60 hari dimuat (${res.health_days} hari kesehatan, ${res.activities} aktivitas).`,
      )
      await loadAll()
      onDataChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal memuat data simulasi.')
    } finally {
      setSeeding(false)
    }
  }

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingProfile(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await api.updateProfile({
        name: name.trim() || undefined,
        max_hr: Number(maxHr) || 190,
        resting_hr: Number(restingHr) || 52,
        lthr: lthr.trim() ? Number(lthr) : null,
        weight_kg: weightKg.trim() ? Number(weightKg) : null,
        equipment_access: equipmentAccess,
        injury_notes: injuryNotes.trim() || null,
      })
      setProfile(updated)
      setNotice('Profil fisiologi atlet berhasil diperbarui.')
      onDataChanged()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Gagal menyimpan profil atlet.')
    } finally {
      setSavingProfile(false)
    }
  }

  if (loading && !status) {
    return (
      <div className="space-y-5">
        <div className="h-48 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60" />
        <div className="h-64 animate-pulse rounded-2xl border border-slate-800 bg-slate-900/60" />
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
      {notice && (
        <div className="rounded-2xl border border-emerald-500/35 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
          {notice}
        </div>
      )}

      {/* Garmin Personal API & Backfill */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-400">
              <RefreshCw className="h-3.5 w-3.5" />
              Koneksi Garmin Personal API
            </div>
            <h2 className="mt-0.5 text-lg font-bold text-slate-100">
              Sinkronisasi Data Kesehatan & Aktivitas Garmin
            </h2>
          </div>

          {status && (
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${
                  status.is_connected || status.has_garmin_key
                    ? 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                    : 'border-amber-500/35 bg-amber-500/15 text-amber-300'
                }`}
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {status.is_connected || status.has_garmin_key
                  ? 'Garmin API Terkonfigurasi'
                  : 'Belum Terhubung (Gunakan Simulasi atau Input Key)'}
              </span>
            </div>
          )}
        </div>

        {status && (
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
              <div className="text-slate-400">Sinkronisasi Terakhir</div>
              <div className="mt-1 font-semibold text-slate-100">
                {formatDateTimeId(status.last_synced_at)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
              <div className="text-slate-400">Batas Backfill Terlama</div>
              <div className="mt-1 font-semibold text-cyan-300">
                {status.backfill_oldest_date ? formatDateId(status.backfill_oldest_date) : '—'}
              </div>
            </div>
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3 text-xs">
              <div className="text-slate-400">Status Sinkronisasi</div>
              <div className="mt-1 font-semibold text-emerald-300 uppercase">
                {status.sync_status}
              </div>
            </div>
          </div>
        )}

        {status?.last_error && (
          <div className="mt-3 rounded-xl border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
            Error Terakhir: {status.last_error}
          </div>
        )}

        <form onSubmit={handleSaveKeys} className="mt-5 space-y-4">
          <div className="grid gap-4 lg:grid-cols-3">
            <div>
              <label className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-300">
                <span>GARMIN_PERSONAL_API_KEY</span>
                <span
                  className={`text-[10px] ${
                    status?.has_garmin_key ? 'text-emerald-400' : 'text-slate-500'
                  }`}
                >
                  {status?.has_garmin_key ? 'Tersimpan' : 'Kosong'}
                </span>
              </label>
              <input
                type="password"
                value={garminKey}
                onChange={(e) => setGarminKey(e.target.value)}
                placeholder="Masukkan Garmin Personal API key baru..."
                className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-emerald-500"
              />
            </div>

            <div>
              <label className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-300">
                <span>GEMINI_API_KEY (Carbon &amp; Neon — Opsional)</span>
                <span
                  className={`text-[10px] ${
                    status?.has_gemini_key ? 'text-cyan-400' : 'text-slate-500'
                  }`}
                >
                  {status?.has_gemini_key ? 'Tersimpan' : 'Kosong'}
                </span>
              </label>
              <input
                type="password"
                value={geminiKey}
                onChange={(e) => setGeminiKey(e.target.value)}
                placeholder="Masukkan Gemini API key..."
                className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-cyan-500"
              />
            </div>

            <div>
              <label className="mb-1.5 flex items-center justify-between text-xs font-medium text-slate-300">
                <span>ANTHROPIC_API_KEY (Claude Manager — Opsional)</span>
                <span
                  className={`text-[10px] ${
                    status?.has_anthropic_key ? 'text-violet-400' : 'text-slate-500'
                  }`}
                >
                  {status?.has_anthropic_key ? 'Tersimpan' : 'Kosong'}
                </span>
              </label>
              <input
                type="password"
                value={anthropicKey}
                onChange={(e) => setAnthropicKey(e.target.value)}
                placeholder="Masukkan Anthropic API key..."
                className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-xs text-slate-100 outline-none focus:border-violet-500"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800 pt-4">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={syncingDays !== null}
                onClick={() => handleSync(14)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500/25 disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${syncingDays === 14 ? 'animate-spin' : ''}`} />
                {syncingDays === 14 ? 'Menyinkronkan...' : 'Sync 14 Hari'}
              </button>

              <span className="text-xs text-slate-500">Backfill Historis:</span>
              {[30, 90, 180, 365].map((d) => (
                <button
                  key={d}
                  type="button"
                  disabled={syncingDays !== null}
                  onClick={() => handleSync(d)}
                  className="rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 transition hover:bg-slate-700 disabled:opacity-50"
                >
                  {syncingDays === d ? '...' : `${d} Hari`}
                </button>
              ))}

              <button
                type="button"
                disabled={seeding}
                onClick={handleSeedDemo}
                className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/35 bg-cyan-500/10 px-3.5 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20 disabled:opacity-50"
              >
                <Database className="h-3.5 w-3.5" />
                {seeding ? 'Memuat Simulasi...' : 'Muat Data Simulasi 60 Hari'}
              </button>
            </div>

            <button
              type="submit"
              disabled={savingKeys || (!garminKey.trim() && !geminiKey.trim() && !anthropicKey.trim())}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-4 py-2 text-xs font-bold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
            >
              <KeyRound className="h-3.5 w-3.5" />
              {savingKeys ? 'Menyimpan...' : 'Simpan API Keys'}
            </button>
          </div>
        </form>
      </div>

      {/* Multi-Agent AI Division of Labor Cards */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-cyan-400">
          <Cpu className="h-3.5 w-3.5" />
          Arsitektur Multi-Agent AI (Gemini Carbon, Gemini Neon, Claude Manager)
        </div>
        <h3 className="mt-0.5 text-base font-bold text-slate-100">
          Pembagian Tugas &amp; Supervisi Guardrails
        </h3>

        <div className="mt-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-xs text-emerald-100">
          <div className="font-bold text-emerald-300">
            Mode Antigravity Subscription (MCP Plugin Aktif)
          </div>
          <p className="mt-1 leading-relaxed text-emerald-100/90">
            API Key <span className="font-mono">GEMINI_API_KEY</span> dan{' '}
            <span className="font-mono">ANTHROPIC_API_KEY</span> bersifat <strong>opsional</strong>.
            Plugin lokal Antigravity <span className="font-mono text-cyan-300">garmin-hybrid-coach</span>{' '}
            terhubung langsung ke database aplikasi ini melalui MCP sehingga Anda dapat langsung
            memakai langganan Antigravity (Gemini Carbon, Gemini Neon, dan Claude) tanpa biaya API tambahan.
          </p>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-3">
          <div className="rounded-2xl border border-cyan-500/30 bg-cyan-500/5 p-4">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-sm font-bold text-cyan-300">
                <Sparkles className="h-4 w-4" />
                Gemini Carbon (Task Besar)
              </span>
              <span className="rounded bg-cyan-950 px-2 py-0.5 font-mono text-[10px] text-cyan-300">
                {status?.gemini_large_model || 'gemini-4-carbon'}
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">
              Menangani tugas penalaran besar: penyusunan program periodisasi Lari + Strength
              multi-minggu, evaluasi blok 28 hari, dan konsultasi strategis kompleks.
            </p>
          </div>

          <div className="rounded-2xl border border-cyan-500/20 bg-slate-950/70 p-4">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-sm font-bold text-cyan-200">
                <Bot className="h-4 w-4" />
                Gemini Neon (Task Kecil)
              </span>
              <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-[10px] text-cyan-400">
                {status?.gemini_small_model || 'gemini-4-neon'}
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">
              Eksekutor cepat berlatensi rendah: adaptasi menu latihan hari ini berdasarkan HRV/tidur
              dan menjawab pertanyaan konsultasi ringan secara instan.
            </p>
          </div>

          <div className="rounded-2xl border border-violet-500/35 bg-violet-500/10 p-4">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-sm font-bold text-violet-200">
                <ShieldCheck className="h-4 w-4 text-amber-400" />
                Claude Manager
              </span>
              <span className="rounded bg-violet-950 px-2 py-0.5 font-mono text-[10px] text-amber-300">
                {status?.claude_supervisor_model || 'claude-sonnet-4'}
              </span>
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-300">
              Mengaudit setiap output worker Gemini terhadap kaidah sports-science (batas kenaikan
              volume, ACWR aman, hari pemulihan) dengan keputusan Approved atau Revised.
            </p>
          </div>
        </div>
      </div>

      {/* Athlete Physiology Profile */}
      <form
        onSubmit={handleSaveProfile}
        className="rounded-2xl border border-slate-800 bg-slate-900/80 p-5"
      >
        <div className="flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-violet-400">
              <UserCheck className="h-3.5 w-3.5" />
              Profil Fisiologi Atlet
            </div>
            <h3 className="mt-0.5 text-base font-bold text-slate-100">
              Parameter Zona HR, Berat Badan & Akses Alat
            </h3>
          </div>
          {profile && (
            <span className="text-xs text-slate-400">
              VDOT Terestimasi:{' '}
              <strong className="text-emerald-400">{profile.vdot_estimate.toFixed(1)}</strong>
            </span>
          )}
        </div>

        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">Nama Atlet</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
              required
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Max Heart Rate (bpm)
            </label>
            <input
              type="number"
              min={120}
              max={230}
              value={maxHr}
              onChange={(e) => setMaxHr(e.target.value)}
              className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
              required
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Resting Heart Rate (bpm)
            </label>
            <input
              type="number"
              min={30}
              max={110}
              value={restingHr}
              onChange={(e) => setRestingHr(e.target.value)}
              className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
              required
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Lactate Threshold HR / LTHR (bpm)
            </label>
            <input
              type="number"
              min={100}
              max={210}
              value={lthr}
              onChange={(e) => setLthr(e.target.value)}
              placeholder="Opsional (mis. 172)"
              className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Berat Badan (kg)
            </label>
            <input
              type="number"
              step="0.1"
              min={30}
              max={200}
              value={weightKg}
              onChange={(e) => setWeightKg(e.target.value)}
              placeholder="Mis. 68.5"
              className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-300">
              Akses Peralatan Strength
            </label>
            <select
              value={equipmentAccess}
              onChange={(e) =>
                setEquipmentAccess(e.target.value as AthleteProfile['equipment_access'])
              }
              className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
            >
              <option value="full_gym">Full Gym (Barbell & Mesin)</option>
              <option value="dumbbell_home">Dumbbell & Home Gym</option>
              <option value="bodyweight">Bodyweight</option>
            </select>
          </div>
        </div>

        <div className="mt-4">
          <label className="mb-1.5 block text-xs font-medium text-slate-300">
            Catatan Cedera / Preferensi Gerakan
          </label>
          <textarea
            rows={2}
            value={injuryNotes}
            onChange={(e) => setInjuryNotes(e.target.value)}
            placeholder="Mis. riwayat IT band ringan di lutut kiri, butuh penguatan glute medius..."
            className="w-full rounded-xl border border-slate-800 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-emerald-500"
          />
        </div>

        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={savingProfile}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-5 py-2.5 text-xs font-bold text-slate-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <Save className="h-4 w-4" />
            {savingProfile ? 'Menyimpan Profil...' : 'Simpan Profil Atlet'}
          </button>
        </div>
      </form>
    </div>
  )
}

export default GarminSettingsPage

import { useState, type FormEvent } from 'react'
import { Activity, Lock, ShieldCheck } from 'lucide-react'
import { api, setAuthToken } from '../api/client'

interface PinGateProps {
  onAuthenticated: () => void
}

export function PinGate({ onAuthenticated }: PinGateProps) {
  const [pin, setPin] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!pin.trim()) return
    setLoading(true)
    setError(null)
    try {
      const res = await api.loginWithPin(pin.trim())
      setAuthToken(res.access_token)
      onAuthenticated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'PIN tidak valid')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center px-4">
      <div className="w-full max-w-sm rounded-2xl border border-slate-800 bg-slate-900/90 p-6 shadow-2xl">
        <div className="flex flex-col items-center text-center mb-6">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-500/20 via-cyan-500/20 to-violet-500/20 border border-emerald-500/30 mb-3">
            <Activity className="h-6 w-6 text-emerald-400" />
          </div>
          <h1 className="text-lg font-bold text-white">Garmin Hybrid Coach</h1>
          <p className="text-xs text-slate-400 mt-1 flex items-center gap-1">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            Akses privat terlindungi PIN
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="access-pin" className="block text-xs font-medium text-slate-300 mb-1.5">
              Masukkan PIN Akses
            </label>
            <div className="relative">
              <Lock className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-500" />
              <input
                id="access-pin"
                type="password"
                inputMode="numeric"
                autoFocus
                value={pin}
                onChange={(e) => setPin(e.target.value)}
                placeholder="••••••"
                className="w-full rounded-xl border border-slate-700 bg-slate-950 pl-9 pr-3 py-2.5 text-sm text-white placeholder:text-slate-600 focus:border-emerald-500 focus:outline-none"
              />
            </div>
          </div>

          {error && (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading || !pin.trim()}
            className="w-full rounded-xl bg-emerald-500 py-2.5 text-sm font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-50 transition cursor-pointer"
          >
            {loading ? 'Memverifikasi...' : 'Buka Dashboard'}
          </button>
        </form>
      </div>
    </div>
  )
}

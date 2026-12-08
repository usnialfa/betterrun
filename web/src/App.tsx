import { useEffect, useState } from 'react'
import {
  Activity,
  Bot,
  Cpu,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Plus,
  Settings,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react'
import { api, clearAuthToken } from './api/client'
import { PinGate } from './components/PinGate'
import { WorkoutLogModal } from './components/WorkoutLogModal'
import { ActivitiesStrengthPage } from './pages/ActivitiesStrengthPage'
import { CoachStudioPage } from './pages/CoachStudioPage'
import { GarminSettingsPage } from './pages/GarminSettingsPage'
import { HealthMonitorPage } from './pages/HealthMonitorPage'
import { OverviewPage } from './pages/OverviewPage'
import { TrainingEvalPage } from './pages/TrainingEvalPage'

type TabKey = 'overview' | 'activities' | 'health' | 'evaluation' | 'coach' | 'settings'

const NAV_ITEMS: Array<{ key: TabKey; label: string; shortLabel: string; icon: typeof LayoutDashboard }> = [
  { key: 'overview', label: 'Dashboard', shortLabel: 'Dashboard', icon: LayoutDashboard },
  { key: 'activities', label: 'Aktivitas & Strength', shortLabel: 'Aktivitas', icon: Activity },
  { key: 'health', label: 'Health Monitor', shortLabel: 'Health', icon: HeartPulse },
  { key: 'evaluation', label: 'Evaluasi Latihan', shortLabel: 'Evaluasi', icon: TrendingUp },
  { key: 'coach', label: 'AI Hybrid Coach', shortLabel: 'Coach', icon: Bot },
  { key: 'settings', label: 'Garmin & Agen AI', shortLabel: 'Pengaturan', icon: Settings },
]

export function App() {
  const [activeTab, setActiveTab] = useState<TabKey>('overview')
  const [logModalOpen, setLogModalOpen] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)
  const [authChecked, setAuthChecked] = useState(false)
  const [authEnabled, setAuthEnabled] = useState(false)
  const [authenticated, setAuthenticated] = useState(true)

  useEffect(() => {
    let active = true
    const checkAuth = async () => {
      try {
        const res = await api.getAuthStatus()
        if (!active) return
        setAuthEnabled(res.auth_enabled)
        setAuthenticated(!res.auth_enabled || res.authenticated)
      } catch {
        if (!active) return
        // If backend unreachable on first paint, allow main UI to show connection banner
        setAuthenticated(true)
      } finally {
        if (active) setAuthChecked(true)
      }
    }
    void checkAuth()

    const onAuthRequired = () => {
      setAuthEnabled(true)
      setAuthenticated(false)
    }
    window.addEventListener('garmin-coach-auth-required', onAuthRequired)
    return () => {
      active = false
      window.removeEventListener('garmin-coach-auth-required', onAuthRequired)
    }
  }, [])

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-slate-950 text-slate-400 flex items-center justify-center text-sm">
        Memuat Garmin Hybrid Coach...
      </div>
    )
  }

  if (authEnabled && !authenticated) {
    return <PinGate onAuthenticated={() => setAuthenticated(true)} />
  }

  const handleNavigate = (tab: string) => {
    if (NAV_ITEMS.some((n) => n.key === tab)) {
      setActiveTab(tab as TabKey)
    }
  }

  const triggerRefresh = () => {
    setRefreshKey((k) => k + 1)
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Navigation Bar */}
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur-md">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="flex h-16 items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-emerald-500/20 via-cyan-500/20 to-violet-500/20 border border-emerald-500/30">
                <Activity className="h-5 w-5 text-emerald-400" />
              </div>
              <div>
                <h1 className="text-base font-bold tracking-tight text-white flex items-center gap-2">
                  Garmin Hybrid Coach
                  <span className="hidden sm:inline-flex items-center gap-1 rounded-full border border-violet-500/30 bg-violet-500/10 px-2 py-0.5 text-[10px] font-semibold text-violet-300">
                    <ShieldCheck className="h-3 w-3" />
                    Claude Manager
                  </span>
                </h1>
                <p className="text-xs text-slate-400 hidden sm:flex items-center gap-2">
                  <span className="inline-flex items-center gap-1 text-cyan-300/90">
                    <Cpu className="h-3 w-3" />
                    Gemini Carbon (Besar) &amp; Neon (Kecil)
                  </span>
                  <span>•</span>
                  <span>Lari &amp; Strength Terintegrasi</span>
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setLogModalOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 shadow-sm shadow-emerald-500/20 hover:bg-emerald-400 transition cursor-pointer"
              >
                <Plus className="h-4 w-4" />
                <span>Catat Latihan</span>
              </button>
              {authEnabled && (
                <button
                  type="button"
                  title="Kunci sesi"
                  onClick={() => {
                    clearAuthToken()
                    setAuthenticated(false)
                  }}
                  className="inline-flex items-center justify-center rounded-xl border border-slate-800 bg-slate-900 p-2 text-slate-400 hover:text-white hover:border-slate-700 transition cursor-pointer"
                >
                  <LogOut className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>

          {/* Navigation Tabs */}
          <nav className="flex gap-1 overflow-x-auto pb-2 pt-1 no-scrollbar">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon
              const active = activeTab === item.key
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => setActiveTab(item.key)}
                  className={`inline-flex items-center gap-2 whitespace-nowrap rounded-xl px-3.5 py-2 text-xs font-medium transition cursor-pointer ${
                    active
                      ? 'bg-slate-800/90 text-emerald-300 border border-emerald-500/30 shadow-sm'
                      : 'text-slate-400 hover:bg-slate-900 hover:text-slate-200 border border-transparent'
                  }`}
                >
                  <Icon className={`h-4 w-4 ${active ? 'text-emerald-400' : 'text-slate-500'}`} />
                  <span className="hidden md:inline">{item.label}</span>
                  <span className="md:hidden">{item.shortLabel}</span>
                </button>
              )
            })}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
        {activeTab === 'overview' && (
          <OverviewPage
            onNavigate={handleNavigate}
            onOpenLogModal={() => setLogModalOpen(true)}
            refreshKey={refreshKey}
          />
        )}
        {activeTab === 'activities' && (
          <ActivitiesStrengthPage
            onOpenLogModal={() => setLogModalOpen(true)}
            refreshKey={refreshKey}
          />
        )}
        {activeTab === 'health' && <HealthMonitorPage />}
        {activeTab === 'evaluation' && <TrainingEvalPage />}
        {activeTab === 'coach' && <CoachStudioPage />}
        {activeTab === 'settings' && <GarminSettingsPage onDataChanged={triggerRefresh} />}
      </main>

      {/* Log Activity / Strength Modal */}
      <WorkoutLogModal
        isOpen={logModalOpen}
        onClose={() => setLogModalOpen(false)}
        onCreated={() => {
          setLogModalOpen(false)
          triggerRefresh()
        }}
      />
    </div>
  )
}

export default App

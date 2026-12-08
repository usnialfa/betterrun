import type {
  Activity,
  ActivityCreateRequest,
  ActivityDetail,
  ActivityEvaluation,
  AgentExecutionLog,
  AthleteProfile,
  AthleteProfileUpdateRequest,
  CoachEvaluation,
  CoachMessage,
  DailyHealthMetric,
  DashboardOverview,
  GarminStatus,
  PlanCompliance,
  PlanRaceCreateRequest,
  PlannedWorkout,
  StrengthAnalytics,
  TodayAdaptation,
  TrainingLoadDaily,
  TrainingPlan,
  TrainingPlanCreateRequest,
  WeeklySummaryReport,
} from '../types/api'

const RAW_API_HOST =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim().replace(/\/+$/, '') || ''
const BASE = RAW_API_HOST
  ? RAW_API_HOST.endsWith('/api/v1')
    ? RAW_API_HOST
    : `${RAW_API_HOST}/api/v1`
  : '/api/v1'

const AUTH_TOKEN_KEY = 'garmin_coach_token'

export function getAuthToken(): string {
  try {
    return localStorage.getItem(AUTH_TOKEN_KEY) || ''
  } catch {
    return ''
  }
}

export function setAuthToken(token: string): void {
  try {
    if (token) {
      localStorage.setItem(AUTH_TOKEN_KEY, token)
    } else {
      localStorage.removeItem(AUTH_TOKEN_KEY)
    }
  } catch {
    // ignore storage errors
  }
}

export function clearAuthToken(): void {
  setAuthToken('')
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAuthToken()
  const res = await fetch(`${BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers || {}),
    },
    ...init,
  })
  if (res.status === 401 && !path.startsWith('/auth/')) {
    clearAuthToken()
    window.dispatchEvent(new CustomEvent('garmin-coach-auth-required'))
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`
    try {
      const body = await res.json()
      detail = body.detail || JSON.stringify(body)
    } catch {
      detail = await res.text()
    }
    throw new Error(detail)
  }
  if (res.status === 204) {
    return undefined as T
  }
  return (await res.json()) as T
}

export const api = {
  getAuthStatus: () => request<{ auth_enabled: boolean; authenticated: boolean }>('/auth/status'),
  loginWithPin: (pin: string) =>
    request<{ access_token: string; token_type: string }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ pin }),
    }),

  getOverview: () => request<DashboardOverview>('/dashboard/overview'),

  // Garmin & AI keys
  getGarminStatus: () => request<GarminStatus>('/garmin/status'),
  connectKeys: (payload: {
    garmin_personal_api_key?: string | null
    gemini_api_key?: string | null
    anthropic_api_key?: string | null
  }) =>
    request<GarminStatus>('/garmin/connect', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  syncGarmin: (days: number) =>
    request<{ health_days: number; activities: number; message: string }>('/garmin/sync', {
      method: 'POST',
      body: JSON.stringify({ days }),
    }),
  seedDemo: () =>
    request<{ status: string; health_days: number; activities: number; message: string }>('/garmin/seed-demo', {
      method: 'POST',
    }),

  // Profile
  getProfile: () => request<AthleteProfile>('/profile'),
  updateProfile: (payload: AthleteProfileUpdateRequest) =>
    request<AthleteProfile>('/profile', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  // Activities & Strength
  getActivities: (params?: { category?: string; days?: number }) => {
    const q = new URLSearchParams()
    if (params?.category && params.category !== 'all') q.set('category', params.category)
    if (params?.days) q.set('days', String(params.days))
    const qs = q.toString()
    return request<Activity[]>(`/activities${qs ? `?${qs}` : ''}`)
  },
  createActivity: (payload: ActivityCreateRequest) =>
    request<Activity>('/activities', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deleteActivity: (id: number) =>
    request<{ deleted: boolean }>(`/activities/${id}`, {
      method: 'DELETE',
    }),
  getActivityDetail: (id: number) => request<ActivityDetail>(`/activities/${id}/detail`),
  evaluateActivity: (id: number) =>
    request<ActivityEvaluation>(`/activities/${id}/evaluate`, {
      method: 'POST',
    }),

  // Health & Analytics
  getHealthDaily: (days = 30) => request<DailyHealthMetric[]>(`/health/daily?days=${days}`),
  getPmc: (days = 60) => request<TrainingLoadDaily[]>(`/analytics/pmc?days=${days}`),
  getStrengthAnalytics: (days = 60) => request<StrengthAnalytics>(`/analytics/strength?days=${days}`),
  getCompliance: () => request<PlanCompliance | null>('/analytics/compliance'),

  // Multi-Agent Coach
  getActivePlan: () => request<TrainingPlan | null>('/coach/plans/active'),
  getPlans: () => request<TrainingPlan[]>('/coach/plans'),
  generatePlan: (payload: TrainingPlanCreateRequest) =>
    request<TrainingPlan>('/coach/plans/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  addPlanRace: (planId: number, payload: PlanRaceCreateRequest) =>
    request<TrainingPlan>(`/coach/plans/${planId}/races`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  deletePlanRace: (planId: number, raceId: number) =>
    request<TrainingPlan>(`/coach/plans/${planId}/races/${raceId}`, {
      method: 'DELETE',
    }),
  updateWorkout: (id: number, payload: { status?: string; coach_adaptation_note?: string }) =>
    request<PlannedWorkout>(`/coach/workouts/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  adaptToday: () =>
    request<TodayAdaptation>('/coach/today/adapt', {
      method: 'POST',
    }),
  evaluateBlock: (days = 28) =>
    request<CoachEvaluation>(`/coach/evaluate?days=${days}`, {
      method: 'POST',
    }),
  getChatMessages: () => request<CoachMessage[]>('/coach/chat'),
  sendChatMessage: (message: string) =>
    request<CoachMessage>('/coach/chat', {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),
  getAgentLogs: () => request<AgentExecutionLog[]>('/coach/logs'),

  // Export
  getWeeklySummary: (targetDate?: string) =>
    request<WeeklySummaryReport>(`/export/weekly-summary${targetDate ? `?target_date=${targetDate}` : ''}`),
  getPlanIcsUrl: (week?: number) => `${BASE}/export/plan.ics${week ? `?week=${week}` : ''}`,
}

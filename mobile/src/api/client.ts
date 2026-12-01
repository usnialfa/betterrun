export const API_BASE = (
  process.env.EXPO_PUBLIC_API_URL || "http://localhost:8000/api/v1"
)
  .trim()
  .replace(/\/+$/, "");

const API_KEY = (process.env.EXPO_PUBLIC_API_KEY || "").trim();

export interface DailyHealth {
  metric_date: string;
  sleep_duration_sec?: number | null;
  sleep_deep_sec?: number | null;
  sleep_light_sec?: number | null;
  sleep_rem_sec?: number | null;
  sleep_score?: number | null;
  avg_spo2?: number | null;
  avg_respiration_rpm?: number | null;
  resting_hr?: number | null;
  min_hr?: number | null;
  max_hr?: number | null;
  hrv_overnight_ms?: number | null;
  hrv_status?: string | null;
  body_battery_charged?: number | null;
  body_battery_drained?: number | null;
  body_battery_highest?: number | null;
  body_battery_lowest?: number | null;
  stress_avg?: number | null;
  stress_max?: number | null;
  steps?: number | null;
  daily_distance_m?: number | null;
  active_calories?: number | null;
  bmr_calories?: number | null;
  moderate_intensity_min?: number | null;
  vigorous_intensity_min?: number | null;
  floors_climbed?: number | null;
  vo2max?: number | null;
  training_readiness?: number | null;
  training_status?: string | null;
}

export interface Activity {
  id: number;
  garmin_activity_id?: string | null;
  strava_activity_id?: string | null;
  primary_source: string;
  sport_type: string;
  name: string;
  start_time: string;
  duration_sec: number;
  distance_m: number;
  elevation_gain_m?: number | null;
  calories?: number | null;
  avg_pace_sec_km?: number | null;
  avg_hr?: number | null;
  max_hr?: number | null;
  avg_cadence?: number | null;
  avg_power_w?: number | null;
  stride_length_cm?: number | null;
  ground_contact_time_ms?: number | null;
  vertical_oscillation_cm?: number | null;
  training_effect_aerobic?: number | null;
  training_effect_anaerobic?: number | null;
  training_load?: number | null;
  relative_effort?: number | null;
  vo2max_estimate?: number | null;
}

export interface ActivityInsightPoint {
  label: string;
  status: "positive" | "info" | "caution" | "alert";
  detail: string;
}

export interface ActivityEvaluation {
  session_type: string;
  intensity_zone: string;
  effort_score?: number | null;
  efficiency_factor?: number | null;
  efficiency_vs_30d_pct?: number | null;
  recovery_hours_estimate: number;
  headline: string;
  highlights: ActivityInsightPoint[];
  next_session_recommendation: string;
}

export interface ActivityDetail extends Activity {
  moving_time_sec?: number | null;
  evaluation: ActivityEvaluation;
}

export interface TrainingLoadPoint {
  metric_date: string;
  daily_load: number;
  ctl: number;
  atl: number;
  tsb: number;
  acwr?: number | null;
  weekly_volume_km: number;
  readiness_index?: number | null;
  hrv_7d_avg?: number | null;
  hrv_28d_avg?: number | null;
}

export interface InsightItem {
  id: number;
  metric_date: string;
  category: string;
  severity: "positive" | "info" | "caution" | "alert";
  title: string;
  summary: string;
  recommendation: string;
}

export interface TodayDashboard {
  as_of_date: string;
  health?: DailyHealth | null;
  training_load?: TrainingLoadPoint | null;
  insights: InsightItem[];
  recent_activities: Activity[];
}

export interface ProviderStatus {
  provider: "garmin" | "strava";
  is_connected: boolean;
  last_synced_at?: string | null;
  backfill_oldest_date?: string | null;
  sync_status: string;
  last_error?: string | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      "ngrok-skip-browser-warning": "true",
    };
    if (API_KEY) {
      headers["X-API-Key"] = API_KEY;
    }
    const res = await fetch(`${API_BASE}${path}`, {
      headers,
      signal: controller.signal,
      ...init,
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(text || `HTTP ${res.status}`);
    }
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof Error && err.name === "AbortError") {
      throw new Error(`Timeout menghubungi backend (${API_BASE}). Cek server FastAPI / URL ngrok.`);
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  getTodayDashboard: () => request<TodayDashboard>("/dashboard/today"),
  getActivities: (limit = 40) => request<Activity[]>(`/activities?limit=${limit}`),
  getActivityDetail: (id: number | string) => request<ActivityDetail>(`/activities/${id}`),
  getHealthTrends: (days = 30) => request<DailyHealth[]>(`/trends/health?days=${days}`),
  getLoadTrends: (days = 42) => request<TrainingLoadPoint[]>(`/trends/training-load?days=${days}`),
  getSyncStatus: () => request<ProviderStatus[]>("/sync/status"),
  saveGarminKey: (personal_api_key: string) =>
    request<ProviderStatus>("/auth/garmin/key", {
      method: "POST",
      body: JSON.stringify({ personal_api_key }),
    }),
  getStravaAuthUrl: () => request<{ authorize_url: string }>("/auth/strava/authorize"),
  syncNow: () => request<Record<string, unknown>>("/sync/now", { method: "POST" }),
  triggerBackfill: (provider: "garmin" | "strava" | "all", days: number) =>
    request<{ status: string; message: string }>("/sync/backfill", {
      method: "POST",
      body: JSON.stringify({ provider, days }),
    }),
};

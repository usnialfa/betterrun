export interface StrengthSet {
  set_no: number
  reps: number
  weight_kg: number
  rpe?: number | null
  is_warmup?: boolean
}

export interface StrengthExercise {
  exercise_name: string
  muscle_group: string
  sets: StrengthSet[]
  estimated_1rm_kg: number
  tonnage_kg: number
}

export interface ActivityCreateRequest {
  category: 'running' | 'strength' | 'cycling' | 'mobility' | 'other'
  sport_type: string
  name: string
  start_time: string
  duration_sec: number
  distance_m: number
  elevation_gain_m?: number | null
  calories?: number | null
  avg_hr?: number | null
  max_hr?: number | null
  avg_cadence?: number | null
  rpe?: number | null
  notes?: string | null
  strength_exercises?: StrengthExercise[] | null
}

export interface Activity {
  id: number
  source: string
  garmin_activity_id?: string | null
  category: string
  sport_type: string
  name: string
  start_time: string
  duration_sec: number
  moving_time_sec?: number | null
  distance_m: number
  elevation_gain_m?: number | null
  calories?: number | null
  avg_pace_sec_km?: number | null
  avg_hr?: number | null
  max_hr?: number | null
  avg_cadence?: number | null
  avg_power_w?: number | null
  training_effect_aerobic?: number | null
  training_effect_anaerobic?: number | null
  training_load?: number | null
  rpe?: number | null
  notes?: string | null
  strength_exercises?: StrengthExercise[] | null
  total_tonnage_kg: number
  total_sets: number
  total_reps: number
}

export interface DailyHealthMetric {
  id: number
  metric_date: string
  sleep_duration_sec?: number | null
  sleep_deep_sec?: number | null
  sleep_light_sec?: number | null
  sleep_rem_sec?: number | null
  sleep_awake_sec?: number | null
  sleep_score?: number | null
  resting_hr?: number | null
  min_hr?: number | null
  max_hr?: number | null
  hrv_overnight_ms?: number | null
  hrv_status?: string | null
  body_battery_charged?: number | null
  body_battery_drained?: number | null
  body_battery_highest?: number | null
  body_battery_lowest?: number | null
  stress_avg?: number | null
  stress_max?: number | null
  steps?: number | null
  daily_distance_m?: number | null
  active_calories?: number | null
  bmr_calories?: number | null
  moderate_intensity_min?: number | null
  vigorous_intensity_min?: number | null
  avg_spo2?: number | null
  avg_respiration_rpm?: number | null
  vo2max?: number | null
  weight_kg?: number | null
  hydration_ml?: number | null
  training_readiness?: number | null
}

export interface TrainingLoadDaily {
  metric_date: string
  run_load: number
  strength_load: number
  total_load: number
  ctl: number
  atl: number
  tsb: number
  acwr?: number | null
  monotony?: number | null
  strain?: number | null
  weekly_run_km: number
  weekly_strength_sessions: number
  weekly_tonnage_kg: number
  readiness_score?: number | null
  hrv_7d_avg?: number | null
  hrv_28d_avg?: number | null
}

export interface PaceZoneInfo {
  label: string
  min_sec_km: number
  max_sec_km: number
  display: string
  hr_zone: string
}

export interface AthleteProfile {
  id: number
  name: string
  age?: number | null
  weight_kg?: number | null
  height_cm?: number | null
  max_hr: number
  resting_hr: number
  lthr?: number | null
  primary_goal: string
  preferred_run_days: number[]
  preferred_strength_days: number[]
  equipment_access: 'full_gym' | 'dumbbell_home' | 'bodyweight'
  injury_notes?: string | null
  baseline_weekly_km: number
  longest_recent_run_km: number
  vo2max?: number | null
  vdot_estimate: number
  hrv_baseline_ms?: number | null
  avg_sleep_hours?: number | null
  aerobic_efficiency?: number | null
  pace_zones?: Record<string, PaceZoneInfo> | null
  hr_zones?: Record<string, unknown> | null
}

export interface AthleteProfileUpdateRequest {
  name?: string
  age?: number | null
  weight_kg?: number | null
  height_cm?: number | null
  max_hr?: number
  resting_hr?: number
  lthr?: number | null
  primary_goal?: string
  preferred_run_days?: number[]
  preferred_strength_days?: number[]
  equipment_access?: 'full_gym' | 'dumbbell_home' | 'bodyweight'
  injury_notes?: string | null
}

export interface GarminStatus {
  provider: string
  is_connected: boolean
  has_garmin_key: boolean
  has_gemini_key: boolean
  has_anthropic_key: boolean
  gemini_large_model: string
  gemini_small_model: string
  claude_supervisor_model: string
  last_synced_at?: string | null
  backfill_oldest_date?: string | null
  sync_status: string
  last_error?: string | null
}

export interface AuditCheck {
  check: string
  passed: boolean
  detail: string
}

export interface SupervisorReview {
  task_name: string
  task_tier: 'large' | 'small'
  worker_model: string
  manager_model: string
  verdict: 'approved' | 'revised'
  audit_checks: AuditCheck[]
  supervisor_notes: string
  latency_ms: number
}

export interface RunSegment {
  stage: string
  detail: string
  pace: string
}

export interface StrengthPrescriptionItem {
  exercise_name: string
  sets: number
  reps: string
  load_guidance: string
  rest_sec: number
  cue: string
}

export interface PlannedWorkout {
  id: number
  plan_id: number
  workout_date: string
  session_order: number
  week_number: number
  phase: string
  day_of_week: number
  domain: string
  workout_type: string
  title: string
  description: string
  target_distance_km?: number | null
  target_duration_min?: number | null
  target_pace_min_sec_km?: number | null
  target_pace_max_sec_km?: number | null
  target_hr_zone?: string | null
  target_rpe?: number | null
  run_segments?: RunSegment[] | null
  strength_prescription?: StrengthPrescriptionItem[] | null
  status: 'planned' | 'completed' | 'skipped' | 'adapted'
  matched_activity_id?: number | null
  actual_distance_km?: number | null
  actual_duration_min?: number | null
  actual_tonnage_kg?: number | null
  coach_adaptation_note?: string | null
}

export interface PlanRaceCreateRequest {
  name: string
  race_date: string
  distance_km: number
  priority: 'B' | 'C'
  target_time_sec?: number | null
  notes?: string | null
}

export interface PlanRace {
  id: number
  plan_id: number
  name: string
  race_date: string
  distance_km: number
  priority: 'A' | 'B' | 'C' | string
  target_time_sec?: number | null
  notes?: string | null
}

export interface TrainingPlanCreateRequest {
  name?: string | null
  goal_type: '5k' | '10k' | 'half_marathon' | 'marathon' | 'hybrid_fitness'
  target_distance_km?: number | null
  target_time_sec?: number | null
  weeks?: number | null
  target_date?: string | null
  run_days_per_week: number
  strength_days_per_week: number
  long_run_day: number
  rest_days?: number[]
  equipment_access: 'full_gym' | 'dumbbell_home' | 'bodyweight'
  experience_level: 'beginner' | 'intermediate' | 'advanced'
  notes?: string | null
  intermediate_races?: PlanRaceCreateRequest[]
}

export interface TrainingPlan {
  id: number
  name: string
  goal_type: string
  target_distance_km: number
  target_time_sec?: number | null
  start_date: string
  target_date: string
  weeks: number
  run_days_per_week: number
  strength_days_per_week: number
  long_run_day: number
  rest_days?: number[]
  equipment_access: string
  experience_level: string
  current_weekly_km: number
  peak_weekly_km: number
  vdot: number
  pace_zones?: Record<string, PaceZoneInfo> | null
  coach_rationale?: string | null
  supervisor_review?: SupervisorReview | null
  status: string
  workouts: PlannedWorkout[]
  races?: PlanRace[]
}

export interface PlanCompliance {
  plan_id: number
  plan_name: string
  planned_runs: number
  completed_runs: number
  run_compliance_pct: number
  planned_run_km: number
  actual_run_km: number
  km_compliance_pct: number
  planned_strength_sessions: number
  completed_strength_sessions: number
  strength_compliance_pct: number
  weekly_breakdown: Array<{
    week_number: number
    phase: string
    planned_km: number
    actual_km: number
    planned_strength: number
    completed_strength: number
  }>
}

export interface StrengthAnalytics {
  total_sessions: number
  total_tonnage_kg: number
  weekly_tonnage: Array<{
    week_label: string
    tonnage_kg: number
    sessions: number
  }>
  exercise_prs: Array<{
    exercise_name: string
    muscle_group: string
    best_1rm_kg: number
    best_weight_kg: number
    total_tonnage_kg: number
  }>
}

export interface CoachEvaluation {
  headline: string
  overall_status: 'optimal' | 'productive' | 'caution' | 'overreaching'
  fitness_trend_summary: string
  recovery_health_summary: string
  strength_balance_summary: string
  key_findings: string[]
  next_week_recommendations: string[]
  supervisor_review: SupervisorReview
}

export interface TodayAdaptation {
  readiness_score?: number | null
  status: 'go' | 'caution' | 'adapt'
  headline: string
  advice: string
  adapted_workouts: PlannedWorkout[]
  supervisor_review: SupervisorReview
}

export interface CoachMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  task_tier: 'small' | 'large'
  worker_model?: string | null
  manager_model?: string | null
  supervisor_verdict?: string | null
  supervisor_notes?: string | null
  created_at: string
}

export interface AgentExecutionLog {
  id: number
  task_name: string
  task_tier: 'large' | 'small'
  worker_model: string
  manager_model: string
  verdict: 'approved' | 'revised'
  audit_checks?: AuditCheck[] | null
  worker_summary: string
  supervisor_notes: string
  latency_ms: number
  created_at: string
}

export interface DashboardOverview {
  readiness_score?: number | null
  readiness_factors: Record<string, number | string | null>
  today_workouts: PlannedWorkout[]
  latest_health?: DailyHealthMetric | null
  latest_load?: TrainingLoadDaily | null
  compliance?: PlanCompliance | null
  recent_activities: Activity[]
  profile: AthleteProfile
  garmin_status: GarminStatus
  recent_agent_logs: AgentExecutionLog[]
}

export interface WeeklySummaryReport {
  week_start: string
  week_end: string
  markdown: string
  summary: {
    runs_completed: number
    total_run_km: number
    strength_sessions: number
    total_tonnage_kg: number
    avg_sleep_hours?: number | null
    avg_hrv_ms?: number | null
  }
}

export interface ActivityHrZone {
  zone: string
  label: string
  seconds: number
  pct: number
}

export interface ActivityInsight {
  category: string
  severity: 'positive' | 'info' | 'caution'
  title: string
  detail: string
}

export interface GarminExerciseSetSummary {
  category: string
  raw_category?: string | null
  sets: number
  reps: number
  volume: number
  max_weight: number
  duration_sec?: number | null
}

export interface ActivityDetail extends Activity {
  running_dynamics: Record<string, number | string | null | undefined>
  fastest_splits: {
    split_1k_sec?: number | null
    split_mile_sec?: number | null
    split_5k_sec?: number | null
  }
  hr_zone_distribution: ActivityHrZone[]
  garmin_exercise_sets: GarminExerciseSetSummary[]
  day_context: {
    activity_date?: string
    sleep_hours?: number | null
    sleep_score?: number | null
    hrv_ms?: number | null
    resting_hr?: number | null
    readiness_score?: number | null
    ctl?: number | null
    atl?: number | null
    tsb?: number | null
    acwr?: number | null
    matched_planned_title?: string | null
  }
  aerobic_efficiency?: number | null
  baseline_aerobic_efficiency?: number | null
  quick_insights: ActivityInsight[]
}

export interface ActivityEvaluation {
  activity_id: number
  headline: string
  performance_rating: 'excellent' | 'solid' | 'moderate' | 'fatigued'
  execution_summary: string
  physiological_impact: string
  biomechanics_or_strength_notes: string
  strengths: string[]
  improvements: string[]
  recovery_and_next_step: string
  supervisor_review: SupervisorReview
}

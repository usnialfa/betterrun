from datetime import date, datetime, time, timedelta, timezone
import random
from typing import Any

from sqlalchemy.orm import Session

from app.database import SessionLocal, init_db
from app.models import (
    Activity,
    AgentExecutionLog,
    AthleteProfile,
    CoachMessage,
    DailyHealthMetric,
    PlannedWorkout,
    ProviderConnection,
    TrainingLoadDaily,
    TrainingPlan,
)
from app.schemas import TrainingPlanCreateRequest


def _estimate_epley_1rm(sets: list[dict[str, Any]]) -> float:
    best = 0.0
    for s in sets:
        weight = float(s.get("weight_kg", 0.0) or 0.0)
        reps = int(s.get("reps", 0) or 0)
        if weight <= 0 or reps <= 0:
            continue
        est = weight if reps == 1 else weight * (1.0 + reps / 30.0)
        if est > best:
            best = est
    return round(best, 1)


def _build_exercise_entry(
    exercise_name: str,
    muscle_group: str,
    reps: int,
    weight_kg: float,
    num_sets: int,
    rpe: float,
) -> dict[str, Any]:
    sets = [
        {
            "set_no": idx,
            "reps": reps,
            "weight_kg": round(weight_kg, 1),
            "rpe": rpe,
            "is_warmup": False,
        }
        for idx in range(1, num_sets + 1)
    ]
    tonnage = round(sum(s["reps"] * s["weight_kg"] for s in sets), 1)
    return {
        "exercise_name": exercise_name,
        "muscle_group": muscle_group,
        "sets": sets,
        "estimated_1rm_kg": _estimate_epley_1rm(sets),
        "tonnage_kg": tonnage,
    }


def _build_strength_session(
    session_date: date,
    session_index: int,
    rng: random.Random,
) -> Activity:
    progression = min(session_index // 2, 7) * 1.25
    is_lower_focus = session_date.weekday() == 0

    if is_lower_focus:
        name = "Lower Body Power & Posterior Chain"
        exercises = [
            _build_exercise_entry(
                "Back Squat",
                "quads_glutes",
                reps=5,
                weight_kg=80.0 + progression,
                num_sets=4,
                rpe=8.0,
            ),
            _build_exercise_entry(
                "Romanian Deadlift",
                "hamstrings_glutes",
                reps=8,
                weight_kg=70.0 + progression,
                num_sets=3,
                rpe=7.5,
            ),
            _build_exercise_entry(
                "Single-Leg Calf Raise",
                "calves",
                reps=15,
                weight_kg=20.0 + (progression * 0.5),
                num_sets=3,
                rpe=8.0,
            ),
            _build_exercise_entry(
                "Plank",
                "core",
                reps=45,
                weight_kg=0.0,
                num_sets=3,
                rpe=7.0,
            ),
        ]
    else:
        name = "Unilateral & Hybrid Upper Strength"
        exercises = [
            _build_exercise_entry(
                "Bulgarian Split Squat",
                "quads_glutes",
                reps=8,
                weight_kg=32.0 + progression,
                num_sets=3,
                rpe=8.0,
            ),
            _build_exercise_entry(
                "Weighted Pull-Up",
                "back_lats",
                reps=6,
                weight_kg=10.0 + (progression * 0.5),
                num_sets=4,
                rpe=8.0,
            ),
            _build_exercise_entry(
                "Single-Leg Calf Raise",
                "calves",
                reps=15,
                weight_kg=20.0 + (progression * 0.5),
                num_sets=3,
                rpe=7.5,
            ),
            _build_exercise_entry(
                "Plank",
                "core",
                reps=60,
                weight_kg=0.0,
                num_sets=3,
                rpe=7.5,
            ),
        ]

    total_tonnage = round(sum(ex["tonnage_kg"] for ex in exercises), 1)
    total_sets = sum(len(ex["sets"]) for ex in exercises)
    total_reps = sum(s["reps"] for ex in exercises for s in ex["sets"])
    duration_sec = rng.randint(2850, 3450)
    avg_hr = round(rng.uniform(118.0, 132.0), 1)

    return Activity(
        source="garmin",
        garmin_activity_id=f"garmin-demo-str-{session_date.isoformat()}",
        category="strength",
        sport_type="strength_training",
        name=name,
        start_time=datetime.combine(session_date, time(10, 0), tzinfo=timezone.utc),
        duration_sec=duration_sec,
        moving_time_sec=duration_sec - 180,
        distance_m=0.0,
        elevation_gain_m=0.0,
        calories=rng.randint(290, 390),
        avg_pace_sec_km=None,
        avg_hr=avg_hr,
        max_hr=rng.randint(148, 164),
        avg_cadence=None,
        avg_power_w=None,
        training_effect_aerobic=round(rng.uniform(1.8, 2.5), 1),
        training_effect_anaerobic=round(rng.uniform(2.0, 2.9), 1),
        training_load=round(rng.uniform(52.0, 74.0), 1),
        rpe=7.5,
        notes="Sesi strength terperiodisasi untuk stabilitas lari jarak jauh dan ekonomi gerak.",
        strength_exercises=exercises,
        total_tonnage_kg=total_tonnage,
        total_sets=total_sets,
        total_reps=total_reps,
    )


def _build_running_session(
    run_date: date,
    week_idx: int,
    rng: random.Random,
) -> Activity:
    wd = run_date.weekday()
    if wd == 6:  # Sunday long run
        distance_km = round(min(17.5, 11.5 + week_idx * 0.75 + rng.uniform(-0.3, 0.4)), 2)
        pace_sec_km = rng.uniform(328.0, 344.0)
        avg_hr = round(rng.uniform(149.0, 157.0), 1)
        max_hr = rng.randint(165, 174)
        te_aero = round(rng.uniform(3.6, 4.3), 1)
        te_anaero = round(rng.uniform(0.4, 0.9), 1)
        load = round(rng.uniform(125.0, 175.0), 1)
        rpe = 7.0
        name = "Long Run Aerobik"
        notes = "Lari jarak jauh zona aerobik menjaga ketahanan untuk target Half Marathon."
    elif wd == 1:  # Tuesday alternating intervals & easy
        if week_idx % 2 == 1:
            distance_km = round(rng.uniform(8.4, 9.8), 2)
            pace_sec_km = rng.uniform(278.0, 294.0)
            avg_hr = round(rng.uniform(161.0, 169.0), 1)
            max_hr = rng.randint(179, 187)
            te_aero = round(rng.uniform(3.3, 3.9), 1)
            te_anaero = round(rng.uniform(2.1, 2.9), 1)
            load = round(rng.uniform(105.0, 138.0), 1)
            rpe = 8.0
            name = "Interval VO2max 5x1000m"
            notes = "Pemanasan 2 km + 5x1000m pace interval dengan jogging recovery 2 menit."
        else:
            distance_km = round(rng.uniform(7.0, 8.2), 2)
            pace_sec_km = rng.uniform(338.0, 354.0)
            avg_hr = round(rng.uniform(140.0, 148.0), 1)
            max_hr = rng.randint(154, 162)
            te_aero = round(rng.uniform(2.6, 3.1), 1)
            te_anaero = round(rng.uniform(0.1, 0.4), 1)
            load = round(rng.uniform(65.0, 84.0), 1)
            rpe = 5.5
            name = "Easy Run Zona 2"
            notes = "Lari santai membangun kapilarisasi aerobik."
    elif wd == 3:  # Thursday tempo / threshold
        distance_km = round(rng.uniform(8.5, 10.4), 2)
        pace_sec_km = rng.uniform(284.0, 300.0)
        avg_hr = round(rng.uniform(159.0, 167.0), 1)
        max_hr = rng.randint(174, 182)
        te_aero = round(rng.uniform(3.4, 4.0), 1)
        te_anaero = round(rng.uniform(1.2, 2.0), 1)
        load = round(rng.uniform(102.0, 132.0), 1)
        rpe = 7.5
        name = "Tempo Threshold Run"
        notes = "Blok tempo stabil di sekitar lactate threshold."
    else:  # Saturday easy shakeout
        distance_km = round(rng.uniform(5.8, 7.4), 2)
        pace_sec_km = rng.uniform(342.0, 358.0)
        avg_hr = round(rng.uniform(138.0, 146.0), 1)
        max_hr = rng.randint(150, 159)
        te_aero = round(rng.uniform(2.3, 2.9), 1)
        te_anaero = round(rng.uniform(0.1, 0.3), 1)
        load = round(rng.uniform(54.0, 72.0), 1)
        rpe = 5.0
        name = "Easy Recovery Run"
        notes = "Lari pemulihan ringan menjaga frekuensi langkah menjelang Long Run."

    distance_m = round(distance_km * 1000.0, 1)
    duration_sec = int(round(distance_km * pace_sec_km))

    return Activity(
        source="garmin",
        garmin_activity_id=f"garmin-demo-run-{run_date.isoformat()}",
        category="running",
        sport_type="running",
        name=name,
        start_time=datetime.combine(run_date, time(6, 0), tzinfo=timezone.utc),
        duration_sec=duration_sec,
        moving_time_sec=max(duration_sec - 25, int(duration_sec * 0.98)),
        distance_m=distance_m,
        elevation_gain_m=round(rng.uniform(18.0, 95.0), 1),
        calories=int(round(distance_km * 66)),
        avg_pace_sec_km=round(pace_sec_km, 1),
        avg_hr=avg_hr,
        max_hr=max_hr,
        avg_cadence=round(rng.uniform(173.0, 182.0), 1),
        avg_power_w=round(rng.uniform(245.0, 310.0), 1),
        training_effect_aerobic=te_aero,
        training_effect_anaerobic=te_anaero,
        training_load=load,
        rpe=rpe,
        notes=notes,
    )


def seed_demo_data(db: Session, days: int = 60, force: bool = False) -> dict[str, int]:
    """Populate realistic 60-day Garmin history, active hybrid plan, and agent logs."""
    existing_health = db.query(DailyHealthMetric).count()
    existing_activities = db.query(Activity).count()
    if not force and existing_health >= 30:
        return {"health_days": existing_health, "activities": existing_activities}

    if force:
        db.query(PlannedWorkout).delete()
        db.query(TrainingPlan).delete()
        db.query(TrainingLoadDaily).delete()
        db.query(Activity).delete()
        db.query(DailyHealthMetric).delete()
        db.query(CoachMessage).delete()
        db.query(AgentExecutionLog).delete()
        db.flush()

    today = date.today()
    start_day = today - timedelta(days=days - 1)
    rng = random.Random(42)

    connection = (
        db.query(ProviderConnection)
        .filter(ProviderConnection.provider == "garmin")
        .first()
    )
    if connection is None:
        connection = ProviderConnection(provider="garmin")
        db.add(connection)
    connection.is_connected = True
    connection.sync_status = "idle"
    connection.last_synced_at = datetime.now(timezone.utc)
    connection.backfill_oldest_date = start_day
    connection.last_error = None

    profile = db.query(AthleteProfile).filter(AthleteProfile.id == 1).first()
    if profile is None:
        profile = AthleteProfile(id=1)
        db.add(profile)
    profile.name = "Atlet Garmin"
    profile.age = 31
    profile.weight_kg = 68.5
    profile.height_cm = 173.0
    profile.max_hr = 190
    profile.resting_hr = 50
    profile.lthr = 172
    profile.primary_goal = "half_marathon"
    profile.preferred_run_days = [1, 3, 5, 6]
    profile.preferred_strength_days = [0, 4]
    profile.equipment_access = "full_gym"

    existing_dates = {
        row[0] for row in db.query(DailyHealthMetric.metric_date).all()
    }

    for idx in range(days):
        metric_date = start_day + timedelta(days=idx)
        if metric_date in existing_dates:
            continue

        sleep_hours = rng.uniform(6.7, 8.1)
        sleep_total_sec = int(round(sleep_hours * 3600))
        deep_sec = int(round(sleep_total_sec * rng.uniform(0.18, 0.23)))
        rem_sec = int(round(sleep_total_sec * rng.uniform(0.20, 0.25)))
        awake_sec = int(round(sleep_total_sec * rng.uniform(0.02, 0.04)))
        light_sec = max(0, sleep_total_sec - deep_sec - rem_sec - awake_sec)

        sleep_score = int(round(min(90, max(72, 72 + (sleep_hours - 6.7) * 11.5 + rng.uniform(-2.0, 2.5)))))
        resting_hr = int(round(rng.uniform(48, 53)))
        hrv_ms = round(rng.uniform(52.0, 68.0), 1)
        hrv_status = "BALANCED" if hrv_ms >= 55.0 else "UNBALANCED"

        bb_highest = rng.randint(85, 98)
        bb_lowest = rng.randint(22, 38)
        bb_charged = rng.randint(54, 72)
        bb_drained = rng.randint(48, 68)
        stress_avg = rng.randint(22, 36)

        is_run_day = metric_date.weekday() in (1, 3, 5, 6)
        steps = rng.randint(10200, 14500) if is_run_day else rng.randint(7800, 10800)

        progress = idx / max(1, days - 1)
        vo2max_val = round(min(49.4, max(47.6, 47.6 + 1.8 * progress + rng.uniform(-0.08, 0.08))), 1)
        if idx == days - 1:
            vo2max_val = 49.4

        db.add(
            DailyHealthMetric(
                metric_date=metric_date,
                sleep_duration_sec=sleep_total_sec,
                sleep_deep_sec=deep_sec,
                sleep_light_sec=light_sec,
                sleep_rem_sec=rem_sec,
                sleep_awake_sec=awake_sec,
                sleep_score=sleep_score,
                resting_hr=resting_hr,
                min_hr=resting_hr - 3,
                max_hr=rng.randint(155, 184) if is_run_day else rng.randint(124, 152),
                hrv_overnight_ms=hrv_ms,
                hrv_status=hrv_status,
                body_battery_charged=bb_charged,
                body_battery_drained=bb_drained,
                body_battery_highest=bb_highest,
                body_battery_lowest=bb_lowest,
                stress_avg=stress_avg,
                stress_max=rng.randint(60, 86),
                steps=steps,
                daily_distance_m=round(steps * 0.78, 1),
                active_calories=rng.randint(680, 1120) if is_run_day else rng.randint(390, 620),
                bmr_calories=1640,
                moderate_intensity_min=rng.randint(22, 48),
                vigorous_intensity_min=rng.randint(28, 64) if is_run_day else rng.randint(0, 20),
                avg_spo2=round(rng.uniform(96.5, 98.8), 1),
                avg_respiration_rpm=round(rng.uniform(13.9, 15.4), 1),
                vo2max=vo2max_val,
                weight_kg=round(68.5 + rng.uniform(-0.3, 0.3), 1),
                hydration_ml=rng.randint(2300, 3100),
                training_readiness=int(round(min(94, max(58, sleep_score * 0.65 + (hrv_ms - 40) * 0.85)))),
            )
        )

    existing_garmin_ids = {
        row[0]
        for row in db.query(Activity.garmin_activity_id)
        .filter(Activity.garmin_activity_id.isnot(None))
        .all()
    }

    run_candidates = [
        start_day + timedelta(days=idx)
        for idx in range(days - 1)
        if (start_day + timedelta(days=idx)).weekday() in (1, 3, 5, 6)
    ]
    run_dates = run_candidates[-32:] if len(run_candidates) > 32 else run_candidates

    for run_date in run_dates:
        gid = f"garmin-demo-run-{run_date.isoformat()}"
        if gid in existing_garmin_ids:
            continue
        week_idx = max(0, (run_date - start_day).days // 7)
        db.add(_build_running_session(run_date, week_idx, rng))

    strength_candidates = [
        start_day + timedelta(days=idx)
        for idx in range(days - 1)
        if (start_day + timedelta(days=idx)).weekday() in (0, 4)
    ]
    strength_dates = strength_candidates[-16:] if len(strength_candidates) > 16 else strength_candidates

    for s_idx, s_date in enumerate(strength_dates):
        gid = f"garmin-demo-str-{s_date.isoformat()}"
        if gid in existing_garmin_ids:
            continue
        db.add(_build_strength_session(s_date, s_idx, rng))

    db.commit()

    from app.services.analytics_engine import recompute_analytics_and_profile
    from app.services.hybrid_planner_engine import generate_hybrid_plan

    try:
        from app.services.hybrid_planner_engine import match_activities_to_active_plan
    except ImportError:
        from app.services.analytics_engine import match_activities_to_active_plan

    recompute_analytics_and_profile(db)

    plan_request = TrainingPlanCreateRequest(
        goal_type="half_marathon",
        target_distance_km=21.1,
        target_time_sec=6300,
        weeks=10,
        run_days_per_week=4,
        strength_days_per_week=2,
        long_run_day=6,
        equipment_access="full_gym",
        experience_level="intermediate",
    )
    generate_hybrid_plan(
        db,
        plan_request,
        start_date=today - timedelta(days=14),
        coach_rationale=(
            "Program Hybrid Half Marathon 10 minggu disusun dari data historis Garmin 60 hari terakhir "
            "(VO2max ~49.4, baseline ~32 km/minggu) dengan 2 sesi strength terperiodisasi tanpa "
            "mengganggu sesi kualitas lari."
        ),
    )

    match_activities_to_active_plan(db)

    if db.query(CoachMessage).count() == 0:
        db.add_all(
            [
                CoachMessage(
                    role="user",
                    content=(
                        "Evaluasi kesiapan saya masuk fase Build Half Marathon dan bagaimana "
                        "pengaturan sesi Back Squat agar tidak mengganggu Long Run Minggu?"
                    ),
                    task_tier="large",
                    worker_model="gemini-4-carbon",
                    manager_model="claude-sonnet-4-20250514",
                    supervisor_verdict="approved",
                    supervisor_notes="Permintaan evaluasi periodisasi hybrid diteruskan ke Gemini Carbon.",
                ),
                CoachMessage(
                    role="assistant",
                    content=(
                        "Berdasarkan riwayat Garmin 60 hari terakhir, VO2max Anda meningkat stabil menuju 49.4 "
                        "dengan rata-rata HRV ~60 ms dan tidur ~7.4 jam. Penjadwalan Lower Body Strength pada Senin "
                        "memberikan jeda >48 jam sebelum Tempo Kamis dan Long Run Minggu sehingga performa lari tetap terjaga."
                    ),
                    task_tier="large",
                    worker_model="gemini-4-carbon",
                    manager_model="claude-sonnet-4-20250514",
                    supervisor_verdict="approved",
                    supervisor_notes="Terverifikasi: jarak sesi strength berat ke sesi kualitas >= 48 jam dan ACWR aman.",
                ),
            ]
        )

    if db.query(AgentExecutionLog).count() == 0:
        db.add_all(
            [
                AgentExecutionLog(
                    task_name="generate_hybrid_training_plan",
                    task_tier="large",
                    worker_model="gemini-4-carbon",
                    manager_model="claude-sonnet-4-20250514",
                    verdict="approved",
                    audit_checks=[
                        {
                            "check": "weekly_km_progression_cap",
                            "passed": True,
                            "detail": "Progresi jarak mingguan <= 10% dengan minggu deload terstruktur.",
                        },
                        {
                            "check": "strength_quality_run_spacing",
                            "passed": True,
                            "detail": "Sesi strength berat terpisah >= 48 jam dari sesi interval dan long run.",
                        },
                    ],
                    worker_summary=(
                        "Menyusun program Hybrid Half Marathon 10 minggu (4 lari + 2 strength/minggu) "
                        "berbasis VO2max 49.4 dan baseline 32 km/minggu."
                    ),
                    supervisor_notes="Rencana disetujui oleh supervisor Claude tanpa pelanggaran safety guardrail.",
                    latency_ms=1420,
                ),
                AgentExecutionLog(
                    task_name="daily_readiness_adaptation",
                    task_tier="small",
                    worker_model="gemini-4-neon",
                    manager_model="claude-sonnet-4-20250514",
                    verdict="approved",
                    audit_checks=[
                        {
                            "check": "hrv_and_sleep_threshold",
                            "passed": True,
                            "detail": "HRV semalam berada dalam rentang baseline 28 hari dengan skor tidur >= 72.",
                        },
                        {
                            "check": "acwr_safety_guard",
                            "passed": True,
                            "detail": "Rasio beban akut-kronis (ACWR) berada pada zona optimal.",
                        },
                    ],
                    worker_summary=(
                        "Evaluasi readiness harian: kondisi pemulihan baik, latihan hari ini dilanjutkan "
                        "sesuai target zona HR dan RPE."
                    ),
                    supervisor_notes="Adaptasi harian disetujui oleh supervisor Claude.",
                    latency_ms=410,
                ),
            ]
        )

    db.commit()

    health_count = db.query(DailyHealthMetric).count()
    activity_count = db.query(Activity).count()
    return {"health_days": health_count, "activities": activity_count}


if __name__ == "__main__":
    init_db()
    with SessionLocal() as session:
        result = seed_demo_data(session)
        print(f"Demo data seeded: {result}")

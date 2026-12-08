from __future__ import annotations

import asyncio
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.main as app_main
from app.database import Base, get_db
from app.main import app
from app.models import (
    Activity,
    AthleteProfile,
    DailyHealthMetric,
    PlannedWorkout,
    TrainingLoadDaily,
    TrainingPlan,
)
from app.schemas import TrainingPlanCreateRequest
from app.services import coach_orchestrator
from app.services.analytics_engine import (
    compute_pace_zones,
    compute_strength_metrics,
    estimate_vdot,
    recompute_analytics_and_profile,
)
from app.services.coach_orchestrator import (
    ClaudeSupervisor,
    _PlanStrategyLLM,
    _TodayAdaptationLLM,
)
from app.services.hybrid_planner_engine import (
    HIGH_PRIORITY_RUN_TYPES,
    LOWER_STRENGTH_TYPES,
    generate_hybrid_plan,
)


@pytest.fixture()
def isolated_db(tmp_path: Path):
    """Create an isolated SQLite database per test without touching garmin_coach.db."""
    db_path = tmp_path / "test.db"
    test_engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=test_engine)

    db = TestingSessionLocal()
    try:
        yield db, TestingSessionLocal, test_engine
    finally:
        db.close()
        test_engine.dispose()


@pytest.fixture()
def client(isolated_db, monkeypatch: pytest.MonkeyPatch):
    """Provide a FastAPI TestClient wired to the isolated tmp_path SQLite DB."""
    _, TestingSessionLocal, test_engine = isolated_db

    def _override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    monkeypatch.setattr(app_main, "init_db", lambda: Base.metadata.create_all(bind=test_engine))
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1. VDOT & Pace Zones Math
# ---------------------------------------------------------------------------


def test_vdot_and_pace_zones_monotonic_order():
    vdot_fast_5k = estimate_vdot(5.0, 20 * 60)
    vdot_slower_5k = estimate_vdot(5.0, 26 * 60)
    vdot_10k = estimate_vdot(10.0, 42 * 60)

    assert 45.0 <= vdot_fast_5k <= 55.0
    assert vdot_fast_5k > vdot_slower_5k
    assert 45.0 <= vdot_10k <= 55.0

    zones = compute_pace_zones(vdot_10k, target_race_pace_sec_km=252.0)
    required_keys = ["interval", "threshold", "marathon", "easy", "recovery", "repetition", "race"]
    for key in required_keys:
        assert key in zones
        assert zones[key]["min_sec_km"] < zones[key]["max_sec_km"]
        assert "/km" in zones[key]["display"]

    # Faster zones have lower sec/km: interval < threshold < marathon < easy < recovery
    assert zones["interval"]["min_sec_km"] < zones["threshold"]["min_sec_km"]
    assert zones["threshold"]["min_sec_km"] < zones["marathon"]["min_sec_km"]
    assert zones["marathon"]["min_sec_km"] < zones["easy"]["min_sec_km"]
    assert zones["easy"]["min_sec_km"] < zones["recovery"]["min_sec_km"]

    assert zones["interval"]["max_sec_km"] < zones["threshold"]["max_sec_km"]
    assert zones["threshold"]["max_sec_km"] < zones["marathon"]["max_sec_km"]
    assert zones["marathon"]["max_sec_km"] < zones["easy"]["max_sec_km"]
    assert zones["easy"]["max_sec_km"] < zones["recovery"]["max_sec_km"]


# ---------------------------------------------------------------------------
# 2. TRIMP, sRPE, CTL / ATL / TSB / ACWR & Readiness
# ---------------------------------------------------------------------------


def test_trimp_srpe_pmc_and_readiness_computation(isolated_db):
    db, _, _ = isolated_db
    today = date.today()
    start_day = today - timedelta(days=34)

    profile = AthleteProfile(id=1, max_hr=190, resting_hr=50)
    db.add(profile)
    db.commit()

    # Seed 35 days of health metrics and alternating running (TRIMP) + strength (sRPE) sessions
    for offset in range(35):
        day = start_day + timedelta(days=offset)
        db.add(
            DailyHealthMetric(
                metric_date=day,
                sleep_duration_sec=int(7.6 * 3600),
                sleep_score=82,
                resting_hr=50,
                hrv_overnight_ms=62.0,
                body_battery_highest=90,
                vo2max=49.0,
                weight_kg=68.5,
            )
        )
        if offset % 2 == 0:
            # Running session without Garmin training_load -> triggers Banister TRIMP formula
            db.add(
                Activity(
                    source="garmin",
                    garmin_activity_id=f"test-run-{day.isoformat()}",
                    category="running",
                    sport_type="running",
                    name="Tempo Aerobik",
                    start_time=datetime.combine(day, time(6, 0), tzinfo=timezone.utc),
                    duration_sec=2700,
                    distance_m=9000.0,
                    avg_hr=158.0,
                    training_load=None,
                    rpe=7.0,
                )
            )
        if offset % 3 == 1:
            # Strength session -> triggers sRPE formula (duration_min * rpe * 0.65)
            exercises, tonnage, sets_cnt, reps_cnt = compute_strength_metrics(
                [
                    {
                        "exercise_name": "Back Squat",
                        "muscle_group": "quads_glutes",
                        "sets": [
                            {"set_no": 1, "reps": 5, "weight_kg": 90.0, "rpe": 8.0},
                            {"set_no": 2, "reps": 5, "weight_kg": 90.0, "rpe": 8.0},
                        ],
                    }
                ]
            )
            db.add(
                Activity(
                    source="manual",
                    category="strength",
                    sport_type="strength_training",
                    name="Lower Strength",
                    start_time=datetime.combine(day, time(17, 0), tzinfo=timezone.utc),
                    duration_sec=3000,
                    distance_m=0.0,
                    rpe=8.0,
                    strength_exercises=exercises,
                    total_tonnage_kg=tonnage,
                    total_sets=sets_cnt,
                    total_reps=reps_cnt,
                )
            )

    db.commit()

    updated_profile = recompute_analytics_and_profile(db)
    loads = (
        db.query(TrainingLoadDaily)
        .order_by(TrainingLoadDaily.metric_date.asc())
        .all()
    )
    assert len(loads) == 35

    run_days_with_load = [row for row in loads if row.run_load > 0]
    strength_days_with_load = [row for row in loads if row.strength_load > 0]
    assert len(run_days_with_load) > 0
    assert len(strength_days_with_load) > 0
    # sRPE for 50 min * RPE 8.0 * 0.65 = 260.0
    assert strength_days_with_load[0].strength_load == pytest.approx(260.0, abs=0.2)

    latest = loads[-1]
    assert latest.ctl > 0
    assert latest.atl > 0
    assert isinstance(latest.tsb, float)
    assert latest.tsb == pytest.approx(latest.ctl - latest.atl, abs=0.2)
    assert latest.acwr is not None and latest.acwr > 0
    assert latest.readiness_score is not None
    assert 0 <= latest.readiness_score <= 100

    assert updated_profile.vdot_estimate > 20.0
    assert updated_profile.baseline_weekly_km > 0
    assert updated_profile.pace_zones is not None
    assert updated_profile.hr_zones is not None


# ---------------------------------------------------------------------------
# 3. Concurrent Hybrid Planner Interference Rule
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "goal_type,run_days,strength_days,long_run_day,equipment",
    [
        ("half_marathon", 4, 2, 6, "full_gym"),
        ("10k", 5, 3, 6, "dumbbell_home"),
        ("5k", 4, 2, 5, "bodyweight"),
    ],
)
def test_hybrid_planner_concurrent_interference_rule(
    isolated_db,
    goal_type: str,
    run_days: int,
    strength_days: int,
    long_run_day: int,
    equipment: str,
):
    db, _, _ = isolated_db
    req = TrainingPlanCreateRequest(
        goal_type=goal_type,
        weeks=8,
        run_days_per_week=run_days,
        strength_days_per_week=strength_days,
        long_run_day=long_run_day,
        equipment_access=equipment,
        experience_level="intermediate",
    )
    plan = generate_hybrid_plan(db, req, start_date=date(2026, 3, 2))
    assert plan.status == "active"
    assert len(plan.workouts) > 0

    high_priority_dates = {
        w.workout_date
        for w in plan.workouts
        if w.domain == "running" and w.workout_type in HIGH_PRIORITY_RUN_TYPES
    }
    assert len(high_priority_dates) > 0

    for w in plan.workouts:
        if w.domain == "strength" and w.workout_type in LOWER_STRENGTH_TYPES:
            next_day = w.workout_date + timedelta(days=1)
            assert next_day not in high_priority_dates, (
                f"Interference violation on {w.workout_date}: {w.workout_type} "
                f"placed before high-priority run on {next_day}"
            )


# ---------------------------------------------------------------------------
# 4. Claude Supervisor Guardrail Auto-Revision
# ---------------------------------------------------------------------------


def test_claude_supervisor_revises_interference_violation(isolated_db):
    db, _, _ = isolated_db
    start_day = date.today() + timedelta(days=1)

    plan = TrainingPlan(
        name="Plan Pelanggaran Interferensi",
        goal_type="10k",
        target_distance_km=10.0,
        start_date=start_day,
        target_date=start_day + timedelta(days=13),
        weeks=2,
        run_days_per_week=4,
        strength_days_per_week=2,
        long_run_day=start_day.weekday(),
        equipment_access="full_gym",
        experience_level="intermediate",
        current_weekly_km=25.0,
        peak_weekly_km=26.5,
        vdot=46.0,
        status="active",
    )
    db.add(plan)
    db.flush()

    bad_strength = PlannedWorkout(
        plan_id=plan.id,
        workout_date=start_day,
        session_order=1,
        week_number=1,
        phase="Build",
        day_of_week=start_day.weekday(),
        domain="strength",
        workout_type="lower_strength",
        title="Kekuatan Tubuh Bawah (Build)",
        description="Sesi Squat berat",
        target_duration_min=50,
        status="planned",
    )
    next_day_long_run = PlannedWorkout(
        plan_id=plan.id,
        workout_date=start_day + timedelta(days=1),
        session_order=1,
        week_number=1,
        phase="Build",
        day_of_week=(start_day + timedelta(days=1)).weekday(),
        domain="running",
        workout_type="long_run",
        title="Long Run Build (14.0 km)",
        description="Long run kunci",
        target_distance_km=14.0,
        target_duration_min=80,
        status="planned",
    )
    db.add_all([bad_strength, next_day_long_run])
    db.commit()
    db.refresh(plan)

    supervisor = ClaudeSupervisor(db)
    review = asyncio.run(
        supervisor.review_plan(
            plan=plan,
            worker_model="gemini-4-carbon",
            worker_summary="Draft plan with deliberate interference",
            latest_load=None,
            readiness_score=82,
            start_ts=0.0,
        )
    )

    assert review.verdict == "revised"
    db.refresh(bad_strength)
    assert bad_strength.workout_type == "upper_core_strength"
    assert bad_strength.coach_adaptation_note is not None
    anti_interference_check = next(
        c for c in review.audit_checks if "Anti-Interferensi" in c.check
    )
    assert anti_interference_check.passed is False


def test_claude_supervisor_revises_excessive_mileage_jump(isolated_db):
    db, _, _ = isolated_db
    start_day = date.today() + timedelta(days=1)

    plan = TrainingPlan(
        name="Plan Lonjakan Volume Berlebih",
        goal_type="half_marathon",
        target_distance_km=21.1,
        start_date=start_day,
        target_date=start_day + timedelta(days=13),
        weeks=2,
        run_days_per_week=3,
        strength_days_per_week=1,
        long_run_day=6,
        equipment_access="full_gym",
        experience_level="intermediate",
        current_weekly_km=20.0,
        peak_weekly_km=32.0,
        vdot=45.0,
        status="active",
    )
    db.add(plan)
    db.flush()

    # Week 1: 20 km total; Week 2: 32 km total (+60% jump > 10% guardrail)
    w1_r1 = PlannedWorkout(
        plan_id=plan.id,
        workout_date=start_day,
        session_order=1,
        week_number=1,
        phase="Base",
        day_of_week=start_day.weekday(),
        domain="running",
        workout_type="easy",
        title="Easy Run 1",
        description="Easy",
        target_distance_km=10.0,
        target_duration_min=55,
        status="planned",
    )
    w1_r2 = PlannedWorkout(
        plan_id=plan.id,
        workout_date=start_day + timedelta(days=3),
        session_order=1,
        week_number=1,
        phase="Base",
        day_of_week=(start_day + timedelta(days=3)).weekday(),
        domain="running",
        workout_type="long_run",
        title="Long Run 1",
        description="Long",
        target_distance_km=10.0,
        target_duration_min=55,
        status="planned",
    )
    w2_r1 = PlannedWorkout(
        plan_id=plan.id,
        workout_date=start_day + timedelta(days=7),
        session_order=1,
        week_number=2,
        phase="Build",
        day_of_week=(start_day + timedelta(days=7)).weekday(),
        domain="running",
        workout_type="easy",
        title="Easy Run 2",
        description="Easy",
        target_distance_km=16.0,
        target_duration_min=85,
        status="planned",
    )
    w2_r2 = PlannedWorkout(
        plan_id=plan.id,
        workout_date=start_day + timedelta(days=10),
        session_order=1,
        week_number=2,
        phase="Build",
        day_of_week=(start_day + timedelta(days=10)).weekday(),
        domain="running",
        workout_type="long_run",
        title="Long Run 2",
        description="Long",
        target_distance_km=16.0,
        target_duration_min=85,
        status="planned",
    )
    db.add_all([w1_r1, w1_r2, w2_r1, w2_r2])
    db.commit()
    db.refresh(plan)

    supervisor = ClaudeSupervisor(db)
    review = asyncio.run(
        supervisor.review_plan(
            plan=plan,
            worker_model="gemini-4-carbon",
            worker_summary="Draft plan with +60% mileage spike",
            latest_load=None,
            readiness_score=85,
            start_ts=0.0,
        )
    )

    assert review.verdict == "revised"
    volume_check = next(c for c in review.audit_checks if "Progresi Volume" in c.check)
    assert volume_check.passed is False

    db.refresh(w2_r1)
    db.refresh(w2_r2)
    revised_wk2_km = (w2_r1.target_distance_km or 0.0) + (w2_r2.target_distance_km or 0.0)
    assert revised_wk2_km <= 22.5  # <= 20.0 * 1.10 (+ rounding tolerance)


# ---------------------------------------------------------------------------
# 5. FastAPI End-to-End Endpoints
# ---------------------------------------------------------------------------


def test_end_to_end_api_workflow(client: TestClient):
    # 1) Seed 60-day demo data
    seed_resp = client.post("/api/v1/garmin/seed-demo")
    assert seed_resp.status_code == 200
    seed_data = seed_resp.json()
    assert seed_data["health_days"] >= 60
    assert seed_data["activities"] >= 40

    # 2) Dashboard overview
    dash_resp = client.get("/api/v1/dashboard/overview")
    assert dash_resp.status_code == 200
    dash_data = dash_resp.json()
    assert dash_data["readiness_score"] is not None
    assert 0 <= dash_data["readiness_score"] <= 100
    assert "profile" in dash_data and dash_data["profile"]["vdot_estimate"] > 0
    assert "garmin_status" in dash_data and dash_data["garmin_status"]["is_connected"] is True

    # 3) Log manual Strength Training session (Back Squat + Romanian Deadlift)
    strength_payload = {
        "category": "strength",
        "sport_type": "strength_training",
        "name": "Lower Body Squat & RDL",
        "start_time": datetime.now(timezone.utc).isoformat(),
        "duration_sec": 3000,
        "rpe": 8.0,
        "strength_exercises": [
            {
                "exercise_name": "Back Squat",
                "muscle_group": "quads_glutes",
                "sets": [
                    {"set_no": 1, "reps": 5, "weight_kg": 85.0, "rpe": 8.0, "is_warmup": False},
                    {"set_no": 2, "reps": 5, "weight_kg": 85.0, "rpe": 8.0, "is_warmup": False},
                    {"set_no": 3, "reps": 5, "weight_kg": 85.0, "rpe": 8.5, "is_warmup": False},
                ],
            },
            {
                "exercise_name": "Romanian Deadlift",
                "muscle_group": "hamstrings_glutes",
                "sets": [
                    {"set_no": 1, "reps": 8, "weight_kg": 75.0, "rpe": 7.5, "is_warmup": False},
                    {"set_no": 2, "reps": 8, "weight_kg": 75.0, "rpe": 8.0, "is_warmup": False},
                ],
            },
        ],
    }
    act_resp = client.post("/api/v1/activities", json=strength_payload)
    assert act_resp.status_code == 201
    act_data = act_resp.json()
    assert act_data["total_tonnage_kg"] > 0
    assert act_data["strength_exercises"] is not None
    assert len(act_data["strength_exercises"]) == 2
    assert all(ex["estimated_1rm_kg"] > 0 for ex in act_data["strength_exercises"])

    # 4) Generate Hybrid Plan (Gemini Carbon + Claude Supervisor)
    plan_req = {
        "name": "Test Hybrid Half Marathon",
        "goal_type": "half_marathon",
        "target_distance_km": 21.1,
        "target_time_sec": 6300,
        "weeks": 8,
        "run_days_per_week": 4,
        "strength_days_per_week": 2,
        "long_run_day": 6,
        "equipment_access": "full_gym",
        "experience_level": "intermediate",
    }
    plan_resp = client.post("/api/v1/coach/plans/generate", json=plan_req)
    assert plan_resp.status_code == 200
    plan_data = plan_resp.json()
    assert plan_data["status"] == "active"
    assert plan_data["supervisor_review"] is not None
    assert "gemini-4-carbon" in plan_data["supervisor_review"]["worker_model"]
    assert plan_data["supervisor_review"]["verdict"] in ("approved", "revised")

    # 5) Today Adaptation (Gemini Neon + Claude Supervisor)
    adapt_resp = client.post("/api/v1/coach/today/adapt")
    assert adapt_resp.status_code == 200
    adapt_data = adapt_resp.json()
    assert adapt_data["status"] in ("go", "caution", "adapt")
    assert adapt_data["supervisor_review"] is not None
    assert "gemini-4-neon" in adapt_data["supervisor_review"]["worker_model"]

    # 6) Coach Chat
    chat_resp = client.post(
        "/api/v1/coach/chat",
        json={"message": "Bagaimana kondisi readiness dan latihan saya hari ini?"},
    )
    assert chat_resp.status_code == 200
    chat_data = chat_resp.json()
    assert chat_data["role"] == "assistant"
    assert len(chat_data["content"]) > 10

    # 7) Export ICS Calendar
    ics_resp = client.get("/api/v1/export/plan.ics")
    assert ics_resp.status_code == 200
    assert ics_resp.headers["content-type"].startswith("text/calendar")
    assert "BEGIN:VCALENDAR" in ics_resp.text
    assert "BEGIN:VEVENT" in ics_resp.text

    # 8) Export Weekly Summary
    summary_resp = client.get("/api/v1/export/weekly-summary")
    assert summary_resp.status_code == 200
    summary_data = summary_resp.json()
    assert "markdown" in summary_data and isinstance(summary_data["markdown"], str)
    assert "summary" in summary_data and isinstance(summary_data["summary"], dict)


def test_coach_endpoints_exact_worker_models_with_gemini_output(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """Verify exact worker_model strings when Gemini structured output succeeds."""

    async def _fake_call_gemini_structured(
        api_key: str,
        model: str,
        system_instruction: str,
        prompt: str,
        response_schema: type[Any],
    ):
        if response_schema is _PlanStrategyLLM:
            return (
                _PlanStrategyLLM(
                    coach_rationale="Strategi periodisasi terstruktur berbasis VDOT dan kontrol beban.",
                    key_focus_points=["80% lari aerobik Z2", "Jarak 48 jam kekuatan kaki vs lari kunci"],
                ),
                None,
            )
        if response_schema is _TodayAdaptationLLM:
            return (
                _TodayAdaptationLLM(
                    status="go",
                    headline="Siap Latihan Sesuai Target",
                    advice="HRV dan skor tidur stabil; jalankan sesi hari ini sesuai rencana.",
                    adjustments=[],
                ),
                None,
            )
        return None, "unsupported_schema"

    monkeypatch.setattr(
        coach_orchestrator,
        "_call_gemini_structured",
        _fake_call_gemini_structured,
    )

    plan_resp = client.post(
        "/api/v1/coach/plans/generate",
        json={
            "goal_type": "10k",
            "weeks": 6,
            "run_days_per_week": 4,
            "strength_days_per_week": 2,
            "long_run_day": 6,
            "equipment_access": "full_gym",
            "experience_level": "intermediate",
        },
    )
    assert plan_resp.status_code == 200
    plan_data = plan_resp.json()
    assert plan_data["status"] == "active"
    assert plan_data["supervisor_review"]["worker_model"] == "gemini-4-carbon"

    adapt_resp = client.post("/api/v1/coach/today/adapt")
    assert adapt_resp.status_code == 200
    adapt_data = adapt_resp.json()
    assert adapt_data["supervisor_review"]["worker_model"] == "gemini-4-neon"


# ---------------------------------------------------------------------------
# 6. Garmin Personal API v2 Parser, text/plain Token & Demo Purge
# ---------------------------------------------------------------------------


def test_garmin_v2_sync_parses_text_token_nested_daily_hrzones_and_purges_demo(
    isolated_db,
    monkeypatch: pytest.MonkeyPatch,
):
    import httpx
    from app.services.garmin_personal_service import GarminPersonalService

    db, _, _ = isolated_db
    # Seed a demo activity & demo health row that must be purged once real Garmin data arrives
    db.add(
        Activity(
            source="garmin",
            garmin_activity_id="garmin-demo-run-2026-12-03",
            category="running",
            sport_type="running",
            name="Demo Run",
            start_time=datetime(2026, 12, 3, 6, 0, tzinfo=timezone.utc),
            duration_sec=2464,
            distance_m=8580.0,
            avg_pace_sec_km=287.2,
        )
    )
    db.add(
        DailyHealthMetric(
            metric_date=date(2026, 12, 3),
            resting_hr=52,
            sleep_score=80,
            raw_payload=None,
        )
    )
    db.commit()

    def _mock_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/personalapitoken-service/personal-api/personal-api-key/token":
            return httpx.Response(200, text="eyJhbGciOiJIUzI1NiJ9.mock.jwt", headers={"content-type": "text/plain"})
        if path == "/usersummary-service/v2/dailysummaries":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "calendarDate": "2026-12-03",
                            "heartRate": {"minValue": 48, "maxValue": 182, "restingValue": 49},
                            "movement": {"steps": {"value": 12450, "distanceInMeters": 9800.0}},
                            "calories": {"burnedActive": 740, "burnedResting": 1650},
                            "intensityMinutes": {"moderate": 20, "vigorous": 45},
                            "stress": {"avgLevel": 24, "maxLevel": 72},
                            "bodyBattery": {"minValue": 20, "maxValue": 88, "chargedValue": 68, "drainedValue": 55},
                            "respiration": {"avgValue": 15},
                            "pulseOx": {"avgValue": 97},
                        }
                    ]
                },
            )
        if path == "/sleep-service/sleep/dailySleepSummariesByDate":
            return httpx.Response(
                200,
                json=[
                    {
                        "calendarDate": "2026-12-03",
                        "sleepTimeSeconds": 26100,
                        "deepSleepSeconds": 5400,
                        "lightSleepSeconds": 15300,
                        "remSleepSeconds": 5400,
                        "awakeSleepSeconds": 300,
                        "sleepScores": {"overall": {"value": 84}},
                    }
                ],
            )
        if path.startswith("/hrv-service/hrv/daily/"):
            return httpx.Response(
                200,
                json={"hrvSummaries": [{"calendarDate": "2026-12-03", "lastNightAvg": 71, "status": "BALANCED"}]},
            )
        if path.startswith("/metrics-service/metrics/maxmet/daily/"):
            return httpx.Response(
                200,
                json=[{"generic": {"calendarDate": "2026-12-03", "vo2MaxPreciseValue": 51.9}}],
            )
        if path == "/biometric-service/heartRateZones/v2":
            return httpx.Response(
                200,
                json=[
                    {"sport": "DEFAULT", "maxHeartRateUsed": 195, "restingHeartRateUsed": 50},
                    {"sport": "RUNNING", "maxHeartRateUsed": 201, "restingHeartRateUsed": 48, "lactateThresholdHeartRateUsed": 178},
                ],
            )
        if path == "/activitylist-service/activities/search/activities":
            if request.url.params.get("start") == "0":
                return httpx.Response(
                    200,
                    json=[
                        {
                            "activityId": 25276969053,
                            "activityName": "Jakarta - Fartlek",
                            "startTimeLocal": "2026-12-03 16:22:10",
                            "startTimeGMT": "2026-12-03 09:22:10",
                            "distance": 8007.85,
                            "duration": 3158.56,
                            "movingDuration": 3141.32,
                            "averageSpeed": 2.535,
                            "averageHR": 164.0,
                            "maxHR": 188.0,
                            "activityType": {"typeId": 1, "typeKey": "running"},
                        }
                    ],
                )
            return httpx.Response(200, json=[])
        return httpx.Response(200, json=[])

    transport = httpx.MockTransport(_mock_handler)
    real_async_client = httpx.AsyncClient

    class _PatchedAsyncClient(real_async_client):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _PatchedAsyncClient)

    svc = GarminPersonalService(db)
    svc.save_keys(garmin_key="mock-garmin-personal-key")
    counts = asyncio.run(svc.sync_historical_range(date(2026, 12, 2), date(2026, 12, 4)))

    assert counts["health_days"] >= 1
    assert counts["activities"] == 1

    # Demo activity must have been purged
    assert db.query(Activity).filter(Activity.garmin_activity_id == "garmin-demo-run-2026-12-03").first() is None
    real_act = db.query(Activity).filter(Activity.garmin_activity_id == "25276969053").first()
    assert real_act is not None
    assert real_act.start_time.strftime("%Y-%m-%d %H:%M") == "2026-12-03 16:22"
    # Moving pace: 3141.32 / 8.00785 ~= 392.3 sec/km (6:32/km)
    assert 390.0 <= (real_act.avg_pace_sec_km or 0.0) <= 394.0

    # Nested v2 health & RUNNING HR zone profile must be populated
    h_row = db.query(DailyHealthMetric).filter(DailyHealthMetric.metric_date == date(2026, 12, 3)).first()
    assert h_row is not None
    assert h_row.resting_hr == 49
    assert h_row.steps == 12450
    assert h_row.body_battery_highest == 88
    assert h_row.stress_avg == 24
    assert h_row.vo2max == 51.9
    assert h_row.hrv_overnight_ms == 71.0

    profile = db.query(AthleteProfile).filter(AthleteProfile.id == 1).first()
    assert profile is not None
    assert profile.max_hr == 201
    assert profile.resting_hr == 49  # updated from synced DailyHealthMetric resting_hr
    assert profile.lthr == 178


def test_activity_detail_and_evaluate_endpoints(client: TestClient, isolated_db):
    db, _, _ = isolated_db
    act = Activity(
        source="garmin",
        garmin_activity_id="9988776655",
        category="running",
        sport_type="running",
        name="Jakarta - Fartlek Test",
        start_time=datetime(2026, 12, 3, 16, 22, 10),
        duration_sec=3158,
        moving_time_sec=3141,
        distance_m=8007.85,
        calories=583,
        avg_pace_sec_km=392.3,
        avg_hr=164.0,
        max_hr=189,
        avg_cadence=170.0,
        training_effect_aerobic=3.8,
        training_effect_anaerobic=0.9,
        raw_payload={
            "hrTimeInZone_1": 76.0,
            "hrTimeInZone_2": 728.0,
            "hrTimeInZone_3": 1230.0,
            "hrTimeInZone_4": 868.0,
            "hrTimeInZone_5": 228.0,
            "averageRunningCadenceInStepsPerMinute": 169.75,
            "avgStrideLength": 88.6,
            "avgGroundContactTime": 255.6,
            "avgVerticalOscillation": 7.79,
            "avgPower": 245.0,
            "maxTemperature": 33.0,
            "waterEstimated": 650.0,
            "fastestSplit_1000": 295.5,
        },
    )
    db.add(act)
    db.add(
        DailyHealthMetric(
            metric_date=date(2026, 12, 3),
            sleep_duration_sec=25200,
            sleep_score=80,
            resting_hr=48,
            hrv_overnight_ms=72.0,
        )
    )
    db.commit()
    db.refresh(act)
    recompute_analytics_and_profile(db)

    # 404 on unknown activity
    missing_resp = client.get("/api/v1/activities/999999/detail")
    assert missing_resp.status_code == 404

    # Detail endpoint
    detail_resp = client.get(f"/api/v1/activities/{act.id}/detail")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["name"] == "Jakarta - Fartlek Test"
    assert len(detail["hr_zone_distribution"]) == 5
    assert detail["running_dynamics"]["cadence_spm"] == 169.75
    assert detail["fastest_splits"]["split_1k_sec"] == 295.5
    assert detail["day_context"]["sleep_score"] == 80
    assert len(detail["quick_insights"]) >= 1

    # Evaluate endpoint (Gemini Neon small-task + Claude Supervisor)
    eval_resp = client.post(f"/api/v1/activities/{act.id}/evaluate")
    assert eval_resp.status_code == 200
    ev = eval_resp.json()
    assert ev["activity_id"] == act.id
    assert ev["performance_rating"] in ("excellent", "solid", "moderate", "fatigued")
    assert len(ev["strengths"]) >= 1
    assert len(ev["improvements"]) >= 1
    assert "gemini-4-neon" in ev["supervisor_review"]["worker_model"]
    assert "claude" in ev["supervisor_review"]["manager_model"].lower()


def test_long_horizon_marathon_plan_by_target_date(client: TestClient):
    target = date(2027, 10, 17)  # ~45 weeks ahead of Dec 2026
    resp = client.post(
        "/api/v1/coach/plans/generate",
        json={
            "goal_type": "marathon",
            "target_date": target.isoformat(),
            "target_time_sec": 14400,
            "run_days_per_week": 4,
            "strength_days_per_week": 2,
            "long_run_day": 6,
            "equipment_access": "full_gym",
            "experience_level": "intermediate",
        },
    )
    assert resp.status_code == 200
    plan = resp.json()
    assert plan["weeks"] >= 40
    assert plan["target_date"] == target.isoformat()

    phases = {w["phase"] for w in plan["workouts"]}
    assert {"Foundation", "Base", "Build", "Peak", "Taper", "Race Week"}.issubset(phases)

    # Final race workout lands on target_date
    race_workouts = [w for w in plan["workouts"] if w["workout_type"] == "race"]
    assert any(w["workout_date"] == target.isoformat() for w in race_workouts)

    # Main A-race stored in plan.races
    assert len(plan["races"]) >= 1
    assert plan["races"][0]["priority"] == "A"
    assert plan["races"][0]["race_date"] == target.isoformat()

    # Zero concurrent interference across the entire 45+ week horizon
    high_dates = {
        w["workout_date"]
        for w in plan["workouts"]
        if w["domain"] == "running" and w["workout_type"] in HIGH_PRIORITY_RUN_TYPES
    }
    for w in plan["workouts"]:
        if w["domain"] == "strength" and w["workout_type"] in LOWER_STRENGTH_TYPES:
            next_d = (date.fromisoformat(w["workout_date"]) + timedelta(days=1)).isoformat()
            assert next_d not in high_dates


def test_mid_plan_intermediate_b_and_c_races_adjust_and_restore(client: TestClient):
    target = date.today() + timedelta(days=180)
    gen_resp = client.post(
        "/api/v1/coach/plans/generate",
        json={
            "goal_type": "marathon",
            "target_date": target.isoformat(),
            "run_days_per_week": 4,
            "strength_days_per_week": 2,
            "long_run_day": 6,
            "equipment_access": "full_gym",
            "experience_level": "intermediate",
        },
    )
    assert gen_resp.status_code == 200
    plan = gen_resp.json()
    plan_id = plan["id"]

    # Add a Half Marathon B-race roughly 10 weeks in (on a Sunday)
    b_race_date = date.today() + timedelta(days=70)
    b_race_date += timedelta(days=(6 - b_race_date.weekday()) % 7)

    add_resp = client.post(
        f"/api/v1/coach/plans/{plan_id}/races",
        json={
            "name": "Jakarta Half Marathon Tune-Up",
            "race_date": b_race_date.isoformat(),
            "distance_km": 21.1,
            "priority": "B",
        },
    )
    assert add_resp.status_code == 200
    updated = add_resp.json()

    b_races = [r for r in updated["races"] if r["priority"] == "B"]
    assert len(b_races) == 1
    b_race_id = b_races[0]["id"]

    # Race workout exists on b_race_date
    on_race_day = [
        w for w in updated["workouts"] if w["workout_date"] == b_race_date.isoformat()
    ]
    assert len(on_race_day) == 1
    assert on_race_day[0]["workout_type"] == "race"
    assert on_race_day[0]["target_distance_km"] == 21.1

    # Mini-taper 5 days before B-race: no lower_strength / plyo_power or quality runs
    taper_window = {
        (b_race_date - timedelta(days=d)).isoformat() for d in range(1, 6)
    }
    for w in updated["workouts"]:
        if w["workout_date"] in taper_window:
            if w["domain"] == "strength":
                assert w["workout_type"] not in LOWER_STRENGTH_TYPES
            if w["domain"] == "running":
                assert w["workout_type"] not in ("interval", "tempo", "long_run")

    # Post-race H+1 rest or recovery for 21.1 km race
    h_plus_1 = (b_race_date + timedelta(days=1)).isoformat()
    after_workouts = [w for w in updated["workouts"] if w["workout_date"] == h_plus_1]
    assert all(w["workout_type"] in ("rest", "recovery", "mobility", "upper_core_strength") for w in after_workouts)
    assert updated["supervisor_review"]["worker_model"] == "gemini-4-neon"

    # Delete B-race and verify schedule restores cleanly
    del_resp = client.delete(f"/api/v1/coach/plans/{plan_id}/races/{b_race_id}")
    assert del_resp.status_code == 200
    restored = del_resp.json()
    assert all(r["priority"] != "B" for r in restored["races"])
    restored_on_day = [
        w for w in restored["workouts"] if w["workout_date"] == b_race_date.isoformat()
    ]
    assert all(w["workout_type"] != "race" for w in restored_on_day)




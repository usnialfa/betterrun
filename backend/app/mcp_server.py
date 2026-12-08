from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

# Ensure backend directory is both on sys.path and active CWD so SQLite resolves consistently
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

from mcp.server.mcpserver import MCPServer  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

from app.database import SessionLocal, init_db  # noqa: E402
from app.models import (  # noqa: E402
    Activity,
    AgentExecutionLog,
    CoachMessage,
    DailyHealthMetric,
    PlannedWorkout,
    TrainingLoadDaily,
    TrainingPlan,
)
from app.schemas import PlanRaceCreateRequest, TrainingPlanCreateRequest  # noqa: E402
from app.services.analytics_engine import (  # noqa: E402
    _as_utc_naive,
    build_activity_detail,
    compute_plan_compliance,
    compute_readiness_breakdown,
    compute_strength_metrics,
    get_or_create_profile,
    match_activities_to_active_plan,
    recompute_analytics_and_profile,
)
from app.services.coach_orchestrator import (  # noqa: E402
    ClaudeSupervisor,
    add_intermediate_race_and_adjust,
)
from app.services.garmin_personal_service import GarminPersonalService  # noqa: E402
from app.services.hybrid_planner_engine import generate_hybrid_plan  # noqa: E402

mcp = MCPServer("garmin-hybrid-coach")


@mcp.tool()
async def sync_garmin_history(days: int = 30) -> dict[str, Any]:
    """Pull historical health & activity data from Garmin Connect Personal API into garmin_coach.db."""
    init_db()
    bounded_days = max(1, min(365, int(days)))
    end_date = date.today()
    start_date = end_date - timedelta(days=bounded_days - 1)
    with SessionLocal() as db:
        service = GarminPersonalService(db)
        counts = await service.sync_historical_range(start_date=start_date, end_date=end_date)
        profile = get_or_create_profile(db)
        return {
            "status": "ok",
            "days_requested": bounded_days,
            "health_days": counts["health_days"],
            "activities": counts["activities"],
            "profile": {
                "name": profile.name,
                "baseline_weekly_km": profile.baseline_weekly_km,
                "longest_recent_run_km": profile.longest_recent_run_km,
                "vo2max": profile.vo2max,
                "vdot_estimate": profile.vdot_estimate,
                "max_hr": profile.max_hr,
                "resting_hr": profile.resting_hr,
                "hrv_baseline_ms": profile.hrv_baseline_ms,
                "avg_sleep_hours": profile.avg_sleep_hours,
            },
        }


@mcp.tool()
def get_athlete_profile_and_status() -> dict[str, Any]:
    """Return athlete physiological profile, pace/HR zones, latest PMC load/readiness, and Garmin status."""
    init_db()
    with SessionLocal() as db:
        profile = get_or_create_profile(db)
        readiness_score, factors = compute_readiness_breakdown(db)
        latest_load = (
            db.query(TrainingLoadDaily)
            .order_by(TrainingLoadDaily.metric_date.desc())
            .first()
        )
        garmin_status = GarminPersonalService(db).get_status()
        active_plan = (
            db.query(TrainingPlan)
            .options(selectinload(TrainingPlan.workouts))
            .filter(TrainingPlan.status == "active")
            .order_by(TrainingPlan.id.desc())
            .first()
        )
        compliance = compute_plan_compliance(db, active_plan)
        today_workouts = (
            [
                {
                    "id": w.id,
                    "domain": w.domain,
                    "workout_type": w.workout_type,
                    "title": w.title,
                    "description": w.description,
                    "target_distance_km": w.target_distance_km,
                    "target_duration_min": w.target_duration_min,
                    "status": w.status,
                    "coach_adaptation_note": w.coach_adaptation_note,
                }
                for w in active_plan.workouts
                if w.workout_date == date.today()
            ]
            if active_plan
            else []
        )

        return {
            "profile": {
                "name": profile.name,
                "age": profile.age,
                "weight_kg": profile.weight_kg,
                "max_hr": profile.max_hr,
                "resting_hr": profile.resting_hr,
                "lthr": profile.lthr,
                "primary_goal": profile.primary_goal,
                "equipment_access": profile.equipment_access,
                "injury_notes": profile.injury_notes,
                "baseline_weekly_km": profile.baseline_weekly_km,
                "longest_recent_run_km": profile.longest_recent_run_km,
                "vo2max": profile.vo2max,
                "vdot_estimate": profile.vdot_estimate,
                "hrv_baseline_ms": profile.hrv_baseline_ms,
                "avg_sleep_hours": profile.avg_sleep_hours,
                "pace_zones": profile.pace_zones,
                "hr_zones": profile.hr_zones,
            },
            "readiness_score": readiness_score,
            "readiness_factors": factors,
            "latest_load": (
                {
                    "metric_date": latest_load.metric_date.isoformat(),
                    "ctl": latest_load.ctl,
                    "atl": latest_load.atl,
                    "tsb": latest_load.tsb,
                    "acwr": latest_load.acwr,
                    "monotony": latest_load.monotony,
                    "weekly_run_km": latest_load.weekly_run_km,
                    "weekly_strength_sessions": latest_load.weekly_strength_sessions,
                    "weekly_tonnage_kg": latest_load.weekly_tonnage_kg,
                }
                if latest_load
                else None
            ),
            "garmin_status": garmin_status,
            "active_plan_summary": (
                {
                    "id": active_plan.id,
                    "name": active_plan.name,
                    "goal_type": active_plan.goal_type,
                    "weeks": active_plan.weeks,
                    "start_date": active_plan.start_date.isoformat(),
                    "target_date": active_plan.target_date.isoformat(),
                    "compliance": compliance,
                }
                if active_plan
                else None
            ),
            "today_workouts": today_workouts,
        }


@mcp.tool()
def get_health_and_activities(days: int = 28) -> dict[str, Any]:
    """Return recent daily Garmin health metrics and running/strength activities."""
    init_db()
    bounded_days = max(1, min(180, int(days)))
    cutoff = date.today() - timedelta(days=bounded_days - 1)
    with SessionLocal() as db:
        health_rows = (
            db.query(DailyHealthMetric)
            .filter(DailyHealthMetric.metric_date >= cutoff)
            .order_by(DailyHealthMetric.metric_date.desc())
            .all()
        )
        activities = [
            a
            for a in db.query(Activity).order_by(Activity.start_time.desc()).all()
            if _as_utc_naive(a.start_time).date() >= cutoff
        ]
        return {
            "window_days": bounded_days,
            "health_metrics": [
                {
                    "date": h.metric_date.isoformat(),
                    "sleep_hours": round(h.sleep_duration_sec / 3600.0, 2) if h.sleep_duration_sec else None,
                    "sleep_score": h.sleep_score,
                    "resting_hr": h.resting_hr,
                    "hrv_ms": h.hrv_overnight_ms,
                    "hrv_status": h.hrv_status,
                    "body_battery_high": h.body_battery_highest,
                    "body_battery_low": h.body_battery_lowest,
                    "stress_avg": h.stress_avg,
                    "steps": h.steps,
                    "vo2max": h.vo2max,
                }
                for h in health_rows
            ],
            "activities": [
                {
                    "id": a.id,
                    "source": a.source,
                    "category": a.category,
                    "sport_type": a.sport_type,
                    "name": a.name,
                    "start_time": a.start_time.isoformat(),
                    "duration_min": round(a.duration_sec / 60.0, 1),
                    "distance_km": round((a.distance_m or 0.0) / 1000.0, 2),
                    "avg_pace_sec_km": a.avg_pace_sec_km,
                    "avg_hr": a.avg_hr,
                    "max_hr": a.max_hr,
                    "rpe": a.rpe,
                    "total_tonnage_kg": a.total_tonnage_kg,
                    "total_sets": a.total_sets,
                    "total_reps": a.total_reps,
                    "strength_exercises": a.strength_exercises,
                }
                for a in activities
            ],
        }


@mcp.tool()
def log_workout_activity(
    category: Literal["running", "strength", "cycling", "mobility", "other"],
    name: str,
    duration_min: int,
    start_date_iso: str | None = None,
    distance_km: float = 0.0,
    avg_hr: float | None = None,
    rpe: float | None = None,
    notes: str | None = None,
    strength_exercises: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Log a manual cardio or strength session into garmin_coach.db and recompute PMC load."""
    init_db()
    with SessionLocal() as db:
        if start_date_iso:
            try:
                parsed_dt = datetime.fromisoformat(start_date_iso.replace("Z", "+00:00"))
                if parsed_dt.tzinfo is None:
                    parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)
            except ValueError:
                parsed_dt = datetime.combine(
                    date.fromisoformat(start_date_iso[:10]),
                    datetime.min.time().replace(hour=17),
                    tzinfo=timezone.utc,
                )
        else:
            parsed_dt = datetime.now(timezone.utc)

        duration_sec = max(60, int(duration_min) * 60)
        distance_m = max(0.0, float(distance_km) * 1000.0)
        avg_pace = (
            round(duration_sec / (distance_m / 1000.0), 1)
            if category == "running" and distance_m > 0
            else None
        )

        norm_ex, total_tonnage, total_sets, total_reps = compute_strength_metrics(
            strength_exercises
        )
        act = Activity(
            source="manual",
            category=category,
            sport_type="strength_training" if category == "strength" else category,
            name=name,
            start_time=parsed_dt,
            duration_sec=duration_sec,
            moving_time_sec=duration_sec,
            distance_m=distance_m,
            avg_pace_sec_km=avg_pace,
            avg_hr=avg_hr,
            rpe=rpe,
            notes=notes,
            strength_exercises=norm_ex if norm_ex else None,
            total_tonnage_kg=total_tonnage,
            total_sets=total_sets,
            total_reps=total_reps,
        )
        db.add(act)
        db.commit()
        db.refresh(act)

        recompute_analytics_and_profile(db)
        match_activities_to_active_plan(db)
        return {
            "status": "created",
            "id": act.id,
            "name": act.name,
            "category": act.category,
            "duration_min": round(act.duration_sec / 60.0, 1),
            "distance_km": round(act.distance_m / 1000.0, 2),
            "total_tonnage_kg": act.total_tonnage_kg,
        }


@mcp.tool()
async def generate_and_save_hybrid_plan(
    goal_type: Literal["5k", "10k", "half_marathon", "marathon", "hybrid_fitness"] = "half_marathon",
    weeks: int | None = 8,
    target_date_iso: str | None = None,
    target_distance_km: float | None = None,
    target_time_sec: int | None = None,
    run_days_per_week: int = 4,
    strength_days_per_week: int = 2,
    long_run_day: int = 6,
    rest_days: list[int] | None = None,
    equipment_access: Literal["full_gym", "dumbbell_home", "bodyweight"] = "full_gym",
    experience_level: Literal["beginner", "intermediate", "advanced"] = "intermediate",
    coach_rationale: str | None = None,
    supervisor_notes: str | None = None,
) -> dict[str, Any]:
    """Generate a flexible Hybrid Running + Strength plan (4-78 weeks or exact target_date_iso), audit via Claude Supervisor, and save."""
    init_db()
    with SessionLocal() as db:
        parsed_target_date = (
            date.fromisoformat(target_date_iso[:10]) if target_date_iso else None
        )
        req = TrainingPlanCreateRequest(
            goal_type=goal_type,
            target_distance_km=target_distance_km,
            target_time_sec=target_time_sec,
            weeks=None if parsed_target_date else weeks,
            target_date=parsed_target_date,
            run_days_per_week=run_days_per_week,
            strength_days_per_week=strength_days_per_week,
            long_run_day=long_run_day,
            rest_days=rest_days or [],
            equipment_access=equipment_access,
            experience_level=experience_level,
        )
        plan = generate_hybrid_plan(db, req, coach_rationale=coach_rationale)
        readiness_score, _ = compute_readiness_breakdown(db)
        latest_load = (
            db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
        )
        supervisor = ClaudeSupervisor(db)
        review = await supervisor.review_plan(
            plan=plan,
            worker_model="gemini-4-carbon (Antigravity Subscription)",
            worker_summary=(coach_rationale or f"Program Hybrid {goal_type} {plan.weeks} minggu.")[:280],
            latest_load=latest_load,
            readiness_score=readiness_score,
            start_ts=0.0,
        )
        if supervisor_notes:
            review.supervisor_notes = f"{supervisor_notes}\n\n{review.supervisor_notes}"
        plan.supervisor_review = review.model_dump()
        db.commit()
        return {
            "plan_id": plan.id,
            "name": plan.name,
            "weeks": plan.weeks,
            "target_date": plan.target_date.isoformat(),
            "vdot": plan.vdot,
            "current_weekly_km": plan.current_weekly_km,
            "peak_weekly_km": plan.peak_weekly_km,
            "total_workouts": len(plan.workouts),
            "supervisor_review": review.model_dump(),
        }


@mcp.tool()
async def add_intermediate_race(
    plan_id: int,
    name: str,
    race_date_iso: str,
    distance_km: float,
    priority: Literal["B", "C"] = "B",
    target_time_sec: int | None = None,
    notes: str | None = None,
) -> dict[str, Any]:
    """Add an intermediate Priority B/C tune-up race to an active plan with automatic mini-taper & post-race recovery."""
    init_db()
    with SessionLocal() as db:
        req = PlanRaceCreateRequest(
            name=name,
            race_date=date.fromisoformat(race_date_iso[:10]),
            distance_km=distance_km,
            priority=priority,
            target_time_sec=target_time_sec,
            notes=notes,
        )
        plan = await add_intermediate_race_and_adjust(db, plan_id, req)
        return {
            "plan_id": plan.id,
            "name": plan.name,
            "races": [
                {
                    "id": r.id,
                    "name": r.name,
                    "race_date": r.race_date.isoformat(),
                    "distance_km": r.distance_km,
                    "priority": r.priority,
                }
                for r in plan.races
            ],
            "supervisor_review": plan.supervisor_review,
        }


@mcp.tool()
def save_daily_adaptation(
    status: Literal["go", "caution", "adapt"],
    headline: str,
    advice: str,
    adapted_note: str | None = None,
    worker_model: str = "gemini-4-neon (Antigravity Subscription)",
    manager_model: str = "claude-supervisor (Antigravity Subscription)",
    supervisor_notes: str = "",
) -> dict[str, Any]:
    """Persist today's workout adaptation note and supervisor audit log directly into the web app DB."""
    init_db()
    with SessionLocal() as db:
        active_plan = (
            db.query(TrainingPlan)
            .filter(TrainingPlan.status == "active")
            .order_by(TrainingPlan.id.desc())
            .first()
        )
        updated_ids: list[int] = []
        if active_plan:
            today_workouts = (
                db.query(PlannedWorkout)
                .filter(
                    PlannedWorkout.plan_id == active_plan.id,
                    PlannedWorkout.workout_date == date.today(),
                )
                .all()
            )
            for w in today_workouts:
                if w.domain == "rest" or w.status == "completed":
                    continue
                if adapted_note:
                    w.coach_adaptation_note = adapted_note
                if status in ("caution", "adapt"):
                    w.status = "adapted"
                updated_ids.append(w.id)

        msg = CoachMessage(
            role="assistant",
            content=f"**{headline}**\n\n{advice}",
            task_tier="small",
            worker_model=worker_model,
            manager_model=manager_model,
            supervisor_verdict="revised" if status == "adapt" else "approved",
            supervisor_notes=supervisor_notes or "Diaudit melalui Antigravity MCP Coach.",
        )
        log = AgentExecutionLog(
            task_name="antigravity_daily_adaptation",
            task_tier="small",
            worker_model=worker_model,
            manager_model=manager_model,
            verdict="revised" if status == "adapt" else "approved",
            audit_checks=[
                {
                    "check": "antigravity_subscription_supervision",
                    "passed": True,
                    "detail": supervisor_notes or headline,
                }
            ],
            worker_summary=f"{headline} — {advice[:200]}",
            supervisor_notes=supervisor_notes or "Adaptasi harian disimpan via MCP Antigravity.",
            latency_ms=0,
        )
        db.add_all([msg, log])
        db.commit()
        return {
            "status": "saved",
            "updated_workout_ids": updated_ids,
            "message_id": msg.id,
            "log_id": log.id,
        }


@mcp.tool()
def save_coach_report(
    task_name: str,
    task_tier: Literal["large", "small"],
    worker_model: str,
    manager_model: str,
    verdict: Literal["approved", "revised"],
    content: str,
    supervisor_notes: str,
) -> dict[str, Any]:
    """Save an Antigravity-authored coaching report or chat insight into CoachMessage and AgentExecutionLog."""
    init_db()
    with SessionLocal() as db:
        msg = CoachMessage(
            role="assistant",
            content=content,
            task_tier=task_tier,
            worker_model=worker_model,
            manager_model=manager_model,
            supervisor_verdict=verdict,
            supervisor_notes=supervisor_notes,
        )
        log = AgentExecutionLog(
            task_name=task_name,
            task_tier=task_tier,
            worker_model=worker_model,
            manager_model=manager_model,
            verdict=verdict,
            audit_checks=[
                {
                    "check": "claude_manager_supervision",
                    "passed": verdict == "approved",
                    "detail": supervisor_notes,
                }
            ],
            worker_summary=content[:280],
            supervisor_notes=supervisor_notes,
            latency_ms=0,
        )
        db.add_all([msg, log])
        db.commit()
        return {"status": "saved", "message_id": msg.id, "log_id": log.id}


@mcp.tool()
def get_activity_detail(activity_id: int) -> dict[str, Any]:
    """Inspect detailed Garmin telemetry, HR zones, running dynamics, strength sets, and insights for one activity."""
    init_db()
    with SessionLocal() as db:
        act = db.get(Activity, activity_id)
        if act is None:
            return {"error": f"Aktivitas dengan ID {activity_id} tidak ditemukan."}
        detail = build_activity_detail(db, act)
        detail["start_time"] = act.start_time.isoformat()
        return detail


if __name__ == "__main__":
    mcp.run()

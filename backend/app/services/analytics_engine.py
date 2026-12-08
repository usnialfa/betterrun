from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models import (
    Activity,
    AthleteProfile,
    DailyHealthMetric,
    PlannedWorkout,
    TrainingLoadDaily,
    TrainingPlan,
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _format_pace(sec_km: float) -> str:
    total_sec = max(1, int(round(sec_km)))
    minutes = total_sec // 60
    seconds = total_sec % 60
    return f"{minutes}:{seconds:02d}"


def _as_utc_naive(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def get_or_create_profile(db: Session) -> AthleteProfile:
    """Fetch singleton AthleteProfile(id=1) or create it with configured HR defaults."""
    profile = db.get(AthleteProfile, 1)
    if profile is None:
        settings = get_settings()
        profile = AthleteProfile(
            id=1,
            max_hr=settings.athlete_max_hr,
            resting_hr=settings.athlete_resting_hr,
        )
        profile.pace_zones = compute_pace_zones(profile.vdot_estimate)
        profile.hr_zones = compute_hr_zones(profile.max_hr, profile.resting_hr, profile.lthr)
        db.add(profile)
        db.commit()
        db.refresh(profile)
    else:
        changed = False
        if not profile.pace_zones:
            profile.pace_zones = compute_pace_zones(profile.vdot_estimate or 42.0)
            changed = True
        if not profile.hr_zones:
            profile.hr_zones = compute_hr_zones(profile.max_hr, profile.resting_hr, profile.lthr)
            changed = True
        if changed:
            db.commit()
            db.refresh(profile)
    return profile


def estimate_vdot(distance_km: float, time_sec: int) -> float:
    """Estimate Jack Daniels VDOT from a distance (km) and finish time (seconds)."""
    if distance_km <= 0.0 or time_sec <= 0:
        return 42.0

    distance_m = distance_km * 1000.0
    time_min = time_sec / 60.0
    velocity = distance_m / time_min  # meters per minute

    vo2 = -4.60 + 0.182258 * velocity + 0.000104 * (velocity**2)
    pct_vo2max = (
        0.8
        + 0.1894393 * math.exp(-0.012778 * time_min)
        + 0.2989558 * math.exp(-0.1932605 * time_min)
    )
    if pct_vo2max <= 0.0:
        return 42.0

    vdot = vo2 / pct_vo2max
    return round(_clamp(vdot, 20.0, 85.0), 1)


def _pace_from_vo2_fraction(vdot: float, fraction: float) -> float:
    """Invert Daniels oxygen-cost equation to sec/km for a given fraction of VDOT."""
    target_vo2 = max(12.0, vdot * fraction)
    discriminant = 0.182258**2 + 4.0 * 0.000104 * (4.60 + target_vo2)
    velocity = (-0.182258 + math.sqrt(discriminant)) / (2.0 * 0.000104)
    velocity = max(60.0, velocity)
    return round(60000.0 / velocity, 1)


def compute_pace_zones(
    vdot: float,
    target_race_pace_sec_km: float | None = None,
) -> dict[str, dict[str, Any]]:
    """Compute Daniels-derived running pace zones (sec/km & formatted strings)."""
    safe_vdot = _clamp(float(vdot or 42.0), 20.0, 85.0)
    zone_specs = [
        ("recovery", "Pemulihan (Recovery)", 0.55, 0.62, "Z1 (<68% HRmax)"),
        ("easy", "Aerobik Mudah (Easy)", 0.62, 0.74, "Z2 (68-78% HRmax)"),
        ("marathon", "Tempo Maraton (Marathon)", 0.77, 0.83, "Z3 (79-85% HRmax)"),
        ("threshold", "Ambang Laktat (Threshold)", 0.85, 0.89, "Z4 (86-91% HRmax)"),
        ("interval", "VO2max Interval", 0.95, 1.00, "Z5 (92-97% HRmax)"),
        ("repetition", "Kecepatan / Repetisi", 1.03, 1.12, "Z5+ (Neuromuskular)"),
    ]

    zones: dict[str, dict[str, Any]] = {}
    for key, label, low_pct, high_pct, hr_zone in zone_specs:
        # Higher %VO2max produces faster pace (lower sec/km)
        min_sec_km = _pace_from_vo2_fraction(safe_vdot, high_pct)
        max_sec_km = _pace_from_vo2_fraction(safe_vdot, low_pct)
        zones[key] = {
            "label": label,
            "min_sec_km": min_sec_km,
            "max_sec_km": max_sec_km,
            "display": f"{_format_pace(min_sec_km)} - {_format_pace(max_sec_km)} /km",
            "hr_zone": hr_zone,
        }

    if target_race_pace_sec_km is not None and target_race_pace_sec_km > 0:
        min_race = round(target_race_pace_sec_km * 0.98, 1)
        max_race = round(target_race_pace_sec_km * 1.02, 1)
        zones["race"] = {
            "label": "Target Pace Lomba",
            "min_sec_km": min_race,
            "max_sec_km": max_race,
            "display": f"{_format_pace(min_race)} - {_format_pace(max_race)} /km",
            "hr_zone": "Z3-Z4 (Pace Lomba)",
        }

    return zones


def compute_hr_zones(
    max_hr: int,
    resting_hr: int,
    lthr: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Compute Karvonen heart-rate reserve training zones."""
    safe_max = max(130, int(max_hr or 190))
    safe_rest = _clamp(float(resting_hr or 52), 32.0, float(safe_max - 40))
    hrr = safe_max - safe_rest

    specs = [
        ("z1", "Z1 Pemulihan", 0.50, 0.60),
        ("z2", "Z2 Aerobik Dasar", 0.60, 0.70),
        ("z3", "Z3 Tempo Aerobik", 0.70, 0.80),
        ("z4", "Z4 Ambang Laktat", 0.80, 0.90),
        ("z5", "Z5 VO2max", 0.90, 1.00),
    ]
    zones: dict[str, dict[str, Any]] = {}
    for key, label, lo, hi in specs:
        low_bpm = int(round(safe_rest + lo * hrr))
        high_bpm = int(round(safe_rest + hi * hrr))
        zones[key] = {
            "label": label,
            "min_bpm": low_bpm,
            "max_bpm": high_bpm,
            "display": f"{low_bpm}-{high_bpm} bpm",
        }
    if lthr:
        zones["lthr"] = {"label": "Lactate Threshold HR", "bpm": int(lthr)}
    return zones


def compute_strength_metrics(
    exercises: list[dict[str, Any]] | None,
) -> tuple[list[dict[str, Any]], float, int, int]:
    """Normalize strength exercises and compute Epley 1RM, working tonnage, sets, and reps."""
    if not exercises:
        return [], 0.0, 0, 0

    normalized: list[dict[str, Any]] = []
    total_tonnage = 0.0
    total_sets = 0
    total_reps = 0

    for raw_ex in exercises:
        ex_dict = dict(raw_ex)
        raw_sets = ex_dict.get("sets") or []
        norm_sets: list[dict[str, Any]] = []
        for idx, raw_set in enumerate(raw_sets, start=1):
            s = dict(raw_set)
            norm_sets.append(
                {
                    "set_no": int(s.get("set_no") or idx),
                    "reps": max(0, int(s.get("reps") or 0)),
                    "weight_kg": round(max(0.0, float(s.get("weight_kg") or 0.0)), 2),
                    "rpe": float(s["rpe"]) if s.get("rpe") is not None else None,
                    "is_warmup": bool(s.get("is_warmup", False)),
                }
            )

        non_warmup = [s for s in norm_sets if not s["is_warmup"]]
        working_sets = non_warmup if non_warmup else norm_sets

        ex_tonnage = 0.0
        best_epley = 0.0
        ex_reps = 0
        for s in working_sets:
            weight = s["weight_kg"]
            reps = s["reps"]
            ex_tonnage += weight * reps
            ex_reps += reps
            if weight > 0 and reps > 0:
                epley = round(weight * (1.0 + reps / 30.0), 1)
                if epley > best_epley:
                    best_epley = epley

        ex_tonnage = round(ex_tonnage, 1)
        total_tonnage += ex_tonnage
        total_sets += len(working_sets)
        total_reps += ex_reps

        normalized.append(
            {
                "exercise_name": str(ex_dict.get("exercise_name") or "Latihan Beban").strip(),
                "muscle_group": str(ex_dict.get("muscle_group") or "full_body").strip(),
                "sets": norm_sets,
                "estimated_1rm_kg": best_epley,
                "tonnage_kg": ex_tonnage,
            }
        )

    return normalized, round(total_tonnage, 1), total_sets, total_reps


def _compute_activity_load(act: Activity, profile: AthleteProfile) -> float:
    """Compute training load for an Activity using Garmin load, Banister TRIMP, sRPE, or fallback."""
    duration_min = max(1.0, act.duration_sec / 60.0)

    if act.category == "strength":
        rpe = act.rpe if act.rpe is not None else 6.5
        return round(duration_min * float(rpe) * 0.65, 1)

    if act.training_load is not None and act.training_load > 0:
        return round(float(act.training_load), 1)

    if act.avg_hr is not None and profile.max_hr > profile.resting_hr:
        hr_reserve_ratio = _clamp(
            (float(act.avg_hr) - float(profile.resting_hr))
            / float(profile.max_hr - profile.resting_hr),
            0.0,
            1.15,
        )
        trimp = duration_min * hr_reserve_ratio * 0.64 * math.exp(1.92 * hr_reserve_ratio)
        if act.category == "mobility":
            trimp *= 0.6
        return round(max(1.0, trimp), 1)

    dist_km = max(0.0, float(act.distance_m or 0.0) / 1000.0)
    rpe_factor = float(act.rpe if act.rpe is not None else 5.5) / 10.0
    if act.category == "running":
        fallback = max(duration_min * rpe_factor * 1.45, dist_km * 7.5)
        return round(max(2.0, fallback), 1)
    if act.category == "mobility":
        return round(max(1.0, duration_min * 0.35), 1)
    return round(max(2.0, duration_min * rpe_factor * 1.15), 1)


def _compute_daily_readiness(
    health: DailyHealthMetric | None,
    baseline_rhr: float,
    hrv_28d_avg: float | None,
    tsb: float,
    acwr: float | None,
) -> tuple[int, dict[str, Any]]:
    """Compute 0-100 composite readiness score (Sleep 30%, HRV 30%, BB/RHR 20%, TSB/ACWR 20%)."""
    sleep_score = health.sleep_score if health and health.sleep_score is not None else None
    sleep_hours = (
        round(health.sleep_duration_sec / 3600.0, 2)
        if health and health.sleep_duration_sec
        else None
    )
    if sleep_score is not None:
        sleep_comp = _clamp(float(sleep_score), 0.0, 100.0)
    elif sleep_hours is not None:
        sleep_comp = _clamp((sleep_hours / 8.0) * 94.0, 20.0, 100.0)
    else:
        sleep_comp = 74.0

    hrv_val = health.hrv_overnight_ms if health and health.hrv_overnight_ms is not None else None
    if hrv_val is not None:
        ref_hrv = hrv_28d_avg if (hrv_28d_avg and hrv_28d_avg > 0) else hrv_val
        hrv_ratio = hrv_val / ref_hrv
        hrv_comp = _clamp(82.0 + (hrv_ratio - 1.0) * 140.0, 20.0, 100.0)
    else:
        hrv_comp = 75.0

    bb_high = (
        health.body_battery_highest
        if health and health.body_battery_highest is not None
        else None
    )
    rhr_val = health.resting_hr if health and health.resting_hr is not None else None
    rhr_comp = (
        _clamp(85.0 - (float(rhr_val) - baseline_rhr) * 4.0, 25.0, 100.0)
        if rhr_val is not None
        else None
    )
    if bb_high is not None and rhr_comp is not None:
        bb_rhr_comp = 0.60 * _clamp(float(bb_high), 0.0, 100.0) + 0.40 * rhr_comp
    elif bb_high is not None:
        bb_rhr_comp = _clamp(float(bb_high), 0.0, 100.0)
    elif rhr_comp is not None:
        bb_rhr_comp = rhr_comp
    else:
        bb_rhr_comp = 75.0

    tsb_comp = _clamp(80.0 + tsb * 1.2, 25.0, 100.0)
    if acwr is not None:
        if 0.8 <= acwr <= 1.3:
            acwr_comp = 96.0
        elif acwr <= 1.5:
            acwr_comp = 70.0
        elif acwr > 1.5:
            acwr_comp = max(25.0, 65.0 - (acwr - 1.5) * 80.0)
        else:
            acwr_comp = 76.0
        load_comp = 0.50 * tsb_comp + 0.50 * acwr_comp
    else:
        load_comp = tsb_comp

    score = int(
        round(
            _clamp(
                0.30 * sleep_comp + 0.30 * hrv_comp + 0.20 * bb_rhr_comp + 0.20 * load_comp,
                1.0,
                100.0,
            )
        )
    )
    factors = {
        "sleep_score": round(sleep_comp, 1),
        "sleep_hours": sleep_hours,
        "hrv_score": round(hrv_comp, 1),
        "hrv_ms": hrv_val,
        "hrv_baseline_ms": round(hrv_28d_avg, 1) if hrv_28d_avg is not None else None,
        "body_battery": bb_high,
        "resting_hr": rhr_val,
        "recovery_score": round(bb_rhr_comp, 1),
        "load_balance_score": round(load_comp, 1),
        "tsb": round(tsb, 1),
        "acwr": acwr,
    }
    return score, factors


def recompute_analytics_and_profile(db: Session) -> AthleteProfile:
    """Recompute daily PMC load metrics, readiness, and singleton AthleteProfile baselines."""
    profile = get_or_create_profile(db)

    health_rows = (
        db.query(DailyHealthMetric).order_by(DailyHealthMetric.metric_date.asc()).all()
    )
    activities = db.query(Activity).order_by(Activity.start_time.asc()).all()

    health_by_date: dict[date, DailyHealthMetric] = {h.metric_date: h for h in health_rows}

    daily_run_load: dict[date, float] = defaultdict(float)
    daily_strength_load: dict[date, float] = defaultdict(float)
    daily_run_km: dict[date, float] = defaultdict(float)
    daily_strength_sessions: dict[date, int] = defaultdict(int)
    daily_tonnage: dict[date, float] = defaultdict(float)

    for act in activities:
        act_date = _as_utc_naive(act.start_time).date()
        load = _compute_activity_load(act, profile)
        if act.category == "strength":
            daily_strength_load[act_date] += load
            daily_strength_sessions[act_date] += 1
            daily_tonnage[act_date] += float(act.total_tonnage_kg or 0.0)
        else:
            daily_run_load[act_date] += load
            if act.category == "running":
                daily_run_km[act_date] += float(act.distance_m or 0.0) / 1000.0

    candidate_dates: list[date] = list(health_by_date.keys()) + [
        _as_utc_naive(a.start_time).date() for a in activities
    ]
    if not candidate_dates:
        profile.pace_zones = compute_pace_zones(profile.vdot_estimate or 42.0)
        profile.hr_zones = compute_hr_zones(profile.max_hr, profile.resting_hr, profile.lthr)
        db.commit()
        db.refresh(profile)
        return profile

    min_date = min(candidate_dates)
    end_date = max(date.today(), max(candidate_dates))

    existing_loads = {
        row.metric_date: row
        for row in db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.asc()).all()
    }

    rhr_samples = [h.resting_hr for h in health_rows[-28:] if h.resting_hr is not None]
    baseline_rhr = float(sum(rhr_samples) / len(rhr_samples)) if rhr_samples else float(profile.resting_hr or 52)

    ctl = 0.0
    atl = 0.0
    ctl_alpha = 2.0 / (42.0 + 1.0)
    atl_alpha = 2.0 / (7.0 + 1.0)

    load_history: list[float] = []
    run_km_history: list[float] = []
    str_sess_history: list[int] = []
    tonnage_history: list[float] = []
    hrv_history: list[float | None] = []

    current = min_date
    while current <= end_date:
        r_load = round(daily_run_load.get(current, 0.0), 1)
        s_load = round(daily_strength_load.get(current, 0.0), 1)
        tot_load = round(r_load + s_load, 1)

        ctl = ctl + ctl_alpha * (tot_load - ctl)
        atl = atl + atl_alpha * (tot_load - atl)
        tsb = ctl - atl

        load_history.append(tot_load)
        run_km_history.append(daily_run_km.get(current, 0.0))
        str_sess_history.append(daily_strength_sessions.get(current, 0))
        tonnage_history.append(daily_tonnage.get(current, 0.0))

        health = health_by_date.get(current)
        hrv_history.append(health.hrv_overnight_ms if health else None)

        win7_loads = load_history[-7:]
        win28_loads = load_history[-28:]
        acute_avg = sum(win7_loads) / len(win7_loads)
        chronic_avg = sum(win28_loads) / len(win28_loads)
        acwr = round(acute_avg / chronic_avg, 2) if chronic_avg > 0.5 else None

        weekly_sum = sum(win7_loads)
        if len(win7_loads) >= 3:
            mean7 = weekly_sum / len(win7_loads)
            variance7 = sum((x - mean7) ** 2 for x in win7_loads) / len(win7_loads)
            stdev7 = math.sqrt(variance7)
            if mean7 <= 0.01:
                monotony = 0.0
                strain = 0.0
            elif stdev7 > 0.25:
                monotony = round(min(5.0, mean7 / stdev7), 2)
                strain = round(weekly_sum * monotony, 1)
            else:
                monotony = 3.0
                strain = round(weekly_sum * 3.0, 1)
        else:
            monotony = None
            strain = round(weekly_sum, 1) if weekly_sum > 0 else 0.0

        hrv_7_vals = [v for v in hrv_history[-7:] if v is not None]
        hrv_28_vals = [v for v in hrv_history[-28:] if v is not None]
        hrv_7d_avg = round(sum(hrv_7_vals) / len(hrv_7_vals), 1) if hrv_7_vals else None
        hrv_28d_avg = round(sum(hrv_28_vals) / len(hrv_28_vals), 1) if hrv_28_vals else None

        readiness_score, _ = _compute_daily_readiness(
            health=health,
            baseline_rhr=baseline_rhr,
            hrv_28d_avg=hrv_28d_avg,
            tsb=tsb,
            acwr=acwr,
        )

        row = existing_loads.get(current)
        if row is None:
            row = TrainingLoadDaily(metric_date=current)
            db.add(row)

        row.run_load = r_load
        row.strength_load = s_load
        row.total_load = tot_load
        row.ctl = round(ctl, 1)
        row.atl = round(atl, 1)
        row.tsb = round(tsb, 1)
        row.acwr = acwr
        row.monotony = monotony
        row.strain = strain
        row.weekly_run_km = round(sum(run_km_history[-7:]), 2)
        row.weekly_strength_sessions = int(sum(str_sess_history[-7:]))
        row.weekly_tonnage_kg = round(sum(tonnage_history[-7:]), 1)
        row.readiness_score = readiness_score
        row.hrv_7d_avg = hrv_7d_avg
        row.hrv_28d_avg = hrv_28d_avg

        current += timedelta(days=1)

    # Update singleton AthleteProfile baselines
    ref_day = date.today()
    cutoff_28d = ref_day - timedelta(days=27)
    cutoff_42d = ref_day - timedelta(days=41)

    recent_runs_28d = [
        a
        for a in activities
        if a.category == "running" and _as_utc_naive(a.start_time).date() >= cutoff_28d
    ]
    recent_runs_42d = [
        a
        for a in activities
        if a.category == "running" and _as_utc_naive(a.start_time).date() >= cutoff_42d
    ]
    all_runs = [a for a in activities if a.category == "running"]

    if recent_runs_28d:
        total_km_28 = sum((a.distance_m or 0.0) / 1000.0 for a in recent_runs_28d)
        span_days = max(7, (ref_day - max(min_date, cutoff_28d)).days + 1)
        weeks_in_span = max(1.0, span_days / 7.0)
        profile.baseline_weekly_km = round(total_km_28 / weeks_in_span, 1)
    elif all_runs:
        total_km_all = sum((a.distance_m or 0.0) / 1000.0 for a in all_runs)
        span_weeks = max(1.0, ((end_date - min_date).days + 1) / 7.0)
        profile.baseline_weekly_km = round(total_km_all / span_weeks, 1)

    longest_pool = recent_runs_42d or all_runs
    if longest_pool:
        profile.longest_recent_run_km = round(
            max((a.distance_m or 0.0) / 1000.0 for a in longest_pool), 1
        )

    latest_vo2 = next((h.vo2max for h in reversed(health_rows) if h.vo2max is not None), None)
    if latest_vo2 is not None:
        profile.vo2max = round(float(latest_vo2), 1)

    qualifying_runs = [
        a
        for a in (recent_runs_42d or all_runs)
        if a.distance_m >= 3000.0 and a.duration_sec >= 600
    ]
    if qualifying_runs:
        est_vdots: list[float] = []
        hr_span = max(40.0, float(profile.max_hr - profile.resting_hr))
        for a in qualifying_runs:
            raw_vdot = estimate_vdot(a.distance_m / 1000.0, a.duration_sec)
            if a.avg_hr and a.avg_hr > profile.resting_hr + 20:
                pct_hrr = _clamp((float(a.avg_hr) - float(profile.resting_hr)) / hr_span, 0.58, 0.98)
                # Submaximal training runs underestimate race VDOT; scale gently by effort
                adj_vdot = _clamp(raw_vdot / max(0.65, pct_hrr + 0.08), raw_vdot, 75.0)
                est_vdots.append(adj_vdot)
            else:
                est_vdots.append(raw_vdot)
        est_vdots.sort()
        idx = max(0, int(len(est_vdots) * 0.85) - 1)
        run_vdot = est_vdots[idx]
        if latest_vo2 is not None:
            # Blend HR-adjusted running VDOT with Garmin VO2max so Zone 2 paces stay realistic
            vo2_vdot = _clamp(float(latest_vo2) * 0.86, 25.0, 80.0)
            profile.vdot_estimate = round((run_vdot * 0.45) + (vo2_vdot * 0.55), 1)
        else:
            profile.vdot_estimate = round(run_vdot, 1)
    elif latest_vo2 is not None:
        profile.vdot_estimate = round(_clamp(float(latest_vo2) * 0.90, 20.0, 85.0), 1)

    recent_hrvs = [
        h.hrv_overnight_ms
        for h in health_rows
        if h.metric_date >= cutoff_28d and h.hrv_overnight_ms is not None
    ]
    if recent_hrvs:
        profile.hrv_baseline_ms = round(sum(recent_hrvs) / len(recent_hrvs), 1)

    cutoff_14d = ref_day - timedelta(days=13)
    recent_sleeps = [
        h.sleep_duration_sec / 3600.0
        for h in health_rows
        if h.metric_date >= cutoff_14d and h.sleep_duration_sec
    ]
    if recent_sleeps:
        profile.avg_sleep_hours = round(sum(recent_sleeps) / len(recent_sleeps), 2)

    recent_rhrs = [
        h.resting_hr
        for h in health_rows
        if h.metric_date >= cutoff_14d and h.resting_hr is not None
    ]
    if recent_rhrs:
        profile.resting_hr = int(round(sum(recent_rhrs) / len(recent_rhrs)))

    latest_weight = next(
        (h.weight_kg for h in reversed(health_rows) if h.weight_kg is not None), None
    )
    if latest_weight is not None:
        profile.weight_kg = round(float(latest_weight), 1)

    ef_runs = [
        a
        for a in (recent_runs_28d or all_runs)
        if a.avg_hr and a.avg_hr > 90 and a.distance_m >= 3000.0 and a.duration_sec > 0
    ]
    if ef_runs:
        efs = [((a.distance_m / (a.duration_sec / 60.0)) / float(a.avg_hr)) for a in ef_runs]
        profile.aerobic_efficiency = round(sum(efs) / len(efs), 3)

    profile.pace_zones = compute_pace_zones(profile.vdot_estimate or 42.0)
    profile.hr_zones = compute_hr_zones(profile.max_hr, profile.resting_hr, profile.lthr)

    db.commit()
    db.refresh(profile)
    return profile


def compute_readiness_breakdown(db: Session) -> tuple[int | None, dict[str, Any]]:
    """Return latest readiness_score and detailed readiness factors for the dashboard."""
    profile = get_or_create_profile(db)
    latest_health = (
        db.query(DailyHealthMetric).order_by(DailyHealthMetric.metric_date.desc()).first()
    )
    latest_load = (
        db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
    )
    if latest_health is None and latest_load is None:
        return None, {
            "status_label": "Belum ada data sinkronisasi",
            "sleep_score": None,
            "hrv_ms": None,
            "hrv_baseline_ms": profile.hrv_baseline_ms,
            "body_battery": None,
            "resting_hr": profile.resting_hr,
            "tsb": None,
            "acwr": None,
        }

    tsb = latest_load.tsb if latest_load else 0.0
    acwr = latest_load.acwr if latest_load else None
    hrv_28d = (
        latest_load.hrv_28d_avg
        if latest_load and latest_load.hrv_28d_avg is not None
        else profile.hrv_baseline_ms
    )
    score, factors = _compute_daily_readiness(
        health=latest_health,
        baseline_rhr=float(profile.resting_hr or 52),
        hrv_28d_avg=hrv_28d,
        tsb=tsb,
        acwr=acwr,
    )
    if latest_load and latest_load.readiness_score is not None:
        score = latest_load.readiness_score

    if score >= 75:
        factors["status_label"] = "Siap Optimal"
    elif score >= 55:
        factors["status_label"] = "Waspada / Moderat"
    else:
        factors["status_label"] = "Perlu Pemulihan"

    return score, factors


def match_activities_to_active_plan(db: Session) -> None:
    """Auto-match recorded Activity entries to PlannedWorkout sessions in the active plan."""
    active_plan = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts))
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )
    if active_plan is None or not active_plan.workouts:
        return

    all_activities = db.query(Activity).order_by(Activity.start_time.asc()).all()
    activity_by_id = {a.id: a for a in all_activities}

    # Clear orphaned matched_activity_id references first
    for w in active_plan.workouts:
        if w.matched_activity_id is not None and w.matched_activity_id not in activity_by_id:
            w.matched_activity_id = None
            if w.status == "completed":
                w.status = "planned"
            w.actual_distance_km = None
            w.actual_duration_min = None
            w.actual_tonnage_kg = None

    used_activity_ids = {
        w.matched_activity_id for w in active_plan.workouts if w.matched_activity_id is not None
    }

    activities_by_date: dict[date, list[Activity]] = defaultdict(list)
    for act in all_activities:
        activities_by_date[_as_utc_naive(act.start_time).date()].append(act)

    domain_to_categories = {
        "running": {"running"},
        "strength": {"strength"},
        "mobility": {"mobility"},
    }

    for w in active_plan.workouts:
        if w.status not in ("planned", "adapted") or w.matched_activity_id is not None:
            continue

        allowed_cats = domain_to_categories.get(w.domain)
        if not allowed_cats:
            continue

        candidates = [
            a
            for a in activities_by_date.get(w.workout_date, [])
            if a.id not in used_activity_ids and a.category in allowed_cats
        ]
        if not candidates:
            continue

        if w.domain == "running" and w.target_distance_km:
            best = min(
                candidates,
                key=lambda a: abs((a.distance_m / 1000.0) - float(w.target_distance_km or 0.0)),
            )
        else:
            best = candidates[0]

        w.status = "completed"
        w.matched_activity_id = best.id
        w.actual_distance_km = (
            round(best.distance_m / 1000.0, 2) if w.domain == "running" or best.distance_m > 0 else None
        )
        w.actual_duration_min = max(1, int(round(best.duration_sec / 60.0)))
        w.actual_tonnage_kg = (
            round(float(best.total_tonnage_kg or 0.0), 1) if w.domain == "strength" else None
        )
        used_activity_ids.add(best.id)

    db.commit()


def compute_plan_compliance(db: Session, plan: TrainingPlan | None) -> dict[str, Any] | None:
    """Calculate adherence metrics and weekly breakdown for a TrainingPlan."""
    if plan is None:
        return None

    workouts = (
        db.query(PlannedWorkout)
        .filter(PlannedWorkout.plan_id == plan.id)
        .order_by(PlannedWorkout.workout_date.asc(), PlannedWorkout.session_order.asc())
        .all()
    )
    today = date.today()

    all_runs = [w for w in workouts if w.domain == "running"]
    due_runs = [w for w in all_runs if w.workout_date <= today or w.status == "completed"]
    eval_runs = due_runs if due_runs else all_runs

    planned_runs = len(eval_runs)
    completed_runs = sum(1 for w in eval_runs if w.status == "completed")
    planned_run_km = round(sum(float(w.target_distance_km or 0.0) for w in eval_runs), 1)
    actual_run_km = round(
        sum(
            float(
                w.actual_distance_km
                if w.actual_distance_km is not None
                else (w.target_distance_km or 0.0)
            )
            for w in eval_runs
            if w.status == "completed"
        ),
        1,
    )

    all_strength = [w for w in workouts if w.domain == "strength"]
    due_strength = [w for w in all_strength if w.workout_date <= today or w.status == "completed"]
    eval_strength = due_strength if due_strength else all_strength

    planned_strength = len(eval_strength)
    completed_strength = sum(1 for w in eval_strength if w.status == "completed")

    weekly_map: dict[int, dict[str, Any]] = {}
    for w in workouts:
        entry = weekly_map.setdefault(
            w.week_number,
            {
                "week_number": w.week_number,
                "phase": w.phase,
                "planned_km": 0.0,
                "actual_km": 0.0,
                "planned_strength": 0,
                "completed_strength": 0,
            },
        )
        if w.domain == "running":
            entry["planned_km"] = round(entry["planned_km"] + float(w.target_distance_km or 0.0), 1)
            if w.status == "completed":
                actual_km = (
                    w.actual_distance_km
                    if w.actual_distance_km is not None
                    else (w.target_distance_km or 0.0)
                )
                entry["actual_km"] = round(entry["actual_km"] + float(actual_km), 1)
        elif w.domain == "strength":
            entry["planned_strength"] += 1
            if w.status == "completed":
                entry["completed_strength"] += 1

    weekly_breakdown = [weekly_map[k] for k in sorted(weekly_map.keys())]

    return {
        "plan_id": plan.id,
        "plan_name": plan.name,
        "planned_runs": planned_runs,
        "completed_runs": completed_runs,
        "run_compliance_pct": round(
            (completed_runs / planned_runs * 100.0) if planned_runs > 0 else 0.0, 1
        ),
        "planned_run_km": planned_run_km,
        "actual_run_km": actual_run_km,
        "km_compliance_pct": round(
            (actual_run_km / planned_run_km * 100.0) if planned_run_km > 0 else 0.0, 1
        ),
        "planned_strength_sessions": planned_strength,
        "completed_strength_sessions": completed_strength,
        "strength_compliance_pct": round(
            (completed_strength / planned_strength * 100.0) if planned_strength > 0 else 0.0, 1
        ),
        "weekly_breakdown": weekly_breakdown,
    }


def compute_strength_analytics(db: Session, days: int = 60) -> dict[str, Any]:
    """Aggregate strength session tonnage, weekly volume, and per-exercise Epley 1RM PRs."""
    cutoff_date = date.today() - timedelta(days=max(0, days - 1))
    strength_activities = (
        db.query(Activity)
        .filter(Activity.category == "strength")
        .order_by(Activity.start_time.asc())
        .all()
    )
    filtered = [
        a for a in strength_activities if _as_utc_naive(a.start_time).date() >= cutoff_date
    ]

    total_sessions = len(filtered)
    total_tonnage_kg = round(sum(float(a.total_tonnage_kg or 0.0) for a in filtered), 1)

    weekly_buckets: dict[date, dict[str, Any]] = {}
    pr_map: dict[str, dict[str, Any]] = {}

    for act in filtered:
        act_date = _as_utc_naive(act.start_time).date()
        week_start = act_date - timedelta(days=act_date.weekday())
        bucket = weekly_buckets.setdefault(
            week_start,
            {
                "week_label": week_start.strftime("%d %b"),
                "tonnage_kg": 0.0,
                "sessions": 0,
            },
        )
        bucket["tonnage_kg"] = round(bucket["tonnage_kg"] + float(act.total_tonnage_kg or 0.0), 1)
        bucket["sessions"] += 1

        exercises = act.strength_exercises or []
        norm_exercises, _, _, _ = compute_strength_metrics(exercises)
        for ex in norm_exercises:
            name = ex["exercise_name"]
            key = name.lower()
            best_weight = max((s["weight_kg"] for s in ex.get("sets", [])), default=0.0)
            rec = pr_map.setdefault(
                key,
                {
                    "exercise_name": name,
                    "muscle_group": ex.get("muscle_group", "full_body"),
                    "best_1rm_kg": 0.0,
                    "best_weight_kg": 0.0,
                    "total_tonnage_kg": 0.0,
                },
            )
            if ex["estimated_1rm_kg"] > rec["best_1rm_kg"]:
                rec["best_1rm_kg"] = ex["estimated_1rm_kg"]
            if best_weight > rec["best_weight_kg"]:
                rec["best_weight_kg"] = round(float(best_weight), 1)
            rec["total_tonnage_kg"] = round(rec["total_tonnage_kg"] + ex["tonnage_kg"], 1)

    weekly_tonnage = [weekly_buckets[k] for k in sorted(weekly_buckets.keys())]
    exercise_prs = sorted(
        pr_map.values(),
        key=lambda item: (item["best_1rm_kg"], item["total_tonnage_kg"]),
        reverse=True,
    )

    return {
        "total_sessions": total_sessions,
        "total_tonnage_kg": total_tonnage_kg,
        "weekly_tonnage": weekly_tonnage,
        "exercise_prs": exercise_prs,
    }


def _humanize_exercise_category(raw_cat: str | None) -> str:
    if not raw_cat:
        return "Latihan Kekuatan"
    cleaned = str(raw_cat).replace("_", " ").strip().title()
    return cleaned or "Latihan Kekuatan"


def build_activity_detail(db: Session, act: Activity) -> dict[str, Any]:
    """Extract deep Garmin telemetry, HR zones, same-day context, and deterministic insights."""
    raw = act.raw_payload if isinstance(act.raw_payload, dict) else {}
    profile = get_or_create_profile(db)

    # 1. HR Zone distribution (hrTimeInZone_1..5)
    zone_defs = [
        ("Z1", "Recovery", "hrTimeInZone_1"),
        ("Z2", "Aerobik", "hrTimeInZone_2"),
        ("Z3", "Tempo", "hrTimeInZone_3"),
        ("Z4", "Threshold", "hrTimeInZone_4"),
        ("Z5", "VO2max", "hrTimeInZone_5"),
    ]
    raw_zone_secs = [
        (code, label, float(raw.get(key) or 0.0)) for code, label, key in zone_defs
    ]
    total_zone_sec = sum(sec for _, _, sec in raw_zone_secs)
    hr_zone_distribution: list[dict[str, Any]] = []
    if total_zone_sec > 0:
        for code, label, sec in raw_zone_secs:
            hr_zone_distribution.append(
                {
                    "zone": code,
                    "label": label,
                    "seconds": round(sec, 1),
                    "pct": round((sec / total_zone_sec) * 100.0, 1),
                }
            )

    # 2. Running dynamics & environmental telemetry
    dynamics_fields = {
        "cadence_spm": raw.get("averageRunningCadenceInStepsPerMinute") or act.avg_cadence,
        "max_cadence_spm": raw.get("maxRunningCadenceInStepsPerMinute"),
        "stride_length_cm": raw.get("avgStrideLength"),
        "ground_contact_time_ms": raw.get("avgGroundContactTime"),
        "vertical_oscillation_cm": raw.get("avgVerticalOscillation"),
        "vertical_ratio_pct": raw.get("avgVerticalRatio"),
        "avg_power_w": raw.get("avgPower") or act.avg_power_w,
        "norm_power_w": raw.get("normPower"),
        "max_power_w": raw.get("maxPower"),
        "elevation_loss_m": raw.get("elevationLoss"),
        "min_temp_c": raw.get("minTemperature"),
        "max_temp_c": raw.get("maxTemperature"),
        "water_loss_ml": raw.get("waterEstimated"),
        "body_battery_delta": raw.get("differenceBodyBattery"),
        "training_effect_label": raw.get("trainingEffectLabel"),
        "aerobic_te_message": raw.get("aerobicTrainingEffectMessage"),
        "anaerobic_te_message": raw.get("anaerobicTrainingEffectMessage"),
        "vo2max_activity": raw.get("vO2MaxValue"),
        "steps": raw.get("steps"),
    }
    running_dynamics = {k: v for k, v in dynamics_fields.items() if v is not None}

    fastest_splits: dict[str, float | None] = {}
    if raw.get("fastestSplit_1000") is not None:
        fastest_splits["split_1k_sec"] = round(float(raw["fastestSplit_1000"]), 1)
    if raw.get("fastestSplit_1609") is not None:
        fastest_splits["split_mile_sec"] = round(float(raw["fastestSplit_1609"]), 1)
    if raw.get("fastestSplit_5000") is not None:
        fastest_splits["split_5k_sec"] = round(float(raw["fastestSplit_5000"]), 1)

    # 3. Garmin Strength summarizedExerciseSets
    garmin_exercise_sets: list[dict[str, Any]] = []
    raw_ex_sets = raw.get("summarizedExerciseSets")
    if isinstance(raw_ex_sets, list):
        for ex in raw_ex_sets:
            if not isinstance(ex, dict):
                continue
            dur_ms = float(ex.get("duration") or 0.0)
            garmin_exercise_sets.append(
                {
                    "category": _humanize_exercise_category(ex.get("category")),
                    "raw_category": ex.get("category"),
                    "sets": int(ex.get("sets") or 0),
                    "reps": int(ex.get("reps") or 0),
                    "volume": round(float(ex.get("volume") or 0.0), 1),
                    "max_weight": round(float(ex.get("maxWeight") or 0.0), 1),
                    "duration_sec": int(round(dur_ms / 1000.0)) if dur_ms > 0 else None,
                }
            )

    # 4. Same-day health & load context
    act_date = _as_utc_naive(act.start_time).date()
    day_health = (
        db.query(DailyHealthMetric)
        .filter(DailyHealthMetric.metric_date == act_date)
        .first()
    )
    day_load = (
        db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.metric_date == act_date)
        .first()
    )
    matched_workout = (
        db.query(PlannedWorkout)
        .filter(PlannedWorkout.matched_activity_id == act.id)
        .first()
    )
    day_context: dict[str, Any] = {
        "activity_date": act_date.isoformat(),
        "sleep_hours": round(day_health.sleep_duration_sec / 3600.0, 2)
        if day_health and day_health.sleep_duration_sec
        else None,
        "sleep_score": day_health.sleep_score if day_health else None,
        "hrv_ms": day_health.hrv_overnight_ms if day_health else None,
        "resting_hr": day_health.resting_hr if day_health else None,
        "readiness_score": day_load.readiness_score if day_load else None,
        "ctl": day_load.ctl if day_load else None,
        "atl": day_load.atl if day_load else None,
        "tsb": day_load.tsb if day_load else None,
        "acwr": day_load.acwr if day_load else None,
        "matched_planned_title": matched_workout.title if matched_workout else None,
    }

    # 5. Aerobic Efficiency (m/min per bpm)
    aerobic_eff: float | None = None
    if act.category == "running" and act.avg_hr and act.avg_hr > 90 and act.distance_m >= 2000 and act.duration_sec > 0:
        aerobic_eff = round((act.distance_m / (act.duration_sec / 60.0)) / float(act.avg_hr), 3)

    # 6. Deterministic quick insights (Bahasa Indonesia)
    insights: list[dict[str, str]] = []

    if hr_zone_distribution:
        z_map = {z["zone"]: z["pct"] for z in hr_zone_distribution}
        easy_pct = round(z_map.get("Z1", 0.0) + z_map.get("Z2", 0.0), 1)
        tempo_plus_pct = round(z_map.get("Z3", 0.0) + z_map.get("Z4", 0.0) + z_map.get("Z5", 0.0), 1)
        high_pct = round(z_map.get("Z4", 0.0) + z_map.get("Z5", 0.0), 1)
        if high_pct >= 35.0:
            insights.append(
                {
                    "category": "hr_zones",
                    "severity": "info",
                    "title": f"Stimulus Intensitas Tinggi Dominan ({high_pct:.0f}% di Z4–Z5)",
                    "detail": f"Zona 4–5 menyumbang {high_pct:.1f}% durasi sesi (Z1–Z2: {easy_pct:.1f}%). Pastikan hari berikutnya diisi pemulihan ringan.",
                }
            )
        elif easy_pct >= 70.0:
            insights.append(
                {
                    "category": "hr_zones",
                    "severity": "positive",
                    "title": f"Disiplin Aerobik Terjaga ({easy_pct:.0f}% di Z1–Z2)",
                    "detail": "Sebagian besar durasi sesi berada di zona aerobik rendah yang efektif membangun kapilarisasi tanpa menumpuk kelelahan.",
                }
            )
        else:
            insights.append(
                {
                    "category": "hr_zones",
                    "severity": "info",
                    "title": f"Distribusi Campuran (Z1–Z2 {easy_pct:.0f}% · Z3–Z5 {tempo_plus_pct:.0f}%)",
                    "detail": "Kombinasi beban aerobik dan tempo/threshold terdistribusi merata sepanjang sesi.",
                }
            )

    if aerobic_eff is not None and profile.aerobic_efficiency:
        diff_pct = ((aerobic_eff - profile.aerobic_efficiency) / profile.aerobic_efficiency) * 100.0
        if diff_pct >= 3.0:
            insights.append(
                {
                    "category": "efficiency",
                    "severity": "positive",
                    "title": f"Efisiensi Aerobik +{diff_pct:.1f}% di Atas Baseline",
                    "detail": f"EF sesi ini {aerobic_eff:.3f} vs rata-rata 28 hari {profile.aerobic_efficiency:.3f} (kecepatan lebih baik pada detak jantung yang sama).",
                }
            )
        elif diff_pct <= -5.0:
            insights.append(
                {
                    "category": "efficiency",
                    "severity": "caution",
                    "title": f"Cardiac Drift / Efisiensi Turun ({diff_pct:.1f}%)",
                    "detail": f"EF {aerobic_eff:.3f} vs baseline {profile.aerobic_efficiency:.3f}; dapat dipicu panas, kelelahan kumulatif, atau intensitas interval.",
                }
            )

    cadence = running_dynamics.get("cadence_spm")
    gct = running_dynamics.get("ground_contact_time_ms")
    if cadence is not None:
        cad_val = float(cadence)
        gct_note = f" dengan GCT {float(gct):.0f} ms" if gct is not None else ""
        if cad_val >= 174:
            insights.append(
                {
                    "category": "biomechanics",
                    "severity": "positive",
                    "title": f"Cadence Optimal ({cad_val:.0f} spm)",
                    "detail": f"Irama langkah cepat{gct_note} membantu mengurangi gaya benturan vertikal dan menjaga ekonomi lari.",
                }
            )
        else:
            insights.append(
                {
                    "category": "biomechanics",
                    "severity": "info",
                    "title": f"Cadence {cad_val:.0f} spm — Ruang Optimasi",
                    "detail": f"Cadence rata-rata {cad_val:.0f} spm{gct_note}. Menambah 3–5% irama langkah saat easy run dapat menekan risiko cedera lutut.",
                }
            )

    max_temp = running_dynamics.get("max_temp_c")
    water_ml = running_dynamics.get("water_loss_ml")
    if max_temp is not None and float(max_temp) >= 30.0:
        water_txt = f" dengan estimasi kehilangan cairan {int(round(float(water_ml)))} ml" if water_ml else ""
        insights.append(
            {
                "category": "environment",
                "severity": "caution",
                "title": f"Stres Panas Tinggi ({float(max_temp):.0f}°C)",
                "detail": f"Suhu mencapai {float(max_temp):.0f}°C{water_txt}. Elevasi HR saat lari wajar terjadi di cuaca panas—prioritaskan rehidrasi + elektrolit.",
            }
        )

    if act.category == "strength":
        sets_cnt = act.total_sets or int(raw.get("totalSets") or raw.get("activeSets") or 0)
        reps_cnt = act.total_reps or int(raw.get("totalReps") or 0)
        if act.total_tonnage_kg > 0 or sets_cnt > 0:
            insights.append(
                {
                    "category": "strength",
                    "severity": "positive",
                    "title": f"Volume Strength: {sets_cnt} Set · {reps_cnt} Reps",
                    "detail": (
                        f"Total tonase {act.total_tonnage_kg:,.0f} kg tercatat. "
                        if act.total_tonnage_kg > 0
                        else "Sesi strength tercatat dari Garmin. "
                    )
                    + "Jaga jarak minimal 24–48 jam sebelum lari intensitas tinggi jika melibatkan otot kaki berat.",
                }
            )

    if act.training_effect_aerobic is not None and float(act.training_effect_aerobic) >= 3.5:
        insights.append(
            {
                "category": "training_effect",
                "severity": "positive",
                "title": f"Dampak Aerobik Tinggi (TE {float(act.training_effect_aerobic):.1f})",
                "detail": f"Sesi ini memberi stimulus adaptasi VO2max/aerobik signifikan (Anaerobik TE: {float(act.training_effect_anaerobic or 0.0):.1f}).",
            }
        )

    return {
        "id": act.id,
        "source": act.source,
        "garmin_activity_id": act.garmin_activity_id,
        "category": act.category,
        "sport_type": act.sport_type,
        "name": act.name,
        "start_time": act.start_time,
        "duration_sec": act.duration_sec,
        "moving_time_sec": act.moving_time_sec,
        "distance_m": act.distance_m,
        "elevation_gain_m": act.elevation_gain_m,
        "calories": act.calories,
        "avg_pace_sec_km": act.avg_pace_sec_km,
        "avg_hr": act.avg_hr,
        "max_hr": act.max_hr,
        "avg_cadence": act.avg_cadence,
        "avg_power_w": act.avg_power_w,
        "training_effect_aerobic": act.training_effect_aerobic,
        "training_effect_anaerobic": act.training_effect_anaerobic,
        "training_load": act.training_load,
        "rpe": act.rpe,
        "notes": act.notes,
        "strength_exercises": act.strength_exercises,
        "total_tonnage_kg": act.total_tonnage_kg,
        "total_sets": act.total_sets,
        "total_reps": act.total_reps,
        "running_dynamics": running_dynamics,
        "fastest_splits": fastest_splits,
        "hr_zone_distribution": hr_zone_distribution,
        "garmin_exercise_sets": garmin_exercise_sets,
        "day_context": day_context,
        "aerobic_efficiency": aerobic_eff,
        "baseline_aerobic_efficiency": profile.aerobic_efficiency,
        "quick_insights": insights,
    }

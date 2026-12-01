import math
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Activity, DailyHealthMetric, Insight, TrainingLoadDaily


def estimate_activity_load(activity: Activity, max_hr: int, resting_hr: int) -> float:
    """Use Garmin training load if available, otherwise estimate Bannister TRIMP."""
    if activity.training_load is not None and activity.training_load > 0:
        return float(activity.training_load)

    duration_min = max(activity.duration_sec / 60.0, 1.0)
    if activity.avg_hr and max_hr > resting_hr:
        hrr = max(0.0, min(1.0, (activity.avg_hr - resting_hr) / (max_hr - resting_hr)))
        trimp = duration_min * hrr * 0.64 * math.exp(1.92 * hrr)
        return round(trimp, 1)

    if activity.relative_effort is not None and activity.relative_effort > 0:
        return float(activity.relative_effort)

    # Fallback: duration-based moderate load
    return round(duration_min * 0.75, 1)


def recompute_analytics_and_insights(db: Session, lookback_days: int = 90) -> dict[str, int]:
    """Recompute daily CTL/ATL/TSB/ACWR, HRV baselines, readiness index, and daily insights."""
    settings = get_settings()

    activities = db.scalars(select(Activity).order_by(Activity.start_time.asc())).all()
    health_rows = db.scalars(select(DailyHealthMetric).order_by(DailyHealthMetric.metric_date.asc())).all()
    health_by_date = {row.metric_date: row for row in health_rows}

    if not activities and not health_rows:
        return {"days_computed": 0, "insights_created": 0}

    candidate_dates: list[date] = []
    if activities:
        candidate_dates.append(activities[0].start_time.date())
        candidate_dates.append(activities[-1].start_time.date())
    if health_rows:
        candidate_dates.append(health_rows[0].metric_date)
        candidate_dates.append(health_rows[-1].metric_date)

    end_date = max(candidate_dates)
    start_date = min(min(candidate_dates), end_date - timedelta(days=lookback_days))

    daily_loads: dict[date, float] = defaultdict(float)
    daily_run_km: dict[date, float] = defaultdict(float)
    for act in activities:
        d = act.start_time.date()
        daily_loads[d] += estimate_activity_load(act, settings.athlete_max_hr, settings.athlete_resting_hr)
        if act.sport_type == "running":
            daily_run_km[d] += (act.distance_m or 0.0) / 1000.0

    ctl = 0.0
    atl = 0.0
    ctl_decay = 1.0 / 42.0
    atl_decay = 1.0 / 7.0

    hrv_history: list[tuple[date, float]] = []
    days_computed = 0
    latest_point: TrainingLoadDaily | None = None

    cursor = start_date
    while cursor <= end_date:
        load = daily_loads.get(cursor, 0.0)
        ctl = ctl + (load - ctl) * ctl_decay
        atl = atl + (load - atl) * atl_decay
        tsb = ctl - atl
        acwr = round(atl / ctl, 2) if ctl >= 5.0 else None

        # Rolling 7-day running volume
        vol_7d = sum(daily_run_km.get(cursor - timedelta(days=offset), 0.0) for offset in range(7))

        health = health_by_date.get(cursor)
        if health and health.hrv_overnight_ms is not None:
            hrv_history.append((cursor, health.hrv_overnight_ms))

        hrv_7 = [v for d, v in hrv_history if cursor - timedelta(days=6) <= d <= cursor]
        hrv_28 = [v for d, v in hrv_history if cursor - timedelta(days=27) <= d <= cursor]
        hrv_7_avg = round(sum(hrv_7) / len(hrv_7), 1) if hrv_7 else None
        hrv_28_avg = round(sum(hrv_28) / len(hrv_28), 1) if hrv_28 else None

        readiness = _compute_readiness_index(health, hrv_7_avg, hrv_28_avg, acwr, tsb)

        existing = db.scalar(select(TrainingLoadDaily).where(TrainingLoadDaily.metric_date == cursor))
        if not existing:
            existing = TrainingLoadDaily(metric_date=cursor)
            db.add(existing)

        existing.daily_load = round(load, 1)
        existing.ctl = round(ctl, 1)
        existing.atl = round(atl, 1)
        existing.tsb = round(tsb, 1)
        existing.acwr = acwr
        existing.weekly_volume_km = round(vol_7d, 2)
        existing.readiness_index = readiness
        existing.hrv_7d_avg = hrv_7_avg
        existing.hrv_28d_avg = hrv_28_avg

        latest_point = existing
        days_computed += 1
        cursor += timedelta(days=1)

    db.flush()

    insights_created = 0
    if latest_point is not None:
        insights_created = _generate_daily_insights(
            db=db,
            target_date=end_date,
            health=health_by_date.get(end_date),
            load_point=latest_point,
            activities=activities,
        )

    db.commit()
    return {"days_computed": days_computed, "insights_created": insights_created}


def _compute_readiness_index(
    health: DailyHealthMetric | None,
    hrv_7d: float | None,
    hrv_28d: float | None,
    acwr: float | None,
    tsb: float,
) -> int | None:
    if health and health.training_readiness is not None:
        return int(health.training_readiness)

    score = 72.0
    has_signal = False

    if health and health.sleep_score is not None:
        has_signal = True
        score += (health.sleep_score - 75) * 0.35

    if health and health.body_battery_highest is not None:
        has_signal = True
        score += (health.body_battery_highest - 75) * 0.25

    if hrv_7d is not None and hrv_28d is not None and hrv_28d > 0:
        has_signal = True
        hrv_delta_pct = (hrv_7d - hrv_28d) / hrv_28d * 100.0
        score += max(-15.0, min(12.0, hrv_delta_pct * 1.1))

    if acwr is not None:
        has_signal = True
        if acwr > 1.5:
            score -= 15.0
        elif acwr > 1.3:
            score -= 6.0
        elif 0.8 <= acwr <= 1.3:
            score += 5.0

    if tsb < -20:
        score -= 8.0

    if not has_signal:
        return None
    return max(10, min(100, int(round(score))))


def _generate_daily_insights(
    db: Session,
    *,
    target_date: date,
    health: DailyHealthMetric | None,
    load_point: TrainingLoadDaily,
    activities: list[Activity],
) -> int:
    """Replace insights for target_date with freshly generated sports-science insights."""
    db.execute(delete(Insight).where(Insight.metric_date == target_date))
    created: list[Insight] = []

    # 1. HRV & Recovery Insight
    if health and health.hrv_overnight_ms and load_point.hrv_28d_avg:
        delta_pct = (health.hrv_overnight_ms - load_point.hrv_28d_avg) / load_point.hrv_28d_avg * 100.0
        if delta_pct <= -10.0:
            created.append(
                Insight(
                    metric_date=target_date,
                    category="recovery",
                    severity="caution",
                    title="HRV di Bawah Baseline 28 Hari",
                    summary=(
                        f"HRV semalam {health.hrv_overnight_ms:.0f} ms ({delta_pct:+.1f}% vs baseline "
                        f"{load_point.hrv_28d_avg:.0f} ms). Sistem saraf menunjukkan tanda kelelahan."
                    ),
                    recommendation="Prioritaskan easy run Zone 2, istirahat aktif, atau tidur lebih awal malam ini.",
                    metrics_snapshot={"hrv_ms": health.hrv_overnight_ms, "hrv_28d": load_point.hrv_28d_avg},
                )
            )
        elif delta_pct >= 5.0:
            created.append(
                Insight(
                    metric_date=target_date,
                    category="recovery",
                    severity="positive",
                    title="Pemulihan Optimal (HRV Kuat)",
                    summary=(
                        f"HRV semalam {health.hrv_overnight_ms:.0f} ms ({delta_pct:+.1f}% di atas baseline "
                        f"{load_point.hrv_28d_avg:.0f} ms)."
                    ),
                    recommendation="Tubuh siap menerima sesi berkualitas seperti tempo run atau interval.",
                    metrics_snapshot={"hrv_ms": health.hrv_overnight_ms, "hrv_28d": load_point.hrv_28d_avg},
                )
            )

    # 2. Training Load & ACWR Insight
    if load_point.acwr is not None:
        if load_point.acwr > 1.5:
            created.append(
                Insight(
                    metric_date=target_date,
                    category="training_load",
                    severity="alert",
                    title="Lonjakan Beban Latihan (ACWR Tinggi)",
                    summary=(
                        f"ACWR berada di {load_point.acwr:.2f} (batas aman 0.8–1.3) dengan ATL {load_point.atl:.1f} "
                        f"dan CTL {load_point.ctl:.1f}."
                    ),
                    recommendation="Kurangi volume/intensitas 20–30% dalam 2–3 hari ke depan untuk mencegah cedera.",
                    metrics_snapshot={"acwr": load_point.acwr, "atl": load_point.atl, "ctl": load_point.ctl},
                )
            )
        elif 0.8 <= load_point.acwr <= 1.3:
            created.append(
                Insight(
                    metric_date=target_date,
                    category="training_load",
                    severity="positive",
                    title="Beban Latihan di Sweet Spot",
                    summary=(
                        f"ACWR {load_point.acwr:.2f} berada di zona produktif (0.8–1.3). "
                        f"Volume lari 7 hari terakhir: {load_point.weekly_volume_km:.1f} km."
                    ),
                    recommendation="Pertahankan progresi mingguan ≤10% agar kebugaran (CTL) naik stabil.",
                    metrics_snapshot={
                        "acwr": load_point.acwr,
                        "weekly_volume_km": load_point.weekly_volume_km,
                        "tsb": load_point.tsb,
                    },
                )
            )
        elif load_point.acwr < 0.8:
            created.append(
                Insight(
                    metric_date=target_date,
                    category="training_load",
                    severity="info",
                    title="Fase Taper / Beban Latihan Ringan",
                    summary=f"ACWR {load_point.acwr:.2f} dan Form (TSB) {load_point.tsb:+.1f} menandakan kaki terasa segar.",
                    recommendation="Bagus jika sedang tapering lomba; jika tidak, tingkatkan volume bertahap minggu ini.",
                    metrics_snapshot={"acwr": load_point.acwr, "tsb": load_point.tsb},
                )
            )

    # 3. Sleep Insight
    if health and health.sleep_duration_sec is not None:
        sleep_hours = health.sleep_duration_sec / 3600.0
        if sleep_hours < 6.5:
            created.append(
                Insight(
                    metric_date=target_date,
                    category="sleep",
                    severity="caution",
                    title="Durasi Tidur Kurang dari Target",
                    summary=f"Tidur semalam {sleep_hours:.1f} jam (Sleep Score: {health.sleep_score or '-'}).",
                    recommendation="Hindari sesi intensitas tinggi hari ini; targetkan 7.5–8 jam tidur malam ini.",
                    metrics_snapshot={"sleep_hours": round(sleep_hours, 2), "sleep_score": health.sleep_score},
                )
            )
        elif sleep_hours >= 7.5 and (health.sleep_score or 0) >= 80:
            created.append(
                Insight(
                    metric_date=target_date,
                    category="sleep",
                    severity="positive",
                    title="Kualitas Tidur Sangat Baik",
                    summary=f"Tidur {sleep_hours:.1f} jam dengan Sleep Score {health.sleep_score}.",
                    recommendation="Pemulihan hormon & otot optimal untuk sesi latihan hari ini.",
                    metrics_snapshot={"sleep_hours": round(sleep_hours, 2), "sleep_score": health.sleep_score},
                )
            )

    # 4. Running Aerobic Efficiency Insight (recent 14d vs previous 14d)
    recent_runs = [
        a
        for a in activities
        if a.sport_type == "running"
        and a.avg_pace_sec_km
        and a.avg_hr
        and a.distance_m >= 3000
        and target_date - timedelta(days=13) <= a.start_time.date() <= target_date
    ]
    prev_runs = [
        a
        for a in activities
        if a.sport_type == "running"
        and a.avg_pace_sec_km
        and a.avg_hr
        and a.distance_m >= 3000
        and target_date - timedelta(days=27) <= a.start_time.date() < target_date - timedelta(days=13)
    ]
    if len(recent_runs) >= 2 and len(prev_runs) >= 2:
        # Efficiency Factor = speed (m/min) / avg_hr (higher is better)
        recent_ef = sum(((1000.0 / (a.avg_pace_sec_km / 60.0)) / a.avg_hr) for a in recent_runs) / len(recent_runs)
        prev_ef = sum(((1000.0 / (a.avg_pace_sec_km / 60.0)) / a.avg_hr) for a in prev_runs) / len(prev_runs)
        ef_change_pct = (recent_ef - prev_ef) / prev_ef * 100.0
        if abs(ef_change_pct) >= 2.5:
            positive = ef_change_pct > 0
            created.append(
                Insight(
                    metric_date=target_date,
                    category="efficiency",
                    severity="positive" if positive else "info",
                    title="Efisiensi Aerobik Meningkat" if positive else "Efisiensi Aerobik Sedikit Turun",
                    summary=(
                        f"Rasio kecepatan terhadap denyut jantung (Efficiency Factor) berubah {ef_change_pct:+.1f}% "
                        f"dalam 14 hari terakhir."
                    ),
                    recommendation=(
                        "Adaptasi aerobik berjalan baik — pace makin cepat pada HR yang sama."
                        if positive
                        else "Cek faktor panas, hidrasi, atau akumulasi kelelahan pada beberapa lari terakhir."
                    ),
                    metrics_snapshot={"recent_ef": round(recent_ef, 3), "prev_ef": round(prev_ef, 3)},
                )
            )

    for insight in created:
        db.add(insight)
    return len(created)


def evaluate_activity(db: Session, activity: Activity) -> dict:
    """Generate detailed sports-science evaluation & insights for a single activity."""
    settings = get_settings()
    max_hr = max(settings.athlete_max_hr, 150)
    resting_hr = settings.athlete_resting_hr

    load = estimate_activity_load(activity, max_hr, resting_hr)
    duration_min = max(activity.duration_sec / 60.0, 1.0)
    dist_km = (activity.distance_m or 0.0) / 1000.0

    # 1. Classify intensity & session type
    pct_max_hr = (activity.avg_hr / max_hr * 100.0) if activity.avg_hr else None
    if pct_max_hr is not None:
        if pct_max_hr < 65:
            intensity_zone = f"Zone 1 ({pct_max_hr:.0f}% Max HR)"
            session_type = "Recovery Run" if activity.sport_type == "running" else "Active Recovery"
        elif pct_max_hr < 75:
            intensity_zone = f"Zone 2 ({pct_max_hr:.0f}% Max HR)"
            session_type = "Long Run" if dist_km >= 14 else "Easy Aerobic Base"
        elif pct_max_hr < 84:
            intensity_zone = f"Zone 3 ({pct_max_hr:.0f}% Max HR)"
            session_type = "Steady / Marathon Pace"
        elif pct_max_hr < 91:
            intensity_zone = f"Zone 4 ({pct_max_hr:.0f}% Max HR)"
            session_type = "Tempo / Threshold"
        else:
            intensity_zone = f"Zone 5 ({pct_max_hr:.0f}% Max HR)"
            session_type = "VO2max / High Strain"
    else:
        intensity_zone = "HR tidak tersedia"
        session_type = "Long Run" if dist_km >= 14 else "General Training"

    effort_score = max(10, min(100, int(round(load * 0.6))))
    highlights: list[dict[str, str]] = []

    # 2. Aerobic Efficiency Factor vs 30-day baseline (for running >= 2 km)
    ef: float | None = None
    ef_vs_30d_pct: float | None = None
    if activity.sport_type == "running" and activity.avg_pace_sec_km and activity.avg_hr and dist_km >= 2.0:
        speed_m_min = 1000.0 / (activity.avg_pace_sec_km / 60.0)
        ef = round(speed_m_min / activity.avg_hr, 3)

        act_day = activity.start_time.date()
        peer_runs = db.scalars(
            select(Activity).where(
                Activity.id != activity.id,
                Activity.sport_type == "running",
                Activity.distance_m >= 2000,
                Activity.avg_pace_sec_km.is_not(None),
                Activity.avg_hr.is_not(None),
            )
        ).all()
        recent_efs = [
            (1000.0 / (r.avg_pace_sec_km / 60.0)) / r.avg_hr
            for r in peer_runs
            if act_day - timedelta(days=30) <= r.start_time.date() <= act_day
        ]
        if recent_efs:
            avg_30d_ef = sum(recent_efs) / len(recent_efs)
            ef_vs_30d_pct = round((ef - avg_30d_ef) / avg_30d_ef * 100.0, 1)
            if ef_vs_30d_pct >= 3.0:
                highlights.append(
                    {
                        "label": "Efisiensi Aerobik",
                        "status": "positive",
                        "detail": (
                            f"Efficiency Factor {ef:.2f} ({ef_vs_30d_pct:+.1f}% di atas rata-rata 30 hari). "
                            "Jantung bekerja lebih hemat pada pace ini."
                        ),
                    }
                )
            elif ef_vs_30d_pct <= -4.0:
                highlights.append(
                    {
                        "label": "Efisiensi Aerobik",
                        "status": "caution",
                        "detail": (
                            f"Efficiency Factor {ef:.2f} ({ef_vs_30d_pct:+.1f}% vs rata-rata 30 hari). "
                            "Bisa dipengaruhi cuaca panas, rute menanjak, dehidrasi, atau sisa kelelahan."
                        ),
                    }
                )
            else:
                highlights.append(
                    {
                        "label": "Efisiensi Aerobik",
                        "status": "info",
                        "detail": f"Efficiency Factor {ef:.2f} ({ef_vs_30d_pct:+.1f}% vs rata-rata 30 hari — stabil).",
                    }
                )

    # 3. Training Effect & Load evaluation
    if activity.training_effect_aerobic is not None:
        te = activity.training_effect_aerobic
        if te >= 4.0:
            te_status, te_msg = "caution", f"Aerobic TE {te:.1f} (Highly Improving / Overreaching). Stimulus sangat tinggi."
        elif te >= 3.0:
            te_status, te_msg = "positive", f"Aerobic TE {te:.1f} (Improving). Sangat efektif menaikkan kebugaran aerobik."
        elif te >= 2.0:
            te_status, te_msg = "info", f"Aerobic TE {te:.1f} (Maintaining). Bagus untuk menjaga fondasi aerobik."
        else:
            te_status, te_msg = "info", f"Aerobic TE {te:.1f} (Recovery). Ringan untuk pemulihan aktif."
        highlights.append({"label": "Training Effect", "status": te_status, "detail": te_msg})
    else:
        highlights.append(
            {
                "label": "Estimasi Beban (TRIMP)",
                "status": "caution" if load >= 130 else ("positive" if load >= 60 else "info"),
                "detail": f"Estimasi beban latihan {load:.0f} selama {duration_min:.0f} menit.",
            }
        )

    # 4. Running Dynamics evaluation (Garmin)
    if activity.avg_cadence:
        cad = activity.avg_cadence
        if 170 <= cad <= 188:
            highlights.append(
                {
                    "label": "Cadence",
                    "status": "positive",
                    "detail": f"Rata-rata {cad:.0f} spm — berada di rentang efisien (170–188 spm) untuk mengurangi impact lutut.",
                }
            )
        elif cad < 170:
            highlights.append(
                {
                    "label": "Cadence",
                    "status": "info",
                    "detail": f"Rata-rata {cad:.0f} spm — sedikit rendah; langkah lebih cepat & pendek dapat membantu efisiensi.",
                }
            )
        else:
            highlights.append(
                {
                    "label": "Cadence",
                    "status": "info",
                    "detail": f"Rata-rata {cad:.0f} spm — ritme langkah cepat, cocok untuk pace kencang.",
                }
            )

    if activity.ground_contact_time_ms:
        gct = activity.ground_contact_time_ms
        highlights.append(
            {
                "label": "Ground Contact Time",
                "status": "positive" if gct <= 245 else "info",
                "detail": (
                    f"{gct:.0f} ms ({'sangat responsif' if gct <= 245 else 'normal untuk lari santai/jarak jauh'})."
                ),
            }
        )

    if activity.vertical_oscillation_cm:
        vo = activity.vertical_oscillation_cm
        highlights.append(
            {
                "label": "Vertical Oscillation",
                "status": "positive" if vo <= 8.8 else "caution",
                "detail": (
                    f"{vo:.1f} cm ({'efisien, pantulan minimal' if vo <= 8.8 else 'agak tinggi, energi banyak terbuang ke atas'})."
                ),
            }
        )

    # 5. Recovery estimate & next session advice
    if load >= 140 or (pct_max_hr is not None and pct_max_hr >= 88):
        recovery_hours = 36
        next_rec = "Ambil 1 hari istirahat penuh atau recovery run sangat santai Zone 1–2 (<35 menit) besok."
        headline = f"Sesi {session_type} berintensitas tinggi dengan beban besar ({load:.0f})."
    elif load >= 85 or (pct_max_hr is not None and pct_max_hr >= 80):
        recovery_hours = 24
        next_rec = "Besok idealnya diisi easy aerobic run Zone 2 atau cross-training ringan sebelum sesi berat berikutnya."
        headline = f"Sesi {session_type} solid — stimulus kuat untuk peningkatan performa."
    else:
        recovery_hours = 12
        next_rec = "Tubuh cukup cepat pulih; jika HRV & tidur besok baik, kamu siap untuk sesi berkualitas."
        headline = f"Sesi {session_type} terkendali — bagus untuk membangun konsistensi aerobik."

    return {
        "session_type": session_type,
        "intensity_zone": intensity_zone,
        "effort_score": effort_score,
        "efficiency_factor": ef,
        "efficiency_vs_30d_pct": ef_vs_30d_pct,
        "recovery_hours_estimate": recovery_hours,
        "headline": headline,
        "highlights": highlights,
        "next_session_recommendation": next_rec,
    }

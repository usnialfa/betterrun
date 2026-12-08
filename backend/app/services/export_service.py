from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import Activity, DailyHealthMetric, PlannedWorkout, TrainingPlan


def _escape_ics_text(value: str) -> str:
    """Escape special characters according to RFC 5545 TEXT rules."""
    normalized = value.replace("\r\n", "\n").replace("\r", "\n")
    return (
        normalized.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _format_pace(sec_per_km: float | None) -> str:
    if not sec_per_km or sec_per_km <= 0:
        return "-"
    total_sec = int(round(sec_per_km))
    minutes, seconds = divmod(total_sec, 60)
    return f"{minutes}:{seconds:02d}/km"


def _format_run_segments(segments: list[dict[str, Any]]) -> list[str]:
    lines = ["Segmen Lari:"]
    for idx, seg in enumerate(segments, start=1):
        name = seg.get("name") or seg.get("label") or seg.get("type") or f"Segmen {idx}"
        parts: list[str] = []
        if seg.get("distance_km"):
            parts.append(f"{seg['distance_km']} km")
        if seg.get("duration_min"):
            parts.append(f"{seg['duration_min']} mnt")
        pace_str = seg.get("target_pace") or seg.get("pace")
        if not pace_str and seg.get("pace_sec_km"):
            pace_str = _format_pace(float(seg["pace_sec_km"]))
        elif not pace_str and seg.get("pace_min_sec_km") and seg.get("pace_max_sec_km"):
            pace_str = (
                f"{_format_pace(float(seg['pace_min_sec_km']))}"
                f"-{_format_pace(float(seg['pace_max_sec_km']))}"
            )
        if pace_str:
            parts.append(f"Pace {pace_str}")
        if seg.get("hr_zone"):
            parts.append(str(seg["hr_zone"]))
        if seg.get("notes"):
            parts.append(str(seg["notes"]))
        detail = f" ({', '.join(parts)})" if parts else ""
        lines.append(f"- {name}{detail}")
    return lines


def _format_strength_prescription(items: list[dict[str, Any]]) -> list[str]:
    lines = ["Latihan Strength:"]
    for idx, item in enumerate(items, start=1):
        name = (
            item.get("exercise_name")
            or item.get("exercise")
            or item.get("name")
            or f"Latihan {idx}"
        )
        sets = item.get("sets")
        reps = item.get("reps")
        load_guidance = (
            item.get("load_guidance")
            or item.get("load")
            or item.get("intensity")
            or ""
        )
        volume = ""
        if sets is not None and reps is not None:
            volume = f": {sets} x {reps}"
        elif sets is not None:
            volume = f": {sets} set"
        elif reps is not None:
            volume = f": {reps} rep"
        guidance = f" ({load_guidance})" if load_guidance else ""
        lines.append(f"- {name}{volume}{guidance}")
    return lines


def _build_workout_description(workout: PlannedWorkout) -> str:
    parts: list[str] = []
    if workout.description:
        parts.append(workout.description.strip())

    meta: list[str] = [f"Fase: {workout.phase} (Minggu {workout.week_number})"]
    if workout.target_distance_km:
        meta.append(f"Target Jarak: {workout.target_distance_km:.1f} km")
    if workout.target_duration_min:
        meta.append(f"Target Durasi: {workout.target_duration_min} menit")
    if workout.target_pace_min_sec_km and workout.target_pace_max_sec_km:
        meta.append(
            "Target Pace: "
            f"{_format_pace(workout.target_pace_min_sec_km)} - "
            f"{_format_pace(workout.target_pace_max_sec_km)}"
        )
    if workout.target_hr_zone:
        meta.append(f"Zona HR: {workout.target_hr_zone}")
    if workout.target_rpe:
        meta.append(f"Target RPE: {workout.target_rpe:.1f}/10")

    parts.append(" | ".join(meta))

    if workout.run_segments:
        parts.extend(_format_run_segments(workout.run_segments))
    if workout.strength_prescription:
        parts.extend(_format_strength_prescription(workout.strength_prescription))

    return "\n".join(parts)


def build_plan_ics(plan: TrainingPlan, week_number: int | None = None) -> str:
    """Export a TrainingPlan (or specific week) as an RFC 5545 VCALENDAR string."""
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Garmin Hybrid Coach//ID",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape_ics_text(plan.name)}",
        "X-WR-TIMEZONE:Asia/Jakarta",
    ]

    workouts = sorted(
        plan.workouts or [],
        key=lambda w: (w.workout_date, w.session_order, w.id or 0),
    )

    for workout in workouts:
        if workout.domain == "rest":
            continue
        if week_number is not None and workout.week_number != week_number:
            continue

        start_hour = 17 if workout.domain == "strength" else 6
        start_dt = datetime.combine(
            workout.workout_date,
            time(hour=start_hour, minute=0, second=0),
        )
        duration_min = workout.target_duration_min or 45
        end_dt = start_dt + timedelta(minutes=duration_min)

        prefix = "[Strength]" if workout.domain == "strength" else "[Lari]"
        summary = f"{prefix} {workout.title}"
        description = _build_workout_description(workout)

        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:garmin-coach-w-{workout.id}@local",
                f"DTSTAMP:{dtstamp}",
                f"DTSTART;TZID=Asia/Jakarta:{start_dt.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND;TZID=Asia/Jakarta:{end_dt.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{_escape_ics_text(summary)}",
                f"DESCRIPTION:{_escape_ics_text(description)}",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def build_weekly_markdown_report(
    db: Session,
    target_date: date | None = None,
) -> dict[str, Any]:
    """Build a Monday-Sunday weekly training & recovery summary in Bahasa Indonesia."""
    ref_date = target_date or date.today()
    week_start = ref_date - timedelta(days=ref_date.weekday())
    week_end = week_start + timedelta(days=6)

    query_start = datetime.combine(week_start - timedelta(days=1), time.min, tzinfo=timezone.utc)
    query_end = datetime.combine(week_end + timedelta(days=1), time.max, tzinfo=timezone.utc)

    candidate_activities = (
        db.query(Activity)
        .filter(Activity.start_time >= query_start, Activity.start_time <= query_end)
        .order_by(Activity.start_time.asc())
        .all()
    )
    activities = [
        act
        for act in candidate_activities
        if week_start <= act.start_time.date() <= week_end
    ]

    health_rows = (
        db.query(DailyHealthMetric)
        .filter(
            DailyHealthMetric.metric_date >= week_start,
            DailyHealthMetric.metric_date <= week_end,
        )
        .order_by(DailyHealthMetric.metric_date.asc())
        .all()
    )

    active_plan = (
        db.query(TrainingPlan)
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )
    planned_workouts: list[PlannedWorkout] = []
    if active_plan is not None:
        planned_workouts = (
            db.query(PlannedWorkout)
            .filter(
                PlannedWorkout.plan_id == active_plan.id,
                PlannedWorkout.workout_date >= week_start,
                PlannedWorkout.workout_date <= week_end,
            )
            .order_by(PlannedWorkout.workout_date.asc(), PlannedWorkout.session_order.asc())
            .all()
        )

    run_activities = [a for a in activities if a.category == "running"]
    strength_activities = [a for a in activities if a.category == "strength"]

    runs_completed = len(run_activities)
    total_run_km = round(sum((a.distance_m or 0.0) for a in run_activities) / 1000.0, 2)
    strength_sessions = len(strength_activities)
    total_tonnage_kg = round(sum((a.total_tonnage_kg or 0.0) for a in strength_activities), 1)

    sleep_hours_list = [
        m.sleep_duration_sec / 3600.0
        for m in health_rows
        if m.sleep_duration_sec is not None
    ]
    avg_sleep_hours = (
        round(sum(sleep_hours_list) / len(sleep_hours_list), 2)
        if sleep_hours_list
        else 0.0
    )

    hrv_list = [m.hrv_overnight_ms for m in health_rows if m.hrv_overnight_ms is not None]
    avg_hrv_ms = round(sum(hrv_list) / len(hrv_list), 1) if hrv_list else 0.0

    rhr_list = [m.resting_hr for m in health_rows if m.resting_hr is not None]
    avg_rhr_bpm = round(sum(rhr_list) / len(rhr_list), 1) if rhr_list else 0.0

    md_lines: list[str] = [
        f"# Laporan Latihan Mingguan ({week_start.isoformat()} s.d. {week_end.isoformat()})",
        "",
        "## Ringkasan Performa",
        f"- **Sesi Lari Selesai:** {runs_completed} sesi",
        f"- **Total Jarak Lari:** {total_run_km:.2f} km",
        f"- **Sesi Strength Selesai:** {strength_sessions} sesi",
        f"- **Total Tonnage Strength:** {total_tonnage_kg:,.1f} kg",
        f"- **Rata-rata Durasi Tidur:** {avg_sleep_hours:.2f} jam/malam",
        f"- **Rata-rata HRV Malam:** {avg_hrv_ms:.1f} ms",
    ]
    if rhr_list:
        md_lines.append(f"- **Rata-rata Denyut Jantung Istirahat (RHR):** {avg_rhr_bpm:.1f} bpm")

    md_lines.extend(["", "## Aktivitas Tercatat"])
    if not activities:
        md_lines.append("_Belum ada aktivitas yang tercatat pada minggu ini._")
    else:
        for act in activities:
            act_date = act.start_time.date().isoformat()
            dur_min = round((act.duration_sec or 0) / 60.0)
            if act.category == "running":
                dist_km = (act.distance_m or 0.0) / 1000.0
                pace = _format_pace(act.avg_pace_sec_km)
                hr_info = f", HR rata-rata {int(round(act.avg_hr))} bpm" if act.avg_hr else ""
                md_lines.append(
                    f"- **{act_date}** — {act.name} (Lari): {dist_km:.2f} km dalam {dur_min} menit "
                    f"(pace {pace}{hr_info})"
                )
            elif act.category == "strength":
                md_lines.append(
                    f"- **{act_date}** — {act.name} (Strength): {dur_min} menit, "
                    f"{act.total_sets} set / {act.total_reps} rep, tonnage {act.total_tonnage_kg:,.1f} kg"
                )
            else:
                md_lines.append(
                    f"- **{act_date}** — {act.name} ({act.category}): {dur_min} menit"
                )

    md_lines.extend(["", "## Kepatuhan Rencana Latihan"])
    non_rest_planned = [w for w in planned_workouts if w.domain != "rest"]
    if active_plan is None or not non_rest_planned:
        md_lines.append("_Tidak ada jadwal rencana latihan aktif pada rentang minggu ini._")
    else:
        completed_count = sum(1 for w in non_rest_planned if w.status == "completed")
        compliance_pct = round((completed_count / len(non_rest_planned)) * 100.0, 1)
        md_lines.append(
            f"Rencana Aktif: **{active_plan.name}** — "
            f"{completed_count}/{len(non_rest_planned)} sesi selesai ({compliance_pct:.1f}%)."
        )
        md_lines.append("")
        md_lines.append("| Tanggal | Sesi | Domain | Status | Catatan |")
        md_lines.append("| --- | --- | --- | --- | --- |")
        for w in non_rest_planned:
            note = w.coach_adaptation_note or "-"
            md_lines.append(
                f"| {w.workout_date.isoformat()} | {w.title} | {w.domain} | {w.status} | {note} |"
            )

    md_lines.extend(["", "## Pemulihan & Kesehatan Harian"])
    if not health_rows:
        md_lines.append("_Belum ada data metrik kesehatan harian Garmin pada minggu ini._")
    else:
        md_lines.append("| Tanggal | Tidur (jam) | Skor Tidur | RHR (bpm) | HRV (ms) | Body Battery | Stress | Langkah |")
        md_lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for m in health_rows:
            sleep_h = f"{m.sleep_duration_sec / 3600.0:.1f}" if m.sleep_duration_sec else "-"
            sleep_sc = str(m.sleep_score) if m.sleep_score is not None else "-"
            rhr = str(m.resting_hr) if m.resting_hr is not None else "-"
            hrv = f"{m.hrv_overnight_ms:.1f}" if m.hrv_overnight_ms is not None else "-"
            bb = (
                f"{m.body_battery_lowest}-{m.body_battery_highest}"
                if m.body_battery_lowest is not None and m.body_battery_highest is not None
                else "-"
            )
            stress = str(m.stress_avg) if m.stress_avg is not None else "-"
            steps = f"{m.steps:,}" if m.steps is not None else "-"
            md_lines.append(
                f"| {m.metric_date.isoformat()} | {sleep_h} | {sleep_sc} | {rhr} | {hrv} | {bb} | {stress} | {steps} |"
            )

    return {
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "markdown": "\n".join(md_lines),
        "summary": {
            "runs_completed": runs_completed,
            "total_run_km": total_run_km,
            "strength_sessions": strength_sessions,
            "total_tonnage_kg": total_tonnage_kg,
            "avg_sleep_hours": avg_sleep_hours,
            "avg_hrv_ms": avg_hrv_ms,
        },
    }

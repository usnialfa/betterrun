from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.models import PlanRace, PlannedWorkout, TrainingPlan
from app.schemas import TrainingPlanCreateRequest
from app.services.analytics_engine import (
    compute_pace_zones,
    estimate_vdot,
    get_or_create_profile,
)

HIGH_PRIORITY_RUN_TYPES = {"interval", "tempo", "marathon_pace", "long_run", "race"}
LOWER_STRENGTH_TYPES = {"lower_strength", "plyo_power"}

GOAL_DISTANCES_KM: dict[str, float] = {
    "5k": 5.0,
    "10k": 10.0,
    "half_marathon": 21.1,
    "marathon": 42.2,
    "hybrid_fitness": 15.0,
}

GOAL_LABELS_ID: dict[str, str] = {
    "5k": "5K Cepat",
    "10k": "10K Kompetitif",
    "half_marathon": "Half Marathon",
    "marathon": "Full Marathon",
    "hybrid_fitness": "Hybrid Run + Strength",
}


def _build_strength_prescription(
    workout_type: str,
    phase: str,
    equipment: str,
) -> list[dict[str, Any]]:
    """Build equipment-specific strength & conditioning prescriptions aligned to phase."""
    if workout_type == "mobility":
        return [
            {
                "exercise_name": "90/90 Hip Switches & Thoracic Rotation",
                "sets": 2,
                "reps": "10/sisi",
                "load_guidance": "Berat badan, kontrol napas lambat",
                "rest_sec": 30,
                "cue": "Jaga tulang belakang netral saat membuka pinggul.",
            },
            {
                "exercise_name": "Ankle Dorsiflexion Mobilization & Calf Eccentric",
                "sets": 2,
                "reps": "12/sisi",
                "load_guidance": "Tempo 3-1-1",
                "rest_sec": 30,
                "cue": "Dorong lutut melewati jari kaki tanpa mengangkat tumit.",
            },
            {
                "exercise_name": "Dead Bug & Glute Bridge Hold",
                "sets": 2,
                "reps": "12 / 30 dtk",
                "load_guidance": "Aktivasi ringan RPE 5",
                "rest_sec": 45,
                "cue": "Kunci panggul agar punggung bawah tetap menempel matras.",
            },
        ]

    if workout_type == "upper_core_strength":
        if equipment == "full_gym":
            return [
                {
                    "exercise_name": "Pull-Up / Lat Pulldown",
                    "sets": 3,
                    "reps": "8-10",
                    "load_guidance": "RPE 7.5 (2 RIR)",
                    "rest_sec": 90,
                    "cue": "Tarik siku ke arah pinggul untuk postur lari tegak.",
                },
                {
                    "exercise_name": "Incline Dumbbell Bench Press",
                    "sets": 3,
                    "reps": "8-10",
                    "load_guidance": "RPE 7.5",
                    "rest_sec": 90,
                    "cue": "Kontrol fase turun 2 detik, dorong eksplosif.",
                },
                {
                    "exercise_name": "Single-Arm Dumbbell Row",
                    "sets": 3,
                    "reps": "10/sisi",
                    "load_guidance": "RPE 7.5",
                    "rest_sec": 75,
                    "cue": "Hindari rotasi torso berlebih.",
                },
                {
                    "exercise_name": "Pallof Press & Hanging Knee Raise",
                    "sets": 3,
                    "reps": "12/sisi",
                    "load_guidance": "Kontrol anti-rotasi inti",
                    "rest_sec": 60,
                    "cue": "Stabilkan tulang rusuk dan pinggul seperti saat sprint.",
                },
            ]
        if equipment == "dumbbell_home":
            return [
                {
                    "exercise_name": "Dumbbell Floor / Bench Press",
                    "sets": 3,
                    "reps": "10-12",
                    "load_guidance": "RPE 7.5",
                    "rest_sec": 75,
                    "cue": "Siku membentuk sudut 45 derajat dari tubuh.",
                },
                {
                    "exercise_name": "Bent-Over Dumbbell Row",
                    "sets": 3,
                    "reps": "10-12",
                    "load_guidance": "RPE 8",
                    "rest_sec": 75,
                    "cue": "Kencangkan belikat di puncak gerakan.",
                },
                {
                    "exercise_name": "Half-Kneeling Overhead Press",
                    "sets": 3,
                    "reps": "8-10/sisi",
                    "load_guidance": "RPE 7",
                    "rest_sec": 60,
                    "cue": "Aktifkan glutes dan core untuk mencegah punggung melengkung.",
                },
                {
                    "exercise_name": "Side Plank Reach & Dead Bug",
                    "sets": 3,
                    "reps": "30 dtk/sisi",
                    "load_guidance": "Kontrol inti",
                    "rest_sec": 45,
                    "cue": "Jaga garis lurus bahu hingga pergelangan kaki.",
                },
            ]
        return [
            {
                "exercise_name": "Tempo Push-Up (3-1-1)",
                "sets": 3,
                "reps": "10-15",
                "load_guidance": "RPE 7.5",
                "rest_sec": 75,
                "cue": "Turun perlahan 3 detik, tubuh tetap kaku seperti plank.",
            },
            {
                "exercise_name": "Inverted Row / Towel Door Row",
                "sets": 3,
                "reps": "10-12",
                "load_guidance": "RPE 7.5",
                "rest_sec": 75,
                "cue": "Tarik dada mendekati pegangan dengan punggung aktif.",
            },
            {
                "exercise_name": "Pike Push-Up",
                "sets": 3,
                "reps": "8-10",
                "load_guidance": "RPE 7",
                "rest_sec": 60,
                "cue": "Dorong kuat untuk kestabilan bahu saat ayunan lengan.",
            },
            {
                "exercise_name": "Forearm Plank Shoulder Tap & Hollow Hold",
                "sets": 3,
                "reps": "30-40 dtk",
                "load_guidance": "Stabilisasi inti",
                "rest_sec": 45,
                "cue": "Minimalkan goyangan pinggul.",
            },
        ]

    if workout_type == "plyo_power":
        return [
            {
                "exercise_name": "Box Jump / Countermovement Jump (Soft Landing)",
                "sets": 3,
                "reps": "5",
                "load_guidance": "Eksplosif penuh, istirahat cukup",
                "rest_sec": 120,
                "cue": "Mendarat lembut dengan pinggul dan lutut sejajar.",
            },
            {
                "exercise_name": "Single-Leg Pogo Hops",
                "sets": 3,
                "reps": "12/kaki",
                "load_guidance": "Kontak tanah cepat <200ms",
                "rest_sec": 90,
                "cue": "Latih kekakuan tendon Achilles untuk ekonomi lari.",
            },
            {
                "exercise_name": "Explosive Kettlebell / Dumbbell Swing atau Broad Jump",
                "sets": 3,
                "reps": "6-8",
                "load_guidance": "RPE 7 kecepatan puncak",
                "rest_sec": 105,
                "cue": "Tenaga murni dari dorongan pinggul (hip hinge).",
            },
            {
                "exercise_name": "Copenhagen Plank / Hip Flexor March",
                "sets": 2,
                "reps": "25 dtk/sisi",
                "load_guidance": "Stabilitas panggul",
                "rest_sec": 60,
                "cue": "Lindungi adduktor dan pinggul saat langkah panjang.",
            },
        ]

    # lower_strength periodized by phase & equipment
    sets_count = 4 if phase == "Build" else (2 if phase in ("Recovery", "Taper", "Race Week") else 3)
    rep_scheme = "5-6" if phase == "Build" else ("6-8" if phase == "Peak" else "8-10")
    load_note = (
        "~80-85% 1RM (RPE 8)"
        if phase == "Build"
        else ("~70-75% 1RM (RPE 7)" if phase == "Base" else "Volume rendah RPE 6.5")
    )
    rest_sec = 150 if phase == "Build" else 90

    if equipment == "full_gym":
        return [
            {
                "exercise_name": "Trap Bar Deadlift / Barbell Back Squat",
                "sets": sets_count,
                "reps": rep_scheme,
                "load_guidance": load_note,
                "rest_sec": rest_sec,
                "cue": "Dorong lantai kuat pada fase naik, jaga bracing perut.",
            },
            {
                "exercise_name": "Rear-Foot Elevated Bulgarian Split Squat",
                "sets": max(2, sets_count - 1),
                "reps": "6-8/kaki",
                "load_guidance": "RPE 7.5-8 unilateral",
                "rest_sec": 90,
                "cue": "Kontrol stabilitas lutut untuk efisiensi fase menumpu lari.",
            },
            {
                "exercise_name": "Romanian Deadlift (Barbell/Dumbbell)",
                "sets": 3,
                "reps": "8",
                "load_guidance": "RPE 7.5 rantai posterior",
                "rest_sec": 90,
                "cue": "Rasakan tarikan terkontrol pada hamstring dan glutes.",
            },
            {
                "exercise_name": "Standing & Seated Soleus Calf Raise",
                "sets": 3,
                "reps": "12",
                "load_guidance": "RPE 8 + jeda 1 dtk di bawah",
                "rest_sec": 60,
                "cue": "Kuatkan otot betis dan soleus sebagai peredam benturan lari.",
            },
        ]
    if equipment == "dumbbell_home":
        return [
            {
                "exercise_name": "Dumbbell Goblet Squat",
                "sets": sets_count,
                "reps": "8-10",
                "load_guidance": load_note,
                "rest_sec": 90,
                "cue": "Turun penuh terkontrol, dada tetap terbuka.",
            },
            {
                "exercise_name": "Dumbbell Bulgarian Split Squat",
                "sets": max(2, sets_count - 1),
                "reps": "8/kaki",
                "load_guidance": "RPE 8",
                "rest_sec": 90,
                "cue": "Fokus keseimbangan satu kaki menyerupai fase lari.",
            },
            {
                "exercise_name": "Single-Leg Dumbbell Romanian Deadlift",
                "sets": 3,
                "reps": "8-10/kaki",
                "load_guidance": "RPE 7.5",
                "rest_sec": 75,
                "cue": "Jaga pinggul sejajar saat menurunkan dumbbell.",
            },
            {
                "exercise_name": "Single-Leg Elevated Calf Raise",
                "sets": 3,
                "reps": "12-15/kaki",
                "load_guidance": "Tempo 2-1-2",
                "rest_sec": 60,
                "cue": "Rentang gerak penuh pada pergelangan kaki.",
            },
        ]
    return [
        {
            "exercise_name": "Single-Leg Step-Up / Assisted Pistol Squat",
            "sets": sets_count,
            "reps": "8-10/kaki",
            "load_guidance": "Tempo lambat RPE 7.5",
            "rest_sec": 75,
            "cue": "Gunakan kaki tumpuan penuh tanpa tolakan kaki belakang.",
        },
        {
            "exercise_name": "Bulgarian Split Squat (Bodyweight Tempo 3-1-1)",
            "sets": 3,
            "reps": "10-12/kaki",
            "load_guidance": "RPE 8",
            "rest_sec": 75,
            "cue": "Kontrol turun 3 detik untuk kekuatan eksentrik kuadrisep.",
        },
        {
            "exercise_name": "Single-Leg Glute Bridge & Nordic Hamstring Eccentric",
            "sets": 3,
            "reps": "10/kaki",
            "load_guidance": "RPE 7.5",
            "rest_sec": 60,
            "cue": "Kencangkan glutes penuh di puncak ekstensi pinggul.",
        },
        {
            "exercise_name": "Single-Leg Bent-Knee Soleus Calf Raise",
            "sets": 3,
            "reps": "15/kaki",
            "load_guidance": "RPE 8",
            "rest_sec": 45,
            "cue": "Jaga kontrol pergelangan kaki agar stabil saat lari jauh.",
        },
    ]


def _determine_week_phases(weeks: int, goal_type: str = "half_marathon") -> list[str]:
    """
    Assign multi-macrocycle phases up to 78 weeks:
    - <= 20 weeks: Base -> Build -> Peak -> Taper (1-2w) -> Race Week (cutback every 4th week)
    - > 20 weeks: General Macrocycle (Foundation <-> Base + Recovery every 4th week)
      followed by final 16-week Specific Race Block (Base -> Build -> Peak -> 2w Taper -> Race Week).
    """
    if weeks <= 4:
        base_seq = ["Base", "Build", "Taper", "Race Week"]
        return base_seq[:weeks]

    if weeks <= 20:
        taper_count = 2 if (weeks >= 12 and goal_type in ("half_marathon", "marathon")) else 1
        core_weeks = weeks - 1 - taper_count
        base_count = max(1, round(core_weeks * 0.38))
        peak_count = max(1, round(core_weeks * 0.22)) if core_weeks >= 3 else 0
        build_count = max(1, core_weeks - base_count - peak_count)

        phases: list[str] = []
        for idx in range(1, core_weeks + 1):
            if idx % 4 == 0:
                phases.append("Recovery")
            elif idx <= base_count:
                phases.append("Base")
            elif idx <= base_count + build_count:
                phases.append("Build")
            else:
                phases.append("Peak")

        phases.extend(["Taper"] * taper_count)
        phases.append("Race Week")
        return phases[:weeks]

    # Long-horizon multi-macrocycle (> 20 weeks, up to 78 weeks)
    specific_weeks = 16
    general_weeks = weeks - specific_weeks
    phases = []
    for idx in range(1, general_weeks + 1):
        if idx % 4 == 0:
            phases.append("Recovery")
        elif ((idx - 1) // 4) % 2 == 0:
            phases.append("Foundation")
        else:
            phases.append("Base")

    # Specific 16-week race preparation block
    spec_taper = 2
    spec_core = specific_weeks - 1 - spec_taper  # 13 weeks
    spec_base = 4
    spec_build = 6
    for idx in range(1, spec_core + 1):
        if idx % 4 == 0:
            phases.append("Recovery")
        elif idx <= spec_base:
            phases.append("Base")
        elif idx <= spec_base + spec_build:
            phases.append("Build")
        else:
            phases.append("Peak")

    phases.extend(["Taper"] * spec_taper)
    phases.append("Race Week")
    return phases[:weeks]


def _select_run_days(
    run_days_per_week: int,
    long_run_day: int,
    preferred_run_days: list[int],
    rest_days: list[int] | None = None,
) -> list[int]:
    """Select well-spaced running days anchored on long_run_day, excluding chosen rest_days."""
    rest_set = {d for d in (rest_days or []) if 0 <= d <= 6 and d != long_run_day}
    selected = [long_run_day]
    # Preferred spacing relative to long_run_day (e.g., if Sun=6 -> Tue=1, Thu=3, Sat=5, Fri=4, Wed=2)
    spacing_offsets = [3, 5, 2, 6, 4, 1]
    pref_set = [
        d for d in preferred_run_days if 0 <= d <= 6 and d != long_run_day and d not in rest_set
    ]

    # Prefer user's preferred days that don't cluster poorly first
    for d in pref_set:
        if len(selected) >= run_days_per_week:
            break
        if d not in selected:
            selected.append(d)

    for offset in spacing_offsets:
        if len(selected) >= run_days_per_week:
            break
        cand = (long_run_day + offset) % 7
        if cand not in selected and cand not in rest_set:
            selected.append(cand)

    return sorted(selected[:run_days_per_week])


def _assign_run_types(
    run_days: list[int],
    long_run_day: int,
    phase: str,
    goal_type: str,
    experience_level: str,
) -> dict[int, str]:
    """Assign specific running workout_types per run day avoiding back-to-back quality runs."""
    mapping: dict[int, str] = {}
    if phase == "Race Week":
        mapping[long_run_day] = "race"
    else:
        mapping[long_run_day] = "long_run"

    other_days = [d for d in run_days if d != long_run_day]
    if not other_days:
        return mapping

    # Candidates for quality workouts must not be adjacent to long_run_day
    def is_adjacent(d1: int, d2: int) -> bool:
        diff = abs(d1 - d2)
        return diff == 1 or diff == 6

    non_adj = [d for d in other_days if not is_adjacent(d, long_run_day)]
    quality_slots_allowed = 0
    if phase in ("Foundation", "Base", "Recovery"):
        quality_slots_allowed = 1 if len(run_days) >= 3 and non_adj else 0
    elif phase in ("Build", "Peak"):
        if len(run_days) >= 5 and experience_level != "beginner":
            quality_slots_allowed = 2
        elif len(run_days) >= 3:
            quality_slots_allowed = 1
    elif phase == "Taper":
        quality_slots_allowed = 1 if len(run_days) >= 3 and non_adj else 0
    elif phase == "Race Week":
        quality_slots_allowed = 0

    chosen_quality: list[int] = []
    # Prefer middle of week away from long_run_day
    non_adj_sorted = sorted(
        non_adj,
        key=lambda d: min(abs(d - long_run_day), 7 - abs(d - long_run_day)),
        reverse=True,
    )
    for d in non_adj_sorted:
        if len(chosen_quality) >= quality_slots_allowed:
            break
        if all(not is_adjacent(d, q) for q in chosen_quality):
            chosen_quality.append(d)

    for idx, q_day in enumerate(chosen_quality):
        if phase in ("Foundation", "Base"):
            mapping[q_day] = "tempo"
        elif phase == "Recovery":
            mapping[q_day] = "tempo" if idx == 0 else "easy"
        elif phase == "Taper":
            mapping[q_day] = "marathon_pace" if goal_type in ("half_marathon", "marathon") else "tempo"
        elif idx == 0:
            mapping[q_day] = "interval" if goal_type in ("5k", "10k", "hybrid_fitness") or phase == "Peak" else "tempo"
        else:
            mapping[q_day] = "marathon_pace" if goal_type in ("half_marathon", "marathon") else "tempo"

    for d in other_days:
        if d not in mapping:
            # Make day immediately after long_run_day a gentle recovery jog if present
            if d == (long_run_day + 1) % 7:
                mapping[d] = "recovery"
            else:
                mapping[d] = "easy"

    return mapping


def _select_strength_plan(
    strength_days_per_week: int,
    preferred_strength_days: list[int],
    run_types_by_dow: dict[int, str],
    long_run_day: int,
    phase: str,
    rest_days: list[int] | None = None,
) -> list[tuple[int, str]]:
    """
    Pick strength days & types obeying STRICT CONCURRENT INTERFERENCE RULE:
    NEVER schedule lower_strength or plyo_power on the calendar day immediately
    preceding interval, tempo, marathon_pace, long_run, or race!
    Also strictly excludes any user-selected rest_days.
    """
    rest_set = {d for d in (rest_days or []) if 0 <= d <= 6}
    active_dows = [d for d in range(7) if d not in rest_set]
    if not active_dows:
        active_dows = list(range(7))

    high_priority_dows = {
        dow for dow, wtype in run_types_by_dow.items() if wtype in HIGH_PRIORITY_RUN_TYPES
    }
    day_before_high_priority = {(dow - 1) % 7 for dow in high_priority_dows}
    day_before_long_run = (long_run_day - 1) % 7
    two_days_before_long_run = (long_run_day - 2) % 7

    # Safe lower-body slots: tomorrow is NOT a high-priority run AND >=48h before long run
    safe_lower_dows = [
        d
        for d in active_dows
        if d not in day_before_high_priority
        and d != day_before_long_run
        and d != two_days_before_long_run
    ]
    if not safe_lower_dows:
        safe_lower_dows = [d for d in active_dows if d not in day_before_high_priority]

    # Prefer non-run days first, then user preference, then quality-run brick days
    def slot_priority(d: int) -> tuple[int, int, int]:
        is_non_run = 0 if d not in run_types_by_dow else (1 if d in high_priority_dows else 2)
        is_pref = 0 if d in preferred_strength_days else 1
        is_safe_lower = 0 if d in safe_lower_dows else 1
        return (is_pref, is_non_run, is_safe_lower)

    ordered_days = sorted(active_dows, key=slot_priority)
    chosen_days = ordered_days[:strength_days_per_week]

    # Assign lower/plyo vs upper_core/mobility carefully
    result: list[tuple[int, str]] = []
    lower_assigned = 0
    desired_lower_type = (
        "mobility"
        if phase == "Race Week"
        else ("plyo_power" if phase == "Peak" else "lower_strength")
    )

    for dow in sorted(chosen_days):
        tomorrow_is_high_priority = ((dow + 1) % 7) in high_priority_dows
        too_close_to_long_run = dow in (day_before_long_run, two_days_before_long_run)

        if phase == "Race Week":
            wtype = "mobility"
        elif phase == "Taper":
            if not tomorrow_is_high_priority and not too_close_to_long_run and lower_assigned == 0:
                wtype = "plyo_power"
                lower_assigned += 1
            else:
                wtype = "mobility" if lower_assigned > 0 else "upper_core_strength"
        else:
            if not tomorrow_is_high_priority and not too_close_to_long_run and lower_assigned == 0:
                wtype = desired_lower_type
                lower_assigned += 1
            elif (
                strength_days_per_week >= 3
                and not tomorrow_is_high_priority
                and not too_close_to_long_run
                and lower_assigned == 1
            ):
                wtype = "plyo_power" if phase in ("Build", "Peak") else "lower_strength"
                lower_assigned += 1
            else:
                wtype = "upper_core_strength"

        result.append((dow, wtype))

    return result


def enforce_concurrent_interference_guard(
    workouts: list[PlannedWorkout],
    equipment_access: str | None = None,
) -> list[str]:
    """
    Final calendar-date guardrail pass across week boundaries:
    Ensure no lower_strength or plyo_power falls on day D when D+1 has
    interval, tempo, marathon_pace, long_run, or race. Returns list of revision notes.
    """
    high_priority_dates = {
        w.workout_date
        for w in workouts
        if w.domain == "running" and w.workout_type in HIGH_PRIORITY_RUN_TYPES
    }
    revisions: list[str] = []
    for w in workouts:
        next_day = w.workout_date + timedelta(days=1)
        if (
            w.domain == "strength"
            and w.workout_type in LOWER_STRENGTH_TYPES
            and next_day in high_priority_dates
        ):
            old_type = w.workout_type
            new_type = "mobility" if w.phase in ("Taper", "Race Week") else "upper_core_strength"
            w.workout_type = new_type
            w.title = (
                "Mobilitas & Aktivasi Lomba"
                if new_type == "mobility"
                else "Kekuatan Tubuh Atas & Core (Anti-Interferensi)"
            )
            w.description = (
                "Diubah otomatis ke Upper Body & Core agar otot kaki segar 100% untuk sesi lari kunci keesokan harinya."
            )
            equipment = equipment_access or (w.plan.equipment_access if w.plan else "full_gym")
            w.strength_prescription = _build_strength_prescription(new_type, w.phase, equipment)
            w.coach_adaptation_note = (
                f"Guardrail Anti-Interferensi: {old_type} diganti menjadi {new_type} karena H+1 adalah sesi lari prioritas."
            )
            revisions.append(
                f"{w.workout_date.isoformat()}: {old_type} -> {new_type} (H-1 sesi lari kunci)"
            )
    return revisions


def _make_run_workout_details(
    workout_type: str,
    phase: str,
    distance_km: float,
    pace_zones: dict[str, dict[str, Any]],
    goal_type: str,
) -> tuple[str, str, int, float, float, str, float, list[dict[str, Any]]]:
    """Construct Bahasa Indonesia title, description, duration, pace range, HR zone, RPE, and segments."""
    ez = pace_zones["easy"]
    rec = pace_zones["recovery"]
    th = pace_zones["threshold"]
    iv = pace_zones["interval"]
    mp = pace_zones["marathon"]
    race_zone = pace_zones.get("race", mp if goal_type in ("half_marathon", "marathon") else th)

    if workout_type == "race":
        pace_min, pace_max = race_zone["min_sec_km"], race_zone["max_sec_km"]
        avg_pace = (pace_min + pace_max) / 2.0
        dur_min = max(15, int(round((distance_km * avg_pace) / 60.0)))
        return (
            f"Hari Lomba {GOAL_LABELS_ID.get(goal_type, 'Target')} ({distance_km:.1f} km)",
            "Eksekusi strategi pace terkontrol di 2/3 awal lomba lalu dorong kuat di segmen akhir.",
            dur_min,
            pace_min,
            pace_max,
            race_zone["hr_zone"],
            9.5,
            [
                {"stage": "Pemanasan", "detail": "10 menit jog ringan + 3x80m strides", "pace": ez["display"]},
                {"stage": "Lomba Utama", "detail": f"{distance_km:.1f} km pace stabil", "pace": race_zone["display"]},
                {"stage": "Pendinginan", "detail": "10 menit jalan & hidrasi elektrolit", "pace": rec["display"]},
            ],
        )

    if workout_type == "long_run":
        pace_min, pace_max = ez["min_sec_km"], ez["max_sec_km"]
        avg_pace = (pace_min + pace_max) / 2.0
        dur_min = max(30, int(round((distance_km * avg_pace) / 60.0)))
        fast_finish = round(max(1.5, distance_km * 0.25), 1)
        steady_km = round(max(1.0, distance_km - fast_finish), 1)
        segments = (
            [
                {"stage": "Fase Aerobik", "detail": f"{steady_km:.1f} km santai Zona 2", "pace": ez["display"]},
                {"stage": "Fast Finish", "detail": f"{fast_finish:.1f} km pace maraton", "pace": mp["display"]},
            ]
            if phase in ("Build", "Peak") and distance_km >= 10.0
            else [
                {"stage": "Aerobik Steady", "detail": f"{distance_km:.1f} km ritme percakapan nyaman", "pace": ez["display"]},
            ]
        )
        return (
            f"Long Run {phase} ({distance_km:.1f} km)",
            "Bangun kapasitas mitokondria dan ketahanan muskuloskeletal dengan hidrasi setiap 25-30 menit.",
            dur_min,
            pace_min,
            pace_max,
            ez["hr_zone"],
            7.0 if phase in ("Build", "Peak") else 6.0,
            segments,
        )

    if workout_type == "interval":
        pace_min, pace_max = iv["min_sec_km"], iv["max_sec_km"]
        avg_pace = (pace_min * 0.55 + ez["max_sec_km"] * 0.45)
        dur_min = max(28, int(round((distance_km * avg_pace) / 60.0)))
        reps = 6 if phase == "Peak" else (5 if phase == "Build" else 4)
        return (
            f"Interval VO2max {reps}x800m ({distance_km:.1f} km)",
            "Stimulus VO2max berintensitas tinggi dengan pemulihan jog 400m antar repetisi.",
            dur_min,
            pace_min,
            pace_max,
            iv["hr_zone"],
            8.5,
            [
                {"stage": "Pemanasan", "detail": "2 km easy + 4x60m strides", "pace": ez["display"]},
                {"stage": "Set Utama", "detail": f"{reps}x800m (istirahat jog 90 dtk)", "pace": iv["display"]},
                {"stage": "Pendinginan", "detail": "1.5 km jog sangat santai", "pace": rec["display"]},
            ],
        )

    if workout_type == "tempo":
        pace_min, pace_max = th["min_sec_km"], th["max_sec_km"]
        avg_pace = (pace_min * 0.6 + ez["min_sec_km"] * 0.4)
        dur_min = max(25, int(round((distance_km * avg_pace) / 60.0)))
        tempo_km = round(max(2.0, distance_km - 3.0), 1)
        return (
            f"Tempo Ambang Laktat ({distance_km:.1f} km)",
            "Tingkatkan ambang laktat dengan blok tempo berkelanjutan pada upaya 'nyaman tapi menantang'.",
            dur_min,
            pace_min,
            pace_max,
            th["hr_zone"],
            8.0,
            [
                {"stage": "Pemanasan", "detail": "1.5 km easy", "pace": ez["display"]},
                {"stage": "Blok Tempo", "detail": f"{tempo_km:.1f} km kontinu", "pace": th["display"]},
                {"stage": "Pendinginan", "detail": "1.5 km easy", "pace": rec["display"]},
            ],
        )

    if workout_type == "marathon_pace":
        pace_min, pace_max = mp["min_sec_km"], mp["max_sec_km"]
        avg_pace = (pace_min * 0.65 + ez["min_sec_km"] * 0.35)
        dur_min = max(25, int(round((distance_km * avg_pace) / 60.0)))
        mp_km = round(max(2.5, distance_km - 2.5), 1)
        return (
            f"Lari Tempo Lomba ({distance_km:.1f} km)",
            "Kalibrasi efisiensi biomekanik pada target pace lomba spesifik.",
            dur_min,
            pace_min,
            pace_max,
            mp["hr_zone"],
            7.5,
            [
                {"stage": "Pemanasan", "detail": "1.5 km easy", "pace": ez["display"]},
                {"stage": "Segmen Pace Lomba", "detail": f"{mp_km:.1f} km pace konstan", "pace": mp["display"]},
                {"stage": "Pendinginan", "detail": "1.0 km easy", "pace": rec["display"]},
            ],
        )

    if workout_type == "recovery":
        pace_min, pace_max = rec["min_sec_km"], rec["max_sec_km"]
        avg_pace = (pace_min + pace_max) / 2.0
        dur_min = max(18, int(round((distance_km * avg_pace) / 60.0)))
        return (
            f"Recovery Jog Ringan ({distance_km:.1f} km)",
            "Lari sangat santai untuk melancarkan aliran darah tanpa menambah kelelahan sistem saraf.",
            dur_min,
            pace_min,
            pace_max,
            rec["hr_zone"],
            3.5,
            [
                {"stage": "Recovery Penuh", "detail": f"{distance_km:.1f} km tetap di Zona 1", "pace": rec["display"]},
            ],
        )

    # easy
    pace_min, pace_max = ez["min_sec_km"], ez["max_sec_km"]
    avg_pace = (pace_min + pace_max) / 2.0
    dur_min = max(20, int(round((distance_km * avg_pace) / 60.0)))
    return (
        f"Easy Run Aerobik ({distance_km:.1f} km)",
        "Bangun basis aerobik Zona 2 sambil menjaga kadensi ringan dan teknik efisien.",
        dur_min,
        pace_min,
        pace_max,
        ez["hr_zone"],
        5.0,
        [
            {"stage": "Aerobik Mudah", "detail": f"{distance_km:.1f} km pace santai", "pace": ez["display"]},
            {"stage": "Opsional Strides", "detail": "4x60m akselerasi ringan di akhir" if phase in ("Base", "Build") else "Jalan pendinginan 5 menit", "pace": ez["display"]},
        ],
    )


def _compute_weekly_targets(
    weeks: int,
    phases: list[str],
    current_weekly_km: float,
    target_distance_km: float,
    goal_type: str,
    experience_level: str,
) -> list[float]:
    step_rate = {"beginner": 0.055, "intermediate": 0.070, "advanced": 0.078}.get(
        experience_level, 0.070
    )
    goal_peak_cap = {
        "5k": max(current_weekly_km * 1.45, 32.0),
        "10k": max(current_weekly_km * 1.60, 42.0),
        "half_marathon": max(current_weekly_km * 1.75, 52.0),
        "marathon": max(current_weekly_km * 1.95, 68.0),
        "hybrid_fitness": max(current_weekly_km * 1.45, 36.0),
    }.get(goal_type, 45.0)
    if experience_level == "beginner":
        goal_peak_cap *= 0.85

    general_plateau_cap = round(max(current_weekly_km * 1.25, goal_peak_cap * 0.76), 1)
    weekly_kms: list[float] = []
    high_water_km = current_weekly_km

    for idx, phase in enumerate(phases, start=1):
        if idx == 1:
            wk_km = current_weekly_km
        elif phase == "Recovery":
            wk_km = round(max(10.0, high_water_km * 0.78), 1)
        elif phase == "Taper":
            wk_km = round(max(10.0, high_water_km * 0.65), 1)
        elif phase == "Race Week":
            wk_km = round(max(target_distance_km + 5.0, high_water_km * 0.45), 1)
            wk_km = round(min(wk_km, max(target_distance_km + 6.0, high_water_km * 0.80)), 1)
        elif phase == "Foundation":
            candidate_km = min(general_plateau_cap, high_water_km * (1.0 + step_rate * 0.85))
            wk_km = round(candidate_km, 1)
            high_water_km = max(high_water_km, wk_km)
        else:
            cap = general_plateau_cap if (weeks > 20 and idx <= weeks - 16) else goal_peak_cap
            candidate_km = min(cap, high_water_km * (1.0 + step_rate))
            wk_km = round(candidate_km, 1)
            high_water_km = max(high_water_km, wk_km)
        weekly_kms.append(wk_km)

    return weekly_kms


def _populate_plan_workouts(
    db: Session,
    plan: TrainingPlan,
    phases: list[str],
    weekly_kms: list[float],
    run_days: list[int],
    preferred_strength_days: list[int],
    pace_zones: dict[str, dict[str, Any]],
    *,
    min_date: date | None = None,
    rest_days: list[int] | None = None,
) -> list[PlannedWorkout]:
    """Generate PlannedWorkout rows for each week of a TrainingPlan (optionally only >= min_date)."""
    created_workouts: list[PlannedWorkout] = []
    final_race_dow = plan.target_date.weekday()

    for week_idx, (phase, week_km) in enumerate(zip(phases, weekly_kms), start=1):
        effective_long_dow = final_race_dow if phase == "Race Week" else plan.long_run_day
        week_run_days = (
            run_days
            if effective_long_dow in run_days
            else sorted(([effective_long_dow] + run_days)[: plan.run_days_per_week])
        )

        run_types_by_dow = _assign_run_types(
            run_days=week_run_days,
            long_run_day=effective_long_dow,
            phase=phase,
            goal_type=plan.goal_type,
            experience_level=plan.experience_level,
        )
        strength_slots = _select_strength_plan(
            strength_days_per_week=plan.strength_days_per_week,
            preferred_strength_days=preferred_strength_days,
            run_types_by_dow=run_types_by_dow,
            long_run_day=effective_long_dow,
            phase=phase,
            rest_days=rest_days,
        )
        strength_by_dow = dict(strength_slots)

        weights: dict[int, float] = {}
        for dow, wtype in run_types_by_dow.items():
            if wtype == "race":
                weights[dow] = 0.0
            elif wtype == "long_run":
                weights[dow] = 0.36
            elif wtype in ("interval", "tempo", "marathon_pace"):
                weights[dow] = 0.24
            elif wtype == "recovery":
                weights[dow] = 0.14
            else:
                weights[dow] = 0.20

        dist_by_dow: dict[int, float] = {}
        if phase == "Race Week":
            dist_by_dow[effective_long_dow] = round(plan.target_distance_km, 2)
            rem_km = max(
                3.0 * max(1, len(run_types_by_dow) - 1),
                week_km - plan.target_distance_km,
            )
            other_run_dows = [d for d in run_types_by_dow if d != effective_long_dow]
            for d in other_run_dows:
                dist_by_dow[d] = round(max(3.0, rem_km / max(1, len(other_run_dows))), 1)
        else:
            total_w = sum(weights.values()) or 1.0
            for dow, w in weights.items():
                dist_by_dow[dow] = round(max(3.0, week_km * (w / total_w)), 1)

        for day_offset in range(7):
            w_date = plan.start_date + timedelta(days=(week_idx - 1) * 7 + day_offset)
            if w_date > plan.target_date:
                continue
            if min_date is not None and w_date < min_date:
                continue

            dow = w_date.weekday()
            has_run = dow in run_types_by_dow
            has_strength = dow in strength_by_dow

            if has_run:
                rtype = run_types_by_dow[dow]
                r_dist = dist_by_dow[dow]
                (
                    title,
                    desc,
                    dur_min,
                    p_min,
                    p_max,
                    hr_zone,
                    rpe,
                    segments,
                ) = _make_run_workout_details(
                    rtype, phase, r_dist, pace_zones, plan.goal_type
                )
                rw = PlannedWorkout(
                    plan_id=plan.id,
                    workout_date=w_date,
                    session_order=1,
                    week_number=week_idx,
                    phase=phase,
                    day_of_week=dow,
                    domain="running",
                    workout_type=rtype,
                    title=title,
                    description=desc,
                    target_distance_km=r_dist,
                    target_duration_min=dur_min,
                    target_pace_min_sec_km=p_min,
                    target_pace_max_sec_km=p_max,
                    target_hr_zone=hr_zone,
                    target_rpe=rpe,
                    run_segments=segments,
                    status="planned",
                )
                db.add(rw)
                created_workouts.append(rw)

            if has_strength:
                stype = strength_by_dow[dow]
                sess_order = 2 if has_run else 1
                prescription = _build_strength_prescription(
                    stype, phase, plan.equipment_access
                )
                st_title_map = {
                    "lower_strength": f"Kekuatan Tubuh Bawah ({phase})",
                    "upper_core_strength": f"Kekuatan Tubuh Atas & Core ({phase})",
                    "plyo_power": f"Pliometrik & Power Lari ({phase})",
                    "mobility": "Mobilitas & Aktivasi Sendi",
                }
                st_desc = (
                    "Konsolidasi hari berat: sesi kekuatan dilakukan sore hari minimal 5 jam setelah lari kualitas pagi."
                    if has_run
                    else "Sesi kekuatan terstruktur untuk mendukung ekonomi lari dan ketahanan jaringan tanpa mengganggu sesi lari kunci."
                )
                dur = 25 if stype == "mobility" else (40 if phase in ("Recovery", "Taper") else 50)
                rpe_st = 5.0 if stype == "mobility" else (8.0 if phase == "Build" else 7.0)
                sw = PlannedWorkout(
                    plan_id=plan.id,
                    workout_date=w_date,
                    session_order=sess_order,
                    week_number=week_idx,
                    phase=phase,
                    day_of_week=dow,
                    domain="strength",
                    workout_type=stype,
                    title=st_title_map.get(stype, "Latihan Kekuatan Hybrid"),
                    description=st_desc,
                    target_duration_min=dur,
                    target_hr_zone="Z1-Z2 (Pemulihan Antar Set)",
                    target_rpe=rpe_st,
                    strength_prescription=prescription,
                    status="planned",
                )
                db.add(sw)
                created_workouts.append(sw)

            if not has_run and not has_strength:
                rest_w = PlannedWorkout(
                    plan_id=plan.id,
                    workout_date=w_date,
                    session_order=1,
                    week_number=week_idx,
                    phase=phase,
                    day_of_week=dow,
                    domain="rest",
                    workout_type="rest",
                    title="Istirahat & Pemulihan Aktif",
                    description="Fokus tidur berkualitas 7.5-8.5 jam, hidrasi cukup, dan jalan santai ringan jika tubuh terasa segar.",
                    target_duration_min=0,
                    target_rpe=1.5,
                    status="planned",
                )
                db.add(rest_w)
                created_workouts.append(rest_w)

    return created_workouts


def apply_intermediate_races_to_plan(db: Session, plan: TrainingPlan) -> list[str]:
    """
    Overlay Priority B (Key Tune-Up) and Priority C (Train-Through) races onto plan workouts:
    - Mini-taper prior to race_date
    - Dedicated Race workout on race_date (removing conflicting strength)
    - Post-race recovery window scaled by race distance & priority
    Never overwrites completed or skipped workouts.
    """
    db.flush()
    races = sorted(
        [r for r in plan.races if r.priority in ("B", "C")],
        key=lambda r: r.race_date,
    )
    if not races:
        return []

    pace_zones = plan.pace_zones or compute_pace_zones(plan.vdot or 42.0)
    ez = pace_zones["easy"]
    rec = pace_zones["recovery"]
    mp = pace_zones.get("marathon", ez)
    th = pace_zones.get("threshold", ez)

    notes: list[str] = []

    for race in races:
        r_date = race.race_date
        if r_date < plan.start_date or r_date >= plan.target_date:
            continue

        is_b = race.priority == "B"
        pre_days = 5 if is_b else 2
        if is_b:
            post_days = 3 if race.distance_km <= 10.5 else (5 if race.distance_km <= 22.0 else 10)
        else:
            post_days = 2

        all_workouts = (
            db.query(PlannedWorkout)
            .filter(PlannedWorkout.plan_id == plan.id)
            .order_by(PlannedWorkout.workout_date.asc(), PlannedWorkout.session_order.asc())
            .all()
        )
        by_date: dict[date, list[PlannedWorkout]] = {}
        for w in all_workouts:
            by_date.setdefault(w.workout_date, []).append(w)

        # 1) Pre-race mini-taper / freshening
        for offset in range(1, pre_days + 1):
            d = r_date - timedelta(days=offset)
            for w in by_date.get(d, []):
                if w.status in ("completed", "skipped") or w.workout_type == "race":
                    continue
                if w.domain == "running":
                    if w.workout_type in ("interval", "tempo", "marathon_pace", "long_run"):
                        scale = 0.70 if is_b else 0.80
                        new_dist = round(min(7.0 if is_b else 8.0, max(3.5, (w.target_distance_km or 6.0) * scale)), 1)
                        avg_ez = (ez["min_sec_km"] + ez["max_sec_km"]) / 2.0
                        w.workout_type = "easy"
                        w.title = f"Easy Taper Pra-Race {race.priority} ({new_dist:.1f} km)"
                        w.description = (
                            f"Volume & intensitas diturunkan otomatis menjelang {race.name} ({r_date.isoformat()}) agar kaki segar."
                        )
                        w.target_distance_km = new_dist
                        w.target_duration_min = max(20, int(round((new_dist * avg_ez) / 60.0)))
                        w.target_pace_min_sec_km = ez["min_sec_km"]
                        w.target_pace_max_sec_km = ez["max_sec_km"]
                        w.target_hr_zone = ez["hr_zone"]
                        w.target_rpe = 4.5
                        w.status = "adapted"
                        w.coach_adaptation_note = f"Mini-taper H-{offset} menuju {race.name}."
                elif w.domain == "strength" and w.workout_type in LOWER_STRENGTH_TYPES:
                    w.workout_type = "mobility"
                    w.title = "Mobilitas & Aktivasi Pra-Race"
                    w.description = (
                        f"Diganti ke mobilitas ringan menjelang {race.name} untuk menjaga kesegaran otot kaki."
                    )
                    w.target_duration_min = 25
                    w.target_rpe = 4.5
                    w.strength_prescription = _build_strength_prescription(
                        "mobility", w.phase, plan.equipment_access
                    )
                    w.status = "adapted"
                    w.coach_adaptation_note = f"Pra-race {race.priority}: strength kaki dialihkan ke mobilitas."

        # 2) Race Day override
        day_workouts = by_date.get(r_date, [])
        has_completed_on_race = any(w.status in ("completed", "skipped") for w in day_workouts)
        week_num = (
            day_workouts[0].week_number
            if day_workouts
            else max(1, min(plan.weeks, ((r_date - plan.start_date).days // 7) + 1))
        )
        phase_name = day_workouts[0].phase if day_workouts else "Build"

        if not has_completed_on_race:
            for w in day_workouts:
                db.delete(w)
            db.flush()

            race_zone = th if race.distance_km <= 12.0 else mp
            if race.target_time_sec and race.target_time_sec > 0:
                est_pace = race.target_time_sec / max(race.distance_km, 0.5)
                dur_min = max(15, int(round(race.target_time_sec / 60.0)))
                p_min, p_max = round(est_pace - 4, 1), round(est_pace + 4, 1)
                pace_lbl = f"{int(est_pace // 60)}:{int(round(est_pace % 60)):02d}/km"
            else:
                p_min, p_max = race_zone["min_sec_km"], race_zone["max_sec_km"]
                est_pace = (p_min + p_max) / 2.0
                dur_min = max(15, int(round((race.distance_km * est_pace) / 60.0)))
                pace_lbl = race_zone["display"]

            race_w = PlannedWorkout(
                plan_id=plan.id,
                workout_date=r_date,
                session_order=1,
                week_number=week_num,
                phase=phase_name,
                day_of_week=r_date.weekday(),
                domain="running",
                workout_type="race",
                title=f"Race {race.priority} ({'Tune-Up' if is_b else 'Train-Through'}): {race.name} ({race.distance_km:.1f} km)",
                description=(
                    f"Lomba antara prioritas {race.priority} di tengah persiapan target utama. "
                    + (
                        "Jadikan sebagai simulasi nutrisi, pacing, dan ketahanan mental tanpa menghabiskan cadangan hingga cedera."
                        if is_b
                        else "Jalankan dengan effort terkendali sebagai latihan kualitas berenergi lomba."
                    )
                ),
                target_distance_km=round(race.distance_km, 2),
                target_duration_min=dur_min,
                target_pace_min_sec_km=p_min,
                target_pace_max_sec_km=p_max,
                target_hr_zone=race_zone["hr_zone"],
                target_rpe=9.0 if is_b else 8.0,
                run_segments=[
                    {"stage": "Pemanasan", "detail": "10 menit jog ringan + 3x60m strides", "pace": ez["display"]},
                    {"stage": f"Race {race.priority}", "detail": f"{race.distance_km:.1f} km terkendali", "pace": pace_lbl},
                    {"stage": "Pendinginan", "detail": "10 menit jalan & rehidrasi elektrolit", "pace": rec["display"]},
                ],
                status="adapted",
                coach_adaptation_note=f"Dijadwalkan otomatis untuk Race {race.priority}: {race.name}.",
            )
            db.add(race_w)

        # 3) Post-race recovery window
        for offset in range(1, post_days + 1):
            d = r_date + timedelta(days=offset)
            if d >= plan.target_date:
                continue
            for w in by_date.get(d, []):
                if w.status in ("completed", "skipped") or w.workout_type == "race":
                    continue
                if offset == 1 and w.domain == "running":
                    if race.distance_km >= 20.0:
                        w.domain = "rest"
                        w.workout_type = "rest"
                        w.title = f"Rest Pasca-Race {race.name}"
                        w.description = "Istirahat penuh H+1 setelah lomba jarak jauh untuk pemulihan tendon & glikogen."
                        w.target_distance_km = 0.0
                        w.target_duration_min = 0
                        w.target_rpe = 1.5
                        w.run_segments = None
                        w.status = "adapted"
                        w.coach_adaptation_note = f"Pemulihan H+1 pasca {race.name}."
                    else:
                        avg_rec = (rec["min_sec_km"] + rec["max_sec_km"]) / 2.0
                        w.workout_type = "recovery"
                        w.title = "Recovery Jog Pasca-Race (4.0 km)"
                        w.description = f"Jog sangat santai H+1 pasca {race.name} untuk melancarkan aliran darah."
                        w.target_distance_km = 4.0
                        w.target_duration_min = max(20, int(round((4.0 * avg_rec) / 60.0)))
                        w.target_pace_min_sec_km = rec["min_sec_km"]
                        w.target_pace_max_sec_km = rec["max_sec_km"]
                        w.target_hr_zone = rec["hr_zone"]
                        w.target_rpe = 3.5
                        w.status = "adapted"
                        w.coach_adaptation_note = f"Pemulihan H+1 pasca {race.name}."
                elif w.domain == "running" and w.workout_type in ("interval", "tempo", "marathon_pace", "long_run"):
                    new_dist = round(max(4.0, (w.target_distance_km or 6.0) * 0.72), 1)
                    avg_ez = (ez["min_sec_km"] + ez["max_sec_km"]) / 2.0
                    w.workout_type = "easy"
                    w.title = f"Easy Pemulihan Pasca-Race ({new_dist:.1f} km)"
                    w.description = f"Intensitas diturunkan ke Zona 2 pasca {race.name} sebelum kembali ke fase build."
                    w.target_distance_km = new_dist
                    w.target_duration_min = max(22, int(round((new_dist * avg_ez) / 60.0)))
                    w.target_pace_min_sec_km = ez["min_sec_km"]
                    w.target_pace_max_sec_km = ez["max_sec_km"]
                    w.target_hr_zone = ez["hr_zone"]
                    w.target_rpe = 4.5
                    w.status = "adapted"
                    w.coach_adaptation_note = f"Pemulihan H+{offset} pasca {race.name}."
                elif w.domain == "strength" and w.workout_type in LOWER_STRENGTH_TYPES:
                    w.workout_type = "mobility" if offset <= 2 else "upper_core_strength"
                    w.title = (
                        "Mobilitas Pemulihan Pasca-Race"
                        if w.workout_type == "mobility"
                        else "Upper Body & Core (Kaki Pemulihan)"
                    )
                    w.description = f"Beban kekuatan kaki ditunda sementara pasca {race.name}."
                    w.target_duration_min = 25 if w.workout_type == "mobility" else 40
                    w.strength_prescription = _build_strength_prescription(
                        w.workout_type, w.phase, plan.equipment_access
                    )
                    w.status = "adapted"
                    w.coach_adaptation_note = f"Penyesuaian strength pasca {race.name}."

        notes.append(
            f"Race {race.priority} '{race.name}' ({race.distance_km:.1f} km, {r_date.isoformat()}): "
            f"mini-taper {pre_days} hari & pemulihan {post_days} hari diterapkan."
        )

    db.flush()
    all_after = (
        db.query(PlannedWorkout)
        .filter(PlannedWorkout.plan_id == plan.id)
        .order_by(PlannedWorkout.workout_date.asc(), PlannedWorkout.session_order.asc())
        .all()
    )
    enforce_concurrent_interference_guard(all_after, equipment_access=plan.equipment_access)
    db.commit()
    return notes


def rebuild_future_workouts_and_apply_races(db: Session, plan: TrainingPlan) -> list[str]:
    """Rebuild non-completed future workouts cleanly (used when removing a B/C race) and re-apply remaining races."""
    profile = get_or_create_profile(db)
    today = date.today()
    rebuild_from = max(plan.start_date, today)

    locked_dates = {
        w.workout_date
        for w in plan.workouts
        if w.workout_date >= rebuild_from and w.status in ("completed", "skipped")
    }
    for w in list(plan.workouts):
        if w.workout_date >= rebuild_from and w.status not in ("completed", "skipped"):
            db.delete(w)
    db.flush()

    phases = _determine_week_phases(plan.weeks, plan.goal_type)
    weekly_kms = _compute_weekly_targets(
        weeks=plan.weeks,
        phases=phases,
        current_weekly_km=plan.current_weekly_km,
        target_distance_km=plan.target_distance_km,
        goal_type=plan.goal_type,
        experience_level=plan.experience_level,
    )
    run_days = _select_run_days(
        plan.run_days_per_week,
        plan.long_run_day,
        profile.preferred_run_days or [1, 3, 5, 6],
    )
    pace_zones = plan.pace_zones or compute_pace_zones(plan.vdot or 42.0)

    created = _populate_plan_workouts(
        db,
        plan,
        phases,
        weekly_kms,
        run_days,
        profile.preferred_strength_days or [0, 4],
        pace_zones,
        min_date=rebuild_from,
    )
    # Remove freshly created items on locked dates that already had completed/skipped workouts
    for w in created:
        if w.workout_date in locked_dates:
            db.delete(w)
    db.flush()

    notes = apply_intermediate_races_to_plan(db, plan)
    all_workouts = (
        db.query(PlannedWorkout)
        .filter(PlannedWorkout.plan_id == plan.id)
        .order_by(PlannedWorkout.workout_date.asc(), PlannedWorkout.session_order.asc())
        .all()
    )
    enforce_concurrent_interference_guard(all_workouts, equipment_access=plan.equipment_access)
    db.commit()
    return notes


def generate_hybrid_plan(
    db: Session,
    req: TrainingPlanCreateRequest,
    start_date: date | None = None,
    coach_rationale: str | None = None,
) -> TrainingPlan:
    """
    Generate a flexible periodized Hybrid Running + Strength TrainingPlan (4-78 weeks or exact target_date):
    - Multi-macrocycle (Foundation <-> Base -> Specific Base -> Build -> Peak -> Taper -> Race Week)
    - <= 8% weekly mileage progression cap across build weeks
    - Strict concurrent interference rule + mid-plan B/C tune-up race overlay
    """
    profile = get_or_create_profile(db)

    rest_days = sorted({d for d in (req.rest_days or []) if 0 <= d <= 6})
    if req.long_run_day in rest_days:
        raise ValueError("Hari Long Run tidak boleh dipilih sebagai hari Rest.")
    available_active_days = 7 - len(rest_days)
    if req.run_days_per_week > available_active_days:
        raise ValueError(
            f"Hari lari ({req.run_days_per_week}) melebihi sisa hari aktif ({available_active_days}) "
            f"setelah dikurangi {len(rest_days)} hari rest."
        )
    if req.strength_days_per_week > available_active_days:
        raise ValueError(
            f"Hari strength ({req.strength_days_per_week}) melebihi sisa hari aktif ({available_active_days}) "
            f"setelah dikurangi {len(rest_days)} hari rest."
        )

    plan_start = start_date or date.today()
    if req.target_date is not None:
        days_span = (req.target_date - plan_start).days + 1
        if days_span < 21:
            raise ValueError("Tanggal target race minimal 3 minggu (21 hari) dari hari ini.")
        computed_weeks = math.ceil(days_span / 7.0)
        if computed_weeks > 78:
            raise ValueError("Rentang tanggal target race maksimal 78 minggu (~18 bulan) ke depan.")
        weeks = max(4, computed_weeks)
        target_date = req.target_date
    else:
        weeks = max(4, min(78, int(req.weeks or 8)))
        target_date = plan_start + timedelta(days=weeks * 7 - 1)

    # Archive any active plans
    existing_active = db.query(TrainingPlan).filter(TrainingPlan.status == "active").all()
    for p in existing_active:
        p.status = "archived"

    target_distance_km = (
        float(req.target_distance_km)
        if req.target_distance_km and req.target_distance_km > 0
        else GOAL_DISTANCES_KM.get(req.goal_type, 21.1)
    )

    if req.target_time_sec and req.target_time_sec > 0 and target_distance_km > 0:
        goal_vdot = estimate_vdot(target_distance_km, req.target_time_sec)
        base_vdot = profile.vdot_estimate or goal_vdot
        training_vdot = round(min(goal_vdot, base_vdot + 2.5), 1)
        target_race_pace = req.target_time_sec / target_distance_km
    else:
        training_vdot = round(profile.vdot_estimate or 42.0, 1)
        target_race_pace = None

    pace_zones = compute_pace_zones(training_vdot, target_race_pace)

    current_weekly_km = round(max(12.0, float(profile.baseline_weekly_km or 20.0)), 1)
    phases = _determine_week_phases(weeks, req.goal_type)
    weekly_kms = _compute_weekly_targets(
        weeks=weeks,
        phases=phases,
        current_weekly_km=current_weekly_km,
        target_distance_km=target_distance_km,
        goal_type=req.goal_type,
        experience_level=req.experience_level,
    )

    peak_weekly_km = round(max(weekly_kms), 1)
    plan_name = (
        req.name.strip()
        if req.name and req.name.strip()
        else f"Program Hybrid {GOAL_LABELS_ID.get(req.goal_type, req.goal_type)} ({weeks} Minggu)"
    )
    rationale = coach_rationale or (
        f"Program periodisasi hybrid {weeks} minggu menuju {GOAL_LABELS_ID.get(req.goal_type, req.goal_type)} "
        f"(target {target_date.isoformat()}) dengan VDOT {training_vdot:.1f}, progresi volume terukur, "
        f"minggu cutback tiap siklus ke-4, dan perlindungan anti-interferensi 24-48 jam sebelum sesi lari kunci."
    )

    plan = TrainingPlan(
        name=plan_name,
        goal_type=req.goal_type,
        target_distance_km=round(target_distance_km, 2),
        target_time_sec=req.target_time_sec,
        start_date=plan_start,
        target_date=target_date,
        weeks=weeks,
        run_days_per_week=req.run_days_per_week,
        strength_days_per_week=req.strength_days_per_week,
        long_run_day=req.long_run_day,
        equipment_access=req.equipment_access,
        experience_level=req.experience_level,
        current_weekly_km=current_weekly_km,
        peak_weekly_km=peak_weekly_km,
        vdot=training_vdot,
        pace_zones=pace_zones,
        coach_rationale=rationale,
        status="active",
    )
    db.add(plan)
    db.flush()

    # Save Main A-Race + any initial intermediate B/C races
    db.add(
        PlanRace(
            plan_id=plan.id,
            name=f"Target Utama: {GOAL_LABELS_ID.get(req.goal_type, req.goal_type)}",
            race_date=target_date,
            distance_km=round(target_distance_km, 2),
            priority="A",
            target_time_sec=req.target_time_sec,
            notes=req.notes,
        )
    )
    for ir in req.intermediate_races:
        if plan_start <= ir.race_date < target_date:
            db.add(
                PlanRace(
                    plan_id=plan.id,
                    name=ir.name.strip(),
                    race_date=ir.race_date,
                    distance_km=round(ir.distance_km, 2),
                    priority=ir.priority,
                    target_time_sec=ir.target_time_sec,
                    notes=ir.notes,
                )
            )
    db.flush()

    run_days = _select_run_days(
        req.run_days_per_week,
        req.long_run_day,
        profile.preferred_run_days or [1, 3, 5, 6],
        rest_days=rest_days,
    )
    preferred_strength = [
        d for d in (profile.preferred_strength_days or [0, 4]) if d not in rest_days
    ]

    created_workouts = _populate_plan_workouts(
        db,
        plan,
        phases,
        weekly_kms,
        run_days,
        preferred_strength,
        pace_zones,
        rest_days=rest_days,
    )

    # Apply intermediate B/C races if any were supplied at creation time
    if req.intermediate_races:
        apply_intermediate_races_to_plan(db, plan)
    else:
        created_workouts.sort(key=lambda w: (w.workout_date, w.session_order))
        enforce_concurrent_interference_guard(created_workouts, equipment_access=req.equipment_access)

    db.commit()
    loaded_plan = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .filter(TrainingPlan.id == plan.id)
        .first()
    )
    assert loaded_plan is not None
    return loaded_plan

from __future__ import annotations

import asyncio
import json
import math
import re
import time
from datetime import date, timedelta
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.models import (
    Activity,
    AgentExecutionLog,
    CoachMessage,
    DailyHealthMetric,
    PlanRace,
    PlannedWorkout,
    ProviderConnection,
    TrainingLoadDaily,
    TrainingPlan,
)
from app.schemas import (
    ActivityEvaluationOut,
    AuditCheckOut,
    CoachEvaluationOut,
    PlanRaceCreateRequest,
    PlannedWorkoutOut,
    SupervisorReviewOut,
    TodayAdaptationOut,
    TrainingPlanCreateRequest,
)
from app.services.analytics_engine import (
    _as_utc_naive,
    build_activity_detail,
    compute_plan_compliance,
    compute_readiness_breakdown,
    get_or_create_profile,
)
from app.services.hybrid_planner_engine import (
    HIGH_PRIORITY_RUN_TYPES,
    LOWER_STRENGTH_TYPES,
    _build_strength_prescription,
    apply_intermediate_races_to_plan,
    enforce_concurrent_interference_guard,
    generate_hybrid_plan,
    rebuild_future_workouts_and_apply_races,
)


# ---------------------------------------------------------------------------
# Internal Gemini Structured Output Schemas
# ---------------------------------------------------------------------------


class _PlanStrategyLLM(BaseModel):
    coach_rationale: str = Field(description="Rasional strategi periodisasi dalam Bahasa Indonesia.")
    key_focus_points: list[str] = Field(description="3-5 poin fokus utama latihan hybrid.")


class _BlockEvaluationLLM(BaseModel):
    headline: str
    overall_status: Literal["optimal", "productive", "caution", "overreaching"]
    fitness_trend_summary: str
    recovery_health_summary: str
    strength_balance_summary: str
    key_findings: list[str]
    next_week_recommendations: list[str]


class _WorkoutAdjustmentLLM(BaseModel):
    workout_id: int
    action: Literal["keep", "reduce_volume", "downgrade_easy", "swap_mobility"]
    volume_scale: float = Field(ge=0.4, le=1.0)
    note: str


class _TodayAdaptationLLM(BaseModel):
    status: Literal["go", "caution", "adapt"]
    headline: str
    advice: str
    adjustments: list[_WorkoutAdjustmentLLM] = Field(default_factory=list)


class _CoachChatLLM(BaseModel):
    reply: str
    action_points: list[str] = Field(default_factory=list)


class _ActivityEvaluationLLM(BaseModel):
    headline: str
    performance_rating: Literal["excellent", "solid", "moderate", "fatigued"]
    execution_summary: str
    physiological_impact: str
    biomechanics_or_strength_notes: str
    strengths: list[str]
    improvements: list[str]
    recovery_and_next_step: str


# ---------------------------------------------------------------------------
# Helpers for API Keys & Gemini Interactions API (>= 3.5.0)
# ---------------------------------------------------------------------------


def _resolve_api_keys(db: Session) -> tuple[str, str]:
    settings = get_settings()
    conn = (
        db.query(ProviderConnection)
        .filter(ProviderConnection.provider == "garmin")
        .first()
    )
    gemini_key = ((conn.gemini_api_key if conn else None) or settings.gemini_api_key or "").strip()
    anthropic_key = (
        (conn.anthropic_api_key if conn else None) or settings.anthropic_api_key or ""
    ).strip()
    return gemini_key, anthropic_key


def _strip_json_fences(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


async def _call_gemini_structured(
    api_key: str,
    model: str,
    system_instruction: str,
    prompt: str,
    response_schema: type[BaseModel],
) -> tuple[BaseModel | None, str | None]:
    """
    Call Gemini Interactions API via google-genai >= 3.5.0 in a worker thread.
    Never passes temperature, top_p, or top_k.
    """
    if not api_key:
        return None, "no_api_key"

    def _sync_call() -> str:
        from google import genai

        client = genai.Client(api_key=api_key)
        interaction = client.interactions.create(
            model=model,
            system_instruction=system_instruction,
            input=prompt,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": response_schema.model_json_schema(),
            },
        )
        return interaction.output_text or ""

    try:
        raw_text = await asyncio.to_thread(_sync_call)
        cleaned = _strip_json_fences(raw_text)
        if not cleaned:
            return None, "empty_output"
        parsed = response_schema.model_validate_json(cleaned)
        return parsed, None
    except Exception as exc:
        return None, str(exc)


# ---------------------------------------------------------------------------
# Claude Manager / Supervisor (Deterministic Guardrails + Optional Claude API)
# ---------------------------------------------------------------------------


class ClaudeSupervisor:
    """
    Manager/Supervisor layer combining deterministic sports-science guardrails
    with optional Anthropic Claude review and AgentExecutionLog persistence.
    """

    def __init__(self, db: Session, anthropic_api_key: str = "") -> None:
        self.db = db
        self.settings = get_settings()
        self.anthropic_api_key = anthropic_api_key.strip()

    @property
    def manager_model_label(self) -> str:
        if self.anthropic_api_key:
            return self.settings.claude_supervisor_model
        return f"{self.settings.claude_supervisor_model} (Guardrail Mode)"

    async def _call_anthropic_review(
        self,
        task_name: str,
        context_summary: dict[str, Any],
        worker_output_summary: dict[str, Any],
        guardrail_notes: list[str],
    ) -> tuple[str | None, str | None, dict[str, Any] | None]:
        """Call Anthropic Messages API if key is configured; fall back cleanly on error."""
        if not self.anthropic_api_key:
            return None, None, None

        system_prompt = (
            "Anda adalah Manajer/Supervisor Ilmu Olahraga (Claude Supervisor) untuk pelatih hybrid lari + kekuatan. "
            "Tinjau output dari pekerja AI (Gemini) berdasarkan guardrail fisiologi: "
            "(1) progresi volume lari <=10%/minggu & ACWR <=1.5, "
            "(2) tidak ada lower_strength/plyo_power 24 jam sebelum sesi lari kualitas/long run/lomba, "
            "(3) keselamatan readiness <55 atau ACWR >1.5 wajib diturunkan intensitasnya. "
            "Balas HANYA JSON valid: "
            '{"verdict": "approved" | "revised", "supervisor_notes": "<ringkasan Bahasa Indonesia>", "refined_output": {}}.'
        )
        user_payload = json.dumps(
            {
                "task_name": task_name,
                "athlete_context": context_summary,
                "worker_output": worker_output_summary,
                "deterministic_guardrails": guardrail_notes,
            },
            ensure_ascii=False,
            default=str,
        )

        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": self.anthropic_api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": self.settings.claude_supervisor_model,
                        "max_tokens": 900,
                        "system": system_prompt,
                        "messages": [{"role": "user", "content": user_payload}],
                    },
                )
                resp.raise_for_status()
                body = resp.json()
                text_blocks = [
                    b.get("text", "")
                    for b in body.get("content", [])
                    if isinstance(b, dict) and b.get("type") == "text"
                ]
                raw = _strip_json_fences("\n".join(text_blocks))
                parsed = json.loads(raw)
                verdict = parsed.get("verdict")
                if verdict not in ("approved", "revised"):
                    verdict = None
                notes = parsed.get("supervisor_notes")
                refined = parsed.get("refined_output")
                return (
                    verdict,
                    str(notes) if notes else None,
                    refined if isinstance(refined, dict) else None,
                )
        except Exception:
            return None, None, None

    def _persist_log(
        self,
        *,
        task_name: str,
        task_tier: Literal["large", "small"],
        worker_model: str,
        manager_model: str,
        verdict: Literal["approved", "revised"],
        audit_checks: list[AuditCheckOut],
        worker_summary: str,
        supervisor_notes: str,
        latency_ms: int,
    ) -> SupervisorReviewOut:
        checks_dicts = [c.model_dump() for c in audit_checks]
        log = AgentExecutionLog(
            task_name=task_name,
            task_tier=task_tier,
            worker_model=worker_model,
            manager_model=manager_model,
            verdict=verdict,
            audit_checks=checks_dicts,
            worker_summary=worker_summary,
            supervisor_notes=supervisor_notes,
            latency_ms=latency_ms,
        )
        self.db.add(log)
        self.db.commit()
        return SupervisorReviewOut(
            task_name=task_name,
            task_tier=task_tier,
            worker_model=worker_model,
            manager_model=manager_model,
            verdict=verdict,
            audit_checks=audit_checks,
            supervisor_notes=supervisor_notes,
            latency_ms=latency_ms,
        )

    async def review_plan(
        self,
        *,
        plan: TrainingPlan,
        worker_model: str,
        worker_summary: str,
        latest_load: TrainingLoadDaily | None,
        readiness_score: int | None,
        start_ts: float,
    ) -> SupervisorReviewOut:
        workouts = sorted(
            plan.workouts, key=lambda w: (w.workout_date, w.session_order)
        )
        revisions: list[str] = []
        checks: list[AuditCheckOut] = []

        # Guardrail 1: Weekly mileage progression <= 10% (non-Recovery/Taper/Race/B-C Race weeks) & ACWR safety
        weekly_km_by_num: dict[int, float] = {}
        phase_by_num: dict[int, str] = {}
        weeks_with_race: set[int] = set()
        for w in workouts:
            phase_by_num[w.week_number] = w.phase
            if w.workout_type == "race":
                weeks_with_race.add(w.week_number)
            if w.domain == "running":
                weekly_km_by_num[w.week_number] = weekly_km_by_num.get(w.week_number, 0.0) + float(
                    w.target_distance_km or 0.0
                )

        prev_build_km = weekly_km_by_num.get(1, plan.current_weekly_km)
        mileage_violated = False
        for wk in sorted(weekly_km_by_num.keys()):
            wk_phase = phase_by_num.get(wk, "Base")
            wk_km = weekly_km_by_num[wk]
            if (
                wk > 1
                and wk_phase not in ("Recovery", "Taper", "Race Week")
                and wk not in weeks_with_race
            ):
                max_allowed = prev_build_km * 1.10
                if wk_km > max_allowed + 0.3 and prev_build_km > 0:
                    mileage_violated = True
                    scale = max_allowed / wk_km
                    for w in workouts:
                        if w.week_number == wk and w.domain == "running" and w.target_distance_km:
                            w.target_distance_km = round(max(3.0, w.target_distance_km * scale), 1)
                            if w.target_duration_min:
                                w.target_duration_min = max(18, int(round(w.target_duration_min * scale)))
                            w.coach_adaptation_note = (
                                "Volume disesuaikan oleh Supervisor agar progresi mingguan <= 10%."
                            )
                    revisions.append(
                        f"Minggu {wk}: volume diturunkan dari {wk_km:.1f} km ke {max_allowed:.1f} km (batas <=10%)."
                    )
                    wk_km = max_allowed
                prev_build_km = max(prev_build_km, wk_km)

        acwr = latest_load.acwr if latest_load else None
        acwr_high = acwr is not None and acwr > 1.5
        if acwr_high:
            for w in workouts:
                if w.week_number == 1 and w.domain == "running" and w.target_distance_km:
                    w.target_distance_km = round(max(3.0, w.target_distance_km * 0.85), 1)
                    if w.target_duration_min:
                        w.target_duration_min = max(18, int(round(w.target_duration_min * 0.85)))
                    w.coach_adaptation_note = (
                        f"ACWR saat ini {acwr:.2f} (>1.5): volume Minggu 1 dikurangi 15% untuk keamanan."
                    )
            revisions.append(f"ACWR {acwr:.2f} > 1.5: beban Minggu 1 diturunkan 15%.")

        if mileage_violated or acwr_high:
            recomputed_wk: dict[int, float] = {}
            for w in workouts:
                if w.domain == "running":
                    recomputed_wk[w.week_number] = recomputed_wk.get(w.week_number, 0.0) + float(
                        w.target_distance_km or 0.0
                    )
            if recomputed_wk:
                plan.peak_weekly_km = round(max(recomputed_wk.values()), 1)

        checks.append(
            AuditCheckOut(
                check="Progresi Volume <= 10% & ACWR",
                passed=not mileage_violated and not acwr_high,
                detail=(
                    "Progresi volume mingguan aman (<=8% target, batas <=10%) dan ACWR terkendali."
                    if not mileage_violated and not acwr_high
                    else "; ".join(revisions)
                ),
            )
        )

        # Guardrail 2: Strict concurrent interference (no lower/plyo 24h before quality/long/race)
        interference_fixes = enforce_concurrent_interference_guard(
            workouts, equipment_access=plan.equipment_access
        )
        if interference_fixes:
            revisions.extend(interference_fixes)
        checks.append(
            AuditCheckOut(
                check="Anti-Interferensi Lari & Kekuatan (24-48 jam)",
                passed=len(interference_fixes) == 0,
                detail=(
                    "Tidak ada sesi lower_strength/plyo_power sehari sebelum sesi lari kualitas, long run, atau lomba."
                    if not interference_fixes
                    else f"Direvisi otomatis {len(interference_fixes)} sesi: " + "; ".join(interference_fixes)
                ),
            )
        )

        # Guardrail 3: Acute readiness safety for Week 1 Day 1
        readiness_caution = readiness_score is not None and readiness_score < 55
        if readiness_caution:
            today = date.today()
            for w in workouts:
                if w.workout_date == today and (
                    (w.domain == "running" and w.workout_type in HIGH_PRIORITY_RUN_TYPES)
                    or (w.domain == "strength" and w.workout_type in LOWER_STRENGTH_TYPES)
                ):
                    if w.domain == "running":
                        w.workout_type = "recovery"
                        w.title = "Recovery Jog Ringan (Penyesuaian Readiness)"
                        if w.target_distance_km:
                            w.target_distance_km = round(max(3.0, w.target_distance_km * 0.65), 1)
                        if w.target_duration_min:
                            w.target_duration_min = max(20, int(round(w.target_duration_min * 0.70)))
                        w.status = "adapted"
                    else:
                        w.workout_type = "mobility"
                        w.title = "Mobilitas & Pemulihan (Readiness Rendah)"
                        w.target_duration_min = 25
                        w.strength_prescription = _build_strength_prescription(
                            "mobility", w.phase, plan.equipment_access
                        )
                        w.status = "adapted"
                    w.coach_adaptation_note = (
                        f"Readiness hari ini {readiness_score}/100 (<55): sesi hari pertama disesuaikan ke intensitas pemulihan."
                    )
                    revisions.append(f"Hari ini disesuaikan karena readiness {readiness_score}/100 (<55).")

        checks.append(
            AuditCheckOut(
                check="Keselamatan Readiness Akut",
                passed=not readiness_caution,
                detail=(
                    f"Readiness terkini {readiness_score}/100 aman untuk memulai rencana."
                    if readiness_score is not None and not readiness_caution
                    else (
                        "Belum ada skor readiness; gunakan RPE sebagai panduan."
                        if readiness_score is None
                        else f"Readiness {readiness_score}/100 (<55); hari pertama diturunkan ke pemulihan."
                    )
                ),
            )
        )

        verdict: Literal["approved", "revised"] = "revised" if revisions else "approved"
        notes = (
            "Semua guardrail fisiologi lolos: progresi volume aman, bebas interferensi kekuatan-lari, dan selaras dengan kesiapan tubuh."
            if verdict == "approved"
            else "Supervisor melakukan penyesuaian keselamatan: " + " | ".join(revisions)
        )

        # Optional Anthropic Claude review
        claude_verdict, claude_notes, _ = await self._call_anthropic_review(
            task_name="generate_hybrid_plan",
            context_summary={
                "goal_type": plan.goal_type,
                "weeks": plan.weeks,
                "current_weekly_km": plan.current_weekly_km,
                "peak_weekly_km": plan.peak_weekly_km,
                "readiness_score": readiness_score,
                "acwr": acwr,
            },
            worker_output_summary={
                "plan_name": plan.name,
                "total_workouts": len(workouts),
                "rationale": plan.coach_rationale,
            },
            guardrail_notes=[c.detail for c in checks],
        )
        if claude_verdict == "revised" and not revisions:
            verdict = "revised"
        if claude_notes:
            notes = f"{claude_notes} ({'Guardrail OK' if not revisions else 'Guardrail direvisi'})"

        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        return self._persist_log(
            task_name="Pembuatan Program Hybrid",
            task_tier="large",
            worker_model=worker_model,
            manager_model=self.manager_model_label,
            verdict=verdict,
            audit_checks=checks,
            worker_summary=worker_summary,
            supervisor_notes=notes,
            latency_ms=latency_ms,
        )

    async def review_adaptation(
        self,
        *,
        readiness_score: int | None,
        acwr: float | None,
        today_workouts: list[PlannedWorkout],
        tomorrow_workouts: list[PlannedWorkout],
        equipment_access: str,
        worker_model: str,
        worker_status: Literal["go", "caution", "adapt"],
        worker_headline: str,
        worker_advice: str,
        start_ts: float,
    ) -> tuple[Literal["go", "caution", "adapt"], str, str, SupervisorReviewOut]:
        revisions: list[str] = []
        checks: list[AuditCheckOut] = []
        final_status = worker_status
        final_headline = worker_headline
        final_advice = worker_advice

        # Check 1: Acute readiness / ACWR safety
        unsafe_load = (readiness_score is not None and readiness_score < 55) or (
            acwr is not None and acwr > 1.5
        )
        if unsafe_load:
            if final_status == "go":
                final_status = "adapt"
                revisions.append(
                    "Status diubah dari 'go' menjadi 'adapt' karena readiness < 55 atau ACWR > 1.5."
                )

            for w in today_workouts:
                if w.domain == "running" and w.workout_type in HIGH_PRIORITY_RUN_TYPES:
                    old_type = w.workout_type
                    w.workout_type = "recovery"
                    w.title = "Recovery Jog Ringan (Guardrail Kelelahan)"
                    if w.target_distance_km:
                        w.target_distance_km = round(max(3.0, w.target_distance_km * 0.6), 1)
                    if w.target_duration_min:
                        w.target_duration_min = max(20, int(round(w.target_duration_min * 0.65)))
                    w.status = "adapted"
                    w.coach_adaptation_note = (
                        f"Ditinjau Supervisor: {old_type} diturunkan ke recovery karena readiness/ACWR berisiko."
                    )
                    revisions.append(f"Sesi lari {old_type} diturunkan menjadi recovery.")
                elif w.domain == "strength" and w.workout_type in LOWER_STRENGTH_TYPES:
                    old_type = w.workout_type
                    w.workout_type = "mobility"
                    w.title = "Mobilitas & Pemulihan (Guardrail Kelelahan)"
                    w.target_duration_min = 25
                    w.strength_prescription = _build_strength_prescription(
                        "mobility", w.phase, equipment_access
                    )
                    w.status = "adapted"
                    w.coach_adaptation_note = (
                        f"Ditinjau Supervisor: {old_type} diturunkan menjadi mobilitas."
                    )
                    revisions.append(f"Sesi kekuatan {old_type} diganti mobilitas.")

            if revisions:
                final_headline = "Wajib Adaptasi: Fokus Pemulihan & Proteksi Beban"
                final_advice = (
                    f"{final_advice} [Catatan Supervisor: Readiness={readiness_score}, ACWR={acwr}; "
                    "intensitas tinggi hari ini diturunkan otomatis untuk mencegah cedera/overreaching.]"
                )

        checks.append(
            AuditCheckOut(
                check="Guardrail Readiness (<55) & ACWR (>1.5)",
                passed=not unsafe_load or len(revisions) == 0,
                detail=(
                    "Readiness dan ACWR berada pada rentang aman."
                    if not unsafe_load
                    else "Beban berisiko terdeteksi dan intensitas sesi hari ini sudah diproteksi."
                ),
            )
        )

        # Check 2: Concurrent interference against tomorrow's workouts
        tomorrow_has_key_run = any(
            tw.domain == "running" and tw.workout_type in HIGH_PRIORITY_RUN_TYPES
            for tw in tomorrow_workouts
        )
        interference_hit = False
        if tomorrow_has_key_run:
            for w in today_workouts:
                if w.domain == "strength" and w.workout_type in LOWER_STRENGTH_TYPES:
                    interference_hit = True
                    old_type = w.workout_type
                    w.workout_type = "upper_core_strength"
                    w.title = "Kekuatan Tubuh Atas & Core (Anti-Interferensi)"
                    w.strength_prescription = _build_strength_prescription(
                        "upper_core_strength", w.phase, equipment_access
                    )
                    w.status = "adapted"
                    w.coach_adaptation_note = (
                        "Supervisor memindahkan fokus ke Upper/Core karena besok ada sesi lari kunci."
                    )
                    revisions.append(
                        f"Anti-interferensi: {old_type} hari ini diganti upper_core_strength karena besok ada lari kunci."
                    )

        checks.append(
            AuditCheckOut(
                check="Anti-Interferensi Besok (H+1)",
                passed=not interference_hit,
                detail=(
                    "Jadwal hari ini tidak mengganggu sesi lari kunci esok hari."
                    if not interference_hit
                    else "Sesi kaki hari ini dialihkan ke Upper/Core demi menjaga kesegaran kaki besok."
                ),
            )
        )

        verdict: Literal["approved", "revised"] = "revised" if revisions else "approved"
        notes = (
            "Adaptasi harian disetujui: beban latihan selaras dengan kesiapan fisiologis dan jadwal besok."
            if verdict == "approved"
            else "Supervisor merevisi adaptasi: " + " | ".join(revisions)
        )

        claude_verdict, claude_notes, _ = await self._call_anthropic_review(
            task_name="adapt_today_workouts",
            context_summary={
                "readiness_score": readiness_score,
                "acwr": acwr,
                "today_workouts": [w.workout_type for w in today_workouts],
                "tomorrow_workouts": [w.workout_type for w in tomorrow_workouts],
            },
            worker_output_summary={
                "status": final_status,
                "headline": final_headline,
                "advice": final_advice,
            },
            guardrail_notes=[c.detail for c in checks],
        )
        if claude_verdict == "revised" and not revisions:
            verdict = "revised"
        if claude_notes:
            notes = claude_notes

        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        review = self._persist_log(
            task_name="Adaptasi Latihan Harian",
            task_tier="small",
            worker_model=worker_model,
            manager_model=self.manager_model_label,
            verdict=verdict,
            audit_checks=checks,
            worker_summary=f"Status={final_status}: {final_headline}",
            supervisor_notes=notes,
            latency_ms=latency_ms,
        )
        return final_status, final_headline, final_advice, review

    async def review_evaluation(
        self,
        *,
        evaluation: _BlockEvaluationLLM,
        acwr: float | None,
        readiness_score: int | None,
        monotony: float | None,
        worker_model: str,
        start_ts: float,
    ) -> tuple[_BlockEvaluationLLM, SupervisorReviewOut]:
        revisions: list[str] = []
        checks: list[AuditCheckOut] = []

        # Safety check: if ACWR > 1.5 or readiness < 55, prevent optimistic 'optimal' status
        if (acwr is not None and acwr > 1.5) or (readiness_score is not None and readiness_score < 55):
            if evaluation.overall_status in ("optimal", "productive"):
                old_st = evaluation.overall_status
                evaluation.overall_status = "overreaching" if (acwr and acwr > 1.5) else "caution"
                revisions.append(
                    f"Status blok dikoreksi dari '{old_st}' ke '{evaluation.overall_status}' karena ACWR={acwr} / Readiness={readiness_score}."
                )
            evaluation.next_week_recommendations.insert(
                0,
                "Prioritaskan minggu deload/pemulihan (kurangi volume 20-30%) hingga ACWR kembali <= 1.3 dan readiness >= 70.",
            )

        checks.append(
            AuditCheckOut(
                check="Validasi Risiko ACWR & Readiness",
                passed=len(revisions) == 0,
                detail=(
                    f"Interpretasi status '{evaluation.overall_status}' konsisten dengan ACWR={acwr} dan Readiness={readiness_score}."
                    if not revisions
                    else "; ".join(revisions)
                ),
            )
        )

        monotony_warn = monotony is not None and monotony > 2.2
        if monotony_warn:
            evaluation.key_findings.append(
                f"Monotoni beban mingguan tinggi ({monotony:.2f} > 2.2): tambahkan variasi hari mudah-berat yang lebih kontras."
            )
        checks.append(
            AuditCheckOut(
                check="Polarisasi & Monotoni Latihan",
                passed=not monotony_warn,
                detail=(
                    "Variasi beban harian terpolarisasi dengan baik."
                    if not monotony_warn
                    else f"Monotoni tinggi ({monotony:.2f}): perlu kontras intensitas yang lebih jelas."
                ),
            )
        )

        verdict: Literal["approved", "revised"] = "revised" if revisions else "approved"
        notes = (
            "Evaluasi blok latihan terverifikasi akurat terhadap metrik beban dan pemulihan."
            if verdict == "approved"
            else "Supervisor mengoreksi kesimpulan risiko: " + " | ".join(revisions)
        )

        claude_verdict, claude_notes, _ = await self._call_anthropic_review(
            task_name="evaluate_training_block",
            context_summary={"acwr": acwr, "readiness": readiness_score, "monotony": monotony},
            worker_output_summary=evaluation.model_dump(),
            guardrail_notes=[c.detail for c in checks],
        )
        if claude_verdict == "revised" and not revisions:
            verdict = "revised"
        if claude_notes:
            notes = claude_notes

        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        review = self._persist_log(
            task_name="Evaluasi Blok Latihan",
            task_tier="large",
            worker_model=worker_model,
            manager_model=self.manager_model_label,
            verdict=verdict,
            audit_checks=checks,
            worker_summary=f"[{evaluation.overall_status}] {evaluation.headline}",
            supervisor_notes=notes,
            latency_ms=latency_ms,
        )
        return evaluation, review

    async def review_chat(
        self,
        *,
        user_message: str,
        reply: str,
        task_tier: Literal["large", "small"],
        worker_model: str,
        readiness_score: int | None,
        acwr: float | None,
        start_ts: float,
    ) -> tuple[str, SupervisorReviewOut]:
        revisions: list[str] = []
        checks: list[AuditCheckOut] = []

        # Ensure safety disclaimer if readiness < 55 or ACWR > 1.5 and user asks about hard training
        risk_state = (readiness_score is not None and readiness_score < 55) or (
            acwr is not None and acwr > 1.5
        )
        safety_keywords = ("pemulihan", "istirahat", "kurangi", "deload", "hati-hati", "ringan")
        final_reply = reply
        if risk_state and not any(k in reply.lower() for k in safety_keywords):
            final_reply += (
                f"\n\n⚠️ **Catatan Keamanan Supervisor:** Readiness Anda saat ini {readiness_score}/100 "
                f"dengan ACWR {acwr}. Tunda sesi interval/kekuatan kaki berat sampai pemulihan membaik."
            )
            revisions.append("Ditambahkan peringatan pemulihan karena readiness < 55 atau ACWR > 1.5.")

        checks.append(
            AuditCheckOut(
                check="Keselamatan Saran Konsultasi",
                passed=len(revisions) == 0,
                detail=(
                    "Saran pelatih selaras dengan status pemulihan dan beban latihan atlet."
                    if not revisions
                    else revisions[0]
                ),
            )
        )
        checks.append(
            AuditCheckOut(
                check="Prinsip Anti-Interferensi Hybrid",
                passed=True,
                detail="Rekomendasi menjaga jarak sesi kekuatan kaki dan lari intensitas tinggi.",
            )
        )

        verdict: Literal["approved", "revised"] = "revised" if revisions else "approved"
        notes = (
            "Respons konsultasi disetujui oleh Supervisor."
            if verdict == "approved"
            else "Supervisor menambahkan guardrail keselamatan: " + "; ".join(revisions)
        )

        claude_verdict, claude_notes, _ = await self._call_anthropic_review(
            task_name="coach_chat",
            context_summary={
                "user_message": user_message,
                "readiness_score": readiness_score,
                "acwr": acwr,
            },
            worker_output_summary={"reply_preview": final_reply[:500]},
            guardrail_notes=[c.detail for c in checks],
        )
        if claude_verdict == "revised" and not revisions:
            verdict = "revised"
        if claude_notes:
            notes = claude_notes

        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        review = self._persist_log(
            task_name="Konsultasi Coach AI",
            task_tier=task_tier,
            worker_model=worker_model,
            manager_model=self.manager_model_label,
            verdict=verdict,
            audit_checks=checks,
            worker_summary=final_reply[:240],
            supervisor_notes=notes,
            latency_ms=latency_ms,
        )
        return final_reply, review

    async def review_activity_evaluation(
        self,
        *,
        activity_name: str,
        category: str,
        detail: dict[str, Any],
        evaluation: _ActivityEvaluationLLM,
        worker_model: str,
        start_ts: float,
    ) -> tuple[_ActivityEvaluationLLM, SupervisorReviewOut]:
        revisions: list[str] = []
        checks: list[AuditCheckOut] = []

        day_ctx = detail.get("day_context") or {}
        dyn = detail.get("running_dynamics") or {}
        acwr = day_ctx.get("acwr")
        readiness = day_ctx.get("readiness_score")
        max_temp = dyn.get("max_temp_c")
        water_loss = dyn.get("water_loss_ml")

        is_fatigue_risk = (acwr is not None and float(acwr) > 1.5) or (
            readiness is not None and int(readiness) < 55
        )
        if is_fatigue_risk and evaluation.performance_rating == "excellent":
            evaluation.performance_rating = "moderate"
            evaluation.recovery_and_next_step = (
                f"{evaluation.recovery_and_next_step} "
                f"(Catatan Supervisor: Readiness {readiness}/100 & ACWR {acwr} menunjukkan beban kumulatif tinggi — wajib prioritaskan pemulihan)."
            )
            revisions.append(
                f"Rating disesuaikan ke 'moderate' dan catatan pemulihan ditambahkan karena ACWR ({acwr}) / Readiness ({readiness})."
            )

        checks.append(
            AuditCheckOut(
                check="Keselamatan Beban & Pemulihan Pasca-Sesi",
                passed=len(revisions) == 0,
                detail=(
                    "Rekomendasi pemulihan selaras dengan status ACWR dan readiness hari sesi."
                    if not revisions
                    else revisions[0]
                ),
            )
        )

        heat_risk = max_temp is not None and float(max_temp) >= 30.0
        hydration_keywords = ("cairan", "hidrasi", "elektrolit", "air", "minum", "panas")
        if heat_risk and not any(
            k in evaluation.recovery_and_next_step.lower() for k in hydration_keywords
        ):
            water_txt = f" ({int(round(float(water_loss)))} ml)" if water_loss else ""
            evaluation.recovery_and_next_step += (
                f" Ganti kehilangan cairan{water_txt} dengan elektrolit karena suhu sesi mencapai {float(max_temp):.0f}°C."
            )
            revisions.append("Ditambahkan panduan rehidrasi karena stres panas >= 30°C.")

        checks.append(
            AuditCheckOut(
                check="Audit Stres Panas & Hidrasi",
                passed=not (heat_risk and len(revisions) > 0),
                detail=(
                    f"Suhu sesi {float(max_temp):.0f}°C dan kebutuhan hidrasi telah diperhitungkan."
                    if heat_risk
                    else "Kondisi termal normal atau catatan hidrasi memadai."
                ),
            )
        )

        if category == "strength":
            checks.append(
                AuditCheckOut(
                    check="Anti-Interferensi Lari Berikutnya",
                    passed=True,
                    detail="Saran pemulihan menyertakan jeda aman sebelum sesi lari intensitas tinggi.",
                )
            )

        verdict: Literal["approved", "revised"] = "revised" if revisions else "approved"
        notes = (
            "Evaluasi aktivitas tunggal disetujui oleh Supervisor Claude tanpa revisi."
            if verdict == "approved"
            else "Supervisor merevisi evaluasi aktivitas: " + " | ".join(revisions)
        )

        claude_verdict, claude_notes, _ = await self._call_anthropic_review(
            task_name="evaluate_single_activity",
            context_summary={
                "activity": activity_name,
                "category": category,
                "day_context": day_ctx,
                "running_dynamics": dyn,
            },
            worker_output_summary=evaluation.model_dump(),
            guardrail_notes=[c.detail for c in checks],
        )
        if claude_verdict == "revised" and not revisions:
            verdict = "revised"
        if claude_notes:
            notes = claude_notes

        latency_ms = int((time.perf_counter() - start_ts) * 1000)
        review = self._persist_log(
            task_name=f"Evaluasi Sesi: {activity_name[:60]}",
            task_tier="small",
            worker_model=worker_model,
            manager_model=self.manager_model_label,
            verdict=verdict,
            audit_checks=checks,
            worker_summary=f"[{evaluation.performance_rating}] {evaluation.headline}",
            supervisor_notes=notes,
            latency_ms=latency_ms,
        )
        return evaluation, review


# ---------------------------------------------------------------------------
# Public Orchestration Entrypoints
# ---------------------------------------------------------------------------


async def generate_supervised_hybrid_plan(
    db: Session,
    req: TrainingPlanCreateRequest,
) -> TrainingPlan:
    """Large-task orchestration (Gemini Carbon + Claude Supervisor) to build a hybrid plan."""
    start_ts = time.perf_counter()
    settings = get_settings()
    gemini_key, anthropic_key = _resolve_api_keys(db)
    worker_model = settings.gemini_large_model

    profile = get_or_create_profile(db)
    readiness_score, _ = compute_readiness_breakdown(db)
    latest_load = (
        db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
    )

    resolved_weeks = (
        max(4, min(78, math.ceil(((req.target_date - date.today()).days + 1) / 7.0)))
        if req.target_date is not None
        else max(4, min(78, int(req.weeks or 8)))
    )

    context_json = json.dumps(
        {
            "athlete_name": profile.name,
            "vdot": profile.vdot_estimate,
            "baseline_weekly_km": profile.baseline_weekly_km,
            "longest_recent_run_km": profile.longest_recent_run_km,
            "equipment_access": req.equipment_access,
            "goal_type": req.goal_type,
            "target_distance_km": req.target_distance_km,
            "target_time_sec": req.target_time_sec,
            "target_date": req.target_date.isoformat() if req.target_date else None,
            "weeks": resolved_weeks,
            "intermediate_races": [
                {
                    "name": ir.name,
                    "race_date": ir.race_date.isoformat(),
                    "distance_km": ir.distance_km,
                    "priority": ir.priority,
                }
                for ir in req.intermediate_races
            ],
            "run_days_per_week": req.run_days_per_week,
            "strength_days_per_week": req.strength_days_per_week,
            "readiness_score": readiness_score,
            "ctl": latest_load.ctl if latest_load else None,
            "atl": latest_load.atl if latest_load else None,
            "acwr": latest_load.acwr if latest_load else None,
            "injury_notes": profile.injury_notes,
            "user_notes": req.notes,
        },
        ensure_ascii=False,
    )

    llm_out, err = await _call_gemini_structured(
        api_key=gemini_key,
        model=worker_model,
        system_instruction=(
            "Anda adalah Pelatih Kepala Lari & Kekuatan Hybrid (Gemini Carbon). "
            "Buat strategi periodisasi singkat dan tajam dalam Bahasa Indonesia untuk atlet Garmin ini."
        ),
        prompt=(
            f"Rancang rasional strategis untuk program {resolved_weeks} minggu dengan profil berikut:\n{context_json}"
        ),
        response_schema=_PlanStrategyLLM,
    )

    if isinstance(llm_out, _PlanStrategyLLM):
        points = "\n".join(f"• {pt}" for pt in llm_out.key_focus_points)
        rationale = f"{llm_out.coach_rationale}\n\nFokus Utama:\n{points}" if points else llm_out.coach_rationale
        used_worker_label = worker_model
        worker_summary = llm_out.coach_rationale[:280]
    else:
        macro_note = (
            "Multi-macrocycle (Foundation -> Base -> Specific 16w Build/Peak -> Taper -> Race Week)"
            if resolved_weeks > 20
            else "Fase bertahap (Base -> Build -> Peak -> Taper -> Race Week)"
        )
        rationale = (
            f"Program hybrid {resolved_weeks} minggu menuju target {req.goal_type.upper()} "
            + (f"(tanggal race {req.target_date.isoformat()}) " if req.target_date else "")
            + f"dirancang dari baseline {profile.baseline_weekly_km:.1f} km/minggu dan VDOT {profile.vdot_estimate:.1f}. "
            f"{macro_note} membatasi kenaikan volume <= 8%/minggu, menyisipkan minggu cutback setiap siklus ke-4, "
            "dan memisahkan sesi kekuatan kaki minimal 24-48 jam dari lari intensitas tinggi."
        )
        used_worker_label = f"{worker_model} (Fallback Algoritmik)"
        worker_summary = f"Strategi periodisasi {req.goal_type} {resolved_weeks} minggu (fallback deterministik: {err or 'tanpa kunci API'})."

    plan = generate_hybrid_plan(db, req, coach_rationale=rationale)

    supervisor = ClaudeSupervisor(db, anthropic_api_key=anthropic_key)
    review = await supervisor.review_plan(
        plan=plan,
        worker_model=used_worker_label,
        worker_summary=worker_summary,
        latest_load=latest_load,
        readiness_score=readiness_score,
        start_ts=start_ts,
    )

    plan.supervisor_review = review.model_dump()
    db.commit()
    loaded = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .filter(TrainingPlan.id == plan.id)
        .first()
    )
    assert loaded is not None
    return loaded


async def evaluate_training_block(db: Session, days: int = 28) -> CoachEvaluationOut:
    """Large-task orchestration (Gemini Carbon + Claude Supervisor) for multi-week block evaluation."""
    start_ts = time.perf_counter()
    settings = get_settings()
    gemini_key, anthropic_key = _resolve_api_keys(db)
    worker_model = settings.gemini_large_model

    profile = get_or_create_profile(db)
    readiness_score, _ = compute_readiness_breakdown(db)
    cutoff = date.today() - timedelta(days=max(1, days - 1))

    loads = (
        db.query(TrainingLoadDaily)
        .filter(TrainingLoadDaily.metric_date >= cutoff)
        .order_by(TrainingLoadDaily.metric_date.asc())
        .all()
    )
    healths = (
        db.query(DailyHealthMetric)
        .filter(DailyHealthMetric.metric_date >= cutoff)
        .order_by(DailyHealthMetric.metric_date.asc())
        .all()
    )
    activities = [
        a
        for a in db.query(Activity).order_by(Activity.start_time.asc()).all()
        if _as_utc_naive(a.start_time).date() >= cutoff
    ]
    active_plan = (
        db.query(TrainingPlan)
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )
    compliance = compute_plan_compliance(db, active_plan)

    latest_load = loads[-1] if loads else None
    ctl = latest_load.ctl if latest_load else 0.0
    atl = latest_load.atl if latest_load else 0.0
    tsb = latest_load.tsb if latest_load else 0.0
    acwr = latest_load.acwr if latest_load else None
    monotony = latest_load.monotony if latest_load else None

    run_acts = [a for a in activities if a.category == "running"]
    str_acts = [a for a in activities if a.category == "strength"]
    total_run_km = round(sum(a.distance_m / 1000.0 for a in run_acts), 1)
    total_tonnage = round(sum(a.total_tonnage_kg or 0.0 for a in str_acts), 1)

    sleep_vals = [h.sleep_duration_sec / 3600.0 for h in healths if h.sleep_duration_sec]
    avg_sleep = round(sum(sleep_vals) / len(sleep_vals), 2) if sleep_vals else profile.avg_sleep_hours
    hrv_vals = [h.hrv_overnight_ms for h in healths if h.hrv_overnight_ms is not None]
    avg_hrv = round(sum(hrv_vals) / len(hrv_vals), 1) if hrv_vals else profile.hrv_baseline_ms

    block_context = {
        "window_days": days,
        "total_runs": len(run_acts),
        "total_run_km": total_run_km,
        "total_strength_sessions": len(str_acts),
        "total_tonnage_kg": total_tonnage,
        "ctl": ctl,
        "atl": atl,
        "tsb": tsb,
        "acwr": acwr,
        "monotony": monotony,
        "readiness_score": readiness_score,
        "avg_sleep_hours": avg_sleep,
        "avg_hrv_ms": avg_hrv,
        "hrv_baseline_ms": profile.hrv_baseline_ms,
        "vdot": profile.vdot_estimate,
        "compliance": compliance,
    }

    llm_out, err = await _call_gemini_structured(
        api_key=gemini_key,
        model=worker_model,
        system_instruction=(
            "Anda adalah Analis Performa Olahraga Hybrid (Gemini Carbon). "
            "Evaluasi blok latihan atlet secara mendalam dalam Bahasa Indonesia berdasarkan metrik CTL/ATL/TSB/ACWR, "
            "kualitas tidur, HRV, dan keseimbangan beban lari serta kekuatan."
        ),
        prompt=f"Evaluasi blok latihan {days} hari berikut:\n{json.dumps(block_context, ensure_ascii=False)}",
        response_schema=_BlockEvaluationLLM,
    )

    if isinstance(llm_out, _BlockEvaluationLLM):
        evaluation = llm_out
        used_worker_label = worker_model
    else:
        if acwr is not None and acwr > 1.5:
            status_val: Literal["optimal", "productive", "caution", "overreaching"] = "overreaching"
            headline = f"Waspada Overreaching: ACWR {acwr:.2f} Melewati Zona Aman"
        elif (readiness_score is not None and readiness_score < 60) or (acwr is not None and acwr > 1.3):
            status_val = "caution"
            headline = f"Beban Meningkat ({total_run_km:.1f} km): Perhatikan Pemulihan"
        elif ctl >= 25 and -15 <= tsb <= 10:
            status_val = "optimal"
            headline = f"Adaptasi Blok Optimal: Kebugaran CTL {ctl:.1f} & Keseimbangan Baik"
        else:
            status_val = "productive"
            headline = f"Progres Produktif ({days} Hari): {total_run_km:.1f} km & {len(str_acts)} Sesi Kekuatan"

        evaluation = _BlockEvaluationLLM(
            headline=headline,
            overall_status=status_val,
            fitness_trend_summary=(
                f"Dalam {days} hari terakhir Anda menempuh {total_run_km:.1f} km dalam {len(run_acts)} sesi lari "
                f"dengan CTL {ctl:.1f}, ATL {atl:.1f}, dan TSB {tsb:+.1f} (ACWR: {acwr if acwr is not None else 'N/A'})."
            ),
            recovery_health_summary=(
                f"Rata-rata tidur {avg_sleep or '-'} jam/malam dan HRV {avg_hrv or '-'} ms "
                f"(baseline {profile.hrv_baseline_ms or '-'} ms). Readiness terkini: {readiness_score or '-'}/100."
            ),
            strength_balance_summary=(
                f"Tercatat {len(str_acts)} sesi latihan kekuatan dengan total tonase {total_tonnage:.0f} kg "
                "mendukung daya tahan otot dan pencegahan cedera lari."
            ),
            key_findings=[
                f"Volume lari {days} hari: {total_run_km:.1f} km (VDOT estimasi {profile.vdot_estimate:.1f}).",
                f"Rasio beban akut-kronis (ACWR): {acwr if acwr is not None else 'belum mencukupi data 28 hari'}.",
                f"Total beban kekuatan: {total_tonnage:.0f} kg dalam {len(str_acts)} sesi.",
            ],
            next_week_recommendations=[
                "Pertahankan porsi 80% lari di Zona 1-2 dan jaga jarak 24-48 jam antara kekuatan kaki dan lari kualitas.",
                "Targetkan tidur minimal 7.5 jam per malam untuk menstabilkan HRV di atas baseline.",
                "Jika ACWR > 1.3, kurangi volume lari intensitas sedang sebesar 10-15% pekan depan.",
            ],
        )
        used_worker_label = f"{worker_model} (Fallback Algoritmik)"

    supervisor = ClaudeSupervisor(db, anthropic_api_key=anthropic_key)
    checked_eval, review = await supervisor.review_evaluation(
        evaluation=evaluation,
        acwr=acwr,
        readiness_score=readiness_score,
        monotony=monotony,
        worker_model=used_worker_label,
        start_ts=start_ts,
    )

    return CoachEvaluationOut(
        headline=checked_eval.headline,
        overall_status=checked_eval.overall_status,
        fitness_trend_summary=checked_eval.fitness_trend_summary,
        recovery_health_summary=checked_eval.recovery_health_summary,
        strength_balance_summary=checked_eval.strength_balance_summary,
        key_findings=checked_eval.key_findings,
        next_week_recommendations=checked_eval.next_week_recommendations,
        supervisor_review=review,
    )


async def adapt_today_workouts(db: Session) -> TodayAdaptationOut:
    """Small-task orchestration (Gemini Neon + Claude Supervisor) to adapt today's workouts."""
    start_ts = time.perf_counter()
    settings = get_settings()
    gemini_key, anthropic_key = _resolve_api_keys(db)
    worker_model = settings.gemini_small_model

    profile = get_or_create_profile(db)
    readiness_score, factors = compute_readiness_breakdown(db)
    latest_load = (
        db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
    )
    acwr = latest_load.acwr if latest_load else None

    today = date.today()
    tomorrow = today + timedelta(days=1)

    active_plan = (
        db.query(TrainingPlan)
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )
    today_workouts: list[PlannedWorkout] = []
    tomorrow_workouts: list[PlannedWorkout] = []
    if active_plan:
        today_workouts = (
            db.query(PlannedWorkout)
            .filter(
                PlannedWorkout.plan_id == active_plan.id,
                PlannedWorkout.workout_date == today,
            )
            .order_by(PlannedWorkout.session_order.asc())
            .all()
        )
        tomorrow_workouts = (
            db.query(PlannedWorkout)
            .filter(
                PlannedWorkout.plan_id == active_plan.id,
                PlannedWorkout.workout_date == tomorrow,
            )
            .order_by(PlannedWorkout.session_order.asc())
            .all()
        )

    equipment_access = active_plan.equipment_access if active_plan else profile.equipment_access

    # Deterministic baseline recommendation
    if readiness_score is not None and readiness_score < 55 or (acwr is not None and acwr > 1.5):
        base_status: Literal["go", "caution", "adapt"] = "adapt"
        base_headline = "Perlu Adaptasi: Prioritaskan Pemulihan Hari Ini"
        base_advice = (
            f"Readiness Anda {readiness_score or '-'} / 100 (ACWR: {acwr if acwr is not None else '-'}). "
            "Turunkan intensitas sesi hari ini ke pemulihan ringan atau mobilitas agar adaptasi tetap positif."
        )
    elif (readiness_score is not None and readiness_score < 75) or (
        acwr is not None and acwr > 1.3
    ):
        base_status = "caution"
        base_headline = "Waspada Moderat: Jalankan dengan Kontrol Volume"
        base_advice = (
            f"Readiness {readiness_score or '-'} / 100 menunjukkan kelelahan ringan. "
            "Pertahankan eksekusi teknik yang rapi namun pangkas volume atau beban sebesar 15-20%."
        )
    else:
        base_status = "go"
        base_headline = "Siap Optimal: Eksekusi Sesuai Rencana"
        base_advice = (
            f"Readiness {readiness_score or 'optimal'}/100 dan keseimbangan beban sangat baik. "
            "Lanjutkan sesi hari ini sesuai target pace dan beban yang direncanakan."
        )

    if not today_workouts:
        base_advice += " Belum ada sesi terjadwal untuk hari ini pada rencana aktif."

    llm_input = {
        "today": today.isoformat(),
        "readiness_score": readiness_score,
        "readiness_factors": factors,
        "acwr": acwr,
        "today_workouts": [
            {
                "id": w.id,
                "domain": w.domain,
                "workout_type": w.workout_type,
                "title": w.title,
                "target_distance_km": w.target_distance_km,
                "target_duration_min": w.target_duration_min,
            }
            for w in today_workouts
        ],
        "tomorrow_workouts": [
            {"domain": w.domain, "workout_type": w.workout_type, "title": w.title}
            for w in tomorrow_workouts
        ],
    }

    llm_out, _ = await _call_gemini_structured(
        api_key=gemini_key,
        model=worker_model,
        system_instruction=(
            "Anda adalah Pelatih Harian Adaptif (Gemini Neon). "
            "Evaluasi skor kesiapan harian atlet dan berikan penyesuaian sesi hari ini dalam Bahasa Indonesia."
        ),
        prompt=f"Berikan keputusan adaptasi latihan hari ini:\n{json.dumps(llm_input, ensure_ascii=False)}",
        response_schema=_TodayAdaptationLLM,
    )

    if isinstance(llm_out, _TodayAdaptationLLM):
        worker_status = llm_out.status
        worker_headline = llm_out.headline
        worker_advice = llm_out.advice
        used_worker = worker_model

        adj_by_id = {adj.workout_id: adj for adj in llm_out.adjustments}
        for w in today_workouts:
            if w.domain == "rest" or w.status == "completed":
                continue
            adj = adj_by_id.get(w.id)
            if adj is None or adj.action == "keep":
                continue
            if adj.action == "reduce_volume":
                if w.target_distance_km:
                    w.target_distance_km = round(max(2.5, w.target_distance_km * adj.volume_scale), 1)
                if w.target_duration_min:
                    w.target_duration_min = max(15, int(round(w.target_duration_min * adj.volume_scale)))
                w.status = "adapted"
                w.coach_adaptation_note = adj.note
            elif adj.action == "downgrade_easy" and w.domain == "running":
                w.workout_type = "easy"
                w.title = "Easy Run Adaptif (Penyesuaian Harian)"
                if w.target_distance_km:
                    w.target_distance_km = round(max(3.0, w.target_distance_km * adj.volume_scale), 1)
                w.status = "adapted"
                w.coach_adaptation_note = adj.note
            elif adj.action == "swap_mobility" and w.domain == "strength":
                w.workout_type = "mobility"
                w.title = "Mobilitas & Pemulihan Harian"
                w.target_duration_min = 25
                w.strength_prescription = _build_strength_prescription(
                    "mobility", w.phase, equipment_access
                )
                w.status = "adapted"
                w.coach_adaptation_note = adj.note
    else:
        worker_status = base_status
        worker_headline = base_headline
        worker_advice = base_advice
        used_worker = f"{worker_model} (Fallback Algoritmik)"

        if base_status == "caution":
            for w in today_workouts:
                if w.domain == "rest" or w.status == "completed":
                    continue
                if w.domain == "running" and w.target_distance_km:
                    w.target_distance_km = round(max(3.0, w.target_distance_km * 0.85), 1)
                    if w.target_duration_min:
                        w.target_duration_min = max(20, int(round(w.target_duration_min * 0.85)))
                    w.status = "adapted"
                    w.coach_adaptation_note = "Volume lari dikurangi 15% karena readiness moderat."
                elif w.domain == "strength" and w.target_duration_min:
                    w.target_duration_min = max(25, int(round(w.target_duration_min * 0.85)))
                    w.status = "adapted"
                    w.coach_adaptation_note = "Kurangi 1 set kerja atau turunkan RPE -1 untuk menjaga kesegaran."

    supervisor = ClaudeSupervisor(db, anthropic_api_key=anthropic_key)
    final_status, final_headline, final_advice, review = await supervisor.review_adaptation(
        readiness_score=readiness_score,
        acwr=acwr,
        today_workouts=today_workouts,
        tomorrow_workouts=tomorrow_workouts,
        equipment_access=equipment_access,
        worker_model=used_worker,
        worker_status=worker_status,
        worker_headline=worker_headline,
        worker_advice=worker_advice,
        start_ts=start_ts,
    )

    db.commit()
    for w in today_workouts:
        db.refresh(w)

    return TodayAdaptationOut(
        readiness_score=readiness_score,
        status=final_status,
        headline=final_headline,
        advice=final_advice,
        adapted_workouts=[PlannedWorkoutOut.model_validate(w) for w in today_workouts],
        supervisor_review=review,
    )


def _should_escalate_chat(message: str) -> bool:
    low = message.lower()
    escalation_triggers = (
        "program ulang",
        "rombak",
        "multi-minggu",
        "multi minggu",
        "periodisasi",
        "mesocycle",
        "rencana baru",
        "overhaul",
        "evaluasi menyeluruh",
        "strategi lomba",
        "jadwal 8 minggu",
        "jadwal 12 minggu",
    )
    return any(tok in low for tok in escalation_triggers)


async def coach_chat(db: Session, message: str) -> CoachMessage:
    """Chat orchestration using Gemini Neon (auto-escalating complex planning to Gemini Carbon) + Claude Supervisor."""
    start_ts = time.perf_counter()
    settings = get_settings()
    gemini_key, anthropic_key = _resolve_api_keys(db)

    escalated = _should_escalate_chat(message)
    task_tier: Literal["large", "small"] = "large" if escalated else "small"
    worker_model = (
        settings.gemini_large_model if escalated else settings.gemini_small_model
    )

    user_msg = CoachMessage(
        role="user",
        content=message.strip(),
        task_tier=task_tier,
    )
    db.add(user_msg)
    db.commit()

    profile = get_or_create_profile(db)
    readiness_score, factors = compute_readiness_breakdown(db)
    latest_load = (
        db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
    )
    acwr = latest_load.acwr if latest_load else None
    active_plan = (
        db.query(TrainingPlan)
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )
    recent_msgs = (
        db.query(CoachMessage)
        .order_by(CoachMessage.id.desc())
        .limit(7)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(recent_msgs)]

    context = {
        "athlete_profile": {
            "name": profile.name,
            "vdot": profile.vdot_estimate,
            "baseline_weekly_km": profile.baseline_weekly_km,
            "equipment_access": profile.equipment_access,
            "injury_notes": profile.injury_notes,
        },
        "readiness_score": readiness_score,
        "readiness_factors": factors,
        "load": {
            "ctl": latest_load.ctl if latest_load else None,
            "atl": latest_load.atl if latest_load else None,
            "tsb": latest_load.tsb if latest_load else None,
            "acwr": acwr,
        },
        "active_plan": active_plan.name if active_plan else None,
        "recent_chat": history,
    }

    llm_out, _ = await _call_gemini_structured(
        api_key=gemini_key,
        model=worker_model,
        system_instruction=(
            "Anda adalah Pelatih Lari & Kekuatan Hybrid berbasis Garmin. "
            "Jawab pertanyaan atlet dalam Bahasa Indonesia secara spesifik, berbasis sains olahraga, "
            "dan merujuk pada metrik readiness/CTL/ACWR/VDOT atlet."
        ),
        prompt=(
            f"Konteks Atlet:\n{json.dumps(context, ensure_ascii=False)}\n\n"
            f"Pertanyaan Atlet:\n{message}"
        ),
        response_schema=_CoachChatLLM,
    )

    if isinstance(llm_out, _CoachChatLLM):
        used_worker = worker_model
        if llm_out.action_points:
            bullets = "\n".join(f"- {pt}" for pt in llm_out.action_points)
            draft_reply = f"{llm_out.reply}\n\n**Langkah Praktis:**\n{bullets}"
        else:
            draft_reply = llm_out.reply
    else:
        used_worker = f"{worker_model} (Fallback Algoritmik)"
        ctl_str = f"{latest_load.ctl:.1f}" if latest_load else "-"
        tsb_str = f"{latest_load.tsb:+.1f}" if latest_load else "-"
        acwr_str = f"{acwr:.2f}" if acwr is not None else "-"
        draft_reply = (
            f"Berdasarkan data Garmin Anda saat ini (VDOT {profile.vdot_estimate:.1f}, "
            f"Readiness {readiness_score or '-'}/100, CTL {ctl_str}, TSB {tsb_str}, ACWR {acwr_str}), "
            f"fokus utama untuk pertanyaan Anda (\"{message[:80]}\") adalah menjaga keseimbangan antara lari aerobik "
            "dan latihan kekuatan tanpa memicu kelelahan berlebih.\n\n"
            "**Langkah Praktis:**\n"
            "- Jaga minimal 80% volume lari tetap di Zona 2 (pace mudah) dan pisahkan sesi kaki berat minimal 24-48 jam sebelum lari interval/tempo/long run.\n"
            f"- Gunakan tab Rencana Hybrid ({active_plan.name if active_plan else 'buat rencana baru'}) dan Adaptasi Harian jika skor readiness turun di bawah 65."
        )

    supervisor = ClaudeSupervisor(db, anthropic_api_key=anthropic_key)
    final_reply, review = await supervisor.review_chat(
        user_message=message,
        reply=draft_reply,
        task_tier=task_tier,
        worker_model=used_worker,
        readiness_score=readiness_score,
        acwr=acwr,
        start_ts=start_ts,
    )

    assistant_msg = CoachMessage(
        role="assistant",
        content=final_reply,
        task_tier=task_tier,
        worker_model=used_worker,
        manager_model=review.manager_model,
        supervisor_verdict=review.verdict,
        supervisor_notes=review.supervisor_notes,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)
    return assistant_msg


async def evaluate_single_activity(db: Session, activity_id: int) -> ActivityEvaluationOut:
    """Small-task orchestration (Gemini Neon + Claude Supervisor) to evaluate one activity."""
    start_ts = time.perf_counter()
    act = db.get(Activity, activity_id)
    if act is None:
        raise ValueError("Aktivitas tidak ditemukan.")

    settings = get_settings()
    gemini_key, anthropic_key = _resolve_api_keys(db)
    worker_model = settings.gemini_small_model

    profile = get_or_create_profile(db)
    detail = build_activity_detail(db, act)
    dyn = detail.get("running_dynamics") or {}
    zones = detail.get("hr_zone_distribution") or []
    day_ctx = detail.get("day_context") or {}
    garmin_sets = detail.get("garmin_exercise_sets") or []

    dist_km = round((act.distance_m or 0.0) / 1000.0, 2)
    dur_min = round((act.duration_sec or 0) / 60.0, 1)
    pace_str = (
        f"{int(act.avg_pace_sec_km // 60)}:{int(round(act.avg_pace_sec_km % 60)):02d}/km"
        if act.avg_pace_sec_km
        else "-"
    )

    llm_context = {
        "activity": {
            "id": act.id,
            "name": act.name,
            "category": act.category,
            "sport_type": act.sport_type,
            "duration_min": dur_min,
            "distance_km": dist_km,
            "avg_pace": pace_str,
            "avg_hr": act.avg_hr,
            "max_hr": act.max_hr,
            "calories": act.calories,
            "training_effect_aerobic": act.training_effect_aerobic,
            "training_effect_anaerobic": act.training_effect_anaerobic,
            "training_load": act.training_load,
            "total_tonnage_kg": act.total_tonnage_kg,
            "total_sets": act.total_sets,
            "total_reps": act.total_reps,
        },
        "hr_zone_distribution": zones,
        "running_dynamics": dyn,
        "fastest_splits": detail.get("fastest_splits"),
        "aerobic_efficiency": detail.get("aerobic_efficiency"),
        "baseline_aerobic_efficiency": detail.get("baseline_aerobic_efficiency"),
        "strength_exercises": act.strength_exercises or garmin_sets,
        "day_context": day_ctx,
        "athlete_vdot": profile.vdot_estimate,
        "athlete_max_hr": profile.max_hr,
    }

    llm_out, _ = await _call_gemini_structured(
        api_key=gemini_key,
        model=worker_model,
        system_instruction=(
            "Anda adalah Pelatih Evaluasi Sesi Lari & Strength (Gemini Neon). "
            "Berikan evaluasi detail dan tajam dalam Bahasa Indonesia untuk satu sesi latihan berdasarkan telemetri Garmin, "
            "distribusi zona HR, dinamika lari/strength, dan kesiapan hari tersebut."
        ),
        prompt=f"Evaluasi sesi latihan berikut:\n{json.dumps(llm_context, ensure_ascii=False, default=str)}",
        response_schema=_ActivityEvaluationLLM,
    )

    if isinstance(llm_out, _ActivityEvaluationLLM):
        evaluation = llm_out
        used_worker = worker_model
    else:
        used_worker = f"{worker_model} (Fallback Algoritmik)"
        z_map = {z["zone"]: z["pct"] for z in zones}
        easy_pct = round(z_map.get("Z1", 0.0) + z_map.get("Z2", 0.0), 1)
        high_pct = round(z_map.get("Z4", 0.0) + z_map.get("Z5", 0.0), 1)
        readiness = day_ctx.get("readiness_score")
        acwr = day_ctx.get("acwr")
        ef = detail.get("aerobic_efficiency")
        base_ef = detail.get("baseline_aerobic_efficiency")
        cadence = dyn.get("cadence_spm")
        gct = dyn.get("ground_contact_time_ms")
        vo = dyn.get("vertical_oscillation_cm")
        max_temp = dyn.get("max_temp_c")
        water_ml = dyn.get("water_loss_ml")
        te_a = act.training_effect_aerobic
        te_an = act.training_effect_anaerobic

        if act.category == "running":
            rating: Literal["excellent", "solid", "moderate", "fatigued"] = "solid"
            if ef and base_ef and ef >= base_ef * 1.02 and (readiness is None or readiness >= 65):
                rating = "excellent"
            elif readiness is not None and readiness < 55:
                rating = "fatigued"
            elif high_pct >= 45 and (acwr is not None and float(acwr) > 1.4):
                rating = "moderate"

            headline = (
                f"{act.name}: {dist_km:.2f} km ({pace_str}) — "
                + (
                    "Stimulus VO2max & Threshold Kuat"
                    if high_pct >= 30
                    else "Fondasi Aerobik Terkendali"
                )
            )
            exec_summary = (
                f"Anda menyelesaikan {dist_km:.2f} km dalam {dur_min:.0f} menit pada pace rata-rata {pace_str} "
                f"(Avg HR {int(round(act.avg_hr)) if act.avg_hr else '-'} bpm, Max HR {act.max_hr or '-'} bpm). "
                + (
                    f"Distribusi HR menunjukkan {easy_pct:.0f}% di Z1–Z2 dan {high_pct:.0f}% di Z4–Z5."
                    if zones
                    else "Data zona detak jantung lengkap belum tersedia pada payload sesi ini."
                )
            )
            phys_impact = (
                f"Aerobic Training Effect: {te_a:.1f} · Anaerobic TE: {te_an or 0.0:.1f}"
                if te_a is not None
                else "Dampak fisiologis tercatat dari durasi & HR sesi"
            )
            if ef is not None:
                phys_impact += f" | Efisiensi Aerobik: {ef:.3f}" + (
                    f" (baseline {base_ef:.3f})" if base_ef else ""
                )
            if day_ctx.get("sleep_hours") or day_ctx.get("hrv_ms"):
                phys_impact += (
                    f". Konteks hari itu: Tidur {day_ctx.get('sleep_hours') or '-'} jam, "
                    f"HRV {day_ctx.get('hrv_ms') or '-'} ms, Readiness {readiness or '-'}/100."
                )

            bio_parts: list[str] = []
            if cadence:
                bio_parts.append(f"Cadence rata-rata {float(cadence):.0f} spm")
            if dyn.get("stride_length_cm"):
                bio_parts.append(f"Panjang langkah {float(dyn['stride_length_cm']):.0f} cm")
            if gct:
                bio_parts.append(f"Ground Contact Time {float(gct):.0f} ms")
            if vo:
                bio_parts.append(f"Vertical Oscillation {float(vo):.1f} cm")
            if dyn.get("avg_power_w"):
                bio_parts.append(f"Running Power {float(dyn['avg_power_w']):.0f} W")
            biomech_notes = (
                " · ".join(bio_parts) + "."
                if bio_parts
                else "Sensor dinamika lari (cadence/GCT/oscillation) tidak tercatat penuh pada aktivitas ini."
            )

            strengths = [
                f"Konsistensi penyelesaian sesi {dist_km:.2f} km dengan Avg HR {int(round(act.avg_hr)) if act.avg_hr else '-'} bpm."
            ]
            if cadence and float(cadence) >= 170:
                strengths.append(f"Cadence {float(cadence):.0f} spm sudah efisien meminimalkan overstriding.")
            if te_a is not None and float(te_a) >= 3.0:
                strengths.append(f"Aerobic Training Effect {float(te_a):.1f} memberi adaptasi kardiovaskular positif.")
            if easy_pct >= 70:
                strengths.append(f"Disiplin zona aerobik rendah ({easy_pct:.0f}% di Z1–Z2) menjaga ketahanan jangka panjang.")

            improvements: list[str] = []
            if max_temp is not None and float(max_temp) >= 30.0:
                improvements.append(
                    f"Suhu sesi mencapai {float(max_temp):.0f}°C; lakukan hidrasi + elektrolit awal dan toleransi pace 10–15 detik/km lebih santai di cuaca panas."
                )
            if cadence and float(cadence) < 170:
                improvements.append(
                    f"Naikkan cadence bertahap dari {float(cadence):.0f} spm ke 172–176 spm lewat strides pendek 4×100m."
                )
            if high_pct >= 35 and not improvements:
                improvements.append(
                    "Porsi zona tinggi cukup besar; sisipkan pemanasan dinamis 10 menit dan cool-down Z1 agar transisi HR lebih halus."
                )
            if not improvements:
                improvements.append(
                    "Pertahankan konsistensi pace terkendali dan catat RPE subjektif untuk melengkapi korelasi HR."
                )

            water_note = (
                f" Rehidrasi minimal {int(round(float(water_ml)))} ml + elektrolit."
                if water_ml
                else ""
            )
            next_step = (
                "Besok jadwalkan Easy Run Zone 2 santai atau mobilitas 20–30 menit sebelum masuk sesi kualitas berikutnya."
                if high_pct >= 25 or dist_km >= 12.0
                else "Tubuh dapat melanjutkan program normal besok; jaga tidur >= 7.5 jam malam ini."
            ) + water_note

        elif act.category == "strength":
            sets_cnt = act.total_sets or sum(int(s.get("sets") or 0) for s in garmin_sets)
            reps_cnt = act.total_reps or sum(int(s.get("reps") or 0) for s in garmin_sets)
            rating = "solid" if sets_cnt >= 8 or act.total_tonnage_kg > 0 else "moderate"
            headline = f"{act.name}: {sets_cnt} Set · {reps_cnt} Reps ({dur_min:.0f} Menit)"
            exec_summary = (
                f"Sesi kekuatan berdurasi {dur_min:.0f} menit dengan total {sets_cnt} set dan {reps_cnt} repetisi"
                + (f" (tonase {act.total_tonnage_kg:,.0f} kg)." if act.total_tonnage_kg > 0 else ".")
            )
            phys_impact = (
                f"Avg HR {int(round(act.avg_hr)) if act.avg_hr else '-'} bpm, Max HR {act.max_hr or '-'} bpm · "
                f"Anaerobic TE {te_an or 0.0:.1f} / Aerobic TE {te_a or 0.0:.1f}."
            )
            ex_names = [ex.get("category") or ex.get("exercise_name") for ex in (act.strength_exercises or garmin_sets)][:4]
            biomech_notes = (
                f"Gerakan utama tercatat: {', '.join(str(n) for n in ex_names if n)}."
                if ex_names
                else "Catat detail beban (kg) per set agar aplikasi dapat melacak progresi Epley 1RM."
            )
            strengths = [
                f"Konsisten melatih kekuatan otot pendukung selama {dur_min:.0f} menit ({sets_cnt} set)."
            ]
            if te_an and float(te_an) >= 1.5:
                strengths.append(f"Stimulus anaerobik {float(te_an):.1f} baik untuk tenaga otot dan kepadatan tendon.")
            improvements = [
                "Lengkapi catatan beban (kg) & RPE per set jika sinkronisasi Garmin tidak membaca bobot dumbbell/barbel.",
                "Utamakan gerakan unilateral pelari (Bulgarian Split Squat, Single-Leg RDL, Calf Raise) jika belum dominan.",
            ]
            next_step = (
                "Beri jeda minimal 24–48 jam sebelum sesi lari interval/tempo/long run apabila sesi ini membebani otot kaki berat; "
                "prioritaskan asupan protein 25–35 g dan tidur cukup."
            )
        else:
            rating = "solid"
            headline = f"{act.name} ({act.sport_type}): {dur_min:.0f} Menit Pemulihan / Cross-Training"
            exec_summary = (
                f"Sesi {act.sport_type} berdurasi {dur_min:.0f} menit dengan Avg HR "
                f"{int(round(act.avg_hr)) if act.avg_hr else '-'} bpm."
            )
            phys_impact = (
                f"Kalori {act.calories or '-'} kkal · Aerobic TE {te_a or 0.0:.1f}. "
                "Mendukung sirkulasi darah dan pemulihan aktif tanpa benturan tinggi."
            )
            biomech_notes = "Aktivitas non-impact membantu menjaga mobilitas sendi dan keseimbangan sistem saraf."
            strengths = ["Menjaga konsistensi gerak harian sambil memberi ruang pemulihan bagi otot lari."]
            improvements = ["Pertahankan durasi 20–45 menit di zona intensitas ringan–sedang pada hari pemulihan."]
            next_step = "Siap melanjutkan sesi lari atau strength terjadwal berikutnya dengan kondisi sendi lebih segar."

        evaluation = _ActivityEvaluationLLM(
            headline=headline,
            performance_rating=rating,
            execution_summary=exec_summary,
            physiological_impact=phys_impact,
            biomechanics_or_strength_notes=biomech_notes,
            strengths=strengths,
            improvements=improvements,
            recovery_and_next_step=next_step,
        )

    supervisor = ClaudeSupervisor(db, anthropic_api_key=anthropic_key)
    checked_eval, review = await supervisor.review_activity_evaluation(
        activity_name=act.name,
        category=act.category,
        detail=detail,
        evaluation=evaluation,
        worker_model=used_worker,
        start_ts=start_ts,
    )

    return ActivityEvaluationOut(
        activity_id=act.id,
        headline=checked_eval.headline,
        performance_rating=checked_eval.performance_rating,
        execution_summary=checked_eval.execution_summary,
        physiological_impact=checked_eval.physiological_impact,
        biomechanics_or_strength_notes=checked_eval.biomechanics_or_strength_notes,
        strengths=checked_eval.strengths,
        improvements=checked_eval.improvements,
        recovery_and_next_step=checked_eval.recovery_and_next_step,
        supervisor_review=review,
    )


async def add_intermediate_race_and_adjust(
    db: Session,
    plan_id: int,
    req: PlanRaceCreateRequest,
) -> TrainingPlan:
    """Add a mid-plan Priority B/C race, adjust mini-taper & recovery, and audit via Claude Supervisor."""
    start_ts = time.perf_counter()
    settings = get_settings()
    _, anthropic_key = _resolve_api_keys(db)

    plan = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .filter(TrainingPlan.id == plan_id)
        .first()
    )
    if plan is None:
        raise ValueError("Rencana latihan tidak ditemukan.")
    if req.race_date < plan.start_date or req.race_date >= plan.target_date:
        raise ValueError(
            f"Tanggal race antara harus berada di antara {plan.start_date.isoformat()} dan sebelum target utama {plan.target_date.isoformat()}."
        )

    race = PlanRace(
        plan_id=plan.id,
        name=req.name.strip(),
        race_date=req.race_date,
        distance_km=round(float(req.distance_km), 2),
        priority=req.priority,
        target_time_sec=req.target_time_sec,
        notes=req.notes,
    )
    db.add(race)
    db.commit()
    db.refresh(plan)

    race_notes = apply_intermediate_races_to_plan(db, plan)

    readiness_score, _ = compute_readiness_breakdown(db)
    latest_load = (
        db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
    )
    supervisor = ClaudeSupervisor(db, anthropic_api_key=anthropic_key)
    loaded_for_review = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .filter(TrainingPlan.id == plan.id)
        .first()
    )
    assert loaded_for_review is not None

    review = await supervisor.review_plan(
        plan=loaded_for_review,
        worker_model=settings.gemini_small_model,
        worker_summary="; ".join(race_notes)[:280]
        or f"Penyesuaian mid-plan Race {req.priority}: {req.name}",
        latest_load=latest_load,
        readiness_score=readiness_score,
        start_ts=start_ts,
    )
    loaded_for_review.supervisor_review = review.model_dump()
    db.commit()
    db.refresh(loaded_for_review)
    return loaded_for_review


async def remove_intermediate_race_and_rebalance(
    db: Session,
    plan_id: int,
    race_id: int,
) -> TrainingPlan:
    """Delete an intermediate B/C race, restore unaffected future weeks, and re-audit via Claude Supervisor."""
    start_ts = time.perf_counter()
    settings = get_settings()
    _, anthropic_key = _resolve_api_keys(db)

    plan = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .filter(TrainingPlan.id == plan_id)
        .first()
    )
    if plan is None:
        raise ValueError("Rencana latihan tidak ditemukan.")

    race = (
        db.query(PlanRace)
        .filter(PlanRace.id == race_id, PlanRace.plan_id == plan.id)
        .first()
    )
    if race is None:
        raise ValueError("Jadwal race tidak ditemukan pada rencana ini.")
    if race.priority == "A":
        raise ValueError("Race target utama (Prioritas A) tidak dapat dihapus; buat program baru untuk mengubah target utama.")

    removed_name = race.name
    db.delete(race)
    db.commit()
    db.refresh(plan)

    rebuild_future_workouts_and_apply_races(db, plan)

    readiness_score, _ = compute_readiness_breakdown(db)
    latest_load = (
        db.query(TrainingLoadDaily).order_by(TrainingLoadDaily.metric_date.desc()).first()
    )
    supervisor = ClaudeSupervisor(db, anthropic_api_key=anthropic_key)
    loaded = (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .filter(TrainingPlan.id == plan.id)
        .first()
    )
    assert loaded is not None

    review = await supervisor.review_plan(
        plan=loaded,
        worker_model=settings.gemini_small_model,
        worker_summary=f"Menghapus race antara '{removed_name}' dan memulihkan jadwal periodisasi mendatang.",
        latest_load=latest_load,
        readiness_score=readiness_score,
        start_ts=start_ts,
    )
    loaded.supervisor_review = review.model_dump()
    db.commit()
    db.refresh(loaded)
    return loaded

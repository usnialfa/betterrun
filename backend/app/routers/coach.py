from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.models import (
    AgentExecutionLog,
    CoachMessage,
    PlannedWorkout,
    TrainingPlan,
)
from app.schemas import (
    AgentExecutionLogOut,
    CoachChatRequest,
    CoachEvaluationOut,
    CoachMessageOut,
    PlanRaceCreateRequest,
    PlannedWorkoutOut,
    PlannedWorkoutUpdateRequest,
    TodayAdaptationOut,
    TrainingPlanCreateRequest,
    TrainingPlanOut,
)
from app.services.coach_orchestrator import (
    adapt_today_workouts,
    add_intermediate_race_and_adjust,
    coach_chat,
    evaluate_training_block,
    generate_supervised_hybrid_plan,
    remove_intermediate_race_and_rebalance,
)

router = APIRouter(prefix="/api/v1/coach", tags=["Multi-Agent Hybrid Coach"])


@router.get("/plans/active", response_model=TrainingPlanOut | None)
def get_active_plan(db: Session = Depends(get_db)) -> TrainingPlan | None:
    return (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .filter(TrainingPlan.status == "active")
        .order_by(TrainingPlan.id.desc())
        .first()
    )


@router.get("/plans", response_model=list[TrainingPlanOut])
def list_plans(db: Session = Depends(get_db)) -> list[TrainingPlan]:
    return (
        db.query(TrainingPlan)
        .options(selectinload(TrainingPlan.workouts), selectinload(TrainingPlan.races))
        .order_by(TrainingPlan.created_at.desc(), TrainingPlan.id.desc())
        .all()
    )


@router.post("/plans/generate", response_model=TrainingPlanOut)
async def generate_plan(
    payload: TrainingPlanCreateRequest,
    db: Session = Depends(get_db),
) -> TrainingPlan:
    try:
        return await generate_supervised_hybrid_plan(db, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/plans/{plan_id}/races", response_model=TrainingPlanOut)
async def add_plan_race(
    plan_id: int,
    payload: PlanRaceCreateRequest,
    db: Session = Depends(get_db),
) -> TrainingPlan:
    try:
        return await add_intermediate_race_and_adjust(db, plan_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/plans/{plan_id}/races/{race_id}", response_model=TrainingPlanOut)
async def delete_plan_race(
    plan_id: int,
    race_id: int,
    db: Session = Depends(get_db),
) -> TrainingPlan:
    try:
        return await remove_intermediate_race_and_rebalance(db, plan_id, race_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/workouts/{workout_id}", response_model=PlannedWorkoutOut)
def update_workout(
    workout_id: int,
    payload: PlannedWorkoutUpdateRequest,
    db: Session = Depends(get_db),
) -> PlannedWorkout:
    workout = db.get(PlannedWorkout, workout_id)
    if workout is None:
        raise HTTPException(status_code=404, detail="Sesi latihan tidak ditemukan.")

    if payload.status is not None:
        workout.status = payload.status
    if payload.coach_adaptation_note is not None:
        workout.coach_adaptation_note = payload.coach_adaptation_note

    db.commit()
    db.refresh(workout)
    return workout


@router.post("/today/adapt", response_model=TodayAdaptationOut)
async def adapt_today(db: Session = Depends(get_db)) -> TodayAdaptationOut:
    return await adapt_today_workouts(db)


@router.post("/evaluate", response_model=CoachEvaluationOut)
async def evaluate_block(
    days: int = Query(default=28, ge=7, le=180),
    db: Session = Depends(get_db),
) -> CoachEvaluationOut:
    return await evaluate_training_block(db, days=days)


@router.get("/chat", response_model=list[CoachMessageOut])
def get_chat_messages(db: Session = Depends(get_db)) -> list[CoachMessage]:
    return (
        db.query(CoachMessage)
        .order_by(CoachMessage.created_at.asc(), CoachMessage.id.asc())
        .all()
    )


@router.post("/chat", response_model=CoachMessageOut)
async def post_chat_message(
    payload: CoachChatRequest,
    db: Session = Depends(get_db),
) -> CoachMessage:
    return await coach_chat(db, payload.message)


@router.get("/logs", response_model=list[AgentExecutionLogOut])
def get_agent_logs(db: Session = Depends(get_db)) -> list[AgentExecutionLog]:
    return (
        db.query(AgentExecutionLog)
        .order_by(AgentExecutionLog.created_at.desc(), AgentExecutionLog.id.desc())
        .limit(30)
        .all()
    )

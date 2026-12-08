from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.schemas import TrainingPlanCreateRequest
from app.services.hybrid_planner_engine import generate_hybrid_plan


def _make_memory_db() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    return Session(engine)


def test_chosen_rest_days_are_strictly_respected():
    with _make_memory_db() as db:
        req = TrainingPlanCreateRequest(
            goal_type="half_marathon",
            weeks=6,
            run_days_per_week=4,
            strength_days_per_week=2,
            long_run_day=6,  # Sunday
            rest_days=[0, 4],  # Monday & Friday MUST be rest
        )
        plan = generate_hybrid_plan(db, req, start_date=date(2026, 12, 7))

        mon_fri_workouts = [w for w in plan.workouts if w.day_of_week in (0, 4)]
        assert len(mon_fri_workouts) == 12  # 2 rest days * 6 weeks
        assert all(w.domain == "rest" and w.workout_type == "rest" for w in mon_fri_workouts)

        # Should still schedule all 4 run days + 2 strength days on non-rest days
        week1 = [w for w in plan.workouts if w.week_number == 1]
        assert sum(1 for w in week1 if w.domain == "running") == 4
        assert sum(1 for w in week1 if w.domain in ("strength", "mobility")) == 2


def test_rest_days_validation_errors():
    with _make_memory_db() as db:
        with pytest.raises(ValueError, match="Long Run"):
            generate_hybrid_plan(
                db,
                TrainingPlanCreateRequest(
                    goal_type="10k",
                    weeks=4,
                    run_days_per_week=3,
                    strength_days_per_week=2,
                    long_run_day=6,
                    rest_days=[6],
                ),
            )

        with pytest.raises(ValueError, match="Hari lari"):
            generate_hybrid_plan(
                db,
                TrainingPlanCreateRequest(
                    goal_type="10k",
                    weeks=4,
                    run_days_per_week=5,
                    strength_days_per_week=2,
                    long_run_day=6,
                    rest_days=[0, 2, 4],  # 4 active days < 5 run days
                ),
            )

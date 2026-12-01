from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Activity, DailyHealthMetric, Insight, TrainingLoadDaily
from app.services.analytics_service import evaluate_activity, recompute_analytics_and_insights
from app.services.dedup import upsert_activity


def _make_memory_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def test_garmin_strava_deduplication_merges_activity():
    db = _make_memory_session()
    start = datetime(2026, 11, 20, 6, 0, 0, tzinfo=timezone.utc)

    upsert_activity(
        db,
        source="garmin",
        data={
            "garmin_activity_id": "g-1001",
            "sport_type": "running",
            "name": "Morning Run",
            "start_time": start,
            "duration_sec": 1800,
            "distance_m": 5000.0,
            "avg_hr": 152.0,
            "avg_cadence": 178.0,
            "training_load": 78.0,
        },
    )
    upsert_activity(
        db,
        source="strava",
        data={
            "strava_activity_id": "s-2002",
            "sport_type": "Run",
            "name": "Morning Tempo 5K",
            "start_time": start + timedelta(seconds=30),
            "duration_sec": 1805,
            "distance_m": 5030.0,
            "relative_effort": 65.0,
            "route_polyline": "abc123polyline",
        },
    )
    db.commit()

    rows = db.scalars(select(Activity)).all()
    assert len(rows) == 1
    merged = rows[0]
    assert merged.primary_source == "merged"
    assert merged.garmin_activity_id == "g-1001"
    assert merged.strava_activity_id == "s-2002"
    assert merged.name == "Morning Tempo 5K"
    assert merged.avg_cadence == 178.0
    assert merged.route_polyline == "abc123polyline"


def test_analytics_computes_ctl_atl_tsb_and_insights():
    db = _make_memory_session()
    today = date(2026, 11, 30)

    for i in range(28, -1, -1):
        d = today - timedelta(days=i)
        db.add(
            DailyHealthMetric(
                metric_date=d,
                sleep_duration_sec=8 * 3600 if i > 0 else 6 * 3600,
                sleep_score=84 if i > 0 else 65,
                resting_hr=50,
                hrv_overnight_ms=65.0 if i > 0 else 52.0,
                body_battery_highest=85,
            )
        )
        if i % 2 == 0:
            upsert_activity(
                db,
                source="garmin",
                data={
                    "garmin_activity_id": f"g-{d.isoformat()}",
                    "sport_type": "running",
                    "name": "Run",
                    "start_time": datetime.combine(d, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=6),
                    "duration_sec": 2400,
                    "distance_m": 7500.0,
                    "avg_pace_sec_km": 320.0,
                    "avg_hr": 150.0,
                    "training_load": 85.0,
                },
            )
    db.commit()

    result = recompute_analytics_and_insights(db)
    assert result["days_computed"] >= 29
    assert result["insights_created"] >= 1

    latest_load = db.scalar(select(TrainingLoadDaily).where(TrainingLoadDaily.metric_date == today))
    assert latest_load is not None
    assert latest_load.ctl > 0
    assert latest_load.atl > 0
    assert latest_load.readiness_index is not None

    insights = db.scalars(select(Insight).where(Insight.metric_date == today)).all()
    categories = {ins.category for ins in insights}
    assert "recovery" in categories
    assert "sleep" in categories


def test_evaluate_activity_returns_insights_and_recovery():
    db = _make_memory_session()
    start = datetime(2026, 11, 25, 6, 0, 0, tzinfo=timezone.utc)
    baseline = upsert_activity(
        db,
        source="garmin",
        data={
            "garmin_activity_id": "g-base-1",
            "sport_type": "running",
            "name": "Easy Run",
            "start_time": start - timedelta(days=3),
            "duration_sec": 2400,
            "distance_m": 7000.0,
            "avg_pace_sec_km": 342.0,
            "avg_hr": 148.0,
            "avg_cadence": 176.0,
            "training_load": 70.0,
        },
    )
    target = upsert_activity(
        db,
        source="garmin",
        data={
            "garmin_activity_id": "g-tempo-1",
            "sport_type": "running",
            "name": "Tempo 8K",
            "start_time": start,
            "duration_sec": 2360,
            "distance_m": 8000.0,
            "avg_pace_sec_km": 295.0,
            "avg_hr": 166.0,
            "avg_cadence": 180.0,
            "ground_contact_time_ms": 232.0,
            "vertical_oscillation_cm": 8.1,
            "training_effect_aerobic": 3.8,
            "training_load": 122.0,
        },
    )
    db.commit()
    assert baseline.id != target.id

    ev = evaluate_activity(db, target)
    assert ev["session_type"] == "Tempo / Threshold"
    assert ev["efficiency_factor"] is not None
    assert ev["efficiency_vs_30d_pct"] is not None
    assert ev["recovery_hours_estimate"] >= 24
    assert len(ev["highlights"]) >= 4

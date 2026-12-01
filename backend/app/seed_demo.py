"""Populate 30 days of realistic Garmin + Strava demo data for Betterrun testing."""

from datetime import date, datetime, timedelta, timezone
import random

from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models import DailyHealthMetric
from app.services.analytics_service import recompute_analytics_and_insights
from app.services.dedup import upsert_activity


def seed_demo_data(days: int = 35) -> None:
    init_db()
    rng = random.Random(42)
    today = date.today()
    db = SessionLocal()

    try:
        for i in range(days, -1, -1):
            d = today - timedelta(days=i)
            existing = db.scalar(select(DailyHealthMetric).where(DailyHealthMetric.metric_date == d))
            if not existing:
                sleep_sec = int(rng.uniform(6.4, 8.3) * 3600)
                hrv = round(rng.uniform(54.0, 74.0) + (2.0 if i < 7 else 0.0), 1)
                rhr = int(rng.uniform(48, 55))
                sleep_score = int(rng.uniform(72, 92))
                bb_high = int(rng.uniform(74, 96))
                stress = int(rng.uniform(22, 42))

                db.add(
                    DailyHealthMetric(
                        metric_date=d,
                        sleep_duration_sec=sleep_sec,
                        sleep_deep_sec=int(sleep_sec * 0.21),
                        sleep_light_sec=int(sleep_sec * 0.54),
                        sleep_rem_sec=int(sleep_sec * 0.22),
                        sleep_awake_sec=int(sleep_sec * 0.03),
                        sleep_score=sleep_score,
                        avg_spo2=round(rng.uniform(96.0, 99.0), 1),
                        avg_respiration_rpm=round(rng.uniform(13.5, 15.5), 1),
                        resting_hr=rhr,
                        min_hr=rhr - 3,
                        max_hr=int(rng.uniform(155, 184)),
                        hrv_overnight_ms=hrv,
                        hrv_status="BALANCED" if hrv >= 58 else "UNBALANCED",
                        body_battery_charged=int(rng.uniform(45, 72)),
                        body_battery_drained=int(rng.uniform(42, 68)),
                        body_battery_highest=bb_high,
                        body_battery_lowest=int(rng.uniform(18, 36)),
                        stress_avg=stress,
                        stress_max=int(rng.uniform(65, 92)),
                        steps=int(rng.uniform(7500, 16500)),
                        daily_distance_m=round(rng.uniform(5800, 14500), 1),
                        active_calories=int(rng.uniform(350, 950)),
                        bmr_calories=1680,
                        moderate_intensity_min=int(rng.uniform(15, 55)),
                        vigorous_intensity_min=int(rng.uniform(10, 40)),
                        floors_climbed=round(rng.uniform(4, 16), 1),
                        vo2max=round(51.5 + (days - i) * 0.04, 1),
                        training_readiness=int(rng.uniform(65, 92)),
                        training_status="PRODUCTIVE",
                    )
                )

            # Create 4-5 running sessions per week
            if d.weekday() in (0, 2, 4, 5, 6) and (d.weekday() != 5 or i % 2 == 0):
                workout_map = {
                    0: ("Easy Recovery Run", 6500, 345, 142, 62.0),
                    2: ("Tempo Threshold 8K", 8500, 295, 166, 118.0),
                    4: ("Easy Aerobic Run", 7200, 338, 145, 70.0),
                    5: ("Strides & Cadence", 5500, 320, 152, 68.0),
                    6: ("Sunday Long Run", 15000, 335, 154, 155.0),
                }
                name, dist_m, pace_s, hr_avg, load_val = workout_map[d.weekday()]
                dist_m = round(dist_m * rng.uniform(0.92, 1.08), 1)
                pace_s = round(pace_s * rng.uniform(0.97, 1.03), 1)
                duration_s = int((dist_m / 1000.0) * pace_s)
                start_dt = datetime.combine(d, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=6, minutes=15)

                # Simulate Garmin record
                upsert_activity(
                    db,
                    source="garmin",
                    data={
                        "garmin_activity_id": f"demo-garmin-{d.isoformat()}",
                        "sport_type": "running",
                        "name": name,
                        "start_time": start_dt,
                        "duration_sec": duration_s,
                        "moving_time_sec": duration_s - 15,
                        "distance_m": dist_m,
                        "elevation_gain_m": round(rng.uniform(25, 140), 1),
                        "calories": int(dist_m / 1000.0 * 65),
                        "avg_pace_sec_km": pace_s,
                        "avg_hr": round(hr_avg + rng.uniform(-3, 3), 1),
                        "max_hr": int(hr_avg + rng.uniform(12, 22)),
                        "avg_cadence": round(rng.uniform(172, 182), 1),
                        "avg_power_w": round(rng.uniform(265, 335), 1),
                        "stride_length_cm": round(rng.uniform(102, 118), 1),
                        "ground_contact_time_ms": round(rng.uniform(228, 252), 1),
                        "vertical_oscillation_cm": round(rng.uniform(7.8, 9.2), 1),
                        "training_effect_aerobic": round(rng.uniform(2.8, 4.3), 1),
                        "training_effect_anaerobic": round(rng.uniform(0.4, 2.2), 1),
                        "training_load": round(load_val * rng.uniform(0.9, 1.12), 1),
                        "vo2max_estimate": round(51.5 + (days - i) * 0.04, 1),
                    },
                )

                # Simulate matching Strava auto-synced workout (deduplicated into "merged")
                upsert_activity(
                    db,
                    source="strava",
                    data={
                        "strava_activity_id": f"demo-strava-{d.isoformat()}",
                        "sport_type": "Run",
                        "name": f"{name} 🏃",
                        "start_time": start_dt + timedelta(seconds=12),
                        "duration_sec": duration_s + 5,
                        "moving_time_sec": duration_s - 15,
                        "distance_m": dist_m * 1.005,
                        "relative_effort": round(load_val * 0.85, 1),
                    },
                )

        db.commit()
        stats = recompute_analytics_and_insights(db)
        print(f"Seeded Betterrun demo data: {stats}")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_data()

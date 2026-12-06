from datetime import date, timedelta

from .models import PatientProfile
from .schemas import PregnancyStatus

MILESTONES = [(4, "Pregnancy confirmed – begin prenatal care"), (8, "First prenatal visit window"), (12, "End of first trimester – dating scan window"),
              (20, "Anatomy scan window"), (24, "Glucose screening window (as advised by your doctor)"), (28, "Third trimester begins"),
              (36, "Weekly check-ups usually begin"), (40, "Estimated due date")]


def compute_due_date(lmp: date) -> date:
    return lmp + timedelta(days=280)  # Naegele's rule


def pregnancy_status(p: PatientProfile, today: date | None = None) -> PregnancyStatus:
    today = today or date.today()
    if p.delivery_date:
        return PregnancyStatus(stage="postpartum", postpartum_weeks=max(0, (today - p.delivery_date).days // 7))
    if not p.last_menstrual_period:
        return PregnancyStatus(stage="unknown")
    days = (today - p.last_menstrual_period).days
    week = max(0, days // 7)
    tri = 1 if week < 14 else 2 if week < 28 else 3
    due = p.expected_due_date or compute_due_date(p.last_menstrual_period)
    milestone = next((m for w, m in MILESTONES if w >= week), None)
    return PregnancyStatus(stage="pregnant", week=week, trimester=tri, days_to_due=(due - today).days,
                           progress_pct=min(100, round(days / 280 * 100)), milestone=milestone)

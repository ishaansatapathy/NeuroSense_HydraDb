"""
Clinic dashboard (plan task 30): one row per patient with the alerts a therapist should look at first.

Every alert is an explicit, documented rule, not a model. Thresholds match the rest of the app: strain >= 0.55 is
where the rehab recommender's safety rule lowers difficulty.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

HIGH_STRAIN = 0.55           # same threshold as rehab_recommender.apply_frustration
RECENT_SESSIONS = 3          # "recent" averages and strain checks look at this many sessions
INACTIVE_DAYS = 7
TREND_WINDOW = 5

LEVEL_ORDER = {"alert": 0, "warn": 1, "info": 2}


def trend(match_pcts: list[float]) -> str:
    """Same rule as /api/rehab/progress: compare the first and last of the last five sessions."""
    recent = match_pcts[-TREND_WINDOW:]
    if len(recent) < 2:
        return "not_enough_data"
    if recent[-1] < recent[0] - 3:
        return "declining"
    if abs(recent[-1] - recent[0]) < 3:
        return "stable"
    return "improving"


def parse_time(value: Any) -> datetime | None:
    """ISO strings from either store; naive ones (the file store writes local time) are read as local time."""
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.fromisoformat(value)
    except ValueError:
        return None
    return t.astimezone(timezone.utc) if t.tzinfo else t.astimezone().astimezone(timezone.utc)


def patient_row(patient: dict[str, Any], data: dict[str, Any], now: datetime,
                therapist_names: dict[str, str] | None = None) -> dict[str, Any]:
    scan = data.get("latest_scan")
    sums = data.get("summaries") or []
    recent = sums[-RECENT_SESSIONS:]
    match_pcts = [round(float(s.get("avg_match") or 0) * 100, 1) for s in sums]
    last_at = parse_time(sums[-1]["started_at"]) if sums else None
    days_since = (now - last_at).days if last_at else None

    scan_view = None
    alerts: list[dict[str, str]] = []
    if scan:
        cls = scan.get("classification") or {}
        scan_view = {
            "scan_id": scan.get("scan_id"),
            "label": scan.get("predicted_class"),
            "uploaded_at": scan.get("uploaded_at"),
            "needs_review": bool(cls.get("uncertain")),
            "p_stroke": cls.get("p_stroke"),
        }
        if scan_view["needs_review"]:
            alerts.append({"code": "scan_review", "level": "alert",
                           "text": "Latest scan result needs a clinician's review (the model was less than 80% sure)."})
    else:
        alerts.append({"code": "no_scan", "level": "info", "text": "No brain scan uploaded yet."})

    peak_strain = max((float(s.get("avg_frustration") or 0) for s in recent), default=0.0)
    if peak_strain >= HIGH_STRAIN:
        alerts.append({"code": "high_strain", "level": "warn",
                       "text": f"High strain ({peak_strain:.0%}) in one of the last {len(recent)} sessions."})
    t = trend(match_pcts)
    if t == "declining":
        alerts.append({"code": "declining", "level": "warn", "text": "Hand-pose match is falling across recent sessions."})
    if days_since is not None and days_since >= INACTIVE_DAYS:
        alerts.append({"code": "inactive", "level": "info", "text": f"No completed session for {days_since} days."})
    if scan and not sums:
        alerts.append({"code": "no_sessions", "level": "info", "text": "Scanned, but no completed exercise session yet."})

    alerts.sort(key=lambda a: LEVEL_ORDER[a["level"]])
    therapist_id = patient.get("therapist_id")
    return {
        "id": patient["id"],
        "name": patient.get("name") or "",
        "therapist_id": therapist_id,
        "therapist_name": (therapist_names or {}).get(therapist_id or "", None),
        "latest_scan": scan_view,
        "sessions": len(sums),
        "last_session_at": last_at.isoformat() if last_at else None,
        "days_since_session": days_since,
        "recent_match_pct": round(sum(match_pcts[-RECENT_SESSIONS:]) / len(recent), 1) if recent else None,
        "recent_peak_strain": round(peak_strain, 3) if recent else None,
        "trend": t,
        "alerts": alerts,
    }


def build_overview(patients: list[dict[str, Any]], data: dict[str, dict[str, Any]], now: datetime | None = None,
                   therapist_names: dict[str, str] | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    rows = [patient_row(p, data.get(p["id"], {}), now, therapist_names) for p in patients]
    # Patients needing attention first: most severe alert, then number of alerts, then name.
    rows.sort(key=lambda r: (min((LEVEL_ORDER[a["level"]] for a in r["alerts"]), default=9), -len(r["alerts"]),
                             (r["name"] or r["id"]).lower()))
    counts: dict[str, int] = {}
    for r in rows:
        for a in r["alerts"]:
            counts[a["code"]] = counts.get(a["code"], 0) + 1
    active = sum(1 for r in rows if r["days_since_session"] is not None and r["days_since_session"] < INACTIVE_DAYS)
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "totals": {
            "patients": len(rows),
            "active_last_7_days": active,
            "needing_attention": sum(1 for r in rows if any(a["level"] in ("alert", "warn") for a in r["alerts"])),
            "sessions": sum(r["sessions"] for r in rows),
        },
        "alert_counts": counts,
        "patients": rows,
        "rules": {"high_strain": HIGH_STRAIN, "inactive_days": INACTIVE_DAYS, "recent_sessions": RECENT_SESSIONS},
    }

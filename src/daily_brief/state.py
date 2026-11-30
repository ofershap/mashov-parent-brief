"""סמן ריצה אחרונה מוצלחת: אידמפוטנטות וסימון "חדש" להודעות.

קובץ JSON מקומי (ברירת מחדל out/state.json). נכתב רק אחרי הפקה מוצלחת.
הודעות שתאריכן אחרי הריצה האחרונה המוצלחת מסומנות 🆕; ריצה חוזרת על אותם
נתונים לא מייצרת "חדש" כפול. קובץ המצב נשאר אצל המשתמש.

ציונים וחיזוקים: מפתחות שכבר דווחו נשמרים ב-"seen" כדי שכל ציון יוצג פעם אחת
בלבד. בריצה הראשונה הציונים הקיימים נרשמים כבסיס ולא מוצגים (אין הצפה).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def load_last_success(path: Path) -> datetime | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return datetime.fromisoformat(raw["last_success"])
    except (OSError, ValueError, KeyError):
        return None


def load_seen(path: Path) -> set[str] | None:
    """מפתחות ציונים/חיזוקים שכבר דווחו. None = אין מצב קודם (ריצה ראשונה)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        seen = raw["seen"]
        return {str(item) for item in seen} if isinstance(seen, list) else None
    except (OSError, ValueError, KeyError):
        return None


def save_success(path: Path, seen: set[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {"last_success": datetime.now(timezone.utc).isoformat()}
    if seen is not None:
        data["seen"] = sorted(seen)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def keep_new_only(kids, seen_before: set[str] | None) -> set[str]:
    """משאיר לכל ילד רק ציונים/חיזוקים שטרם דווחו ומחזיר את קבוצת המפתחות המעודכנת.

    seen_before=None (ריצה ראשונה): הכול נרשם כבסיס ולא מוצג. המפתחות נשמרים
    כ-hash קצר של שם הילד + סוג + הפריט, לא בטקסט גלוי.
    """
    seen_now: set[str] = set(seen_before or ())
    for kid in kids:
        for attr in ("grades", "praise"):
            fresh = []
            for item in getattr(kid, attr):
                digest = hashlib.sha256(f"{kid.name}|{attr}|{item.key}".encode("utf-8")).hexdigest()[:16]
                if seen_before is not None and digest not in seen_before:
                    fresh.append(item)
                seen_now.add(digest)
            setattr(kid, attr, fresh)
    return seen_now

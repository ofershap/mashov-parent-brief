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


def load_seen(path: Path) -> dict[str, str] | None:
    """זהות פריט (hash) -> hash של ערך הגרסה שדווח. None = אין מצב קודם (ריצה ראשונה)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        seen = raw["seen"]
        if isinstance(seen, dict):
            return {str(k): str(v) for k, v in seen.items()}
        return None  # פורמט ישן/זר: מתייחסים כריצה ראשונה (בסיס חדש, בלי הצפה)
    except (OSError, ValueError, KeyError):
        return None


def save_success(path: Path, seen: dict[str, str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {"last_success": datetime.now(timezone.utc).isoformat()}
    if seen is not None:
        data["seen"] = dict(sorted(seen.items()))
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def keep_new_only(kids, seen_before: dict[str, str] | None) -> dict[str, str]:
    """משאיר לכל ילד רק פריטים חדשים או ששונה ערכם, ומחזיר את המצב המעודכן.

    זהות הפריט (שם ילד + סוג + key) נפרדת מערך הגרסה (הציון). פריט עם זהות מוכרת
    וערך זהה לא מוצג שוב. זהות מוכרת עם ערך שונה מוצגת פעם אחת כעדכון
    (item.updated=True), בלי להציג את הערך הישן. seen_before=None (ריצה ראשונה):
    הכול נרשם כבסיס ולא מוצג. כל המפתחות נשמרים כ-hash קצר, לא בטקסט גלוי.
    """
    seen_now: dict[str, str] = dict(seen_before or {})
    for kid in kids:
        for attr in ("grades", "praise"):
            fresh = []
            for item in getattr(kid, attr):
                ident = _h(f"{kid.name}|{attr}|{item.key}")
                rev = _h(getattr(item, "revision", ""))
                if seen_before is not None:
                    old = seen_before.get(ident)
                    if old is None:
                        fresh.append(item)
                    elif old != rev:
                        item.updated = True
                        fresh.append(item)
                seen_now[ident] = rev
            setattr(kid, attr, fresh)
    return seen_now

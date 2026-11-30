"""מודל הנתונים המשותף לבריף היומי.

כל מתאם (מקור) ממלא את אותם טיפוסים, כך שהמעצב ושאר הזרימה לא תלויים
במקור הספציפי. זה החלק הדטרמיניסטי: בלי בוט, בלי שיקול דעת.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Lesson:
    time: str          # "08:00"
    subject: str
    teacher: str = ""
    room: str = ""


@dataclass
class Homework:
    subject: str
    title: str
    due: str = ""      # "3.11" או ""; רק אם המקור מספק מועד הגשה אמיתי
    given: str = ""    # "29.10.2026" — תאריך מתן, כפי שהמקור מספק


@dataclass
class SchoolEvent:
    title: str
    note: str = ""
    date: str = ""     # DD.MM.YYYY או "" אם המקור לא סיפק


@dataclass
class Grade:
    subject: str
    score: str         # הציון כפי שהמקור מספק, כמחרוזת (למשל "92")
    title: str = ""    # שם המבחן/המטלה אם קיים
    date: str = ""     # DD.MM.YYYY או "" אם המקור לא סיפק
    key: str = ""      # זהות המטלה (מקצוע+שם+תאריך), בלי הציון: יציבה גם כשהציון משתנה
    revision: str = ""  # ערך הגרסה (הציון עצמו); שינוי בו עם אותו key = עדכון
    updated: bool = False  # נקבע בזמן הסינון: ציון שהשתנה, לא ציון חדש


@dataclass
class Praise:
    """רשומת התנהגות שהוגדרה לאיסוף (חיזוק חיובי, ואופציונלית שלילי/הערה)."""
    title: str         # סוג הרישום כפי שמשו״ב מציגה
    category: str = "praise"  # praise | negative | remark
    subject: str = ""
    teacher: str = ""
    date: str = ""
    key: str = ""


@dataclass
class SchoolMessage:
    sender: str
    subject: str
    date: str = ""
    has_attachment: bool = False
    is_new: bool = False


@dataclass
class CalendarEvent:
    title: str
    date: str          # DD.MM.YYYY (מועד ראשון; גם לאירוע חוזר)
    source: str = "יומן"
    rrule: str = ""    # RRULE גולמי אם נתמך (DAILY/WEEKLY פשוט), אחרת ""
    exdates: tuple = ()  # תאריכי ISO מוחרגים (EXDATE)


@dataclass
class SourceConflict:
    title: str
    date_a: str
    source_a: str
    date_b: str
    source_b: str


@dataclass
class SourceStatus:
    name: str
    ok: bool
    detail: str = ""   # סיבת כשל/חלקיות, בעברית קצרה


@dataclass
class KidBrief:
    name: str
    lessons: list[Lesson] = field(default_factory=list)
    homework: list[Homework] = field(default_factory=list)
    events: list[SchoolEvent] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    grades: list[Grade] = field(default_factory=list)    # רק ציונים חדשים; אופציונלי (MASHOV_GRADES=1)
    praise: list[Praise] = field(default_factory=list)   # רק חיזוקים חדשים; אופציונלי (MASHOV_BEHAVIOR=1)


@dataclass
class DayBrief:
    date: str          # "1.11.2026"
    weekday_he: str    # "ראשון"
    kids: list[KidBrief] = field(default_factory=list)
    messages: list[SchoolMessage] = field(default_factory=list)
    calendar_events: list[CalendarEvent] = field(default_factory=list)
    conflicts: list[SourceConflict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sources: list[SourceStatus] = field(default_factory=list)


WEEKDAYS_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def weekday_he(date_str: str) -> str:
    """'3.11.2026' -> 'שלישי', מחושב מלוח השנה האמיתי. בלתי תקין -> ''."""
    from datetime import date as _date
    try:
        day, month, year = (int(part) for part in date_str.split("."))
        return WEEKDAYS_HE[_date(year, month, day).weekday()]
    except (ValueError, AttributeError):
        return ""

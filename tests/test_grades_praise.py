"""ציונים וחיזוקים: מיפוי, נכשל סגור, "חדש פעם אחת", ועיצוב. נתונים בדויים בלבד."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from daily_brief.collectors import demo
from daily_brief.collectors.mashov import CollectorError, map_grades, map_praise
from daily_brief.formatters import format_brief
from daily_brief.models import Grade, KidBrief, Praise
from daily_brief.state import keep_new_only, load_seen, save_success

FIX = Path(__file__).resolve().parent / "fixtures"


def _load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


class GradesMappingTest(unittest.TestCase):
    def test_maps_scores_and_skips_entries_without_score(self):
        grades = map_grades("נועה", _load("mashov_grades.json"))
        self.assertEqual([g.score for g in grades], ["92", "87.5"])
        self.assertEqual(grades[0].subject, "מתמטיקה")
        self.assertEqual(grades[0].title, "בוחן פרק 3")
        self.assertEqual(grades[0].date, "2.11.2030")

    def test_zero_is_a_real_score(self):
        grades = map_grades("נועה", [{"subject": "ספורט", "grade": 0, "date": "2030-01-01T00:00:00"}])
        self.assertEqual([g.score for g in grades], ["0"])

    def test_identity_is_the_assessment_not_row_order(self):
        rows = [
            {"subject": "מתמטיקה", "event": "בוחן א", "date": "2030-11-02T00:00:00", "grade": 90},
            {"subject": "מתמטיקה", "event": "בוחן ב", "date": "2030-11-02T00:00:00", "grade": 90},
        ]
        a = map_grades("נועה", rows)
        b = map_grades("נועה", list(reversed(rows)))
        self.assertEqual(len({g.key for g in a}), 2)
        self.assertEqual({g.key for g in a}, {g.key for g in b})

    def test_wrong_envelope_fails_closed(self):
        with self.assertRaises(CollectorError):
            map_grades("נועה", {"grades": []})

    def test_no_readable_score_fails_closed(self):
        with self.assertRaises(CollectorError):
            map_grades("נועה", [{"subject": "מתמטיקה", "weird": 1}])

    def test_empty_list_is_fine(self):
        self.assertEqual(map_grades("נועה", []), [])


class PraiseMappingTest(unittest.TestCase):
    def test_only_positive_reinforcement_is_kept(self):
        praise = map_praise("עמית", _load("mashov_behave.json"))
        self.assertEqual(len(praise), 1)
        self.assertEqual(praise[0].title, "חיזוק חיובי")
        self.assertEqual(praise[0].teacher, "המורה שרה")

    def test_generic_positive_words_are_not_praise(self):
        rows = [{"type": "התנהגות חיובית מאוד", "subject": "עברית", "date": "2030-11-02T00:00:00"},
                {"type": "positive remark", "subject": "עברית", "date": "2030-11-02T00:00:00"}]
        self.assertEqual(map_praise("עמית", rows), [])

    def test_exact_type_override(self):
        rows = [{"type": "עידוד", "subject": "עברית", "date": "2030-11-02T00:00:00"}]
        self.assertEqual(len(map_praise("עמית", rows, {"praise": frozenset({"עידוד"})})), 1)

    def test_record_without_readable_type_fails_closed(self):
        with self.assertRaises(CollectorError):
            map_praise("עמית", [{"subject": "עברית"}])

    def test_presence_and_praise_same_day_subject_lesson_stay_separate(self):
        rows = [
            {"type": "נוכח", "subject": "עברית", "reporter": "המורה שרה", "date": "2030-11-02T00:00:00", "lesson": 2},
            {"type": "חיזוק חיובי", "subject": "עברית", "reporter": "המורה שרה", "date": "2030-11-02T00:00:00", "lesson": 2},
            {"type": "חיזוק חיובי", "subject": "עברית", "reporter": "המורה שרה", "date": "2030-11-02T00:00:00", "lesson": 3},
        ]
        praise = map_praise("עמית", rows)
        self.assertEqual(len(praise), 2)  # נוכחות לא נספרת
        self.assertEqual(len({p.key for p in praise}), 2)  # שיעור שונה = אירוע שונה

    def test_wrong_envelope_fails_closed(self):
        with self.assertRaises(CollectorError):
            map_praise("עמית", "oops")


class NewOnceTest(unittest.TestCase):
    def _kids(self):
        return [KidBrief(name="נועה", grades=[Grade("מתמטיקה", "92", "בוחן", "2.11.2030", "k1")],
                         praise=[Praise("חיזוק חיובי", key="p1")])]

    def test_first_run_records_baseline_without_showing(self):
        kids = self._kids()
        seen = keep_new_only(kids, None)
        self.assertEqual(kids[0].grades, [])
        self.assertEqual(kids[0].praise, [])
        self.assertEqual(len(seen), 2)

    def test_second_run_shows_only_new_item_once(self):
        seen = keep_new_only(self._kids(), None)
        kids = self._kids()
        kids[0].grades.append(Grade("מדעים", "95", "", "3.11.2030", "k2"))
        seen2 = keep_new_only(kids, seen)
        self.assertEqual([g.score for g in kids[0].grades], ["95"])
        kids_again = self._kids()
        kids_again[0].grades.append(Grade("מדעים", "95", "", "3.11.2030", "k2"))
        keep_new_only(kids_again, seen2)
        self.assertEqual(kids_again[0].grades, [])

    def test_changed_score_for_same_assessment_is_one_labeled_update(self):
        base = [Grade("מתמטיקה", "80", "בוחן", "2.11.2030", "מתמטיקה|בוחן|2.11.2030", revision="80")]
        seen = keep_new_only([KidBrief(name="נועה", grades=base)], None)
        # אותו מבחן, ציון תוקן: הצגה אחת כעדכון, לא כציון חדש ולא כפילות עם הישן
        fixed = KidBrief(name="נועה", grades=[Grade("מתמטיקה", "85", "בוחן", "2.11.2030", "מתמטיקה|בוחן|2.11.2030", revision="85")])
        seen2 = keep_new_only([fixed], seen)
        self.assertEqual([(g.score, g.updated) for g in fixed.grades], [("85", True)])
        self.assertIn("🔄 *ציון עודכן:* מתמטיקה: 85", format_brief(_brief_with(fixed)))
        again = KidBrief(name="נועה", grades=[Grade("מתמטיקה", "85", "בוחן", "2.11.2030", "מתמטיקה|בוחן|2.11.2030", revision="85")])
        keep_new_only([again], seen2)
        self.assertEqual(again.grades, [])

    def test_unchanged_regrade_is_silent_and_new_assessment_is_new(self):
        k = lambda *g: KidBrief(name="נועה", grades=list(g))
        a = Grade("מתמטיקה", "80", "בוחן", "2.11.2030", "m|b|2", revision="80")
        seen = keep_new_only([k(a)], None)
        a2 = Grade("מתמטיקה", "80", "בוחן", "2.11.2030", "m|b|2", revision="80")
        b = Grade("מדעים", "70", "דוח", "3.11.2030", "s|r|3", revision="70")
        kid = k(a2, b)
        keep_new_only([kid], seen)
        self.assertEqual([(g.subject, g.updated) for g in kid.grades], [("מדעים", False)])

    def test_same_grade_for_two_kids_is_not_merged(self):
        a = KidBrief(name="א", grades=[Grade("מתמטיקה", "90", key="same")])
        seen = keep_new_only([a], None)
        b = KidBrief(name="ב", grades=[Grade("מתמטיקה", "90", key="same")])
        keep_new_only([b], seen)
        self.assertEqual(len(b.grades), 1)

    def test_state_roundtrip_keeps_hashes_not_plain_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            self.assertIsNone(load_seen(path))
            save_success(path, keep_new_only(self._kids(), None))
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("מתמטיקה", raw)
            self.assertEqual(len(load_seen(path)), 2)

    def test_old_list_state_is_treated_as_first_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text('{"seen": ["a", "b"]}', encoding="utf-8")
            self.assertIsNone(load_seen(path))


def _brief_with(kid):
    brief = demo.collect()
    brief.kids = [kid]
    return brief


class BehaviorCategoriesTest(unittest.TestCase):
    ROWS = [
        {"type": "חיזוק חיובי", "subject": "עברית", "date": "2030-11-02T00:00:00", "lesson": 1},
        {"type": "נוכח", "subject": "עברית", "date": "2030-11-02T00:00:00", "lesson": 1},
        {"type": "חיסור", "subject": "מתמטיקה", "date": "2030-11-02T00:00:00", "lesson": 2},
        {"type": "איחור", "subject": "מדעים", "date": "2030-11-02T00:00:00", "lesson": 3},
        {"type": "ציוד לא הובא", "subject": "ספורט", "date": "2030-11-02T00:00:00", "lesson": 4},
        {"type": "הערה על שיעור", "subject": "אנגלית", "date": "2030-11-02T00:00:00", "lesson": 5},
    ]

    def test_default_collects_only_positive_reinforcement(self):
        out = map_praise("עמית", self.ROWS, {"praise": frozenset({"חיזוק חיובי"}), "negative": frozenset(), "remark": frozenset()})
        self.assertEqual([(p.category, p.title) for p in out], [("praise", "חיזוק חיובי")])

    def test_unconfigured_categories_collect_nothing_not_guessed(self):
        out = map_praise("עמית", self.ROWS)  # סביבה ריקה: רק ברירת המחדל המוכרת
        self.assertEqual([p.category for p in out], ["praise"])

    def test_remark_and_negative_only_when_configured_exactly(self):
        cats = {"praise": frozenset({"חיזוק חיובי"}), "negative": frozenset({"ציוד לא הובא"}), "remark": frozenset({"הערה על שיעור"})}
        out = map_praise("עמית", self.ROWS, cats)
        self.assertEqual(sorted(p.category for p in out), ["negative", "praise", "remark"])
        # נוכחות/חיסור/איחור לא מומרים לשלילי בשום מצב
        self.assertFalse({"נוכח", "חיסור", "איחור"} & {p.title for p in out})

    def test_category_icons_in_format(self):
        kid = KidBrief(name="עמית", praise=[Praise("הערה על שיעור", category="remark", subject="אנגלית"),
                                             Praise("ציוד לא הובא", category="negative", subject="ספורט")])
        text = format_brief(_brief_with(kid))
        self.assertIn("✏️ *הערה על שיעור:* ב", text)
        self.assertIn("⚠️ *ציוד לא הובא:* ב", text)


class FormatTest(unittest.TestCase):
    def setUp(self):
        self.text = format_brief(demo.collect())

    def test_grade_and_praise_lines(self):
        self.assertIn("🆕 *ציון חדש:* מדעים: 94 (בוחן), 31.10.2026", self.text)
        self.assertIn("🌟 *חיזוק חיובי:* בעברית, המורה שרה (31.10.2026)", self.text)

    def test_blank_line_between_every_line_in_a_kid_block(self):
        lines = self.text.split("\n")
        start = lines.index("📘 *נועה*")
        block = lines[start:start + 7]
        self.assertEqual(block[1], "")
        self.assertTrue(block[2].startswith("🕐"))
        self.assertEqual(block[3], "")
        self.assertTrue(block[4].startswith("📚"))

    def test_each_kid_starts_with_a_different_emoji(self):
        self.assertIn("📘 *נועה*", self.text)
        self.assertIn("📗 *עמית*", self.text)

    def test_kid_emojis_are_gender_neutral(self):
        for banned in ("👧", "👦", "👨", "👩", "🚹", "🚺"):
            self.assertNotIn(banned, self.text)

    def test_no_grade_lines_when_none(self):
        brief = demo.collect()
        for kid in brief.kids:
            kid.grades, kid.praise = [], []
        out = format_brief(brief)
        self.assertNotIn("ציון חדש", out)
        self.assertNotIn("🌟", out)


if __name__ == "__main__":
    unittest.main()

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
        self.assertEqual(len(map_praise("עמית", rows, frozenset({"עידוד"}))), 1)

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

import datetime as dt
import json
import unittest
from unittest.mock import Mock, patch
import briefing as b

class BriefingTests(unittest.TestCase):
    def setUp(self):
        b.AI_CALLS = 0
        b.PROVIDER_STATS.clear()
        b.PROVIDER_COOLDOWN.clear()

    def row(self, i=0):
        return {"id": i, "category": b.CATEGORIES[0], "summary": ["핵심 내용 확인"], "exclusive": False, "river": False, "kim": False, "case": ""}

    def test_validate_ids_and_summary(self):
        self.assertEqual(b.validate_rows({"items": [self.row(1), self.row()]}, 2)[0]["id"], 0)
        with self.assertRaises(ValueError):
            b.validate_rows({"items": [self.row(), self.row()]}, 2)
        with self.assertRaises(ValueError):
            b.validate_rows({"items": [{**self.row(), "summary": "invalid"}]}, 1)

    def test_excluded_no_summary(self):
        row = {**self.row(), "category": "제외", "summary": []}
        self.assertEqual(b.validate_rows({"items": [row]}, 1), [row])

    def test_fallback_on_invalid_response(self):
        google = Mock()
        google.json.return_value = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}
        groq = Mock()
        groq.json.return_value = {"choices": [{"message": {"content": json.dumps({"items": [self.row()]})}}]}
        with patch.dict(b.os.environ, {"GEMINI_API_KEY": "test", "GROQ_API_KEY": "test"}):
            with patch.object(b, "request", side_effect=[google, groq]):
                self.assertEqual(b.classify([{"title": "test"}]), [self.row()])
        self.assertEqual(b.PROVIDER_STATS["Gemini invalid AI object"], 1)
        self.assertEqual(b.PROVIDER_STATS["Groq OK"], 1)

    def test_split_failed_batch(self):
        def fake(batch):
            if len(batch) > 1:
                raise ValueError("incomplete AI batch")
            return [self.row()]
        with patch.dict(b.os.environ, {"GEMINI_API_KEY": "test"}):
            with patch.object(b, "classify", side_effect=fake):
                rows, errors = b.classify_with_recovery([{"title": "a"}, {"title": "b"}])
        self.assertEqual(len(rows), 2)
        self.assertEqual(errors, 0)

    def test_targets_do_not_write_hub(self):
        n = b.Notion.__new__(b.Notion)
        n.page = "hub"
        def child(name, bid):
            return {"type": "child_page", "id": bid, "child_page": {"title": name}}
        def heading(name, bid):
            return {"type": "heading_1", "id": bid, "heading_1": {"rich_text": [{"plain_text": name}]}}
        data = {"hub": [child("2026년 12월 뉴스브리핑", "month"), child(b.RIVER, "rp"), child(b.KIM, "kp")],
                "rp": [heading(b.RIVER, "r")], "kp": [heading(b.KIM, "k")], "month": []}
        n.children = lambda bid: data[bid]
        self.assertEqual(n.targets(dt.date(2026, 12, 13)), ("month", "r", "k"))
        with self.assertRaisesRegex(RuntimeError, "missing monthly page"):
            n.targets(dt.date(2027, 1, 1))

    def test_log_does_not_expose_payload(self):
        self.assertEqual(b.safe_error(RuntimeError("HTTP 429")), "HTTP 429")
        self.assertEqual(b.safe_error(RuntimeError("private payload secret")), "RuntimeError")

if __name__ == "__main__":
    unittest.main()

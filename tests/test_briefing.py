import datetime as dt
import json
import unittest
from unittest.mock import Mock, patch
import briefing as b

class BriefingTests(unittest.TestCase):
    def setUp(self):
        b.AI_CALLS = 0
        b.GEMINI_MODEL = "test-flash-lite"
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

    def test_public_report(self):
        import tempfile
        from pathlib import Path
        row = {"title":"<검증 기사>", "media":"매체", "time":"2026-12-12T12:00:00+09:00",
               "url":"https://www.yna.co.kr/view/TEST","category":b.CATEGORIES[0],
               "summary":["공개 기사 요약"],"exclusive":True,"kim":False,"case":"","status":"시험"}
        report = {"window":"test","mode":"dry-run","status":"부분 완료","metrics":{},
                  "articles":[row],"pending":[],"sources":[]}
        with tempfile.TemporaryDirectory() as d:
            b.render_report(report, Path(d))
            content = (Path(d)/"briefing.html").read_text(encoding="utf-8")
            self.assertIn("&lt;검증 기사&gt;",content)
            self.assertIn("https://www.yna.co.kr/view/TEST",content)
            self.assertIn("공개 기사 요약",content)
            self.assertEqual(json.loads((Path(d)/"briefing.json").read_text())["articles"],[row])

    def test_gemini_model_discovery(self):
        b.GEMINI_MODEL = None
        response = Mock()
        response.json.return_value = {"models":[{"name":"models/gemini-3.5-flash-lite",
                                        "supportedGenerationMethods":["generateContent"]}]}
        with patch.object(b,"request",return_value=response):
            self.assertEqual(b.gemini_model("test"),"gemini-3.5-flash-lite")

    def test_shortlist_removes_navigation_and_weekly_roundup(self):
        rows=[{"url":"https://news.sbs.co.kr/news/newsMain.do","title":"정치","feed":"SBS"},
              {"url":"https://www.newsis.com/view/NISX20261211_0003905698","title":"사진으로 보는 일주일 [뉴시스Pic]","feed":"뉴시스"},
              {"url":"https://www.yna.co.kr/view/AKR20261211164800004","title":"특검 수사 결과 발표","feed":"연합뉴스"}]
        self.assertEqual(b.shortlist_candidates(rows),[rows[2]])

    def test_choose_core_caps_and_prioritizes(self):
        items=[]
        for i in range(6):
            a={"url":f"https://www.yna.co.kr/view/AKR{i}","title":"정부 정책 발표",
               "time":f"2026-12-12T06:0{i}:00+09:00","exclusive":False}
            row={**self.row(),"priority":i%5+1,"event":f"구체적 정책 발표 {i}"}
            items.append((a,row,b.CATEGORIES[0]))
        chosen=b.choose_core(items)
        self.assertEqual(len(chosen),3)
        self.assertEqual(sorted(row["priority"] for _,row,_ in chosen),[3,4,5])
        self.assertEqual(b.choose_core([]),[])

    def test_core_cross_reference_cap(self):
        items=[]
        for i in range(4):
            a={"url":f"https://www.yna.co.kr/view/AKR{i}","title":"단독 정부 정책 발표",
               "time":f"2026-12-12T06:0{i}:00+09:00","exclusive":True}
            items.append((a,{**self.row(),"priority":4},b.CATEGORIES[i]))
        self.assertEqual(len(b.choose_core(items)),3)

if __name__ == "__main__":
    unittest.main()

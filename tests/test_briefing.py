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
            a={"url":f"https://www.yna.co.kr/view/AKR{i}","title":f"정부 정책 발표 {i}",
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
            a={"url":f"https://www.yna.co.kr/view/AKR{i}","title":f"단독 정부 정책 발표 {i}",
               "time":f"2026-12-12T06:0{i}:00+09:00","exclusive":True}
            items.append((a,{**self.row(),"priority":4},b.CATEGORIES[i]))
        self.assertEqual(len(b.choose_core(items)),3)

    def test_broadcast_merge_prefers_marked_title(self):
        rows={}
        b.merge_candidate(rows,{"url":"https://news.sbs.co.kr/news/endPage.do?news_id=N1008918233&cooper=abc","title":"","feed":"SBS"})
        b.merge_candidate(rows,{"url":"https://news.sbs.co.kr/amp/news.amp?news_id=N1008918233","title":"[단독] 미술 사건","feed":"SBS 단독 목록","listing_time":"2026-12-31T13:31:00+09:00"})
        self.assertEqual(len(rows),1)
        a=next(iter(rows.values()))
        self.assertTrue(b.broadcast_exclusive_candidate(a))
        self.assertEqual(a["listing_time"],"2026-12-31T13:31:00+09:00")
        self.assertEqual(b.shortlist_candidates(list(rows.values())),[a])

    def test_jtbc_playlist_discovery_not_article(self):
        rows,playlists=b.jtbc_listing_rows('<a href="/video/ND10787598">뉴스룸 다시보기</a><a href="/video/NB12335739">[단독] 추가의견서</a><a href="/article/NB12335739">기사보기</a>',"https://news.jtbc.co.kr/")
        self.assertEqual(playlists,["https://news.jtbc.co.kr/video/ND10787598"])
        self.assertFalse(b.article_url(playlists[0]))
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["url"],"https://news.jtbc.co.kr/article/NB12335739")
        self.assertTrue(b.broadcast_exclusive_candidate(rows[0]))

    def test_kbs_sitemap_exact_window(self):
        start,end=b.window("2027-01-01")
        xml='<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:n="http://www.google.com/schemas/sitemap-news/0.9">'
        for i,title,date in [(1,"[단독] 사건","2026-12-31T13:00:00+09:00"),(2,"[단독] 늦은 기사","2027-01-01T09:00:00+09:00"),(3,"단독주택 화재","2026-12-31T14:00:00+09:00")]:
            xml+=f'<url><loc>https://news.kbs.co.kr/news/view.do?ncd={i}</loc><n:news><n:publication_date>{date}</n:publication_date><n:title>{title}</n:title></n:news></url>'
        rows=b.kbs_news_rows((xml+"</urlset>").encode(),start,end)
        self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]["url"].endswith("ncd=1"))

    def test_sbs_archive_extracts_headline_not_teaser(self):
        rows=b.sbs_exclusive_rows('<a class="news" title="[단독] 미술품 사건" href="/news/endPage.do?news_id=N1008918233"><strong class="sub">[단독] 미술품 사건</strong><span class="read">설명</span><span class="date">2026.12.31 13:31</span></a>',"https://news.sbs.co.kr/news/newsPlusList.do?themeId=10000000034")
        self.assertEqual(rows[0]["title"],"[단독] 미술품 사건")
        self.assertEqual(rows[0]["listing_time"],"2026-12-31T13:31:00+09:00")

    def test_kbs_transcript_without_paragraphs(self):
        response=Mock()
        response.url="https://news.kbs.co.kr/news/pc/view/view.do?ncd=8752852"
        response.content=('<html><meta property="og:title" content="[단독] 경찰 징계"><meta property="og:site_name" content="KBS 뉴스"><em class="input-date">입력 2026.12.31 (10:16)</em><div id="cont_newstext">[앵커]<br>'+("확인된 보도 내용입니다. "*15)+'</div></html>').encode()
        with patch.object(b,"public_get",return_value=response):
            a,reason=b.original({"url":response.url},*b.window("2027-01-01"))
        self.assertEqual(reason,"verified")
        self.assertEqual(a["time"],"2026-12-31T10:16:00+09:00")

    def test_exact_headline_duplicate(self):
        a={"url":"https://news.kbs.co.kr/news/view.do?ncd=8752852","title":"[단독] 제주 실종 신고 허위 종결","time":"2026-12-31T10:16:00+09:00","exclusive":True}
        b2={**a,"url":"https://news.kbs.co.kr/news/view.do?ncd=8752674"}
        self.assertEqual(len(b.choose_core([(a,{**self.row(),"priority":4},b.CATEGORIES[-1]),(b2,{**self.row(),"priority":4},b.CATEGORIES[-1])])),1)

    def test_jtbc_flight_utf8_frame(self):
        from bs4 import BeautifulSoup
        body='<div id="div_ND10787569" class="jtbc_vod">[앵커]<br>'+("보도의 핵심 내용을 확인합니다. "*12)+"[기자]</div>"
        frame="82:T"+format(len(body.encode("utf-8")),"x")+","+body+"83:[]\n"
        script="self.__next_f.push("+json.dumps([1,frame],ensure_ascii=False)+")"
        soup=BeautifulSoup("<script>"+script+"</script>","html.parser")
        self.assertIn("[앵커]",b.jtbc_flight_body(soup))
        response=Mock()
        response.url="https://news.jtbc.co.kr/article/NB12335739"
        response.content=('<meta property="og:title" content="[단독] 추가 의견서"><script type="application/ld+json">'+json.dumps({"@type":"NewsArticle","headline":"[단독] 추가 의견서","datePublished":"2026-12-31T19:57+09:00"})+'</script><script>'+script+'</script>').encode()
        with patch.object(b,"public_get",return_value=response):
            a,reason=b.original({"url":response.url},*b.window("2027-01-01"))
        self.assertEqual(reason,"verified")
        self.assertEqual(a["time"],"2026-12-31T19:57:00+09:00")
        self.assertTrue(a["exclusive"])

    def test_jtbc_latest_sitemap_cdata(self):
        xml='<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:n="http://www.google.com/schemas/sitemap-news/0.9"><url><loc>https://news.jtbc.co.kr/article/NB12335736</loc><n:news><title>&lt;![CDATA[[단독] 보안 점검]]&gt;</title><publication_date>2026-12-31T20:21:00+09:00</publication_date></n:news></url></urlset>'
        rows=b.jtbc_news_rows(xml.encode(),*b.window("2027-01-01"))
        self.assertEqual(rows[0]["title"],"[단독] 보안 점검")
        self.assertEqual(rows[0]["listing_time"],"2026-12-31T20:21:00+09:00")

if __name__ == "__main__":
    unittest.main()


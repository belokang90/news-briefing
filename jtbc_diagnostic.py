import briefing as b
import xml.etree.ElementTree as E
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor
urls=["https://news.jtbc.co.kr/sitemaps/latest-articles","https://news.jtbc.co.kr/sitemaps/articles/2026","https://news.jtbc.co.kr/sitemaps/articles/2027"]
def check(url):
 try:
  r=b.public_get(url)
  root=E.fromstring(r.content)
  print("SITEMAP",url,len(r.content),root.tag,len(root),E.tostring(root[0],encoding="unicode")[:1000] if len(root) else "")
  for entry in root:
   loc=entry.findtext("{*}loc","")
   title=entry.findtext(".//{*}title","")
   time=entry.findtext(".//{*}publication_date","")
   if "NB12335739" in loc or "NB12335736" in loc or "2026-12-31" in time and "[단독]" in title:
    print("MATCH",loc,title,time)
 except Exception as e: print("SITEMAP FAIL",url,b.safe_error(e))
with ThreadPoolExecutor(max_workers=3) as ex: list(ex.map(check,urls))
for url in ["https://news.jtbc.co.kr/article/NB12335739","https://news.jtbc.co.kr/article/NB12335736"]:
 try:
  r=b.public_get(url);s=BeautifulSoup(r.content,"html.parser")
  print("ARTICLE",url,"published_date",[(x.get("content")) for x in s.find_all("meta",attrs={"name":"published_date"})], "description chars",[(len(x.get("content",""))) for x in s.find_all("meta",attrs={"property":"og:description"})],"article body fields",r.text.count("articleBody"),"anchor markers",r.text.count("[앵커]"),"reporter markers",r.text.count("[기자]"))
 except Exception as e: print("ARTICLE FAIL",url,b.safe_error(e))

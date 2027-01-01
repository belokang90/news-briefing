import briefing as b
import xml.etree.ElementTree as E
from bs4 import BeautifulSoup
import re,json
from concurrent.futures import ThreadPoolExecutor
def test(url):
 try:
  r=b.public_get(url)
  if "sitemap" in url:
   root=E.fromstring(r.content)
   print("XML",url,len(root),E.tostring(root[0],encoding="unicode")[:1500])
   hits=[el for el in root if any(i in E.tostring(el,encoding="unicode") for i in ("NB12335739","NB12335736"))]
   for x in hits: print("XML HIT",E.tostring(x,encoding="unicode")[:1000])
   return
  s=BeautifulSoup(r.content,"html.parser");chunks=[]
  for x in s.find_all("script"):
   for m in re.finditer(r"self\.__next_f\.push\((\[.*?\])\)\s*;?",x.string or x.get_text()):
    try:
     a=json.loads(m.group(1))
     if len(a)>1 and isinstance(a[1],str):chunks.append(a[1])
    except ValueError: pass
  flight="".join(chunks).encode("utf-8"); off=0
  print("ARTICLE",url,"date metakey",[(x.get("content")) for x in s.select('meta[name="published_date"]')])
  while off<len(flight):
   m=re.match(rb"([0-9a-f]+):T([0-9a-f]+),",flight[off:])
   if m:
    n=int(m.group(2),16); start=off+m.end(); raw=flight[start:start+n]; off=start+n
    try:
     ss=BeautifulSoup(raw.decode("utf-8"),"html.parser")
     if "[앵커]" in ss.get_text() or "[기자]" in ss.get_text():
      print("TEXT FRAME",m.group(1).decode(),"bytes",n,"text chars",len(ss.get_text(" ",strip=True)),"tags",[(x.name,x.get("id"),x.get("class")) for x in ss.find_all(["div","article"])[:5]])
    except Exception as e: print("FRAME FAIL",type(e).__name__)
   else:
    pos=flight.find(b"\n",off); off=pos+1 if pos>=0 else len(flight)
  for x in s.select('script[type="application/ld+json"]'):
   try:
    a=json.loads(x.string or x.get_text()); print("LD date",a.get("datePublished"),"keys",list(a))
   except: pass
 except Exception as e: print("FAIL",url,b.safe_error(e))
with ThreadPoolExecutor(max_workers=4) as ex:list(ex.map(test,["https://news.jtbc.co.kr/sitemaps/articles/2026/1231","https://news.jtbc.co.kr/sitemaps/articles/2027/0101","https://news.jtbc.co.kr/sitemaps/latest-articles","https://news.jtbc.co.kr/article/NB12335739","https://news.jtbc.co.kr/article/NB12335736"]))

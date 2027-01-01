import briefing as b
from bs4 import BeautifulSoup
from urllib.parse import urlsplit,urljoin
import requests,re
from collections import Counter
host="news.jtbc.co.kr"
r=requests.get("https://"+host+"/robots.txt",headers={"User-Agent":b.UA},timeout=8)
print("robots status",r.status_code)
print("robots sitemap declarations",[x for x in r.text.splitlines() if x.lower().startswith("sitemap:")])
for url in ["https://news.jtbc.co.kr/sitemap/2026/12/31","https://news.jtbc.co.kr/program/NG10000002?searchDate=20261231","https://news.jtbc.co.kr/video/ND10787598","https://news.jtbc.co.kr/article/NB12335739","https://news.jtbc.co.kr/article/NB12335736"]:
 try:
  r=b.public_get(url)
  s=BeautifulSoup(r.content,"html.parser")
  print("page",url,"bytes",len(r.content),"anchor count",len(s.select("a[href]")),"text len",len(s.get_text(" ",strip=True)))
  print("script hosts",Counter(urlsplit(urljoin(url,x["src"])).hostname for x in s.select("script[src]")))
  print("meta keys",[x.get("property") or x.get("name") for x in s.select("meta[property],meta[name]")])
  print("structured scripts",[(x.get("id"),x.get("type"),len(x.get_text())) for x in s.select("script[id],script[type='application/ld+json']")])
  print("public direct IDs", sorted(set(re.findall(r"NB[0-9]{7,}|ND[0-9]{7,}",r.text)))[:40])
  rendered=b.rendered_jtbc(r.url,expand='article/' not in url)
  s=BeautifulSoup(rendered,"html.parser")
  print("rendered",len(rendered),"anchor",len(s.select("a[href]")),"text len",len(s.get_text(" ",strip=True)),"IDs",sorted(set(re.findall(r"NB[0-9]{7,}|ND[0-9]{7,}",rendered)))[:40])
  rows,pl=b.jtbc_listing_rows(rendered,url)
  print("list detected",len(rows),len(pl))
  if 'article/' in url:
   print("verified original",b.original({"url":url},*b.window("2027-01-01"))[1])
 except Exception as e: print("error",b.safe_error(e))

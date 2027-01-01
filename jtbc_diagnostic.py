import briefing as b
import xml.etree.ElementTree as E
from bs4 import BeautifulSoup
import re,json
from concurrent.futures import ThreadPoolExecutor
urls=["https://news.jtbc.co.kr/sitemaps/articles/2026/1231","https://news.jtbc.co.kr/sitemaps/articles/2027/0101"]
def check(url):
 try:
  r=b.public_get(url); root=E.fromstring(r.content)
  print("DAILY SITEMAP",url,len(r.content),len(root))
  for el in root.findall("{*}url"):
   loc=el.findtext("{*}loc",""); title=el.findtext(".//{*}title",""); time=el.findtext(".//{*}publication_date","")
   if "[단독]" in title: print("EXCLUSIVE",loc,title,time)
 except Exception as e: print("SITEMAP FAIL",url,b.safe_error(e))
with ThreadPoolExecutor(max_workers=2) as x:list(x.map(check,urls))
def walk(obj,path=""):
 if isinstance(obj,dict):
  for k,v in obj.items(): walk(v,path+"/"+k)
 elif isinstance(obj,list):
  for i,v in enumerate(obj): walk(v,path+"/"+str(i))
 elif isinstance(obj,str) and ("[앵커]" in obj or "[기자]" in obj):
  print("FLIGHT STRING",path[-160:],"length",len(obj),"marker count",obj.count("[앵커]"),obj.count("[기자]"))
for url in ["https://news.jtbc.co.kr/article/NB12335739","https://news.jtbc.co.kr/article/NB12335736"]:
 try:
  r=b.public_get(url);s=BeautifulSoup(r.content,"html.parser")
  print("ARTICLE",url)
  chunks=[]
  for x in s.find_all("script"):
   t=x.string or x.get_text()
   for m in re.finditer(r"self\.__next_f\.push\((\[.*?\])\)\s*;?",t):
    try:
     a=json.loads(m.group(1))
     if len(a)>1 and isinstance(a[1],str):chunks.append(a[1])
    except ValueError: pass
  flight="".join(chunks)
  print("FLIGHT CHUNKS",len(chunks),len(flight))
  for line in flight.splitlines():
   if "[앵커]" in line or "[기자]" in line:
    print("FLIGHT LINE LEN",len(line),"markers",line.count("[앵커]"),line.count("[기자]"))
    payload=line.partition(":")[2]
    try: walk(json.loads(payload))
    except ValueError: print("FLIGHT NONJSON PREFIX",payload[:15])
  for node in s.find_all("meta"):
   c=node.get("content","")
   if "[앵커]" in c or "[기자]" in c: print("META STRING",node.get("name") or node.get("property"),len(c))
 except Exception as e: print("ARTICLE FAIL",url,b.safe_error(e))

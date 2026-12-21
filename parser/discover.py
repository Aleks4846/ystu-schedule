# -*- coding: utf-8 -*-
"""Разведка-2: цепочка страниц системы raspz.php -> parser/out/report2.txt"""
import pathlib, re, time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE = "https://www.ystu.ru"
START = "https://www.ystu.ru/WPROG/rasp/raspz.php"
LOOSE = re.compile(r"[А-ЯЁA-Z]{1,6}[-–]?\s?\d{2}\s?[А-ЯЁA-Zа-яёa-z]?[-–]?\d{0,2}")
out = pathlib.Path(__file__).parent / "out"; out.mkdir(exist_ok=True)
S = requests.Session(); S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
rep = []

def get(u):
    r = S.get(u, timeout=30); r.encoding = r.apparent_encoding or "utf-8"; return r.text

def tables_dump(sp, lt=3, lr=12):
    for ti, tb in enumerate(sp.find_all("table")[:lt]):
        rep.append(f"  TABLE#{ti} rows={len(tb.find_all('tr'))}")
        for tr in tb.find_all("tr")[:lr]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            rep.append("    | " + " | ".join(cells)[:220])

html = get(START)
(out / "raspz.html").write_text(html, encoding="utf-8")
soup = BeautifulSoup(html, "lxml")
rep.append(f"START {START} len={len(html)}")
for f in soup.find_all("form"):
    rep.append(f"FORM action={f.get('action')} method={f.get('method')}")
    for i in f.find_all("input"):
        rep.append(f"  input name={i.get('name')} type={i.get('type')} value={i.get('value')}")
    for sel in f.find_all("select"):
        opts = sel.find_all("option")
        rep.append(f"  SELECT name={sel.get('name')} n={len(opts)}")
        rep += [f"    opt value={o.get('value')} :: {o.get_text(strip=True)}" for o in opts[:60]]
links = [(a.get_text(" ", strip=True), urljoin(START, a["href"])) for a in soup.find_all("a", href=True)]
rep.append(f"LINKS total={len(links)}")
rep += [f"  {t} :: {u}" for t, u in links[:150]]
tables_dump(soup)

rep.append("--- chain depth-2 ---")
cands, seen = [], set()
for t, u in links:
    lu = u.lower()
    if u.startswith(BASE) and u not in seen and ("rasp" in lu or re.search(r"институт|колледж|курс|форма|офо|зф|направл", t.lower())):
        seen.add(u); cands.append((t, u))
for t, u in cands[:12]:
    try:
        sp = BeautifulSoup(get(u), "lxml"); time.sleep(0.3)
        gl = [(a.get_text(" ", strip=True), urljoin(u, a["href"])) for a in sp.find_all("a", href=True)
              if LOOSE.search(a.get_text(" ", strip=True))]
        sels = sp.find_all("select")
        rep.append(f"\nSUB2 {t} :: {u}\n  group-links={len(gl)} selects={len(sels)} tables={len(sp.find_all('table'))}")
        rep += [f"    G {gt} :: {gu}" for gt, gu in gl[:10]]
        for sel in sels:
            opts = sel.find_all("option")
            rep.append(f"    SELECT {sel.get('name')} n={len(opts)}: " +
                       "; ".join(f"{o.get('value')}={o.get_text(strip=True)}" for o in opts[:20]))
        if not sels:
            tables_dump(sp, 2, 8)
        if gl and not (out / "group_sample.html").exists():
            gh = get(gl[0][1]); time.sleep(0.3)
            (out / "group_sample.html").write_text(gh, encoding="utf-8")
            rep.append(f"  saved group_sample.html :: {gl[0][1]}")
            tables_dump(BeautifulSoup(gh, "lxml"), 3, 14)
    except Exception as e:
        rep.append(f"\nSUB2 {t} :: {u} ERROR {e}")

(out / "report2.txt").write_text("\n".join(rep), encoding="utf-8")
print("\n".join(rep[:60]))

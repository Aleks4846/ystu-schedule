# -*- coding: utf-8 -*-
"""Разведка структуры сайта ЯГТУ. Пишет parser/out/report.txt."""
import pathlib, re, time
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE = "https://www.ystu.ru"
INDEX = "https://www.ystu.ru/information/students/raspisanie-zanyatiy/"
LOOSE = re.compile(r"[А-ЯЁA-Z]{1,6}[-–]?\s?\d{2}\s?[А-ЯЁA-Zа-яёa-z]?[-–]?\d{0,2}")
out = pathlib.Path(__file__).parent / "out"; out.mkdir(exist_ok=True)
S = requests.Session(); S.headers.update({"User-Agent": "Mozilla/5.0"})

def get(u):
    r = S.get(u, timeout=30); r.encoding = r.apparent_encoding or "utf-8"; return r.text

html = get(INDEX)
(out / "index.html").write_text(html, encoding="utf-8")
soup = BeautifulSoup(html, "lxml")
links = [(a.get_text(" ", strip=True), urljoin(INDEX, a["href"])) for a in soup.find_all("a", href=True)]
(out / "links.txt").write_text("\n".join(f"{t}\t{u}" for t, u in links), encoding="utf-8")

rep = [f"INDEX {INDEX}", f"TOTAL LINKS {len(links)}", "", "--- ссылки с распис/xls/pdf/груп ---"]
rep += [f"{t}\t{u}" for t, u in links if re.search(r"распис|schedule|xls|pdf|csv|group|груп", (t + " " + u).lower())]
for sel in soup.find_all("select"):
    rep.append(f"\nSELECT name={sel.get('name')} id={sel.get('id')}")
    rep += [f"  opt: {o.get_text(strip=True)} | value={o.get('value')}" for o in sel.find_all("option")[:60]]
for fr in soup.find_all(["iframe", "frame"]):
    rep.append(f"FRAME src={fr.get('src')}")
for sc in soup.find_all("script", src=True):
    rep.append(f"script src={sc['src']}")

rep.append("\n--- probe depth-1 ---")
subs, seen = [], set()
for t, u in links:
    if u.startswith(BASE) and u not in seen and u.rstrip("/") != INDEX.rstrip("/"):
        if re.search(r"распис|институт|факульт|кафед|студ|образов", (t + " " + u).lower()):
            seen.add(u); subs.append((t, u))
for t, u in subs[:15]:
    try:
        sp = BeautifulSoup(get(u), "lxml"); time.sleep(0.3)
        gl = [(a.get_text(" ", strip=True), urljoin(u, a["href"])) for a in sp.find_all("a", href=True)
              if LOOSE.search(a.get_text(" ", strip=True))]
        sels = sp.find_all("select")
        rep.append(f"\nSUB {t} | {u}\n  group-links: {len(gl)}; selects: {len(sels)}; tables: {len(sp.find_all('table'))}")
        rep += [f"    {gt}\t{gu}" for gt, gu in gl[:8]]
        for sel in sels:
            opts = sel.find_all("option")
            rep.append(f"    SELECT {sel.get('name') or sel.get('id')} n={len(opts)}: " +
                       "; ".join(o.get_text(strip=True) for o in opts[:12]))
        if gl and not (out / "group_sample.html").exists():
            (out / "group_sample.html").write_text(get(gl[0][1]), encoding="utf-8")
            rep.append(f"    saved group_sample.html from {gl[0][1]}")
    except Exception as e:
        rep.append(f"\nSUB {t} | {u} ERROR {e}")

(out / "report.txt").write_text("\n".join(rep), encoding="utf-8")
print("\n".join(rep[:80]))

# -*- coding: utf-8 -*-
"""Расписание ЯГТУ → JSON для мини-аппа. Запускается в GitHub Actions."""
import json, re, sys, time, datetime, pathlib
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

BASE = "https://www.ystu.ru"
INDEX_PATHS = ["/education/schedule/", "/education/schedule", "/student/schedule/",
               "/raspisanie/", "/schedule/"]
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "data"

# ⚠ Проверь расписание звонков ЯГТУ и поправь при необходимости:
BELLS = [["08:30","10:00"],["10:10","11:40"],["12:10","13:40"],
         ["13:50","15:20"],["15:50","17:20"],["17:30","19:00"],["19:10","20:40"]]

GROUP_RE = re.compile(r"^[А-ЯЁA-Z]{1,6}[-–—]?\d{2}[А-ЯЁA-Zа-яё]?(?:[-–]\d{1,2})?$")
DAYS = ["понедельник","вторник","среда","четверг","пятница","суббота","воскресенье"]
SHORT = ["пн","вт","ср","чт","пт","сб","вс"]
TRANSLIT = {c: t for c, t in zip("АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ",
    ["A","B","V","G","D","E","E","ZH","Z","I","Y","K","L","M","N","O","P","R","S","T","U","F","H","C","CH","SH","SCH","","Y","","E","YU","YA"])}

S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (compatible; YSTUScheduleBot/1.0)"})

def get(url):
    for i in range(3):
        try:
            r = S.get(url, timeout=30); r.raise_for_status()
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception:
            if i == 2: raise
            time.sleep(2 + 2*i)

def slug(name):
    out = []
    for ch in name.upper():
        out.append(TRANSLIT.get(ch, ch))
    return re.sub(r"[^A-Z0-9]+", "-", "".join(out)).strip("-") or "g"

def find_index():
    for p in INDEX_PATHS:
        try:
            return BASE + p, get(BASE + p)
        except Exception:
            continue
    html = get(BASE + "/")
    soup = BeautifulSoup(html, "lxml")
    for a in soup.find_all("a", href=True):
        if "расписан" in a.get_text(strip=True).lower():
            u = urljoin(BASE + "/", a["href"])
            return u, get(u)
    raise SystemExit("Раздел расписания не найден — запусти parser/discover.py")

def collect_groups(index_url, html):
    soup = BeautifulSoup(html, "lxml")
    found = {}
    def scan(url, doc):
        sp = BeautifulSoup(doc, "lxml")
        for a in sp.find_all("a", href=True):
            name = a.get_text(" ", strip=True).replace(" ", "")
            if GROUP_RE.match(name):
                found.setdefault(name, urljoin(url, a["href"]))
    scan(index_url, html)
    if not found:  # ссылки ведут через страницы факультетов — заходим на уровень глубже
        subs, seen = [], set()
        for a in soup.find_all("a", href=True):
            t = (a.get_text(" ", strip=True) + " " + a["href"]).lower()
            u = urljoin(index_url, a["href"])
            if u.startswith(BASE) and u not in seen and re.search(r"расписан|schedule|факульт|институт|grp?|group", t):
                seen.add(u); subs.append(u)
        for u in subs[:25]:
            try: scan(u, get(u)); time.sleep(0.3)
            except Exception: pass
    return [{"id": slug(n), "name": n, "url": u} for n, u in sorted(found.items())]

def table_week(table):
    cap = table.find("caption")
    prev = table.find_previous(["h1","h2","h3","h4","b","strong","p"])
    txt = ((cap.get_text() if cap else "") + " " + (prev.get_text() if prev else "")).lower()
    if "числит" in txt or "нечёт" in txt or "нечет" in txt: return 1
    if "знамен" in txt or re.search(r"(?<!не)ч[её]тн", txt): return 2
    return 0

def day_map(table):
    rows = table.find_all("tr")
    for ri, tr in enumerate(rows[:3]):
        cells = [c.get_text(" ", strip=True).lower() for c in tr.find_all(["td","th"])]
        hits = {}
        for ci, txt in enumerate(cells):
            for di, name in enumerate(DAYS):
                if name in txt or txt.replace(".", "") == SHORT[di]:
                    hits[di+1] = ci
        if len(hits) >= 4: return ri, hits
    return 0, {d: d for d in range(1, 7)}

def pair_num(first, fallback):
    m = re.match(r"^\s*([1-8])\b", first)
    if m: return int(m.group(1))
    m = re.search(r"(\d{1,2})[:.](\d{2})", first)
    if m:
        t = f"{int(m.group(1)):02d}:{m.group(2)}"
        for i, b in enumerate(BELLS):
            if b[0] == t: return i + 1
    return fallback

def week_marker(line):
    lm = line.lower()
    if re.search(r"неч|числ|1\s*н", lm): return 1
    if re.search(r"\bчет|\bчёт|знам|2\s*н", lm) and "неч" not in lm: return 2
    return 0

def blocks_of(td):
    for br in td.find_all("br"): br.replace_with("\n")
    lines = [l.strip() for l in td.get_text("\n").split("\n")]
    blocks, cur = [], []
    for l in lines:
        if not l:
            if cur: blocks.append(cur); cur = []
            continue
        if week_marker(l) and cur and any(week_marker(x) for x in cur):
            blocks.append(cur); cur = [l]; continue
        cur.append(l)
    if cur: blocks.append(cur)
    return blocks

def classify(block, tw):
    w, subj, ttype, teach, room = tw, [], "", "", ""
    for l in block:
        wm = week_marker(l)
        if wm:
            w = wm
            l = re.sub(r"^(неч|чет|чёт|числ|знам|1н|2н)[.\s:]*", "", l, flags=re.I).strip()
            if not l: continue
        lm = l.lower()
        mt = re.match(r"^(лек\w*|практ\w*|пр\.?|лаб\w*|сем\w*|экзамен\w*|зач[её]т\w*|конс\w*)", lm)
        if mt and len(l) < 25:
            raw = mt.group(1)
            ttype = ("лек" if raw.startswith("лек") else "пр" if raw.startswith(("пр","практ"))
                     else "лаб" if raw.startswith("лаб") else "сем" if raw.startswith("сем")
                     else "экзамен" if raw.startswith("экз") else "зачёт" if raw.startswith("зач") else "конс")
            continue
        if re.search(r"ауд|каб\.|корп|зал|спорт|а\.\s?\d", lm) or re.fullmatch(r"\d{3,4}[а-яa-z]?", lm):
            room = l; continue
        if re.search(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s?[А-ЯЁ]\.", l) or re.search(r"\b(доц|проф|преп|асс)\.?", lm):
            teach = l; continue
        subj.append(l)
    s = " ".join(subj).strip(" .,;")
    return (s, ttype, teach, room, w) if s else None

def parse_group(html):
    soup = BeautifulSoup(html, "lxml")
    lessons, seen = [], set()
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 3: continue
        tw = table_week(table)
        hri, dmap = day_map(table)
        counter = 0
        for tr in rows[hri+1:]:
            cells = tr.find_all(["td","th"])
            if len(cells) < 2: continue
            counter += 1
            p = pair_num(cells[0].get_text(" ", strip=True), counter)
            if not 1 <= p <= 8: continue
            for d, ci in dmap.items():
                if ci >= len(cells): continue
                for block in blocks_of(cells[ci]):
                    r = classify(block, tw)
                    if not r: continue
                    s, ttype, teach, room, w = r
                    key = (d, w, p, s, teach, room)
                    if key in seen: continue
                    seen.add(key)
                    lessons.append({"d": d, "w": w, "p": p, "s": s, "t": ttype, "teach": teach, "r": room})
    lessons.sort(key=lambda l: (l["d"], l["p"], l["w"]))
    return lessons

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "g").mkdir(exist_ok=True)
    index_url, html = find_index()
    groups = collect_groups(index_url, html)
    report = {"index": index_url, "found": len(groups), "ok": [], "empty": [], "failed": []}
    for g in groups:
        try:
            lessons = parse_group(get(g["url"]))
            (OUT / "g" / f"{g['id']}.json").write_text(
                json.dumps({"group": g["name"], "lessons": lessons}, ensure_ascii=False), encoding="utf-8")
            (report["ok"] if lessons else report["empty"]).append(
                {"id": g["id"], "n": len(lessons)} if lessons else g["id"])
            time.sleep(0.4)
        except Exception as e:
            report["failed"].append({"id": g["id"], "error": str(e)})
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    (OUT / "groups.json").write_text(json.dumps(
        [{"id": g["id"], "name": g["name"]} for g in groups], ensure_ascii=False), encoding="utf-8")
    (OUT / "config.json").write_text(json.dumps(
        {"updated": now, "bells": BELLS, "source": index_url, "groups": len(groups)}, ensure_ascii=False), encoding="utf-8")
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Индекс: {index_url}\nГрупп: {len(groups)}, ok: {len(report['ok'])}, пусто: {len(report['empty'])}, ошибок: {len(report['failed'])}")
    if not groups:
        print("Группы не найдены. Запусти parser/discover.py и пришли out/links.txt + out/group_sample.html.")
        sys.exit(1)

if __name__ == "__main__":
    main()

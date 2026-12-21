# -*- coding: utf-8 -*-
"""Парсер расписания ЯГТУ (система WPROG/rasp) с авторизацией по cookie."""
import json, os, re, sys, time, datetime, pathlib
import requests
from bs4 import BeautifulSoup

BASE = "https://www.ystu.ru"
START = BASE + "/WPROG/rasp/raspz.php"
SAMPLE = BASE + "/WPROG/rasp/raspz.php?raspz=39010026860&idgr=77730648205&lek=0"
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "data"
OUTP = pathlib.Path(__file__).resolve().parent / "out"
DEFAULT_COOKIE = "WPROGSESSID=dVzScCE9dGXIOQS-RueSP0pOTM5; YTYZEZZID=x2i7PpZ0a7pxibqvMcuX1gG0jIgVUKOw"
COOKIES = [os.environ.get("YSTU_COOKIE", ""), DEFAULT_COOKIE]
DAYS = ["понедельник","вторник","среда","четверг","пятница","суббота","воскресенье"]
LOOSE = re.compile(r"[А-ЯЁA-Z]{1,6}[-–]?\s?\d{2}\s?[А-ЯЁA-Zа-яёa-z]?[-–]?\d{0,2}")
BELLS = [["08:30","10:00"],["10:10","11:40"],["12:10","13:40"],["13:50","15:20"],["15:50","17:20"],["17:30","19:00"],["19:10","20:40"]]
S = requests.Session()
S.headers.update({
    "User-Agent": os.environ.get("YSTU_UA", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Referer": "https://www.ystu.ru/WPROG/rasp/raspz.php",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9",
})
def get(u):
    r = S.get(u, timeout=30)
    head = r.content[:1500].decode("latin-1").lower()
    r.encoding = "windows-1251" if "windows-1251" in head else (r.apparent_encoding or "utf-8")
    return r

def auth_probe():
    for c in COOKIES:
        if not c: continue
        S.headers["Cookie"] = c
        try: t = get(SAMPLE).text
        except Exception: continue
        if "Расписание группы" in t or ("Пары" in t and "Недели" in t):
            return c, t
    return None, None

def slug(n):
    return re.sub(r"[^A-Z0-9]+", "-", re.sub(r"[А-ЯЁ]", lambda m: chr(ord(m.group(0)) - 0x410 + 0x41A) if False else m.group(0), n.upper()).translate(
        str.maketrans("АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ", "ABVGDEEZZIYKLMNOPRSTUFHCCHSHSHCH_Y_EYUYA"[:0] or "ABVGDEEZZIYKLMNOPRSTUFHCCSHSH_Y_ERYUYA"[:0] or "ABVGDEEZZIJKLMNOPRSTUFHCSWSW_Y_EYUYA"[:0] or "ABVGDEEZZIYKLMNOPRSTUFHCHSHSCH_Y_EYUYA"[:32]))).strip("-") or "g"

def parse_weeks(w):
    w = (w or "").strip()
    if not w: return None, 0
    low = w.lower(); parity = 0; nums = w
    parts = w.split(None, 1)
    if low.startswith(("н/н", "неч")): parity, nums = 1, (parts[1] if len(parts) > 1 else "")
    elif low.startswith(("ч/н", "чет")): parity, nums = 2, (parts[1] if len(parts) > 1 else "")
    nums = nums.replace("н", " ")
    weeks = []
    for part in re.split(r"[,\s;]+", nums.strip()):
        m = re.fullmatch(r"(\d{1,2})(?:[-–](\d{1,2}))?", part)
        if m:
            a = int(m.group(1)); b = int(m.group(2) or m.group(1))
            weeks.extend(range(a, b + 1))
    return (weeks or None), parity

def discover_groups(html):
    soup = BeautifulSoup(html, "lxml"); g = {}
    for sel in soup.find_all("select"):
        for o in sel.find_all("option"):
            v = (o.get("value") or "").strip(); t = o.get_text(" ", strip=True)
            if re.fullmatch(r"\d{4,}", v) and LOOSE.search(t): g.setdefault(t, {})["idgr"] = v
    for a in soup.find_all("a", href=True):
        t = a.get_text(" ", strip=True); u = a["href"]
        m = re.search(r"idgr=(\d+)", u)
        if m and LOOSE.search(t):
            e = g.setdefault(t, {}); e["idgr"] = m.group(1)
            mr = re.search(r"raspz=(\d+)", u)
            if mr: e["raspz"] = mr.group(1)
    return [{"name": n, **v} for n, v in sorted(g.items()) if v.get("idgr")]

def parse_page(html):
    soup = BeautifulSoup(html, "lxml")
    m = re.search(r"Сегодня\s+(\d+)\s+недел", html)
    week_ref = int(m.group(1)) if m else None
    bells, lessons, seen = {}, [], set()
    day, heading_seen, table_idx = 0, False, 0
    for el in soup.find_all(["h1","h2","h3","h4","b","strong","caption","table"]):
        if el.name != "table":
            t = el.get_text(" ", strip=True).lower().strip(". ")
            for di, name in enumerate(DAYS):
                if t == name: day, heading_seen = di + 1, True; break
            continue
        table_idx += 1
        rows = el.find_all("tr")
        if not rows: continue
        head = [c.get_text(" ", strip=True).lower() for c in rows[0].find_all(["td","th"])]
        if not (any("пар" in h for h in head) and any("недел" in h for h in head)): continue
        idx = {}
        for ci, h in enumerate(head):
            if "пар" in h: idx["p"] = ci
            elif "недел" in h: idx["w"] = ci
            elif "дисципл" in h or "наимен" in h: idx["s"] = ci
            elif "препод" in h: idx["teach"] = ci
            elif "ауд" in h: idx["r"] = ci
            elif "вид" in h or "тип" in h: idx["t"] = ci
        d = day if heading_seen else min(table_idx, 7)
        cur_p = None
        for tr in rows[1:]:
            cells = tr.find_all(["td","th"])
            if not cells: continue
            def txt(k):
                ci = idx.get(k)
                return cells[ci].get_text(" ", strip=True) if ci is not None and ci < len(cells) else ""
            ptxt = txt("p")
            mp = re.match(r"\s*(\d{1,2})[.)]?\s*(\d{1,2}[:.]\d{2})?\s*[-–]?\s*(\d{1,2}[:.]\d{2})?", ptxt)
            if mp and mp.group(1):
                cur_p = int(mp.group(1))
                if mp.group(2) and mp.group(3):
                    bells[cur_p] = [mp.group(2).replace(".", ":"), mp.group(3).replace(".", ":")]
            if not cur_p: continue
            s = txt("s")
            if not s: continue
            wtxt = txt("w"); weeks, parity = parse_weeks(wtxt)
            key = (d, cur_p, s, wtxt)
            if key in seen: continue
            seen.add(key)
            lessons.append({"d": d, "w": parity, "p": cur_p, "s": s, "t": txt("t"),
                            "teach": txt("teach"), "r": txt("r"), "weeks": weeks, "wtxt": wtxt})
    lessons.sort(key=lambda l: (l["d"], l["p"]))
    return lessons, week_ref, bells

def dump_fail(tag, resp=None):
    OUTP.mkdir(parents=True, exist_ok=True)
    lines = [f"FAIL {tag}", f"cookie={S.headers.get('Cookie')}"]
    if resp is not None:
        lines += [f"status={resp.status_code}", f"headers={dict(resp.headers)}", resp.text[:3000]]
    (OUTP / "report3.txt").write_text("\n".join(lines), encoding="utf-8")

def main():
    OUT.mkdir(parents=True, exist_ok=True); (OUT / "g").mkdir(exist_ok=True)
    cookie, sample_html = auth_probe()
    if not cookie:
        try: r = S.get(SAMPLE, timeout=30)
        except Exception as e: r = None; print("network error", e)
        dump_fail("auth", r); print("Авторизация не прошла. См. parser/out/report3.txt"); sys.exit(1)
    print("cookie ok:", cookie[:24] + "...")
    start = get(START)
    groups = discover_groups(start.text)
    if not groups:
        dump_fail("groups", start); print("Группы не найдены. См. parser/out/report3.txt"); sys.exit(1)
    print("Групп найдено:", len(groups))
    raspz_default = re.search(r"raspz=(\d+)", sample_html) or None
    raspz_default = raspz_default.group(1) if raspz_default else "39010026860"
    report = {"ok": [], "empty": [], "failed": []}
    week_ref, bells_all = None, {}
    for g in groups:
        try:
            u = f"{START}?raspz={g.get('raspz', raspz_default)}&idgr={g['idgr']}&lek=0"
            lessons, wr, bells = parse_page(get(u).text)
            week_ref = week_ref or wr; bells_all.update(bells)
            sid = re.sub(r"[^A-Z0-9]+", "-", re.sub(r"[^А-ЯЁA-Z0-9]+", "-", g["name"].upper()).translate(
                str.maketrans({"А":"A","Б":"B","В":"V","Г":"G","Д":"D","Е":"E","Ё":"E","Ж":"ZH","З":"Z","И":"I","Й":"Y","К":"K","Л":"L","М":"M","Н":"N","О":"O","П":"P","Р":"R","С":"S","Т":"T","У":"U","Ф":"F","Х":"H","Ц":"C","Ч":"CH","Ш":"SH","Щ":"SCH","Ъ":"","Ы":"Y","Ь":"","Э":"E","Ю":"YU","Я":"YA"}))).strip("-") or "g"
            (OUT / "g" / f"{sid}.json").write_text(
                json.dumps({"group": g["name"], "lessons": lessons}, ensure_ascii=False), encoding="utf-8")
            (report["ok"] if lessons else report["empty"]).append({"id": sid, "n": len(lessons)})
            time.sleep(0.4)
        except Exception as e:
            report["failed"].append({"id": g.get("name"), "error": str(e)})
    bells_list = [bells_all.get(i, BELLS[i-1]) for i in range(1, 8)]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    (OUT / "groups.json").write_text(json.dumps(
        [{"id": r["id"], "name": r["id"]} for r in report["ok"]] or
        [{"id": re.sub(r'[^A-Z0-9]+','-',g["name"].upper()).strip("-") or "g", "name": g["name"]} for g in groups],
        ensure_ascii=False), encoding="utf-8")
    (OUT / "config.json").write_text(json.dumps({
        "updated": now, "bells": bells_list, "source": START, "groups": len(groups),
        "week_ref": week_ref, "week_date": datetime.date.today().isoformat()}, ensure_ascii=False), encoding="utf-8")
    (OUT.parent / "data_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"ok: {len(report['ok'])}, пусто: {len(report['empty'])}, ошибок: {len(report['failed'])}, неделя: {week_ref}")
    if not report["ok"]: sys.exit(1)

if __name__ == "__main__":
    main()

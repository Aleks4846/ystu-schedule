# -*- coding: utf-8 -*-
"""Сохраняет реальную структуру сайта в out/ — пришли файлы для точной настройки парсера."""
import pathlib, re, time
from urllib.parse import urljoin
from parse import BASE, GROUP_RE, find_index, get
from bs4 import BeautifulSoup

out = pathlib.Path(__file__).parent / "out"; out.mkdir(exist_ok=True)
url, html = find_index()
(out / "index.html").write_text(html, encoding="utf-8")
soup = BeautifulSoup(html, "lxml")
links = [f"{a.get_text(' ', strip=True)}\t{urljoin(url, a['href'])}" for a in soup.find_all("a", href=True)]
(out / "links.txt").write_text("\n".join(links), encoding="utf-8")
print("Индекс:", url, "| ссылок:", len(links))
sample = next((u for a in soup.find_all("a", href=True)
               if GROUP_RE.match(a.get_text(" ", strip=True).replace(" ", ""))
               for u in [urljoin(url, a["href"])]), None)
if sample:
    (out / "group_sample.html").write_text(get(sample), encoding="utf-8")
    print("Пример страницы группы:", sample)
else:
    subs = [urljoin(url, a["href"]) for a in soup.find_all("a", href=True)
            if re.search(r"расписан|schedule|факульт|институт", (a.get_text(" ") + a["href"]).lower())][:3]
    for i, u in enumerate(dict.fromkeys(subs), 1):
        try:
            (out / f"sub_{i}.html").write_text(get(u), encoding="utf-8"); print("Подстраница:", u); time.sleep(0.4)
        except Exception as e: print("Ошибка:", u, e)
print("Готово. Пришли содержимое папки out/ — подгоню парсер под точную структуру.")

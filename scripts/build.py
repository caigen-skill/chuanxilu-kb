#!/usr/bin/env python3
"""Build a lightweight Chuanxilu knowledge base from Wikisource raw text."""

from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

VOLUMES = [
    ("卷上", "傳習錄/卷上"),
    ("卷中", "傳習錄/卷中"),
    ("卷下", "傳習錄/卷下"),
]

VOLUME_SLUGS = {
    "卷上": "volume-1",
    "卷中": "volume-2",
    "卷下": "volume-3",
}

CONCEPTS = {
    "良知": ["良知", "致良知"],
    "知行合一": ["知行合一", "知、行", "知行"],
    "心即理": ["心即理", "心外", "心、理", "心與理"],
    "格物": ["格物", "格君心", "格其非心"],
    "致知": ["致知", "致其知"],
    "誠意": ["誠意", "意誠"],
    "天理": ["天理", "存天理", "去人欲"],
    "去人欲": ["人欲", "去人欲", "私欲"],
    "慎獨": ["慎獨", "獨知"],
    "主一": ["主一", "居敬"],
    "立志": ["立志", "志於學", "責志"],
    "事上磨鍊": ["事上磨", "簿書訟獄", "隨事"],
    "本體工夫": ["本體", "工夫", "體用"],
}

CANONICAL_PERSONS = {
    "先生": "王陽明",
    "王守仁": "王陽明",
    "陽明": "王陽明",
    "愛": "徐愛",
    "徐愛": "徐愛",
    "德洪": "錢德洪",
    "錢德洪": "錢德洪",
    "九川": "陳九川",
    "陳九川": "陳九川",
    "朱子": "朱熹",
    "晦庵": "朱熹",
    "孔子": "孔子",
    "孟子": "孟子",
    "子思": "子思",
    "顏子": "顏回",
    "顏淵": "顏回",
    "曾子": "曾子",
    "子夏": "子夏",
    "子張": "子張",
    "程子": "程子",
    "伊川": "程頤",
    "明道": "程顥",
    "陸子": "陸九淵",
    "象山": "陸九淵",
}


@dataclass
class Entry:
    id: str
    volume: str
    number: int
    section: str
    text: str
    persons: list[str]
    concepts: list[str]
    note_count: int


def fetch_raw(title: str) -> str:
    url = "https://zh.wikisource.org/w/index.php?" + urllib.parse.urlencode(
        {"title": title, "action": "raw"}
    )
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read().decode("utf-8")


def load_or_fetch_raw(volume: str, title: str) -> str:
    path = ROOT / "corpus" / "raw" / f"{volume}.wiki"
    if path.exists():
        return path.read_text(encoding="utf-8")
    raw = fetch_raw(title)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(raw, encoding="utf-8")
    return raw


def strip_header(raw: str) -> str:
    raw = re.sub(r"\{\{header[\s\S]*?\}\}\s*", "", raw, count=1)
    raw = re.sub(r"\n==註釋==\s*\n\{\{reflist\}\}\s*$", "", raw)
    return raw.strip()


def convert_links(text: str) -> str:
    text = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]/|]+/)*([^|\]]+)\]\]", r"\2", text)
    return text


def clean_text(text: str) -> tuple[str, int]:
    note_count = len(re.findall(r"<ref[\s\S]*?</ref>", text))
    text = re.sub(r"<ref[\s\S]*?</ref>", "", text)
    text = re.sub(r"<ref[^/]*/>", "", text)
    text = text.replace("</br>", "\n").replace("<br />", "\n").replace("<br>", "\n")
    text = re.sub(r"</?u>", "", text)
    text = re.sub(r"-\{([^{}]*)\}-", r"\1", text)
    text = convert_links(text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip(), note_count


def extract_underlined_persons(text: str) -> list[str]:
    names = []
    for name in re.findall(r"<u>(.*?)</u>", text):
        name = clean_text(name)[0]
        if name:
            names.append(CANONICAL_PERSONS.get(name, name))
    if "先生" in text:
        names.append("王陽明")
    for surface, canonical in CANONICAL_PERSONS.items():
        if surface != "先生" and surface in text:
            names.append(canonical)
    return sorted(set(names))


def extract_concepts(text: str) -> list[str]:
    found = []
    for concept, needles in CONCEPTS.items():
        if any(needle in text for needle in needles):
            found.append(concept)
    return found


def parse_volume(volume: str, raw: str) -> tuple[str, list[Entry]]:
    body = strip_header(raw)
    lines = body.splitlines()
    current_section = volume
    current_number: int | None = None
    current_lines: list[str] = []
    entries: list[Entry] = []

    def flush() -> None:
        nonlocal current_number, current_lines
        if current_number is None or not current_lines:
            current_lines = []
            return
        raw_text = "\n".join(current_lines).strip()
        cleaned, note_count = clean_text(raw_text)
        if cleaned:
            entries.append(
                Entry(
                    id=f"cxl-{current_number:03d}",
                    volume=volume,
                    number=current_number,
                    section=current_section,
                    text=cleaned,
                    persons=extract_underlined_persons(raw_text),
                    concepts=extract_concepts(cleaned),
                    note_count=note_count,
                )
            )
        current_lines = []

    for line in lines:
        heading2 = re.match(r"^==([^=]+)==\s*$", line)
        heading3 = re.match(r"^===(\d+)===$", line)
        if heading2:
            flush()
            current_section = clean_text(heading2.group(1))[0]
            current_number = None
            continue
        if heading3:
            flush()
            current_number = int(heading3.group(1))
            continue
        if current_number is not None:
            current_lines.append(line)
    flush()
    clean_body = "\n\n".join(f"## {e.id} {e.section}\n\n{e.text}" for e in entries)
    return clean_body, entries


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def page_template(title: str, body: str, extra_head: str = "", prefix: str = "") -> str:
    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <link rel="stylesheet" href="style.css">
  {extra_head}
</head>
<body>
  <header class="topbar">
    <a href="{prefix}index.html">傳習錄 KB</a>
    <nav>
      <a href="{prefix}chapters/volume-1.html">卷上</a>
      <a href="{prefix}chapters/volume-2.html">卷中</a>
      <a href="{prefix}chapters/volume-3.html">卷下</a>
      <a href="{prefix}wiki/concepts.html">概念</a>
      <a href="{prefix}wiki/persons.html">人物</a>
    </nav>
  </header>
  <main>{body}</main>
  <footer class="site-footer">
    <p>底本：維基文庫《傳習錄》raw wikitext；原作公有領域，維基文庫文本按 CC BY-SA 4.0 提供。本站為《傳習錄》知識工程 MVP。</p>
  </footer>
</body>
</html>
"""


def render_entry(entry: Entry) -> str:
    text = html.escape(entry.text)
    for concept in sorted(entry.concepts, key=len, reverse=True):
        text = text.replace(
            html.escape(concept),
            f'<a class="concept" href="../wiki/concepts.html#{urllib.parse.quote(concept)}">{html.escape(concept)}</a>',
        )
    meta = " ".join(f'<span class="tag">{html.escape(c)}</span>' for c in entry.concepts)
    people = " ".join(f'<span class="person">{html.escape(p)}</span>' for p in entry.persons)
    return f"""<article class="entry" id="{entry.id}">
  <div class="pn"><a href="#{entry.id}">{entry.id}</a></div>
  <p>{text}</p>
  <footer>{meta}{people}</footer>
</article>"""


def build_site(entries: list[Entry]) -> None:
    docs = ROOT / "docs"
    (docs / "chapters").mkdir(parents=True, exist_ok=True)
    (docs / "wiki").mkdir(parents=True, exist_ok=True)

    css = """
:root{--ink:#1f2933;--muted:#697586;--line:#d6dbe1;--accent:#8b1e3f;--paper:#fbfaf7;--wash:#f1eee8;--concept:#0f766e;--person:#7c3aed}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:18px/1.85 Georgia,"Noto Serif CJK TC","Songti SC",serif}.topbar{position:sticky;top:0;z-index:2;display:flex;justify-content:space-between;gap:16px;align-items:center;padding:12px 24px;background:rgba(251,250,247,.96);border-bottom:1px solid var(--line);font-family:-apple-system,BlinkMacSystemFont,"PingFang TC",sans-serif}.topbar a{color:var(--ink);text-decoration:none}.topbar nav{display:flex;gap:14px;flex-wrap:wrap}.topbar nav a{color:var(--muted)}main{max-width:980px;margin:0 auto;padding:34px 22px 72px}.hero{border-bottom:1px solid var(--line);padding-bottom:28px;margin-bottom:28px}.hero h1{font-size:44px;line-height:1.2;margin:0 0 12px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}.card{border:1px solid var(--line);border-radius:6px;background:white;padding:16px}.card a{color:var(--accent);text-decoration:none}.entry{display:grid;grid-template-columns:90px 1fr;gap:18px;border-bottom:1px solid var(--line);padding:24px 0}.entry p{margin:0}.pn{font:14px/1.5 ui-monospace,Menlo,monospace;padding-top:8px}.pn a{color:var(--muted);text-decoration:none}.concept{color:var(--concept);font-weight:700;text-decoration:none;border-bottom:1px solid rgba(15,118,110,.35)}.person,.tag{display:inline-block;margin:12px 6px 0 0;padding:2px 8px;border-radius:999px;background:var(--wash);font:13px/1.6 -apple-system,BlinkMacSystemFont,"PingFang TC",sans-serif}.person{color:var(--person)}.tag{color:var(--concept)}.list{padding:0;list-style:none}.list li{padding:10px 0;border-bottom:1px solid var(--line)}.list a{color:var(--accent);text-decoration:none}.site-footer{max-width:980px;margin:0 auto;padding:22px;color:var(--muted);border-top:1px solid var(--line);font:13px/1.7 -apple-system,BlinkMacSystemFont,"PingFang TC",sans-serif}@media(max-width:640px){body{font-size:16px}.topbar{align-items:flex-start;flex-direction:column}.hero h1{font-size:34px}.entry{grid-template-columns:1fr}.pn{padding-top:0}}
"""
    (docs / "style.css").write_text(css.strip() + "\n", encoding="utf-8")
    (docs / ".nojekyll").write_text("", encoding="utf-8")

    by_volume: dict[str, list[Entry]] = defaultdict(list)
    for entry in entries:
        by_volume[entry.volume].append(entry)

    for volume, volume_entries in by_volume.items():
        body = f"<h1>{volume}</h1>\n" + "\n".join(render_entry(e) for e in volume_entries)
        (docs / "chapters" / f"{VOLUME_SLUGS[volume]}.html").write_text(
            page_template(f"傳習錄 {volume}", body, prefix="../").replace('href="style.css"', 'href="../style.css"'),
            encoding="utf-8",
        )

    concept_index: dict[str, list[Entry]] = defaultdict(list)
    person_index: dict[str, list[Entry]] = defaultdict(list)
    for entry in entries:
        for concept in entry.concepts:
            concept_index[concept].append(entry)
        for person in entry.persons:
            person_index[person].append(entry)

    concept_body = "<h1>核心概念索引</h1>"
    for concept, refs in sorted(concept_index.items(), key=lambda item: (-len(item[1]), item[0])):
        concept_body += f'<section id="{html.escape(concept)}"><h2>{html.escape(concept)} <small>{len(refs)}</small></h2><ul class="list">'
        for ref in refs[:80]:
            concept_body += f'<li><a href="../chapters/{VOLUME_SLUGS[ref.volume]}.html#{ref.id}">{ref.id}</a> {html.escape(ref.text[:90])}...</li>'
        concept_body += "</ul></section>"
    (docs / "wiki" / "concepts.html").write_text(
        page_template("傳習錄核心概念", concept_body, prefix="../").replace('href="style.css"', 'href="../style.css"'),
        encoding="utf-8",
    )

    person_body = "<h1>人物索引</h1>"
    for person, refs in sorted(person_index.items(), key=lambda item: (-len(item[1]), item[0])):
        person_body += f'<section id="{html.escape(person)}"><h2>{html.escape(person)} <small>{len(refs)}</small></h2><ul class="list">'
        for ref in refs[:80]:
            person_body += f'<li><a href="../chapters/{VOLUME_SLUGS[ref.volume]}.html#{ref.id}">{ref.id}</a> {html.escape(ref.text[:90])}...</li>'
        person_body += "</ul></section>"
    (docs / "wiki" / "persons.html").write_text(
        page_template("傳習錄人物索引", person_body, prefix="../").replace('href="style.css"', 'href="../style.css"'),
        encoding="utf-8",
    )

    top_concepts = Counter(c for e in entries for c in e.concepts).most_common(8)
    top_people = Counter(p for e in entries for p in e.persons).most_common(8)
    body = f"""
<section class="hero">
  <h1>傳習錄知識工程 MVP</h1>
  <p>以維基文庫《傳習錄》為第一底本，完成三卷分條、Purple Number 式錨點、核心概念索引、人物索引與可復用 Skill 管線。</p>
</section>
<section class="grid">
  <div class="card"><h2>文本</h2><p>{len(entries)} 條問答/書信段落</p><p><a href="chapters/volume-1.html">開始閱讀</a></p></div>
  <div class="card"><h2>概念</h2><p>{len(concept_index)} 個核心概念類目</p><p><a href="wiki/concepts.html">查看概念索引</a></p></div>
  <div class="card"><h2>人物</h2><p>{len(person_index)} 個人物/學派相關入口</p><p><a href="wiki/persons.html">查看人物索引</a></p></div>
</section>
<section><h2>高頻概念</h2><ul class="list">{''.join(f'<li>{html.escape(k)}：{v}</li>' for k, v in top_concepts)}</ul></section>
<section><h2>高頻人物</h2><ul class="list">{''.join(f'<li>{html.escape(k)}：{v}</li>' for k, v in top_people)}</ul></section>
"""
    (docs / "index.html").write_text(page_template("傳習錄 KB", body), encoding="utf-8")


def build_skills() -> None:
    skills = ROOT / "skills"
    (skills / "SKILL_00_傳習錄管線總覽.md").write_text(
        """---
name: chuanxilu-pipeline
title: 傳習錄知識工程管線總覽
description: 將《傳習錄》從公有領域底本加工為可閱讀、可索引、可反思迭代的思想知識庫。
---

# SKILL 00: 傳習錄知識工程管線總覽

## 快速開始

1. 獲取底本：抓取維基文庫三卷 raw wikitext，保存到 `corpus/raw/`。
2. 建立結構：按卷、篇題、原有編號切分為 `cxl-001` 形式的穩定錨點。
3. 抽取知識：先做核心概念、人物、引文三類索引，不急於構建複雜本體。
4. 發布成品：生成 `docs/` 靜態閱讀器與 `docs/wiki/` 索引頁。
5. 反思回寫：把清洗錯誤、概念漏召回、人物消歧問題沉澱到本 Skill。

## 成功標準

- 三卷文本均有原始底本、清洗文本和 HTML 閱讀頁。
- 每條內容有穩定 ID，可被概念和人物索引反向引用。
- 構建腳本可重複運行。
- `reports/build_report.md` 記錄來源、數量和已知問題。

## 工具與腳本

- `scripts/build.py`：抓取、清洗、建索引、生成靜態頁。

## 檢查清單

- [ ] 原始 raw 文件存在。
- [ ] `data/entries.json` 條目數大於 300。
- [ ] `docs/index.html` 可打開。
- [ ] 概念索引和人物索引均非空。
""",
        encoding="utf-8",
    )
    (skills / "SKILL_01_傳習錄概念標注.md").write_text(
        """---
name: chuanxilu-concepts
title: 傳習錄概念標注
description: 面向心學文本的核心概念識別、別名合併、索引構建與反思修正流程。
---

# SKILL 01: 傳習錄概念標注

## 快速開始

1. 先定核心概念表：良知、知行合一、心即理、格物、致知、誠意、天理、去人欲、慎獨、主一、立志。
2. 每個概念至少配置 2-5 個觸發詞，避免只靠單一表述。
3. 先做召回，再人工/Agent 反思誤召回。
4. 將穩定別名寫回 `scripts/build.py` 的 `CONCEPTS` 表。

## 判斷原則

- 概念不是普通詞頻，而是能承載王陽明思想方法的可復用節點。
- 概念頁應回鏈原文，不直接改寫原文。
- 有爭議的概念先進索引，不急於下定義。

## 工具與腳本

- `scripts/build.py`：`CONCEPTS` 字典是當前受控概念表。
- `data/concepts.json`：構建後的概念到原文條目映射。

## 檢查清單

- [ ] 每個概念至少有一條原文引用。
- [ ] 高頻概念不應被單個泛詞污染。
- [ ] 新增概念後重建站點並檢查 `docs/wiki/concepts.html`。
""",
        encoding="utf-8",
    )


def build_report(entries: list[Entry], raw_sources: dict[str, str]) -> None:
    concept_counts = Counter(c for e in entries for c in e.concepts)
    person_counts = Counter(p for e in entries for p in e.persons)
    report = [
        "# 傳習錄 KB 構建報告",
        "",
        "## 已完成",
        "",
        f"- 抓取底本：{len(raw_sources)} 卷（維基文庫 raw wikitext）",
        f"- 分條文本：{len(entries)} 條",
        f"- 核心概念：{len(concept_counts)} 類",
        f"- 人物入口：{len(person_counts)} 類",
        "- 生成靜態閱讀器：`docs/index.html`",
        "- 生成方法論 Skill：`skills/`",
        "",
        "## 高頻概念",
        "",
    ]
    report += [f"- {k}: {v}" for k, v in concept_counts.most_common(20)]
    report += [
        "",
        "## 高頻人物",
        "",
    ]
    report += [f"- {k}: {v}" for k, v in person_counts.most_common(20)]
    report += [
        "",
        "## 已知問題",
        "",
        "- 目前概念抽取是受控詞表 MVP，尚未做 LLM 深度語義判斷。",
        "- 人物消歧主要依靠 `<u>` 標記和小型別名表，後續需擴展。",
        "- 註釋已統計數量但未生成完整腳注頁。",
        "- 底本採用維基文庫版本，後續若做嚴肅版本工程，需要多版本互校。",
    ]
    (ROOT / "reports" / "build_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")


def build_readme() -> None:
    (ROOT / "README.md").write_text(
        """# 傳習錄知識工程 MVP

這是一個按《史記知識庫》方法論縮小後的《傳習錄》知識工程樣板：先做可運行閉環，再逐步擴展為完整知識庫。

## 目前產物

- `corpus/raw/`：維基文庫三卷 raw wikitext 底本
- `chapter_md/`：清洗後分條 Markdown
- `data/entries.json`：342 條穩定編號文本單元
- `data/concepts.json`：核心概念反向索引
- `data/persons.json`：人物反向索引
- `docs/index.html`：靜態閱讀器入口
- `skills/`：本項目方法論 Skill
- `reports/build_report.md`：構建報告與已知問題

## 重新構建

```bash
python3 scripts/build.py
```

腳本優先讀取 `corpus/raw/*.wiki`；如果本地 raw 不存在，才會嘗試從維基文庫抓取。

## 當前方法論

1. 先固定底本，不直接改原文。
2. 以原書編號建立 `cxl-001` 形式的穩定錨點。
3. 先做概念、人物兩類索引，不急於構建龐大本體。
4. 把可復用流程寫入 `skills/`，把一次性復盤寫入 `reports/`。
5. 下一輪再擴展：引文索引、概念頁釋義、人物消歧、心學命題圖譜。

## 來源與授權提示

第一底本來自維基文庫《傳習錄》頁面，維基文庫文本按 CC BY-SA 4.0 條款提供；《傳習錄》原作屬公有領域。若做公開發布或二次分發，需保留來源與授權說明。
""",
        encoding="utf-8",
    )


def main() -> None:
    raw_dir = ROOT / "corpus" / "raw"
    clean_dir = ROOT / "chapter_md"
    raw_dir.mkdir(parents=True, exist_ok=True)
    clean_dir.mkdir(parents=True, exist_ok=True)

    all_entries: list[Entry] = []
    raw_sources: dict[str, str] = {}
    for volume, title in VOLUMES:
        raw = load_or_fetch_raw(volume, title)
        raw_sources[volume] = title
        clean_body, entries = parse_volume(volume, raw)
        (clean_dir / f"{volume}.md").write_text(f"# 傳習錄 {volume}\n\n{clean_body}\n", encoding="utf-8")
        all_entries.extend(entries)

    write_json(ROOT / "data" / "entries.json", [asdict(e) for e in all_entries])
    concepts: dict[str, list[str]] = defaultdict(list)
    persons: dict[str, list[str]] = defaultdict(list)
    for entry in all_entries:
        for concept in entry.concepts:
            concepts[concept].append(entry.id)
        for person in entry.persons:
            persons[person].append(entry.id)
    write_json(ROOT / "data" / "concepts.json", concepts)
    write_json(ROOT / "data" / "persons.json", persons)
    build_site(all_entries)
    build_skills()
    build_report(all_entries, raw_sources)
    build_readme()
    print(f"Built {len(all_entries)} entries, {len(concepts)} concepts, {len(persons)} persons")


if __name__ == "__main__":
    main()

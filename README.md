# 傳習錄知識工程 MVP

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

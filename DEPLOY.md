# 傳習錄 KB 部署說明

## 已準備好的發布包

- 靜態站目錄：`docs/`
- 可上傳壓縮包：`chuanxilu-kb-site.zip`

站點已做發布前檢查：

- 6 個 HTML 頁面
- 內部鏈接 0 錯誤
- 發布包約 684KB
- 已包含 `.nojekyll`
- 章節頁使用 ASCII 文件名：`volume-1.html`、`volume-2.html`、`volume-3.html`

## 推薦方式一：GitHub Pages

前提：本機 GitHub CLI 已登入。

```bash
cd /Users/caigen/Codex/chuanxilu-kb
gh auth login
gh repo create chuanxilu-kb --public --source=. --remote=origin --push
gh api repos/:owner/chuanxilu-kb/pages \
  --method POST \
  -f source.branch=main \
  -f source.path=/docs
```

完成後網址通常是：

```text
https://<你的 GitHub 用户名>.github.io/chuanxilu-kb/
```

## 推薦方式二：拖拽部署

如果不想登 GitHub CLI，可以把 `chuanxilu-kb-site.zip` 上传到：

- Netlify Drop: https://app.netlify.com/drop
- Cloudflare Pages: https://pages.cloudflare.com/

上传后平台会直接给一个可转发 URL。

## 重新生成站点

```bash
cd /Users/caigen/Codex/chuanxilu-kb
python3 scripts/build.py
```

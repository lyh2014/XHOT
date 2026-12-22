"""
Build a clean, mobile-friendly static website (GitHub Pages) from reports/*.md.
"""
import html
from pathlib import Path
import markdown

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
SITE_DIR = ROOT / "site"
ARCHIVE_DIR = SITE_DIR / "archive"

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{page_title} · 知识果壳 X 情报早报</title>
  <style>
    :root {{
      --bg: #f6fbfa; --card: #ffffff; --text: #0f2731; --muted: #527680;
      --accent: #0d9488; --accent-soft: rgba(13, 148, 136, 0.10);
      --border: #d9ece8; --code-bg: #eef7f5;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0b1418; --card: #122026; --text: #e6f2f0; --muted: #8fb0b8;
        --accent: #2dd4bf; --accent-soft: rgba(45, 212, 191, 0.14);
        --border: #1e353d; --code-bg: #182b33;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
      background: var(--bg); color: var(--text); line-height: 1.75;
    }}
    .top-bar {{ height: 4px; background: linear-gradient(90deg, #0d9488, #38bdf8); }}
    .layout {{
      max-width: 1040px; margin: 0 auto; padding: 24px 16px 64px;
      display: grid; grid-template-columns: 1fr 240px; gap: 24px; align-items: start;
    }}
    @media (max-width: 820px) {{ .layout {{ grid-template-columns: 1fr; }} .sidebar {{ order: 2; }} }}
    .header {{
      grid-column: 1 / -1; display: flex; justify-content: space-between;
      align-items: baseline; flex-wrap: wrap; gap: 12px;
      padding-bottom: 14px; border-bottom: 1px solid var(--border);
    }}
    .brand {{ font-size: 1.35rem; font-weight: 700; color: var(--text); text-decoration: none; display: flex; align-items: center; gap: 8px; }}
    .badge {{ font-size: 0.75rem; padding: 2px 10px; border-radius: 999px; background: var(--accent-soft); color: var(--accent); font-weight: 600; }}
    .date-tag {{ color: var(--muted); font-size: 0.9rem; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 28px 32px; box-shadow: 0 4px 20px rgba(13, 148, 136, 0.05); }}
    @media (max-width: 600px) {{ .card {{ padding: 20px 18px; }} }}
    article h1 {{ font-size: 1.65rem; margin-top: 0; line-height: 1.35; }}
    article h2 {{ font-size: 1.25rem; margin-top: 2rem; padding-left: 10px; border-left: 4px solid var(--accent); }}
    article h3 {{ font-size: 1.08rem; margin-top: 1.5rem; color: var(--accent); }}
    article a {{ color: var(--accent); word-break: break-all; }}
    article blockquote {{ margin: 1rem 0; padding: 10px 16px; border-left: 3px solid var(--accent); background: var(--accent-soft); border-radius: 0 8px 8px 0; color: var(--muted); }}
    article code {{ background: var(--code-bg); padding: 2px 6px; border-radius: 5px; font-size: 0.9em; }}
    article hr {{ border: none; border-top: 1px solid var(--border); margin: 1.8rem 0; }}
    .sidebar {{ background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px; position: sticky; top: 20px; }}
    .sidebar h4 {{ margin: 0 0 12px; font-size: 0.92rem; color: var(--muted); }}
    .archive-list {{ list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 6px; max-height: 65vh; overflow-y: auto; }}
    .archive-list a {{ display: block; padding: 6px 10px; border-radius: 8px; text-decoration: none; color: var(--text); font-size: 0.92rem; }}
    .archive-list a:hover, .archive-list a.active {{ background: var(--accent-soft); color: var(--accent); font-weight: 600; }}
    footer {{ grid-column: 1 / -1; text-align: center; color: var(--muted); font-size: 0.85rem; margin-top: 16px; }}
  </style>
</head>
<body>
  <div class="top-bar"></div>
  <div class="layout">
    <header class="header">
      <a class="brand" href="{home_href}">
        <span>知识果壳 · X 情报早报</span>
        <span class="badge">每日 08:00 自动更新</span>
      </a>
      <span class="date-tag">当前期数：{current_date}</span>
    </header>
    <main class="card"><article>{content_html}</article></main>
    <aside class="sidebar">
      <h4>历史归档（{total_count} 期）</h4>
      <ul class="archive-list">{archive_items}</ul>
    </aside>
    <footer>由 GitHub Actions + FxTwitter 开源情报管线自动构建</footer>
  </div>
</body>
</html>
"""


def build_site():
    SITE_DIR.mkdir(parents=True, exist_ok=True)
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    md_files = sorted(REPORTS_DIR.glob("*.md"), key=lambda p: p.stem, reverse=True)

    if not md_files:
        empty_html = HTML_TEMPLATE.format(
            page_title="等待首期生成", home_href="./index.html", current_date="暂无数据",
            content_html="<h1>欢迎使用私人 X 情报早报</h1><p>请前往 GitHub 仓库的 <strong>Actions</strong> 页面手动运行一次 <code>Daily X Intel Brief & Pages</code>。</p>",
            total_count=0, archive_items="<li><span style='color:var(--muted);font-size:0.88rem;'>暂无历史归档</span></li>",
        )
        (SITE_DIR / "index.html").write_text(empty_html, encoding="utf-8")
        return

    dates = [f.stem for f in md_files]

    def make_links(active_date: str, prefix: str) -> str:
        items = []
        for idx, d in enumerate(dates):
            href = f"{prefix}index.html" if idx == 0 else f"{prefix}archive/{d}.html"
            cls = ' class="active"' if d == active_date else ""
            label = f"{d}（最新）" if idx == 0 else d
            items.append(f'<li><a href="{href}"{cls}>{html.escape(label)}</a></li>')
        return "\n".join(items)

    for idx, md_file in enumerate(md_files):
        date_str = md_file.stem
        content_html = markdown.markdown(md_file.read_text(encoding="utf-8"), extensions=["extra", "sane_lists", "nl2br"])
        arch_page = HTML_TEMPLATE.format(
            page_title=date_str, home_href="../index.html", current_date=date_str,
            content_html=content_html, total_count=len(dates), archive_items=make_links(date_str, "../"),
        )
        (ARCHIVE_DIR / f"{date_str}.html").write_text(arch_page, encoding="utf-8")
        if idx == 0:
            home_page = HTML_TEMPLATE.format(
                page_title=f"最新 {date_str}", home_href="./index.html", current_date=date_str,
                content_html=content_html, total_count=len(dates), archive_items=make_links(date_str, "./"),
            )
            (SITE_DIR / "index.html").write_text(home_page, encoding="utf-8")

    print(f"[SITE] Built {len(md_files)} report page(s) into ./site/")


if __name__ == "__main__":
    build_site()

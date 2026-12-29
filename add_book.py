#!/usr/bin/env python3
"""
add_book.py — บอทแปลงไฟล์ Markdown (.md) เป็นหน้าอ่าน eBook HTML
และลงทะเบียนเข้าชั้นหนังสือ d:\EBook (data/books.json + sitemap.xml + index.html fallback)

วิธีใช้งาน:
  python add_book.py path\to\book.md --id my-book --title "ชื่อหนังสือ" --subtitle "คำโปรย" --category "คู่มือ How-to"
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "books.json"
BOOKS_DIR = ROOT / "books"
SITEMAP_FILE = ROOT / "sitemap.xml"
INDEX_FILE = ROOT / "index.html"

PRONUNCIATION_MAP = {
    r"\beBook\b": "อี บุ๊ก",
    r"\be-book\b": "อี บุ๊ก",
    r"อีบุ๊ก": "อี บุ๊ก",
    r"อีบุค": "อี บุ๊ก",
    r"\bEPUB\b": "อี พับ",
    r"อีผับ": "อี พับ",
    r"\bISBN\b": "ไอ เอส บี เอ็น",
    r"ไอเอสบีเอ็น": "ไอ เอส บี เอ็น",
    r"\bPDF\b": "พี ดี เอฟ",
    r"\bSEO\b": "เอส อี โอ",
    r"\bAI\b": "เอไอ",
    r"\bCreative IP\b": "ครีเอทีฟ ไอพี",
}


def unescape_gdoc_md(text: str) -> str:
    return re.sub(r"\\([\\`*_{}\[\]()#+\-.!|$<>~])", r"\1", text)


def normalize_for_tts(text: str) -> str:
    # Strip markdown table separator lines (| :---- |) and pipe symbols
    clean = re.sub(r"^\|[\s:\-|]+\|$", " ", text, flags=re.M)
    clean = unescape_gdoc_md(clean)
    clean = re.sub(r"[#*_`>|]+", " ", clean)
    clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
    for pattern, replacement in PRONUNCIATION_MAP.items():
        clean = re.sub(pattern, replacement, clean, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", clean).strip()


def generate_chapter_audio(text: str, out_mp3: Path, speed: float = 1.2, volume: float = 3.0) -> bool:
    try:
        from gtts import gTTS
        import imageio_ffmpeg
    except ImportError:
        print("  ! ข้ามการสร้างเสียง: ไม่พบ gTTS หรือ imageio_ffmpeg", file=sys.stderr)
        return False

    spoken = normalize_for_tts(text)
    if len(spoken) < 5:
        return False
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    raw_mp3 = out_mp3.with_suffix(".raw.mp3")
    gTTS(text=spoken, lang="th", slow=False).save(str(raw_mp3))
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    af = f"atempo={speed},volume={volume},alimiter=limit=0.95"
    subprocess.run([ff, "-y", "-i", str(raw_mp3), "-af", af, str(out_mp3)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    raw_mp3.unlink(missing_ok=True)
    return True


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-")
    return slug or "new-book"


def inline_md(text: str) -> str:
    text = unescape_gdoc_md(text)
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)
    text = re.sub(r"\[(.+?)\]\((https?://[^\s)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', text)
    return text


def md_to_html_and_toc(md_text: str):
    lines = md_text.splitlines()
    html_parts = []
    toc_items = []
    in_ul = False
    in_ol = False
    table_rows = []
    sec_idx = 0

    def close_lists():
        nonlocal in_ul, in_ol
        if in_ul:
            html_parts.append("</ul>")
            in_ul = False
        if in_ol:
            html_parts.append("</ol>")
            in_ol = False

    def flush_table():
        nonlocal table_rows
        if not table_rows:
            return
        html_parts.append('<div class="table-wrap" style="overflow-x:auto; margin:16px 0;"><table style="width:100%; border-collapse:collapse; font-size:0.92em; border:1px solid var(--border);">')
        for r_idx, cols in enumerate(table_rows):
            tag = "th" if r_idx == 0 else "td"
            bg = "background:var(--surface-alt); font-weight:600;" if r_idx == 0 else ""
            cells = "".join(f'<{tag} style="padding:10px 12px; border:1px solid var(--border); text-align:left; vertical-align:top; {bg}">{inline_md(c.strip())}</{tag}>' for c in cols)
            html_parts.append(f"<tr>{cells}</tr>")
        html_parts.append("</table></div>")
        table_rows = []

    for raw in lines:
        line = raw.strip()
        if not line or re.match(r"^!\[\]\[image\d+\]$", line):
            close_lists()
            flush_table()
            continue

        # Markdown table row
        if line.startswith("|") and line.endswith("|"):
            close_lists()
            if re.match(r"^\|[\s:\-|]+\|$", line):
                continue
            cols = [c for c in line[1:-1].split("|")]
            table_rows.append(cols)
            continue
        else:
            flush_table()

        # Headings
        m = re.match(r"^(#{1,4})\s+(.*)$", line)
        if m:
            close_lists()
            level = len(m.group(1))
            title = re.sub(r"\*\*(.+?)\*\*", r"\1", m.group(2).replace("\\.", ".")).strip()
            sec_idx += 1
            anchor = f"sec-{sec_idx}"
            if level <= 2:
                html_parts.append(f'<h2 id="{anchor}">{inline_md(title)}</h2>')
                toc_items.append(f'<li><a href="#{anchor}">{html.escape(title)}</a></li>')
            else:
                html_parts.append(f'<h3 id="{anchor}">{inline_md(title)}</h3>')
                toc_items.append(f'<li><a class="toc-sub" href="#{anchor}">{html.escape(title)}</a></li>')
            continue

        # Unordered list
        m_ul = re.match(r"^[-*•]\s+(.*)$", line)
        if m_ul:
            if in_ol:
                html_parts.append("</ol>")
                in_ol = False
            if not in_ul:
                html_parts.append("<ul>")
                in_ul = True
            html_parts.append(f"<li>{inline_md(m_ul.group(1))}</li>")
            continue

        # Ordered list
        m_ol = re.match(r"^\d+\\?\.\s+(.*)$", line)
        if m_ol:
            if in_ul:
                html_parts.append("</ul>")
                in_ul = False
            if not in_ol:
                html_parts.append("<ol>")
                in_ol = True
            html_parts.append(f"<li>{inline_md(m_ol.group(1))}</li>")
            continue

        close_lists()
        html_parts.append(f"<p>{inline_md(line)}</p>")

    close_lists()
    flush_table()
    return "\n        ".join(html_parts), "\n        ".join(toc_items)


def build_reader_html(book: dict, body_html: str, toc_html: str) -> str:
    title = html.escape(book["title"])
    subtitle = html.escape(book.get("subtitle", ""))
    desc = html.escape(book.get("description", subtitle or title))
    book_id = book["id"]
    gradient = book.get("coverGradient", "linear-gradient(135deg, #1e3a8a 0%, #2563eb 55%, #0284c7 100%)")
    return f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <meta name="description" content="{desc}" />
  <meta property="og:type" content="book" />
  <meta property="og:title" content="{title}" />
  <meta property="og:description" content="{desc}" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Thai:wght@400;500;600;700&family=Sarabun:wght@400;500;600&display=swap" rel="stylesheet" />
  <style>
    :root {{ --bg:#f8fafc; --surface:#fff; --surface-alt:#f1f5f9; --text:#1e293b; --text-muted:#475569; --accent:#2563eb; --accent-soft:#eff6ff; --border:#e2e8f0; --reader-font-size:17px; }}
    [data-theme="sepia"] {{ --bg:#f4ecd8; --surface:#fbf6ea; --surface-alt:#efe5cc; --text:#3d3122; --text-muted:#6b5742; --accent:#b45309; --accent-soft:#fef3c7; --border:#e2d5b7; }}
    [data-theme="dark"] {{ --bg:#0f172a; --surface:#1e293b; --surface-alt:#0f172a; --text:#e2e8f0; --text-muted:#94a3b8; --accent:#60a5fa; --accent-soft:rgba(59,130,246,0.16); --border:#334155; }}
    * {{ box-sizing:border-box; }}
    html {{ scroll-behavior:smooth; }}
    body {{ margin:0; font-family:"Sarabun",sans-serif; background:var(--bg); color:var(--text); font-size:var(--reader-font-size); line-height:1.85; }}
    h1,h2,h3,.ui-font {{ font-family:"Noto Sans Thai",sans-serif; }}
    .progress-track {{ position:fixed; top:0; left:0; width:100%; height:4px; z-index:100; }}
    .progress-bar {{ height:100%; width:0%; background:linear-gradient(90deg,#2563eb,#06b6d4); }}
    .topbar {{ position:sticky; top:0; z-index:50; display:flex; align-items:center; justify-content:space-between; gap:10px; padding:10px 16px; background:var(--surface); border-bottom:1px solid var(--border); }}
    .topbar-left,.controls {{ display:flex; align-items:center; gap:8px; }}
    .book-title-mini {{ font-size:0.9rem; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:340px; }}
    .btn {{ font-family:"Noto Sans Thai",sans-serif; font-size:0.84rem; border:1px solid var(--border); background:var(--surface); color:var(--text); padding:6px 10px; border-radius:8px; cursor:pointer; text-decoration:none; }}
    .btn:hover {{ background:var(--surface-alt); }}
    .layout {{ display:flex; max-width:1240px; margin:0 auto; }}
    .sidebar {{ width:280px; flex-shrink:0; position:sticky; top:54px; height:calc(100vh - 54px); overflow-y:auto; padding:18px 14px; border-right:1px solid var(--border); background:var(--surface); }}
    .toc-list {{ list-style:none; margin:0; padding:0; }}
    .toc-list a {{ display:block; padding:6px 10px; border-radius:8px; font-size:0.86rem; color:var(--text-muted); text-decoration:none; }}
    .toc-list a:hover {{ background:var(--accent-soft); color:var(--accent); }}
    .toc-sub {{ padding-left:18px !important; font-size:0.8rem !important; }}
    .content {{ flex:1; min-width:0; padding:24px 20px 80px; }}
    .book-page {{ max-width:820px; margin:0 auto; background:var(--surface); border:1px solid var(--border); border-radius:16px; padding:36px 40px; -webkit-user-select:none; user-select:none; }}
    .cover {{ text-align:center; padding:32px 20px; margin-bottom:32px; border-radius:14px; background:{gradient}; color:#fff; }}
    h2 {{ color:var(--accent); margin-top:28px; }}
    .toc-toggle {{ display:none; }}
    @media (max-width:960px) {{
      .toc-toggle {{ display:inline-flex; }}
      .sidebar {{ position:fixed; top:0; left:0; height:100vh; z-index:60; transform:translateX(-100%); transition:transform .25s ease; }}
      .sidebar.open {{ transform:translateX(0); }}
      .book-page {{ padding:22px 16px; }}
    }}
    @media print {{
      body * {{ display:none !important; }}
      body::after {{ content:"เนื้อหานี้สงวนลิขสิทธิ์ ไม่อนุญาตให้พิมพ์หรือทำซ้ำ"; display:block; text-align:center; padding:80px 20px; font-family:"Noto Sans Thai",sans-serif; }}
    }}
  </style>
</head>
<body>
  <div class="progress-track"><div class="progress-bar" id="progressBar"></div></div>
  <header class="topbar">
    <div class="topbar-left">
      <a href="../../index.html" class="btn">← ชั้นหนังสือ</a>
      <button class="btn toc-toggle" id="tocToggle">☰</button>
      <div class="book-title-mini ui-font">{title}</div>
    </div>
    <div class="controls">
      <button class="btn" id="fontDec">A-</button>
      <button class="btn" id="fontInc">A+</button>
      <button class="btn" id="themeBtn">🌙</button>
    </div>
  </header>
  <div class="layout">
    <nav class="sidebar" id="sidebar">
      <ul class="toc-list">{toc_html}</ul>
    </nav>
    <main class="content">
      <article class="book-page">
        <div class="cover">
          <h1>{title}</h1>
          <p>{subtitle}</p>
        </div>
        {body_html}
        <div style="margin-top:32px; padding:22px; border-radius:14px; background:var(--accent-soft); border:1px solid var(--border); text-align:center;" class="ui-font">
          <div style="font-size:1.05rem; font-weight:700; margin-bottom:6px;">📩 อยากรับ eBook เล่มใหม่ก่อนใคร?</div>
          <div style="font-size:0.9rem; color:var(--text-muted); margin-bottom:14px;">แอดไลน์รับอัปเดตหนังสือและคู่มือดีๆ ฟรีทันทีที่มีเล่มใหม่</div>
          <a href="https://line.me/R/ti/p/@137gsref" target="_blank" rel="noopener" style="display:inline-flex; align-items:center; gap:8px; background:#06c755; color:#fff; text-decoration:none; font-weight:700; padding:10px 22px; border-radius:999px;">💬 เพิ่มเพื่อน LINE (@137gsref)</a>
        </div>
      </article>
    </main>
  </div>
  <script>
    const BOOK_ID = '{book_id}';
    const progressBar = document.getElementById('progressBar');
    let saveTimer = null;
    window.addEventListener('scroll', () => {{
      const h = document.documentElement;
      const max = h.scrollHeight - h.clientHeight;
      const pct = max > 0 ? Math.min(100, Math.round((h.scrollTop / max) * 100)) : 0;
      progressBar.style.width = `${{pct}}%`;
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => {{
        try {{ localStorage.setItem(`ebook-progress-${{BOOK_ID}}`, JSON.stringify({{ percent: pct, scrollY: Math.round(h.scrollTop), updatedAt: Date.now() }})); }} catch {{}}
      }}, 250);
    }});
    document.getElementById('tocToggle').addEventListener('click', () => document.getElementById('sidebar').classList.toggle('open'));
    let fontSize = Number(localStorage.getItem('ebook-font-size')) || 17;
    const applyFont = () => {{ document.documentElement.style.setProperty('--reader-font-size', `${{fontSize}}px`); localStorage.setItem('ebook-font-size', fontSize); }};
    applyFont();
    document.getElementById('fontDec').addEventListener('click', () => {{ fontSize = Math.max(14, fontSize - 1); applyFont(); }});
    document.getElementById('fontInc').addEventListener('click', () => {{ fontSize = Math.min(24, fontSize + 1); applyFont(); }});
    const themes = ['light','sepia','dark'];
    let theme = localStorage.getItem('ebook-theme') || 'light';
    const applyTheme = () => {{ document.documentElement.setAttribute('data-theme', theme); localStorage.setItem('ebook-theme', theme); }};
    applyTheme();
    document.getElementById('themeBtn').addEventListener('click', () => {{ theme = themes[(themes.indexOf(theme)+1)%3]; applyTheme(); }});
    document.addEventListener('contextmenu', e => e.preventDefault());
    document.addEventListener('copy', e => e.preventDefault());
    document.addEventListener('keydown', e => {{
      if ((e.ctrlKey || e.metaKey) && ['c','s','p','u'].includes((e.key||'').toLowerCase())) e.preventDefault();
    }});
  </script>
</body>
</html>
"""


def update_sitemap(book_id: str):
    if not SITEMAP_FILE.exists():
        return
    content = SITEMAP_FILE.read_text(encoding="utf-8")
    entry_loc = f"https://yourdomain.com/books/{book_id}/"
    if entry_loc in content:
        return
    new_entry = f"  <url>\n    <loc>{entry_loc}</loc>\n    <priority>0.8</priority>\n  </url>\n</urlset>"
    content = content.replace("</urlset>", new_entry)
    SITEMAP_FILE.write_text(content, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="เพิ่ม eBook ใหม่เข้าชั้นหนังสือ d:\\EBook")
    parser.add_argument("source", help="ไฟล์ต้นฉบับ .md")
    parser.add_argument("--id", help="รหัสโฟลเดอร์ (ภาษาอังกฤษตัวเล็ก เช่น book-02)")
    parser.add_argument("--title", required=True, help="ชื่อหนังสือ")
    parser.add_argument("--subtitle", default="", help="คำโปรยสั้น")
    parser.add_argument("--category", default="คู่มือ How-to", help="หมวดหมู่")
    parser.add_argument("--badge", default="ใหม่ • อ่านฟรี", help="ป้ายบนปก")
    parser.add_argument("--description", default="", help="คำอธิบายย่อ")
    parser.add_argument("--cover", default="", help="ไฟล์ภาพปก (.jpg/.png)")
    parser.add_argument("--with-audio", action="store_true", help="สร้างไฟล์เสียง MP3 ด้วย gTTS + ffmpeg (ดัง 3x, เร็ว 1.2x)")
    parser.add_argument("--audio-base-url", default="", help="URL ปลายทางของไฟล์เสียง เช่น Cloudflare R2 (เว้นว่างใช้ path ในเครื่อง)")
    args = parser.parse_args()

    src = Path(args.source)
    if not src.exists():
        print(f"ไม่พบไฟล์: {src}", file=sys.stderr)
        sys.exit(1)

    book_id = slugify(args.id or src.stem)
    out_dir = BOOKS_DIR / book_id
    out_dir.mkdir(parents=True, exist_ok=True)

    cover_rel = ""
    if args.cover and Path(args.cover).exists():
        ext = Path(args.cover).suffix.lower() or ".jpg"
        dest_cover = out_dir / f"cover{ext}"
        shutil.copy2(args.cover, dest_cover)
        cover_rel = f"books/{book_id}/cover{ext}"

    md_text = src.read_text(encoding="utf-8")
    body_html, toc_html = md_to_html_and_toc(md_text)

    if args.with_audio:
        audio_path = out_dir / "audio" / "summary.mp3"
        print("กำลังสร้างไฟล์เสียง MP3 (ดัง 3x, เร็ว 1.2x, ปรับคำอ่านภาษาไทย)...")
        if generate_chapter_audio(md_text[:3000], audio_path):
            src_url = f"{args.audio_base_url.rstrip('/')}/{book_id}/summary.mp3" if args.audio_base_url else "audio/summary.mp3"
            player_html = (
                f'<div style="margin:0 0 24px; padding:12px 14px; border-radius:12px; background:var(--surface-alt); border:1px solid var(--border);">'
                f'<div style="font-size:0.85rem; margin-bottom:6px;" class="ui-font">🎧 ฟังเสียงอ่าน (MP3)</div>'
                f'<audio controls preload="none" style="width:100%; height:36px;"><source src="{src_url}" type="audio/mpeg" /></audio>'
                f'</div>\n        '
            )
            body_html = player_html + body_html
            print(f"  ✓ สร้างไฟล์เสียงสำเร็จ: {audio_path}")

    book = {
        "id": book_id,
        "title": args.title,
        "subtitle": args.subtitle,
        "category": args.category,
        "badge": args.badge,
        "chapters": f"{toc_html.count('<li>')} หัวข้อ",
        "features": "มีเสียงอ่าน MP3" if args.with_audio else "อ่านออนไลน์ฟรี",
        "description": args.description or args.subtitle or args.title,
        "url": f"books/{book_id}/index.html",
        "coverImage": cover_rel,
        "coverGradient": "linear-gradient(135deg, #1e3a8a 0%, #2563eb 55%, #0284c7 100%)"
    }

    (out_dir / "index.html").write_text(build_reader_html(book, body_html, toc_html), encoding="utf-8")

    books = json.loads(DATA_FILE.read_text(encoding="utf-8")) if DATA_FILE.exists() else []
    books = [b for b in books if b.get("id") != book_id]
    books.insert(0, book)
    DATA_FILE.write_text(json.dumps(books, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    update_sitemap(book_id)
    print(f"เสร็จเรียบร้อย! สร้างหนังสือ '{args.title}' ที่ books/{book_id}/index.html")
    print("อัปเดต data/books.json และ sitemap.xml แล้ว")


if __name__ == "__main__":
    main()

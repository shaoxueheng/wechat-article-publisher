#!/usr/bin/env python3
"""
WeChat Official Account API client — publish articles to draft box.

Features:
  - Auto-generate cover image from article content (requires Pillow)
  - Upload cover to WeChat permanent material
  - Convert Markdown to HTML
  - Add article to draft box via official WeChat API

Authentication:
    Set WECHAT_APP_ID and WECHAT_APP_SECRET in .env file.

Usage:
    python wechat_api.py get-token
    python wechat_api.py add-draft --markdown /path/to/article.md
    python wechat_api.py add-draft --html /path/to/article.html
    python wechat_api.py add-draft --markdown /path/to/article.md --cover-image /path/to/cover.jpg
    python wechat_api.py add-draft --markdown /path/to/article.md --no-cover

Dependencies:
    pip install Pillow markdown
"""

import argparse
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Optional
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

WECHAT_API_BASE = "https://api.weixin.qq.com/cgi-bin"
TOKEN_CACHE_FILE = Path.home() / ".wechat_token_cache.json"
COVER_WIDTH, COVER_HEIGHT = 900, 500


# ---------------------------------------------------------------------------
# Environment & credentials
# ---------------------------------------------------------------------------

def load_env_file() -> None:
    current = Path.cwd()
    for _ in range(5):
        candidate = current / ".env"
        if candidate.exists():
            with open(candidate, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        key, value = line.split("=", 1)
                        key = key.strip()
                        value = value.strip().strip('"').strip("'")
                        if key and value:
                            os.environ.setdefault(key, value)
            return
        current = current.parent


def get_credentials() -> tuple[str, str]:
    load_env_file()
    app_id = os.environ.get("WECHAT_APP_ID", "")
    app_secret = os.environ.get("WECHAT_APP_SECRET", "")
    if not app_id or not app_secret:
        print("Error: WECHAT_APP_ID and WECHAT_APP_SECRET must be set in .env", file=sys.stderr)
        sys.exit(1)
    return app_id, app_secret


# ---------------------------------------------------------------------------
# Access token (file-cached)
# ---------------------------------------------------------------------------

def get_access_token() -> str:
    if TOKEN_CACHE_FILE.exists():
        try:
            cache = json.loads(TOKEN_CACHE_FILE.read_text(encoding="utf-8"))
            if cache.get("expires_at", 0) > time.time() + 60:
                return cache["access_token"]
        except Exception:
            pass

    app_id, app_secret = get_credentials()
    url = (f"{WECHAT_API_BASE}/token"
           f"?grant_type=client_credential&appid={app_id}&secret={app_secret}")
    try:
        with urlopen(Request(url), timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError) as e:
        print(f"Network Error: {e}", file=sys.stderr)
        sys.exit(1)

    if "errcode" in data:
        print(f"WeChat Error {data['errcode']}: {data.get('errmsg', '')}", file=sys.stderr)
        sys.exit(1)

    token = data["access_token"]
    try:
        TOKEN_CACHE_FILE.write_text(
            json.dumps({"access_token": token, "expires_at": time.time() + data.get("expires_in", 7200)}),
            encoding="utf-8",
        )
    except Exception:
        pass
    return token


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def wechat_post(endpoint: str, payload: dict) -> dict:
    token = get_access_token()
    url = f"{WECHAT_API_BASE}/{endpoint}?access_token={token}"
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    try:
        req = Request(url, data=body, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
        with urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError) as e:
        print(f"Network Error: {e}", file=sys.stderr)
        sys.exit(1)
    if result.get("errcode", 0) != 0:
        print(f"WeChat API Error {result['errcode']}: {result.get('errmsg', '')}", file=sys.stderr)
        sys.exit(1)
    return result


def wechat_upload(endpoint: str, file_path: str, file_type: str = "image") -> dict:
    """Upload a file to WeChat via multipart/form-data."""
    token = get_access_token()
    url = f"{WECHAT_API_BASE}/{endpoint}?access_token={token}&type={file_type}"

    file_data = Path(file_path).read_bytes()
    filename = Path(file_path).name
    boundary = uuid.uuid4().hex

    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="media"; filename="{filename}"\r\n'
        f"Content-Type: image/jpeg\r\n\r\n"
    ).encode("utf-8") + file_data + f"\r\n--{boundary}--\r\n".encode("utf-8")

    try:
        req = Request(
            url, data=body,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
            method="POST",
        )
        with urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except (HTTPError, URLError) as e:
        print(f"Network Error: {e}", file=sys.stderr)
        sys.exit(1)
    if result.get("errcode", 0) != 0:
        print(f"WeChat Upload Error {result['errcode']}: {result.get('errmsg', '')}", file=sys.stderr)
        sys.exit(1)
    return result


# ---------------------------------------------------------------------------
# Cover image generation
# ---------------------------------------------------------------------------

# Color schemes keyed by topic keywords
_COLOR_SCHEMES = [
    (["ai", "人工智能", "机器学习", "大模型", "gpt", "llm", "智能", "算法", "神经"],
     {"grad_top": (10, 20, 60), "grad_bot": (40, 10, 80), "accent": (80, 160, 255), "text": (240, 240, 255)}),
    (["科技", "技术", "编程", "代码", "开发", "软件", "数字", "互联网", "区块链"],
     {"grad_top": (0, 40, 80), "grad_bot": (0, 20, 50), "accent": (0, 200, 220), "text": (220, 245, 255)}),
    (["商业", "创业", "管理", "战略", "市场", "品牌", "营销", "运营"],
     {"grad_top": (15, 25, 55), "grad_bot": (45, 60, 100), "accent": (255, 180, 50), "text": (255, 248, 220)}),
    (["健康", "医疗", "养生", "运动", "营养", "心理", "生活"],
     {"grad_top": (5, 60, 45), "grad_bot": (10, 90, 60), "accent": (80, 230, 140), "text": (220, 255, 235)}),
    (["金融", "投资", "理财", "股票", "经济", "财富", "资产"],
     {"grad_top": (50, 35, 5), "grad_bot": (30, 20, 0), "accent": (255, 200, 60), "text": (255, 245, 210)}),
    (["文化", "历史", "艺术", "哲学", "文学", "教育", "读书"],
     {"grad_top": (40, 20, 50), "grad_bot": (60, 30, 40), "accent": (220, 130, 200), "text": (255, 235, 250)}),
]
_DEFAULT_SCHEME = {"grad_top": (15, 30, 65), "grad_bot": (35, 15, 55), "accent": (130, 180, 255), "text": (240, 240, 255)}


def _pick_scheme(text: str) -> dict:
    text_lower = text.lower()
    for keywords, scheme in _COLOR_SCHEMES:
        if any(kw in text_lower for kw in keywords):
            return scheme
    return _DEFAULT_SCHEME


def _get_font(size: int):
    from PIL import ImageFont
    font_paths = [
        "C:/Windows/Fonts/msyh.ttc",       # Microsoft YaHei (Windows)
        "C:/Windows/Fonts/msyhbd.ttc",     # Microsoft YaHei Bold
        "C:/Windows/Fonts/simhei.ttf",     # SimHei
        "C:/Windows/Fonts/simsun.ttc",     # SimSun
        "/System/Library/Fonts/PingFang.ttc",                          # macOS
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",              # Linux
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    ]
    for path in font_paths:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_cjk(text: str, font, max_px: int, draw) -> list[str]:
    """Wrap CJK/mixed text to fit within max_px width."""
    lines, line = [], ""
    for ch in text:
        test = line + ch
        w = draw.textbbox((0, 0), test, font=font)[2]
        if w > max_px and line:
            lines.append(line)
            line = ch
        else:
            line = test
    if line:
        lines.append(line)
    return lines


def generate_cover(title: str, content: str, output_path: str) -> str:
    """
    Generate a styled cover image (900×500 JPEG) based on article title and content.
    Color scheme is chosen automatically from article keywords.

    Requires: pip install Pillow
    """
    try:
        from PIL import Image, ImageDraw, ImageFilter
    except ImportError:
        print("Error: Pillow not installed. Run: pip install Pillow", file=sys.stderr)
        sys.exit(1)

    scheme = _pick_scheme(title + " " + content[:300])
    W, H = COVER_WIDTH, COVER_HEIGHT

    img = Image.new("RGB", (W, H))
    draw = ImageDraw.Draw(img)

    # --- Gradient background ---
    r0, g0, b0 = scheme["grad_top"]
    r1, g1, b1 = scheme["grad_bot"]
    for y in range(H):
        t = y / H
        draw.line([(0, y), (W, y)], fill=(
            int(r0 + (r1 - r0) * t),
            int(g0 + (g1 - g0) * t),
            int(b0 + (b1 - b0) * t),
        ))

    # --- Subtle diagonal texture lines ---
    for i in range(-H, W + H, 60):
        draw.line([(i, 0), (i + H, H)], fill=(255, 255, 255, 8), width=1)

    # --- Bottom dark overlay for text legibility ---
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ov_draw = ImageDraw.Draw(overlay)
    for y in range(H // 2, H):
        alpha = int(160 * (y - H // 2) / (H // 2))
        ov_draw.line([(0, y), (W, y)], fill=(0, 0, 0, alpha))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    # --- Accent bar (left edge) ---
    ar, ag, ab = scheme["accent"]
    bar_w = 8
    for y in range(H):
        alpha = 1.0 - abs(y / H - 0.5) * 1.2
        alpha = max(0.0, min(1.0, alpha))
        r = int(scheme["grad_top"][0] * (1 - alpha) + ar * alpha)
        g = int(scheme["grad_top"][1] * (1 - alpha) + ag * alpha)
        b = int(scheme["grad_top"][2] * (1 - alpha) + ab * alpha)
        draw.line([(0, y), (bar_w, y)], fill=(r, g, b))

    # --- Accent horizontal line above title area ---
    line_y = int(H * 0.42)
    padding = 60
    draw.rectangle([padding, line_y, padding + 50, line_y + 3], fill=scheme["accent"])

    # --- Title text ---
    font_title = _get_font(48)
    title_lines = _wrap_cjk(title, font_title, W - padding * 2, draw)
    # Max 2 lines
    if len(title_lines) > 2:
        title_lines = title_lines[:2]
        title_lines[-1] = title_lines[-1][:-1] + "…"

    tr, tg, tb = scheme["text"]
    title_y = line_y + 20
    line_h = 60
    for line in title_lines:
        draw.text((padding, title_y), line, font=font_title, fill=(tr, tg, tb))
        title_y += line_h

    # --- Summary text ---
    summary_raw = ""
    for line in content.split("\n"):
        s = line.strip()
        if s and not re.match(r"^[#!>\-\*`]", s) and len(s) > 10:
            summary_raw = s
            break
    if summary_raw:
        # Truncate to ~50 chars
        if len(summary_raw) > 50:
            summary_raw = summary_raw[:49] + "…"
        font_summary = _get_font(22)
        summary_color = (int(tr * 0.75), int(tg * 0.75), int(tb * 0.75))
        draw.text((padding, title_y + 12), summary_raw, font=font_summary, fill=summary_color)

    # --- Decorative dots (bottom-right) ---
    dot_x, dot_y = W - 80, H - 60
    for di in range(3):
        for dj in range(3):
            cx = dot_x + di * 18
            cy = dot_y + dj * 18
            opacity = 60 + (di + dj) * 15
            draw.ellipse([cx - 3, cy - 3, cx + 3, cy + 3],
                         fill=(ar, ag, ab, opacity))

    # Apply slight blur for polish
    img = img.filter(ImageFilter.GaussianBlur(radius=0.5))

    img.save(output_path, "JPEG", quality=90)
    print(f"Cover image generated: {output_path}")
    return output_path


# ---------------------------------------------------------------------------
# WeChat material upload
# ---------------------------------------------------------------------------

def upload_cover_material(image_path: str) -> str:
    """Upload image as WeChat permanent material, return media_id."""
    print(f"Uploading cover image to WeChat: {image_path}")
    result = wechat_upload("material/add_material", image_path, file_type="image")
    media_id = result.get("media_id", "")
    print(f"Cover uploaded, media_id: {media_id}")
    return media_id


# ---------------------------------------------------------------------------
# Markdown → HTML
# ---------------------------------------------------------------------------

def markdown_to_html(md_text: str) -> str:
    try:
        import markdown as md_lib
        return md_lib.markdown(md_text, extensions=["fenced_code", "tables", "nl2br"])
    except ImportError:
        pass

    html = md_text
    html = re.sub(r"```[^\n]*\n(.*?)```",
                  lambda m: f"<pre><code>{m.group(1)}</code></pre>", html, flags=re.DOTALL)
    html = re.sub(r"^#### (.+)$", r"<h4>\1</h4>", html, flags=re.MULTILINE)
    html = re.sub(r"^### (.+)$", r"<h3>\1</h3>", html, flags=re.MULTILINE)
    html = re.sub(r"^## (.+)$", r"<h2>\1</h2>", html, flags=re.MULTILINE)
    html = re.sub(r"^# (.+)$", r"<h1>\1</h1>", html, flags=re.MULTILINE)
    html = re.sub(r"\*\*\*(.+?)\*\*\*", r"<strong><em>\1</em></strong>", html)
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
    html = re.sub(r"\*(.+?)\*", r"<em>\1</em>", html)
    html = re.sub(r"`([^`]+)`", r"<code>\1</code>", html)
    html = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img alt="\1" src="\2"/>', html)
    html = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', html)
    html = re.sub(r"^> (.+)$", r"<blockquote>\1</blockquote>", html, flags=re.MULTILINE)

    def _ul(m):
        items = re.findall(r"^[-*] (.+)$", m.group(0), re.MULTILINE)
        return "<ul>\n" + "".join(f"<li>{i}</li>\n" for i in items) + "</ul>"
    html = re.sub(r"(^[-*] .+\n?)+", _ul, html, flags=re.MULTILINE)

    def _ol(m):
        items = re.findall(r"^\d+\. (.+)$", m.group(0), re.MULTILINE)
        return "<ol>\n" + "".join(f"<li>{i}</li>\n" for i in items) + "</ol>"
    html = re.sub(r"(^\d+\. .+\n?)+", _ol, html, flags=re.MULTILINE)

    html = re.sub(r"^---+$", "<hr/>", html, flags=re.MULTILINE)
    blocks = re.split(r"\n{2,}", html)
    result = []
    for block in blocks:
        block = block.strip()
        if block and not re.match(r"^<[a-zA-Z/]", block):
            block = f"<p>{block}</p>"
        result.append(block)
    return "\n".join(result)


# ---------------------------------------------------------------------------
# File parsers
# ---------------------------------------------------------------------------

def parse_markdown(filepath: str) -> dict:
    path = Path(filepath)
    if not path.exists():
        print(f"Error: File not found: {filepath}", file=sys.stderr)
        sys.exit(1)

    raw = path.read_text(encoding="utf-8")
    lines = raw.strip().split("\n")

    title, content_start = "Untitled", 0
    for idx, line in enumerate(lines):
        s = line.strip()
        if not s:
            continue
        if s.startswith("# "):
            title, content_start = s[2:].strip(), idx + 1
        elif not s.startswith("!["):
            title = s[:64]
        break

    md_body = "\n".join(lines[content_start:]).strip()

    summary = None
    for line in lines[content_start:]:
        s = line.strip()
        if s and not re.match(r"^[#!>\-\*`]", s) and len(s) > 5:
            summary = s[:120]
            break

    return {
        "title": title[:64],
        "content": markdown_to_html(md_body),
        "raw_content": md_body,
        "summary": summary,
    }


def parse_html(filepath: str) -> dict:
    path = Path(filepath)
    if not path.exists():
        print(f"Error: File not found: {filepath}", file=sys.stderr)
        sys.exit(1)

    raw = path.read_text(encoding="utf-8")

    title = "Untitled"
    m = re.search(r"<title[^>]*>([^<]+)</title>", raw, re.IGNORECASE)
    if m:
        title = m.group(1).strip()
    else:
        m = re.search(r"<h1[^>]*>([^<]+)</h1>", raw, re.IGNORECASE)
        if m:
            title = m.group(1).strip()

    body_m = re.search(r"<body[^>]*>(.*?)</body>", raw, re.IGNORECASE | re.DOTALL)
    if body_m:
        html_content = body_m.group(1).strip()
    else:
        html_content = re.sub(r"<!DOCTYPE[^>]*>", "", raw, flags=re.IGNORECASE)
        html_content = re.sub(r"<html[^>]*>|</html>", "", html_content, flags=re.IGNORECASE)
        html_content = re.sub(r"<head[^>]*>.*?</head>", "", html_content,
                               flags=re.IGNORECASE | re.DOTALL).strip()

    summary = None
    p_m = re.search(r"<p[^>]*>(.*?)</p>", html_content, re.IGNORECASE | re.DOTALL)
    if p_m:
        summary = re.sub(r"<[^>]+>", "", p_m.group(1)).strip()[:120]

    plain_text = re.sub(r"<[^>]+>", " ", html_content)
    plain_text = re.sub(r"\s+", " ", plain_text).strip()

    return {
        "title": title[:64],
        "content": html_content,
        "raw_content": plain_text,
        "summary": summary,
    }


# ---------------------------------------------------------------------------
# Draft API
# ---------------------------------------------------------------------------

def add_draft(
    title: str,
    content: str,
    summary: Optional[str] = None,
    thumb_media_id: Optional[str] = None,
    author: Optional[str] = None,
    content_source_url: Optional[str] = None,
) -> dict:
    article: dict = {
        "title": title,
        "content": content,
        "need_open_comment": 0,
        "only_fans_can_comment": 0,
    }
    if summary:
        article["digest"] = summary
    if thumb_media_id:
        article["thumb_media_id"] = thumb_media_id
    if author:
        article["author"] = author
    if content_source_url:
        article["content_source_url"] = content_source_url
    return wechat_post("draft/add", {"articles": [article]})


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="WeChat Official Account API Client")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("get-token", help="Fetch and cache WeChat access token")

    dp = sub.add_parser("add-draft", help="Add article to WeChat draft box")
    dp.add_argument("--markdown", help="Path to Markdown file")
    dp.add_argument("--html", help="Path to HTML file")
    dp.add_argument("--title", help="Override article title")
    dp.add_argument("--summary", help="Article digest (max 120 chars)")
    dp.add_argument("--author", help="Author name")
    dp.add_argument("--source-url", help="Original article URL")
    cover_group = dp.add_mutually_exclusive_group()
    cover_group.add_argument("--cover-image", help="Local image to use as cover (auto-uploaded)")
    cover_group.add_argument("--thumb-media-id", help="Existing WeChat media_id for cover")
    cover_group.add_argument("--no-cover", action="store_true", help="Skip cover image")

    args = parser.parse_args()

    if args.command == "get-token":
        token = get_access_token()
        print(json.dumps({"status": "ok", "token_preview": token[:8] + "..."}, indent=2))

    elif args.command == "add-draft":
        if args.html:
            parsed = parse_html(args.html)
            src_path = args.html
        elif args.markdown:
            parsed = parse_markdown(args.markdown)
            src_path = args.markdown
        else:
            print("Error: --markdown or --html is required", file=sys.stderr)
            sys.exit(1)

        title = args.title or parsed["title"]
        content = parsed["content"]
        summary = args.summary or parsed.get("summary")

        # --- Cover image resolution ---
        thumb_media_id = None

        if args.no_cover:
            print("Skipping cover image.")

        elif args.thumb_media_id:
            thumb_media_id = args.thumb_media_id

        elif args.cover_image:
            thumb_media_id = upload_cover_material(args.cover_image)

        else:
            # Auto-generate from article content
            print("Generating cover image from article content...")
            cover_path = str(Path(src_path).parent / f"_cover_{uuid.uuid4().hex[:8]}.jpg")
            generate_cover(title, parsed.get("raw_content", content), cover_path)
            thumb_media_id = upload_cover_material(cover_path)
            # Clean up temp file
            try:
                Path(cover_path).unlink()
            except Exception:
                pass

        result = add_draft(
            title=title,
            content=content,
            summary=summary,
            thumb_media_id=thumb_media_id,
            author=args.author,
            content_source_url=args.source_url,
        )

        print(json.dumps({
            "success": True,
            "media_id": result.get("media_id"),
            "message": "文章已成功发布到公众号草稿箱",
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

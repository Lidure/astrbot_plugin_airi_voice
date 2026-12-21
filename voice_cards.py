"""Mobile-first chat cards. No network or dependency on another loaded plugin."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageOps, ImageFont

WIDTH = 1080
PAGE_SIZE = 60
LIST_MAX_BYTES = 3_000_000
LIST_WIDTH = 1440
LIST_COLUMNS = 3
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
LIGHT = ("#FFF0F6", "#FFF9FC", "#43243C", "#775368", "#A33268", "#F6DFEB")
DARK = ("#221B30", "#30263D", "#FFF5FC", "#E6C8DF", "#FFB4D9", "#533B55")


def background(plugin_dir, data_dir, config, now=None):
    now = now or datetime.now(timezone(timedelta(hours=8)))
    hour = now.astimezone(timezone(timedelta(hours=8))).hour if now.utcoffset() is not None else now.hour
    theme = config.get("voice_card_theme", "auto")
    dark = theme == "dark" or (theme != "light" and (hour < 6 or hour >= 18))
    mode = config.get("voice_card_background", "builtin")
    try:
        if mode == "poke":
            root = Path(plugin_dir).parent / "astrbot_plugin_airi_core" / "assets" / "rank_backgrounds"
            folder = root
            prefix = "dark-" if dark else "light-"
        elif mode == "gallery":
            root = Path(data_dir).parent / "astrbot_plugin_airi_gallery" / "gallery"
            category = str(config.get("voice_card_gallery_category", "AI绘图") or "AI绘图").strip()
            folder = root / category
            prefix = ""
            # A category must be an immediate child of the gallery.
            if folder.resolve().parent != root.resolve():
                return dark, None
            # Airi gallery stores the Poke illustrations in separate light/dark categories.
            themed = root / (category + ("暗" if dark else "亮"))
            if themed.resolve().parent == root.resolve() and themed.is_dir():
                folder = themed
        else:
            return dark, None
        candidates = [p for p in folder.iterdir()
                      if p.suffix.lower() in EXTENSIONS and p.name.startswith(prefix)
                      and p.is_file() and not p.is_symlink()]
        random.shuffle(candidates)
        for path in candidates[:24]:
            try:
                with Image.open(path) as source:
                    if source.width * source.height > 30_000_000:
                        continue
                    return dark, ImageOps.exif_transpose(source).convert("RGB")
            except (OSError, ValueError, Image.DecompressionBombError):
                continue
    except (OSError, ValueError):
        pass
    return dark, None


def mode_hint(mode):
    return {
        "direct": "直接发送名称，或使用 /语音 名称",
        "prefix": "发送 /语音 名称（也支持 #voice 名称）",
        "llm": "当前由 AI 选择语音，不能直接点播",
    }.get(mode, "发送 /语音 名称")


def help_groups(mode, admin, example):
    example = example or "语音名称"
    if mode == "llm":
        groups = [
            ("浏览语音", [("/语音列表", "查看有哪些语音"), ("/语音列表 2 或 /语音列表2", "查看第 2 页"), ("/语音列表all", "一次查看全部页（也可在 all 前加空格）"), ("/语音列表 关键词", "筛选主关键词或额外关键词")]),
            ("让 AI 发语音", [("请发一条语音", "唤醒 AI 后，用自然语言提出请求")]),
        ]
    else:
        groups = [
            ("01  找到喜欢的语音", [("/语音列表", "打开语音列表"), ("/语音列表 2 或 /语音列表2", "查看第 2 页"), ("/语音列表all", "一次查看全部页（也可在 all 前加空格）"), ("/语音列表 关键词", "筛选主关键词或额外关键词")]),
            ("02  点播或随机抽取", [(f"/语音 {example}", "发送对应语音"),
                                     ("/抽语音", "随机发送一条"),
                                     ("/抽语音 关键词", "从名称包含关键词的语音中随机抽取")]),
        ]
    if admin:
        groups.append(("管理语音", [("/添加语音 名称", "先引用一条语音，再发送命令"),
                                  ("/删除语音 名称", "仅删除通过聊天添加的语音"),
                                  ("/重载语音", "刷新语音库")]))
    return groups


def _wrap(draw, text, font, width):
    lines = []
    line = ""
    for char in str(text):
        if line and draw.textlength(line + char, font=font) > width:
            lines.append(line)
            line = char
        else:
            line += char
    return lines + [line]


def _panel(image, box, fill, alpha=213):
    ImageDraw.Draw(image, "RGBA").rounded_rectangle(box, 28, fill=(*_rgb(fill), alpha))


def _rgb(hex_color):
    return tuple(bytes.fromhex(hex_color.lstrip("#")))


def _canvas(height, dark, art, font, title, subtitle, hint):
    base, panel, ink, muted, accent, soft = DARK if dark else LIGHT
    image = Image.new("RGB", (WIDTH, height), base)
    draw = ImageDraw.Draw(image)
    # Keep a wide visible illustration at the top, and use soft glass below.
    if art is not None:
        natural = round(art.height * WIDTH / art.width)
        art_h = min(height, max(360, natural))
        fitted = ImageOps.fit(art, (WIDTH, art_h), method=Image.Resampling.LANCZOS,
                              centering=(0.5, 0.68))
        image.paste(fitted, (0, 0))
        if art_h < height:
            fade_h = min(160, art_h)
            fade = Image.new("RGB", (WIDTH, fade_h), base)
            mask = Image.new("L", fade.size)
            md = ImageDraw.Draw(mask)
            for y in range(fade_h):
                md.line((0, y, WIDTH, y), fill=round(255 * y / max(1, fade_h - 1)))
            image.paste(fade, (0, art_h - fade_h), mask)
    else:
        draw.ellipse((720, -190, 1260, 350), fill=soft)
        draw.ellipse((870, 120, 1150, 400), outline=accent, width=3)
    _panel(image, (36, 36, 740 if art is not None else 1044, 246), panel, 224)
    draw.text((66, 58), "AIRI  /  VOICE", font=font(24, True), fill=accent)
    draw.text((66, 92), title, font=font(58, True), fill=ink)
    draw.text((68, 176), subtitle, font=font(28), fill=muted)
    _panel(image, (36, 270, 1044, 346), panel)
    draw.text((64, 289), hint, font=font(32, True), fill=accent)
    return image


def _png(image):
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def render_help(font, mode, admin, example, dark=False, art=None, font_path=None):
    _, panel, ink, muted, accent, soft = DARK if dark else LIGHT
    groups = help_groups(mode, admin, example)
    texts = ["AIRI / VOICE 语音使用指南 第一次使用？照着例子发送即可 Airi音频 · 旧版 voice.* 命令仍可使用", mode_hint(mode)]
    for heading, rows in groups:
        texts.append(heading)
        for cmd, detail in rows:
            texts.extend((cmd, detail))
    selected = _list_font_factory(font, font_path, texts)
    if selected is not font:
        font = lambda size, bold=False: selected(round(size * 1.08), bold)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    cmd_font, detail_font = font(36, True), font(30)
    prepared = []
    for heading, rows in groups:
        items = [(_wrap(measure, cmd, cmd_font, 922), _wrap(measure, detail, detail_font, 922))
                 for cmd, detail in rows]
        prepared.append((heading, items, 86 + sum(46 * len(c) + 39 * len(d) + 22 for c, d in items)))
    height = 380 + sum(h + 20 for _, _, h in prepared) + 58
    image = _canvas(height, dark, art, font, "语音使用指南", "第一次使用？照着例子发送即可", mode_hint(mode))
    draw = ImageDraw.Draw(image)
    y = 370
    for heading, items, h in prepared:
        _panel(image, (36, y, 1044, y + h), panel)
        draw.text((64, y + 22), heading, font=font(33, True), fill=ink)
        pos = y + 78
        for commands, details in items:
            for line in commands:
                draw.text((66, pos), line, font=cmd_font, fill=accent)
                pos += 46
            for line in details:
                draw.text((66, pos), line, font=detail_font, fill=muted)
                pos += 39
            pos += 22
        y += h + 20
    draw.text((64, height - 52), "Airi音频  ·  旧版 voice.* 命令仍可使用", font=font(25), fill=muted)
    return _png(image)


def _list_image_bytes(image, illustrated):
    """Prefer full-resolution quality, with a strict 3 MB encoded-image limit."""
    if not illustrated:
        buf = BytesIO()
        image.save(buf, format="PNG", optimize=True)
        if buf.tell() <= LIST_MAX_BYTES:
            return buf.getvalue()
    for quality in (95, 92, 88, 83, 76, 68, 60):
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=quality, subsampling=0, optimize=True)
        if buf.tell() <= LIST_MAX_BYTES:
            return buf.getvalue()
    # The caller falls back to plain text rather than sending an oversized
    # image or silently shrinking the type below its intended readable size.
    raise ValueError("voice list image exceeds 3 MB")


def _list_canvas(height, dark, art):
    base, _, _, _, accent, soft = DARK if dark else LIGHT
    image = Image.new("RGB", (LIST_WIDTH, height), base)
    if art is not None:
        # Preserve the original illustration at natural proportions. On tall
        # lists extend the lower edge into the base color, rather than crop
        # the character horizontally. No Gaussian blur or duplicated artwork.
        natural = round(art.height * LIST_WIDTH / art.width)
        if natural >= height:
            return ImageOps.fit(art, image.size, method=Image.Resampling.LANCZOS,
                                centering=(0.5, 0.28))
        fitted = art.resize((LIST_WIDTH, max(1, natural)), Image.Resampling.LANCZOS)
        image.paste(fitted, (0, 0))
        fade_h = min(180, natural)
        fade = Image.new("L", (LIST_WIDTH, fade_h))
        fd = ImageDraw.Draw(fade)
        for y in range(fade_h):
            fd.line((0, y, LIST_WIDTH, y), fill=round(255 * y / max(1, fade_h - 1)))
        image.paste(Image.new("RGB", fade.size, base), (0, natural - fade_h), fade)
        return image

    draw = ImageDraw.Draw(image)
    draw.ellipse((960, -250, 1690, 480), fill=soft)
    draw.ellipse((-280, height - 460, 480, height + 280), fill=soft)
    draw.ellipse((1170, 100, 1570, 500), outline=accent, width=2)
    return image


def _glass(image, box, dark, illustrated, strong=False):
    """Tint only the text surface; keep original art visible through the glass."""
    _, panel, _, _, accent, _ = DARK if dark else LIGHT
    opacity = (200 if strong else (148 if dark else 144)) if illustrated else 234
    draw = ImageDraw.Draw(image, "RGBA")
    border = (255, 214, 240, 112) if dark else (255, 255, 255, 190)
    draw.rounded_rectangle(box, radius=20, fill=(*_rgb(panel), opacity),
                           outline=border, width=2)


def _centered_text(draw, x, y, h, value, font, ink, halo, stroke=0):
    bbox = draw.textbbox((0, 0), value, font=font, stroke_width=stroke)
    ty = y + (h - (bbox[3] - bbox[1])) // 2 - bbox[1]
    draw.text((x, ty), value, font=font, fill=ink,
              stroke_width=stroke, stroke_fill=halo)


def _list_tile(image, box, dark, illustrated):
    """Retain the deployed card shape, but improve its boundary and text contrast."""
    _, panel, _, _, _, _ = DARK if dark else LIGHT
    x, y, r, b = box
    d = ImageDraw.Draw(image, "RGBA")
    d.rounded_rectangle((x+1, y+3, r+1, b+3), radius=20,
                        fill=(23, 16, 35, 42) if dark else (125, 76, 103, 24))
    d.rounded_rectangle(box, radius=20,
                        fill=(*_rgb(panel), (207 if dark else 190) if illustrated else 234),
                        outline=(235, 179, 224, 190) if dark else (198, 147, 174, 185), width=3)
    d.rounded_rectangle((x+3, y+3, r-3, b-3), radius=17,
                        outline=(255, 225, 246, 80) if dark else (255, 255, 255, 180), width=1)


def _list_font_factory(fallback, font_path, texts):
    """Optional plugin-local rounded font; fall back if missing or incomplete."""
    if not font_path:
        return fallback
    try:
        probe = ImageFont.truetype(str(font_path), 43)
        missing = probe.getmask("\U0010ffff")
        signature = (missing.size, bytes(missing))
        for char in set("".join(texts)):
            if char.isspace():
                continue
            mask = probe.getmask(char)
            if not mask.getbbox() or (mask.size, bytes(mask)) == signature:
                return fallback
        cache = {43: probe}
        def load(size, bold=False):
            if size not in cache:
                try:
                    cache[size] = ImageFont.truetype(str(font_path), size)
                except (OSError, ValueError):
                    return fallback(size, bold)
            return cache[size]
        return load
    except (OSError, ValueError):
        return fallback


def render_list(font, names, page, total, pages, mode, dark=False, art=None, font_path=None, *, filtered=False):
    _, panel, ink, muted, accent, soft = DARK if dark else LIGHT
    font = _list_font_factory(font, font_path, list(names) + [
        "语音列表 筛选结果 共 个关键词 · 0123456789/页 上一页 下一页 已经是最后一页 /语音帮助",
        mode_hint(mode),
    ])
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    name_font = font(43, False)
    margin, gutter, inset = 30, 22, 25
    cell_w = (LIST_WIDTH - 2 * margin - (LIST_COLUMNS - 1) * gutter) // LIST_COLUMNS
    rows = []
    for i in range(0, len(names), LIST_COLUMNS):
        cells = [_wrap(measure, name, name_font, cell_w - 2 * inset - 4)
                 for name in names[i:i + LIST_COLUMNS]]
        rows.append((cells, max(85, 30 + max(map(len, cells)) * 55)))

    header_h, footer_h, row_gap = 114, 134, 19
    content_h = sum(h for _, h in rows) + max(0, len(rows) - 1) * row_gap
    height = max(340, header_h + content_h + footer_h + 18)
    image = _list_canvas(height, dark, art)
    illustrated = art is not None

    # One compact information strip replaces the old large title and hero.
    _glass(image, (margin, 18, LIST_WIDTH - margin, 84), dark, illustrated, True)
    draw = ImageDraw.Draw(image)
    _centered_text(draw, 52, 18, 66, "语音筛选结果" if filtered else "语音列表", font(39, True), ink, panel)
    meta = f"共 {total} 个关键词  ·  {page}/{pages} 页"
    meta_font = font(32, True)
    meta_w = draw.textlength(meta, font=meta_font)
    _centered_text(draw, int(LIST_WIDTH - 52 - meta_w), 18, 66, meta,
                   meta_font, ink, panel)

    # Three aligned columns, with a fine glass rim and contrasting text halo.
    # The art stays sharp everywhere; gaps and translucent fills show details.
    y = header_h
    for cells, h in rows:
        for col, lines in enumerate(cells):
            x = margin + col * (cell_w + gutter)
            _list_tile(image, (x, y, x + cell_w, y + h), dark, illustrated)
            draw = ImageDraw.Draw(image)
            ty = y + (h - len(lines) * 55) // 2
            for line in lines:
                _centered_text(draw, x + inset, ty, 55, line, name_font, ink,
                               panel, stroke=0)
                ty += 55
        y += h + row_gap

    footer_y = height - footer_h
    _glass(image, (margin, footer_y, LIST_WIDTH - margin, height - 18),
           dark, illustrated, True)
    draw = ImageDraw.Draw(image)
    nav = []
    if not filtered and page > 1:
        nav.append(f"上一页 /语音列表 {page - 1}")
    if not filtered and page < pages:
        nav.append(f"下一页 /语音列表 {page + 1}")
    nav_text = "筛选结果" if filtered else ("    ·    ".join(nav) or "已经是最后一页")
    _centered_text(draw, 52, footer_y + 4, 46, nav_text, font(32, True), ink, panel)
    hint = mode_hint(mode) + "  ·  /语音帮助"
    _centered_text(draw, 52, footer_y + 49, 46, hint, font(28), ink, panel)
    return _list_image_bytes(image, illustrated)

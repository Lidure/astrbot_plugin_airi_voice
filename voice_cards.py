"""Mobile-first chat cards. No network or dependency on another loaded plugin."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageOps

WIDTH = 1080
PAGE_SIZE = 48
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
            ("浏览语音", [("/语音列表", "查看有哪些语音"), ("/语音列表 2", "查看第 2 页")]),
            ("让 AI 发语音", [("请发一条语音", "唤醒 AI 后，用自然语言提出请求")]),
        ]
    else:
        groups = [
            ("01  找到喜欢的语音", [("/语音列表", "打开语音列表"), ("/语音列表 2", "查看第 2 页")]),
            ("02  点播或随机抽取", [(f"/语音 {example}", "发送对应语音"),
                                     ("/抽语音", "随机发送一条"),
                                     ("/抽语音 关键词", "从名称包含关键词的语音中随机抽取")]),
        ]
    groups.append(("更多帮助", [("/语音帮助", "重新打开这张指南"), ("/语音权限", "查看自己能否管理语音")]))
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


def render_help(font, mode, admin, example, dark=False, art=None):
    _, panel, ink, muted, accent, soft = DARK if dark else LIGHT
    groups = help_groups(mode, admin, example)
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
    """Preserve full resolution and avoid chroma blur on colored text."""
    buf = BytesIO()
    if illustrated:
        image.save(buf, format="JPEG", quality=88, subsampling=0, optimize=True)
    else:
        image.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _list_canvas(height, dark, art):
    base, _, _, _, accent, soft = DARK if dark else LIGHT
    image = Image.new("RGB", (LIST_WIDTH, height), base)
    if art is None:
        draw = ImageDraw.Draw(image)
        draw.ellipse((1000, -240, 1640, 390), fill=soft)
        draw.ellipse((1210, 115, 1550, 455), outline=accent, width=3)
        return image

    natural = round(art.height * LIST_WIDTH / art.width)
    art_h = min(height, max(360, natural))
    fitted = ImageOps.fit(art, (LIST_WIDTH, art_h), method=Image.Resampling.LANCZOS,
                          centering=(0.5, 0.68))
    image.paste(fitted, (0, 0))
    if art_h < height:
        fade_h = min(180, art_h)
        mask = Image.new("L", (LIST_WIDTH, fade_h))
        md = ImageDraw.Draw(mask)
        for y in range(fade_h):
            md.line((0, y, LIST_WIDTH, y), fill=round(255 * y / max(1, fade_h - 1)))
        image.paste(Image.new("RGB", mask.size, base), (0, art_h - fade_h), mask)
    return image


def render_list(font, names, page, total, pages, mode, dark=False, art=None):
    _, panel, ink, muted, accent, soft = DARK if dark else LIGHT
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    name_font = font(43, True)
    margin, gutter, inset = 32, 14, 20
    cell_w = (LIST_WIDTH - 2 * margin - (LIST_COLUMNS - 1) * gutter) // LIST_COLUMNS
    rows = []
    for i in range(0, len(names), LIST_COLUMNS):
        cells = [_wrap(measure, name, name_font, cell_w - 2 * inset)
                 for name in names[i:i + LIST_COLUMNS]]
        rows.append((cells, max(72, 18 + max(map(len, cells)) * 54)))

    header_h, footer_h, row_gap = 250, 122, 8
    content_h = sum(h for _, h in rows) + max(0, len(rows) - 1) * row_gap
    height = max(470, header_h + content_h + footer_h + 20)
    image = _list_canvas(height, dark, art)
    draw = ImageDraw.Draw(image)

    # Compact header: leave space at the right for the original illustration.
    _panel(image, (margin, 24, 1000 if art is not None else LIST_WIDTH - margin, 160), panel, 230)
    draw.text((58, 32), "AIRI / VOICE", font=font(25, True), fill=accent)
    draw.text((58, 62), "语音列表", font=font(58, True), fill=ink)
    summary = f"{total} 个关键词 · {page}/{pages} 页"
    draw.text((330, 85), summary, font=font(37, True), fill=muted)
    _panel(image, (margin, 174, LIST_WIDTH - margin, 234), panel, 238)
    draw.text((58, 184), mode_hint(mode), font=font(36, True), fill=accent)

    # A shared high-opacity surface keeps text legible even over busy artwork.
    if rows:
        _panel(image, (margin, header_h - 4, LIST_WIDTH - margin, header_h + content_h + 4),
               panel, 235)
    y = header_h
    for row_index, (cells, h) in enumerate(rows):
        for col, lines in enumerate(cells):
            x = margin + col * (cell_w + gutter)
            if row_index % 2 == 0:
                draw.rounded_rectangle((x + 5, y + 3, x + cell_w - 5, y + h - 3),
                                       radius=14, fill=soft)
            # Never truncate a keyword; users need the complete name to send it.
            ty = y + (h - len(lines) * 54) // 2
            for line in lines:
                draw.text((x + inset, ty), line, font=name_font, fill=ink)
                ty += 54
        y += h + row_gap

    footer_y = height - footer_h
    _panel(image, (margin, footer_y, LIST_WIDTH - margin, height - 20), panel, 238)
    nav = []
    if page > 1:
        nav.append(f"上一页 /语音列表 {page - 1}")
    if page < pages:
        nav.append(f"下一页 /语音列表 {page + 1}")
    draw.text((58, footer_y + 10), "     ·     ".join(nav) or "已经是最后一页",
              font=font(34, True), fill=accent)
    draw.text((58, footer_y + 55), "使用帮助：/语音帮助", font=font(32), fill=muted)
    return _list_image_bytes(image, art is not None)

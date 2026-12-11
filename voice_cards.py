"""Mobile-first chat cards. No network or dependency on another loaded plugin."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageOps, ImageFilter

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
    if art is not None:
        # A gently softened, continuous illustrated backdrop remains visible
        # between cards; the hero separately preserves the actual artwork.
        fitted = ImageOps.fit(art, image.size, method=Image.Resampling.LANCZOS,
                              centering=(0.5, 0.5))
        fitted = fitted.filter(ImageFilter.GaussianBlur(7))
        return Image.blend(fitted, image, 0.40 if dark else 0.32)

    draw = ImageDraw.Draw(image)
    draw.ellipse((960, -250, 1690, 480), fill=soft)
    draw.ellipse((-280, height - 460, 480, height + 280), fill=soft)
    draw.ellipse((1170, 100, 1570, 500), outline=accent, width=2)
    return image


def _flower(draw, x, y, radius, color):
    # Four rounded petals and a small center, no font or emoji dependencies.
    r = radius
    for dx, dy in ((-r, 0), (r, 0), (0, -r), (0, r)):
        draw.ellipse((x + dx - r, y + dy - r, x + dx + r, y + dy + r),
                     outline=color, width=2)
    draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=color)


def _hero_art(image, art, box, panel):
    """Show the original composition, without stretching or covering the face."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    # Contain rather than crop: portrait and landscape artwork remain intact.
    contained = ImageOps.contain(art, (w, h), method=Image.Resampling.LANCZOS)
    backing = ImageOps.fit(art, (w, h), method=Image.Resampling.LANCZOS)
    backing = Image.blend(backing.filter(ImageFilter.GaussianBlur(24)),
                          Image.new("RGB", (w, h), panel), 0.30)
    backing.paste(contained, ((w - contained.width) // 2, (h - contained.height) // 2))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=32, fill=255)
    image.paste(backing, (x1, y1), mask)
    ImageDraw.Draw(image).rounded_rectangle((x1, y1, x2 - 1, y2 - 1),
                                           radius=32, outline=panel, width=3)


def render_list(font, names, page, total, pages, mode, dark=False, art=None):
    _, panel, ink, muted, accent, soft = DARK if dark else LIGHT
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    name_font = font(43, True)
    margin, gutter, inset = 40, 16, 19
    cell_w = (LIST_WIDTH - 2 * margin - (LIST_COLUMNS - 1) * gutter) // LIST_COLUMNS
    rows = []
    for i in range(0, len(names), LIST_COLUMNS):
        cells = [_wrap(measure, name, name_font, cell_w - 2 * inset)
                 for name in names[i:i + LIST_COLUMNS]]
        rows.append((cells, max(70, 16 + max(map(len, cells)) * 54)))

    hero_h = 550 if art is not None else 332
    header_h, footer_h, row_gap = hero_h + 80, 120, 12
    content_h = sum(h for _, h in rows) + max(0, len(rows) - 1) * row_gap
    height = max(header_h + footer_h + 40, header_h + content_h + footer_h + 40)
    image = _list_canvas(height, dark, art)
    draw = ImageDraw.Draw(image)
    right = 800 if art is not None else LIST_WIDTH - margin
    _panel(image, (margin, 32, right, hero_h - 10), panel, 226)
    if art is not None:
        _hero_art(image, art, (824, 32, LIST_WIDTH - margin, hero_h - 10), panel)

    draw = ImageDraw.Draw(image)
    _flower(draw, 80, 77, 9, accent)
    draw.text((112, 58), "AIRI  /  VOICE COLLECTION", font=font(25, True), fill=accent)
    title_y = 116 if art is not None else 100
    draw.text((68, title_y), "语音列表", font=font(78, True), fill=ink)
    draw.text((72, title_y + 110), "找到喜欢的声音，和 Airi 一起聊天", font=font(32), fill=muted)
    if art is not None:
        draw.line((72, 300, right - 36, 300), fill=soft, width=3)
        # Editorial-style count and page numbers in a single compact metric row.
        draw.text((72, 320), str(total), font=font(70, True), fill=accent)
        draw.text((74, 407), "可用关键词", font=font(29), fill=muted)
        draw.text((406, 320), f"{page:02d}/{pages:02d}", font=font(56, True), fill=ink)
        draw.text((410, 407), "当前页 / 总页数", font=font(29), fill=muted)
    else:
        summary = f"共 {total} 个关键词  ·  第 {page}/{pages} 页"
        draw.text((72, 247), summary, font=font(36, True), fill=accent)

    hint_y = hero_h + 4
    _panel(image, (margin, hint_y, LIST_WIDTH - margin, hint_y + 56), panel, 230)
    draw.text((62, hint_y + 8), mode_hint(mode), font=font(32, True), fill=accent)

    # Separate glass cards reveal the background in the gutters. Use a strong
    # enough scrim for contrast; avoid solid stripes or a single opaque sheet.
    y = header_h
    for cells, h in rows:
        for col, lines in enumerate(cells):
            x = margin + col * (cell_w + gutter)
            _panel(image, (x, y, x + cell_w, y + h), panel, 209 if art is not None else 240)
            draw = ImageDraw.Draw(image)
            ty = y + (h - len(lines) * 54) // 2
            for line in lines:
                draw.text((x + inset, ty), line, font=name_font, fill=ink)
                ty += 54
        y += h + row_gap

    footer_y = height - footer_h
    _panel(image, (margin, footer_y, LIST_WIDTH - margin, height - 24), panel, 229)
    draw = ImageDraw.Draw(image)
    nav = []
    if page > 1:
        nav.append(f"上一页 /语音列表 {page - 1}")
    if page < pages:
        nav.append(f"下一页 /语音列表 {page + 1}")
    draw.text((64, footer_y + 8), "     ·     ".join(nav) or "已经是最后一页",
              font=font(34, True), fill=accent)
    draw.text((64, footer_y + 51), "使用帮助：/语音帮助", font=font(30), fill=muted)
    return _list_image_bytes(image, art is not None)

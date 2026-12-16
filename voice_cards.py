"""Mobile-first chat cards. No network or dependency on another loaded plugin."""
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import random
import re

from PIL import Image, ImageDraw, ImageOps, ImageChops, ImageFilter, ImageFont

WIDTH = 1080
PAGE_SIZE = 60
LIST_MAX_BYTES = 3_000_000
LIST_WIDTH = 2160
LIST_COLUMNS = 3
LIST_MAX_HEIGHT = 12000
LIST_FOOTER_HEIGHT = 188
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
    """Prefer full-resolution quality, with a strict 3 MB encoded-image limit."""
    if not illustrated:
        buf = BytesIO()
        image.save(buf, format="PNG", optimize=True)
        if buf.tell() <= LIST_MAX_BYTES:
            return buf.getvalue()
    for quality in (95, 92, 88, 83, 76, 68, 60, 52, 45):
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=quality, subsampling=0, optimize=True)
        if buf.tell() <= LIST_MAX_BYTES:
            return buf.getvalue()
    # On exceptionally detailed backgrounds, keep full resolution but allow
    # chroma subsampling before falling back to text.
    for quality in (65, 55, 45, 38, 32):
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=quality, subsampling=2, optimize=True)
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
        fade_h = min(360, max(180, height - natural), natural)
        fade = Image.new("L", (LIST_WIDTH, fade_h))
        fd = ImageDraw.Draw(fade)
        for y in range(fade_h):
            fd.line((0, y, LIST_WIDTH, y), fill=round(255 * y / max(1, fade_h - 1)))
        image.paste(Image.new("RGB", fade.size, base), (0, natural - fade_h), fade)
        return image

    draw = ImageDraw.Draw(image)
    draw.ellipse((LIST_WIDTH - 840, -250, LIST_WIDTH + 150, 520), fill=soft)
    draw.ellipse((-280, height - 460, 480, height + 280), fill=soft)
    draw.ellipse((LIST_WIDTH - 630, 100, LIST_WIDTH - 230, 500), outline=accent, width=2)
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


def _contrast_ratio(a, b):
    def luminance(rgb):
        values = [c / 255 for c in rgb]
        return sum(w * (c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4)
                   for w, c in zip((.2126, .7152, .0722), values))
    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)


def _list_opacity(dark):
    _, panel, ink, _, _, _ = DARK if dark else LIGHT
    extreme = 255 if dark else 0
    for alpha in range(155, 256):
        mixed = tuple(round((p * alpha + extreme * (255 - alpha)) / 255)
                      for p in _rgb(panel))
        if _contrast_ratio(_rgb(ink), mixed) >= 4.5:
            return alpha
    return 255


def _list_geometry(columns):
    margin, gutter, inset = 76, 64, 38
    cell_w = (LIST_WIDTH - 2 * margin - (columns - 1) * gutter) // columns
    size = 82 if columns == 2 else 76
    return margin, gutter, inset, cell_w, size


def _list_columns(font, names, layout):
    if layout == "comfortable":
        return 2
    if layout != "auto":
        return 3
    if len(names) < 36:
        return 2
    _, _, inset, cell_w, size = _list_geometry(3)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    nf = font(size)
    overflow = sum(measure.textlength(name, font=nf) > cell_w - 2 * inset - 4
                   for name in names)
    return 3 if overflow * 10 <= len(names) else 2


def _list_wrap(draw, name, font, width):
    """Preserve Latin words when possible, without dropping any characters."""
    tokens = re.findall(r"[A-Za-z0-9]+|[\s\S]", name)
    lines, line = [], ""
    for token in tokens:
        if draw.textlength(token, font=font) > width:
            if line:
                lines.append(line)
                line = ""
            pieces = _wrap(draw, token, font, width)
            lines.extend(pieces[:-1])
            line = pieces[-1]
        elif line and draw.textlength(line + token, font=font) > width:
            lines.append(line)
            line = token
        else:
            line += token
    return lines + [line]


def _list_rows(font, names, columns, layout="spacious"):
    _, _, inset, cell_w, size = _list_geometry(columns)
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    fonts = {n: font(n) for n in (size, size - 4, size - 8)}
    max_w = cell_w - 2 * inset - 6
    rows = []
    for start in range(0, len(names), columns):
        cells = []
        for name in names[start:start + columns]:
            if len(name) > 2048:
                raise ValueError("voice keyword too long for image")
            # Modest local adjustment avoids unnecessary two-line labels.
            selected = next((n for n in fonts if measure.textlength(name, font=fonts[n]) <= max_w), size)
            lines = _list_wrap(measure, name, fonts[selected], max_w)
            cells.append((lines, selected))
        gap = 24 if layout == "compact" else 36
        padding = 35 if layout == "compact" else 48
        height = max(148 if layout == "compact" else 172,
                     max(len(lines) * (n + 12) + padding + gap for lines, n in cells))
        rows.append((height, cells))
    return rows


def _poster_header_height(rows, art, layout):
    if art is None:
        return 490
    if layout == "compact":
        return min(950, 480 + 25 * rows)
    return min(1480, 520 + 52 * rows)


def _poster_canvas(height, hero, dark, art):
    """Keep the original illustration sharp, with a gradual editorial fade."""
    base, _, _, _, _, _ = DARK if dark else LIGHT
    # A shallow top crop for shorter portrait artwork lets a tall masthead
    # show more of the subject below the sky, without stretching or replacing art.
    # Keep tall portraits and short pages at their original framing.
    framed_art = art
    if art is not None and hero >= 1000 and art.height / art.width < 1.5:
        crop_top = min(round(art.height * .12), round(360 * art.width / LIST_WIDTH))
        framed_art = art.crop((0, crop_top, art.width, art.height))
    image = _list_canvas(height, dark, framed_art)
    if art is None:
        return image
    # The upper illustration remains exposed. Only the reading area gradually
    # becomes calmer; no blur, replacement image or geometric distortion.
    start = max(0, hero - 180)
    end = min(height - LIST_FOOTER_HEIGHT, hero + 1150)
    fade = Image.new("L", (1, height - start))
    fd = ImageDraw.Draw(fade)
    for y in range(start, height):
        t = max(0, min(1, (y - start) / max(1, end - start)))
        opacity = round((205 if dark else 185) * t * t * (3 - 2 * t))
        fd.point((0, y - start), fill=opacity)
    image.paste(base, (0, start, LIST_WIDTH, height),
                fade.resize((LIST_WIDTH, height - start)))
    # Left-side soft veil for the unboxed masthead; it fades before the artwork.
    # A local gradient, rather than a full-width opaque information toolbar.
    veil_h = min(hero - 35, 700)
    veil_w = 1350
    mask = Image.new("L", (veil_w, veil_h))
    # Separable gradients avoid large per-pixel Python loops.
    x_ramp = Image.new("L", (veil_w, 1))
    xd = ImageDraw.Draw(x_ramp)
    for x in range(veil_w):
        t = max(0, min(1, (x - 760) / 590))
        xd.point((x, 0), fill=round(235 * (1 - t * t * (3 - 2 * t))))
    y_ramp = Image.new("L", (1, veil_h))
    yd = ImageDraw.Draw(y_ramp)
    for y in range(veil_h):
        t = max(0, min(1, (y - (veil_h - 170)) / 170))
        yd.point((0, y), fill=round(255 * (1 - t * t * (3 - 2 * t))))
    mask = ImageChops.multiply(x_ramp.resize(mask.size), y_ramp.resize(mask.size))
    image.paste(base, (0, 0, veil_w, veil_h), mask)
    return image


def _poster_title_font(font, size):
    for path in ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
                 "C:/Windows/Fonts/simsun.ttc", "NotoSerifCJK-Bold.ttc"):
        try:
            return ImageFont.truetype(path, size, index=2 if "NotoSerifCJK" in path else 0)
        except (OSError, ValueError):
            continue
    return font(size, True)


def _poster_sparkle(draw, x, y, radius, color):
    r = radius
    draw.polygon([(x, y-r), (x+r//4, y-r//4), (x+r, y),
                  (x+r//4, y+r//4), (x, y+r), (x-r//4, y+r//4),
                  (x-r, y), (x-r//4, y-r//4)], fill=color)


def _list_bubble_material(width, height, dark, illustrated):
    """Small reusable RGBA tile: soft gradient, a visible rim and local shadow."""
    radius = min(52, height // 3)
    pad = 12
    mask = Image.new("L", (width, height))
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, width - 1, height - 1), radius=radius, fill=255)
    inner = Image.new("L", mask.size)
    ImageDraw.Draw(inner).rounded_rectangle(
        (5, 5, width - 6, height - 6), radius=max(1, radius - 5), fill=255)
    rim = ImageChops.subtract(mask, inner)
    top, bottom = ("#493751", "#342941") if dark else ("#FFF8FC", "#F9E6F0")
    rim_top, rim_bottom = ("#E9B5DE", "#A67CA8") if dark else ("#FFFFFF", "#D69CB9")
    ramp = Image.linear_gradient("L").resize((width, height))
    gradient = ImageOps.colorize(ramp, black=top, white=bottom)
    edge = ImageOps.colorize(ramp, black=rim_top, white=rim_bottom)
    alpha = (215 if dark else 200) if illustrated else 242
    gradient.putalpha(mask.point(lambda value: value * alpha // 255))
    edge.putalpha(rim.point(lambda value: value * 238 // 255))
    shadow_mask = Image.new("L", (width + 2 * pad, height + 2 * pad))
    shadow_mask.paste(mask.point(lambda value: value * (56 if dark else 42) // 255),
                      (pad, pad + 3))
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(4))
    tile = Image.new("RGBA", shadow_mask.size, "#17121F" if dark else "#91647D")
    tile.putalpha(shadow_mask)
    tile.alpha_composite(gradient, (pad, pad))
    tile.alpha_composite(edge, (pad, pad))
    return tile


def _draw_list_bubble(image, box, dark, illustrated, cache=None):
    x, y, right, bottom = box
    key = (right - x + 1, bottom - y + 1, dark, illustrated)
    material = cache.get(key) if cache is not None else None
    if material is None:
        material = _list_bubble_material(*key)
        if cache is not None and len(cache) < 8:
            cache[key] = material
    image.paste(material, (x - 12, y - 12), material)
    # A restrained accent dash, with enough clearance above the text.
    if bottom - y >= 118:
        accent = "#EAB0D9" if dark else "#CA719F"
        ImageDraw.Draw(image).rounded_rectangle(
            (x + 38, y + 12, x + 94, y + 18), radius=3, fill=accent)


def render_list(font, names, page, total, pages, mode, dark=False, art=None,
                layout="spacious"):
    base, panel, ink, muted, accent, soft = DARK if dark else LIGHT
    if any(len(name) > 2048 for name in names):
        raise ValueError("voice keyword too long for image")
    columns = _list_columns(font, names, layout)
    margin, gutter, inset, cell_w, size = _list_geometry(columns)
    rows = _list_rows(font, names, columns, layout)
    hero = _poster_header_height(len(rows), art, layout)
    content_h = sum(h for h, _ in rows)
    height = hero + content_h + LIST_FOOTER_HEIGHT
    if height > LIST_MAX_HEIGHT:
        raise ValueError("voice list is too tall for image")
    image = _poster_canvas(height, hero, dark, art)
    illustrated = art is not None

    # Unboxed poster masthead, with separate page metadata.
    draw = ImageDraw.Draw(image)
    title_ink = "#FFE3F1" if dark else "#8B2857"
    label_font = font(48, True)
    shift = 48 if illustrated and hero >= 900 else 0
    _poster_sparkle(draw, margin + 13, 110 + shift, 12, accent)
    _centered_text(draw, margin + 42, 76 + shift, 68, "AIRI / VOICE", label_font, title_ink, panel)
    label_right = margin + 42 + int(draw.textlength("AIRI / VOICE", font=label_font))
    draw.line((label_right + 28, 110 + shift, label_right + 174, 110 + shift), fill=accent, width=3)
    _poster_sparkle(draw, label_right + 195, 110 + shift, 10, accent)
    title_font = _poster_title_font(font, 164 if illustrated else 140)
    _centered_text(draw, margin, 155 + shift, 184, "语音列表", title_font, title_ink, panel)
    title_w = int(draw.textlength("语音列表", font=title_font))
    rule_y = 346 + shift
    draw.line((margin + 8, rule_y, margin + title_w - 20, rule_y), fill=accent, width=4)
    _poster_sparkle(draw, margin + title_w + 5, rule_y, 11, accent)
    # Split longer mode guidance, without shrinking body labels or hiding aliases.
    if mode == "prefix":
        hint, sub = "点播 /语音 名称  ·  随机 /抽语音", "也支持 #voice 名称"
    elif mode == "direct":
        hint, sub = "直接发送语音名称  ·  随机 /抽语音", "也支持 /语音 名称"
    elif mode == "llm":
        hint, sub = "当前由 AI 选择语音，不能直接点播", ""
    else:
        hint, sub = "点播 /语音 名称  ·  随机 /抽语音", ""
    hint_font = font(44)
    # Builtin pages have a shorter masthead, so use two compact instruction lines.
    hint_y = 365 + shift
    _centered_text(draw, margin, hint_y, 52, hint, hint_font, ink, panel)
    if sub:
        _centered_text(draw, margin, hint_y + 58, 44, sub, font(35), muted, panel)
    meta = f"{total} 个关键词  ·  {page}/{pages} 页"
    meta_font = font(47, True)
    meta_w = int(draw.textlength(meta, font=meta_font))
    meta_x = LIST_WIDTH - margin - meta_w
    if illustrated:
        # A small soft local surface keeps page information legible on any art.
        _glass(image, (meta_x - 27, 52, LIST_WIDTH - margin + 25, 135), dark, True, True)
        draw = ImageDraw.Draw(image)
    _centered_text(draw, meta_x, 54, 78, meta, meta_font, ink, panel)
    if illustrated:
        draw.line((meta_x, 154, LIST_WIDTH - margin, 154), fill=accent, width=3)

    # Row-major reading order: each row is aligned, with only long labels wrapping.
    bubble_cache = {}
    gap = 24 if layout == "compact" else 36
    fonts = {n: font(n) for n in (size, size - 4, size - 8)}
    y = hero
    for h, cells in rows:
        top, bottom = y + gap // 2, y + h - (gap - gap // 2)
        for col, (lines, n) in enumerate(cells):
            x = margin + col * (cell_w + gutter)
            _draw_list_bubble(image, (x, top, x + cell_w, bottom),
                              dark, illustrated, bubble_cache)
            draw = ImageDraw.Draw(image)
            line_h = n + 12
            ty = top + 14 + (bottom - top - 14 - len(lines) * line_h) // 2
            for line in lines:
                _centered_text(draw, x + inset, ty, line_h, line, fonts[n], ink, panel)
                ty += line_h
        y += h

    # Lightweight magazine-style footer, keeping actual pagination commands.
    draw = ImageDraw.Draw(image)
    nav = []
    if page > 1:
        nav.append(f"上一页 /语音列表 {page - 1}")
    if page < pages:
        nav.append(f"下一页 /语音列表 {page + 1}")
    nav_text = "  ·  ".join(nav) or "全部已显示"
    nav_font = font(43)
    help_text = "/语音帮助"
    help_w = int(draw.textlength(help_text, font=nav_font))
    nav_w = int(draw.textlength(nav_text, font=nav_font))
    footer_y = y + 45
    _centered_text(draw, margin, footer_y, 85, help_text, nav_font, ink, panel)
    nav_x = LIST_WIDTH - margin - nav_w
    _centered_text(draw, nav_x, footer_y, 85, nav_text, nav_font, ink, panel)
    left, right = margin + help_w + 35, nav_x - 35
    if right - left > 100:
        cy = footer_y + 43
        middle = (left + right) // 2
        draw.line((left, cy, middle - 23, cy), fill=accent, width=3)
        draw.line((middle + 23, cy, right, cy), fill=accent, width=3)
        _poster_sparkle(draw, middle, cy, 12, accent)
    return _list_image_bytes(image, illustrated)

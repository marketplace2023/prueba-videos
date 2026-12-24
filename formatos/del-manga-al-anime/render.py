"""Expediente Anime · Del manga al anime.

Cada escena enfrenta una viñeta y el plano del anime que la adapta.
Uso:  python render.py --episode episodio.json --output video.mp4 [--cover portada.png]
"""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from motor import (FPS, H, W, add_grain, cli, ease_out, encode, episode_timing, faded,
                   font, gradient, hexrgb, kenburns, load_episode, smooth, soundtrack, wrap)

CREAM, INK, NIGHT = "#f6ecdc", "#16131b", "#0b0a10"
PAPER, SCREEN = "#f3efe6", "#d9d3c7"
RED, RED_LIGHT = "#cf3a22", "#ff6b4a"
MARGIN = 72
TITLE_Y = 300
CAPTION_Y = 1340
TONE = (INK, PAPER)          # tinta y papel con los que se imprimen las viñetas


# ---------- Texto ----------

def fit_size(draw, text, face, size, width, minimum):
    while size > minimum and draw.textlength(text, font=font(face, size)) > width:
        size -= 4
    return size


def rich_line(draw, pos, line, face, size, base, accent, anchor_x="l"):
    """Dibuja una línea donde *palabras* van en color de acento."""
    f = font(face, size)
    x, y = pos
    if anchor_x == "m":
        x -= draw.textlength(line.replace("*", ""), font=f) / 2
    on = False
    for chunk in line.split("*"):
        if chunk:
            draw.text((x, y), chunk, font=f, fill=accent if on else base, anchor="ls")
            x += draw.textlength(chunk, font=f)
        on = not on


def chip(draw, pos, text, fg, bg, size=22, anchor="l"):
    f = font("mono", size)
    w = draw.textlength(text, font=f) + 28
    x, y = pos
    if anchor == "r":
        x -= w
    draw.rectangle((x, y, x + w, y + size + 20), fill=bg)
    draw.text((x + 14, y + size + 6), text, font=f, fill=fg, anchor="ls")
    return w


# ---------- Cabecera: la regleta manga ⟷ anime ----------

def masthead(draw, data, ink):
    draw.text((MARGIN, 150), "EXPEDIENTE ANIME", font=font("mono", 26), fill=ink, anchor="ls")
    draw.text((W - MARGIN, 150), data.get("series", "").upper(), font=font("mono", 24),
              fill=ink, anchor="rs")
    draw.line((MARGIN, 172, W - MARGIN, 172), fill=ink, width=2)


def ledger(draw, data, index, side, ink, dim, accent, local):
    """side: 'manga', 'anime' o 'both'. Marca qué lado de la comparación está en pantalla."""
    y = 222
    left = f"MANGA · {data.get('chapter', '')}".strip(" ·").upper()
    right = f"{data.get('episode', '')} · ANIME".strip(" ·").upper()
    on_l = side in ("manga", "both")
    on_r = side in ("anime", "both")
    f = font("mono", 22)
    draw.rectangle((MARGIN, y - 18, MARGIN + 14, y - 4), fill=accent if on_l else dim)
    draw.text((MARGIN + 26, y), left, font=f, fill=ink if on_l else dim, anchor="ls")
    draw.rectangle((W - MARGIN - 14, y - 18, W - MARGIN, y - 4), fill=accent if on_r else dim)
    draw.text((W - MARGIN - 26, y), right, font=f, fill=ink if on_r else dim, anchor="rs")
    total = len(data["scenes"])
    draw.text((W // 2, y), f"{index + 1:02d} / {total:02d}", font=f, fill=dim, anchor="ms")
    # Barra de progreso de la comparación: se llena hacia el lado activo.
    grow = ease_out(local / 20)
    cx, bar_y = W // 2, y + 22
    draw.line((MARGIN, bar_y, W - MARGIN, bar_y), fill=dim, width=2)
    if on_l:
        draw.line((cx - (cx - MARGIN) * grow, bar_y, cx, bar_y), fill=accent, width=4)
    if on_r:
        draw.line((cx, bar_y, cx + (W - MARGIN - cx) * grow, bar_y), fill=accent, width=4)


def title_block(frame, scene, local, ink, accent):
    appear = ease_out((local - 4) / 14)
    if appear <= 0:
        return
    layer = Image.new("RGBA", (W, 240), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((MARGIN, 40), scene.get("kicker", "").upper(), font=font("mono", 26), fill=accent, anchor="ls")
    size = fit_size(d, scene["title"], "serif", 120, W - 2 * MARGIN, 76)
    d.text((MARGIN, 56 + size), scene["title"], font=font("serif", size), fill=ink, anchor="ls")
    frame.paste(faded(layer, appear).convert("RGB"), (0, int(TITLE_Y + 24 * (1 - appear))),
                faded(layer, appear))


def chrome(frame, data, scene, index, local, side, dark=True):
    d = ImageDraw.Draw(frame)
    ink = CREAM if dark else INK
    dim = "#6f6a76" if dark else "#b3ab9c"
    accent = RED_LIGHT if dark else RED
    masthead(d, data, ink)
    ledger(d, data, index, side, ink, dim, accent, local)
    title_block(frame, scene, local, ink, accent)


# ---------- Material ----------

def crop_of(scene, k):
    crops = scene.get("crops") or [{}, {}]
    c = crops[min(k, len(crops) - 1)] if crops else {}
    return tuple(c.get("focus", (.5, .5))), float(c.get("zoom", 0))


def manga_img(scene, size, p=0.0, push=.06, extra=0.0):
    focus, zoom = crop_of(scene, 0)
    return kenburns(scene["images"][0], size, focus, zoom + extra + push * smooth(p), tone=TONE)


def anime_img(scene, size, p=0.0, push=.06, extra=0.0):
    focus, zoom = crop_of(scene, 1)
    return kenburns(scene["images"][-1], size, focus, zoom + extra + push * smooth(p))


def label_of(data, scene, k):
    if k == 0:
        return scene.get("manga_label") or f"MANGA · {data.get('chapter', '')}".strip(" ·")
    return scene.get("anime_label") or f"ANIME · {data.get('episode', '')}".strip(" ·")


def reveal_at(scene, count_s, key="reveal_at", default=.5):
    at = scene.get(key)
    return count_s * default if at is None else float(at)


@lru_cache(maxsize=2)
def screentone(dark):
    """Papel con trama de puntos que se densifica hacia abajo, como una página impresa."""
    base = np.array(hexrgb(NIGHT if dark else PAPER), np.float32)
    dot = np.array(hexrgb("#1c1a22" if dark else SCREEN), np.float32)
    y, x = np.mgrid[0:H, 0:W]
    step = 14
    gx = (x % step) - step / 2
    gy = ((y + (x // step % 2) * step / 2) % step) - step / 2
    radius = np.clip((y / H - .45) / .55, 0, 1) * step * .42
    inside = (np.hypot(gx, gy) < radius).astype(np.float32)
    img = base + inside[..., None] * (dot - base)
    return Image.fromarray(img.astype(np.uint8), "RGB")


@lru_cache(maxsize=4)
def scrim(until):
    """Franja oscura superior para que cabecera y título se lean sobre imágenes claras."""
    alpha = np.zeros((H,), np.float32)
    y = np.arange(H)
    solid = until - 170
    alpha[y < solid] = 228
    ramp = (y >= solid) & (y < until)
    alpha[ramp] = 228 * (1 - (y[ramp] - solid) / 170) ** 1.4
    layer = Image.new("RGBA", (W, H), hexrgb(NIGHT) + (0,))
    layer.putalpha(Image.fromarray(np.repeat(alpha[:, None], W, 1).astype(np.uint8), "L"))
    return layer


def paste_card(frame, img, pos, angle, appear, border, label, label_fg, label_bg, rise=80):
    """Tarjeta con borde, etiqueta y sombra que entra deslizándose."""
    if appear <= 0:
        return
    bw = 12
    card = Image.new("RGBA", (img.width + 2 * bw, img.height + 2 * bw), border)
    card.paste(img, (bw, bw))
    d = ImageDraw.Draw(card)
    chip(d, (bw, bw), label, label_fg, label_bg, 20)
    card = card.rotate(angle, Image.Resampling.BICUBIC, expand=True)
    shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
    shadow.putalpha(card.getchannel("A").point(lambda a: int(a * .55)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    x, y = pos
    y = int(y + rise * (1 - appear))
    frame.paste((0, 0, 0), (x + 14, y + 22), faded(shadow, appear))
    frame.paste(card.convert("RGB"), (x, y), faded(card, appear))


# ---------- Composiciones ----------

def layout_split(data, scene, index, p, local, count_s):
    """Viñeta arriba, plano abajo, separados por un corte diagonal."""
    frame = Image.new("RGB", (W, H), NIGHT)
    top, cut_l, cut_r, bottom = 520, 1130, 1030, 1720
    m = manga_img(scene, (W, cut_l - top), p)
    a = anime_img(scene, (W, bottom - cut_r), p)
    slide_m = ease_out((local - 2) / 16)
    slide_a = ease_out((local - 8) / 16)
    if slide_m > 0:
        frame.paste(m, (int(-W * .3 * (1 - slide_m)), top))
    if slide_a > 0:
        mask = Image.new("L", (W, bottom - cut_r), 0)
        ImageDraw.Draw(mask).polygon([(0, cut_l - cut_r), (W, 0), (W, bottom - cut_r), (0, bottom - cut_r)],
                                     fill=255)
        layer = Image.new("RGB", (W, bottom - cut_r), NIGHT)
        layer.paste(a, (int(W * .3 * (1 - slide_a)), 0))
        frame.paste(layer, (0, cut_r), mask)
    frame = frame.convert("RGBA")
    frame.alpha_composite(gradient((W, H), 210, 200, NIGHT))
    frame = frame.convert("RGB")
    d = ImageDraw.Draw(frame)
    draw_len = ease_out((local - 8) / 12)
    d.line((0, cut_l, W * draw_len, cut_l - (cut_l - cut_r) * draw_len), fill=RED_LIGHT, width=8)
    if slide_m > .5:
        chip(d, (MARGIN, top + 26), label_of(data, scene, 0).upper(), PAPER, INK)
    if slide_a > .5:
        chip(d, (W - MARGIN, bottom - 76), label_of(data, scene, 1).upper(), "#ffffff", RED, anchor="r")
    chrome(frame, data, scene, index, local, "both")
    return frame


def layout_manga(data, scene, index, p, local, count_s):
    """La página impresa: viñeta enmarcada sobre trama; el plano del anime entra como prueba."""
    frame = screentone(False).copy()
    pw, ph = W - 2 * MARGIN, 690
    m = manga_img(scene, (pw, ph), p, .08)
    appear = ease_out((local - 2) / 14)
    mask = Image.new("L", (pw, ph), 0)
    ImageDraw.Draw(mask).rectangle((0, 0, pw, int(ph * appear)), fill=255)
    frame.paste(m, (MARGIN, 540), mask)
    d = ImageDraw.Draw(frame)
    d.rectangle((MARGIN - 4, 536, MARGIN + pw + 4, 544 + ph), outline=INK, width=8)
    chip(d, (MARGIN + 4, 544 + ph + 18), label_of(data, scene, 0).upper(), PAPER, INK)
    k = (local / FPS - reveal_at(scene, count_s)) * FPS
    card = anime_img(scene, (560, 315), p, .04)
    paste_card(frame, card, (W - MARGIN - 600, 1010), 3, ease_out(k / 14), "#ffffff",
               "EN EL ANIME", "#ffffff", RED)
    chrome(frame, data, scene, index, local, "manga" if k < 0 else "both", dark=False)
    return frame


def layout_anime(data, scene, index, p, local, count_s):
    """El plano a sangre; la viñeta original entra como recorte de papel."""
    focus, zoom = crop_of(scene, 1)
    frame = kenburns(scene["images"][-1], (W, H), focus, zoom + .1 * smooth(p),
                     drift=tuple(np.array(scene.get("drift", (0, 0))) * p)).convert("RGBA")
    frame.alpha_composite(gradient((W, H), 0, 235, NIGHT))
    frame.alpha_composite(scrim(560))
    frame = frame.convert("RGB")
    d = ImageDraw.Draw(frame)
    chip(d, (MARGIN, 1200), label_of(data, scene, 1).upper(), "#ffffff", RED)
    k = (local / FPS - reveal_at(scene, count_s)) * FPS
    card = manga_img(scene, (430, 560), p, .04)
    paste_card(frame, card, (MARGIN - 10, 560), -3, ease_out(k / 14), PAPER,
               "EN EL MANGA", PAPER, INK)
    chrome(frame, data, scene, index, local, "anime" if k < 0 else "both")
    return frame


def layout_wipe(data, scene, index, p, local, count_s):
    """La viñeta a pantalla completa y una cortina que destapa el plano del anime."""
    m = manga_img(scene, (W, H), p, .05)
    a = anime_img(scene, (W, H), p, .05)
    at = reveal_at(scene, count_s, "wipe_at")
    k = local / FPS - at
    pos = ease_out(k / 1.1) if k > 0 else 0.0
    edge = int(W * pos)
    frame = m.copy()
    if edge > 0:
        frame.paste(a.crop((0, 0, edge, H)), (0, 0))
    frame = frame.convert("RGBA")
    frame.alpha_composite(gradient((W, H), 0, 215, NIGHT))
    frame.alpha_composite(scrim(560))
    frame = frame.convert("RGB")
    d = ImageDraw.Draw(frame)
    if 0 < pos < 1:
        d.rectangle((edge - 4, 0, edge + 4, H), fill=RED_LIGHT)
        cy = 960
        d.ellipse((edge - 34, cy - 34, edge + 34, cy + 34), fill=RED_LIGHT)
        d.text((edge, cy + 8), "‹ ›", font=font("mono", 30), fill="#ffffff", anchor="ms")
    if pos < .5:
        chip(d, (MARGIN, 1200), label_of(data, scene, 0).upper(), PAPER, INK)
    else:
        chip(d, (MARGIN, 1200), label_of(data, scene, 1).upper(), "#ffffff", RED)
    side = "manga" if pos == 0 else ("anime" if pos >= 1 else "both")
    chrome(frame, data, scene, index, local, side)
    return frame


def layout_recap(data, scene, index, p, local, count_s):
    """Archivo de pruebas: cada pareja del episodio, viñeta frente a plano."""
    frame = screentone(True).copy()
    pairs = [s for s in data["scenes"] if s is not scene][:4]
    if scene.get("pairs"):
        pairs = [data["scenes"][i] for i in scene["pairs"]]
    row_h, gap, top = 178, 20, 530
    tw = (W - 2 * MARGIN - 70) // 2
    d = ImageDraw.Draw(frame)
    for r, s in enumerate(pairs):
        appear = ease_out((local - 3 - r * 6) / 12)
        if appear <= 0:
            continue
        y = top + r * (row_h + gap) + int(30 * (1 - appear))
        m = manga_img(s, (tw, row_h), 0, 0, .05)
        a = anime_img(s, (tw, row_h), 0, 0, .05)
        frame.paste(m, (MARGIN, y), faded(m.convert("RGBA"), appear))
        frame.paste(a, (W - MARGIN - tw, y), faded(a.convert("RGBA"), appear))
        cx = W // 2
        d.text((cx, y + row_h // 2 + 14), "=", font=font("display", 56), fill=RED_LIGHT, anchor="ms")
        d.text((MARGIN + 10, y + row_h - 14), f"{r + 1:02d}", font=font("mono", 22), fill=PAPER, anchor="ls")
    chrome(frame, data, scene, index, local, "both")
    return frame


LAYOUTS = {"split": layout_split, "manga": layout_manga, "anime": layout_anime,
           "wipe": layout_wipe, "recap": layout_recap}
DEFAULT = ["split", "wipe", "manga", "anime", "recap"]


def layout_for(data, index):
    scene = data["scenes"][index]
    if scene.get("layout"):
        return scene["layout"]
    last = len(data["scenes"]) - 1
    if index == 0:
        return "split"
    if index == last:
        return "recap"
    return DEFAULT[1 + (index - 1) % 3]


# ---------- Frase protagonista y subtítulos ----------

@lru_cache(maxsize=32)
def statement_layer(text, accent):
    layer = Image.new("RGBA", (W, 520), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    s1 = fit_size(d, text, "serif", 120, W - 2 * MARGIN, 66)
    s2 = fit_size(d, accent, "italic", 132, W - 2 * MARGIN, 66)
    d.rectangle((MARGIN, 34, MARGIN + 90, 40), fill=RED_LIGHT)
    d.text((MARGIN, 90 + s1), text, font=font("serif", s1), fill=CREAM, anchor="ls")
    d.text((MARGIN, 110 + s1 + s2), accent, font=font("italic", s2), fill=RED_LIGHT, anchor="ls")
    return layer


def statement(frame, scene, t_local):
    st = scene.get("statement")
    if not st:
        return frame
    at = st.get("at")
    if at is None:
        starts = scene.get("caption_starts") or []
        at = starts[st.get("caption", len(starts) - 1)] if starts else 0
    k = (t_local - at) * FPS
    if k < 0:
        return frame
    frame = Image.blend(frame, Image.new("RGB", (W, H), NIGHT), smooth(k / 12) * .72)
    a = ease_out((k - 4) / 14)
    if a > 0:
        layer = statement_layer(st["text"], st["accent"])
        frame.paste(layer.convert("RGB"), (0, int(640 + 40 * (1 - a))), faded(layer, a))
    return frame


@lru_cache(maxsize=64)
def caption_layer(text):
    probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    rows = wrap(probe, text, "body", 50, W - 2 * MARGIN - 60)[:3]
    f = font("body", 50)
    widths = [probe.textlength(r.replace("*", ""), font=f) for r in rows]
    line_h = 64
    h = line_h * len(rows) + 36
    w = int(max(widths) + 60)
    layer = Image.new("RGBA", (W, h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0 = (W - w) // 2
    d.rounded_rectangle((x0, 0, x0 + w, h), radius=14, fill=(11, 10, 16, 205))
    d.rectangle((x0, 0, x0 + 8, h), fill=RED_LIGHT)
    for i, row in enumerate(rows):
        rich_line(d, (W // 2 + 4, 18 + 48 + i * line_h), row, "body", 50, CREAM, RED_LIGHT, "m")
    return layer


def caption(frame, scene, t_local, count_s, y=CAPTION_Y):
    captions = scene.get("captions") or []
    if not captions:
        return frame
    starts = scene.get("caption_starts") or [count_s * i / len(captions) for i in range(len(captions))]
    current = None
    for i, s in enumerate(starts):
        if t_local >= s:
            current = i
    if current is None:
        return frame
    a = ease_out((t_local - starts[current]) * FPS / 5)
    layer = caption_layer(captions[current])
    frame.paste(layer.convert("RGB"), (0, int(y + 14 * (1 - a))), faded(layer, a))
    return frame


# ---------- Transiciones ----------

def ink_cut(prior, frame, local, length=9):
    """Tajo diagonal: la escena nueva entra detrás de una franja de tinta y un filo rojo."""
    if local >= length:
        return frame
    t = ease_out((local + 1) / length)
    slope = 420
    x = -slope + (W + 2 * slope) * t
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon([(0, 0), (x + slope, 0), (x - slope, H), (0, H)], fill=255)
    out = prior.copy()
    out.paste(frame, (0, 0), mask)
    d = ImageDraw.Draw(out)
    band = 46 * (1 - t) + 10
    d.polygon([(x + slope, 0), (x + slope + band, 0), (x - slope + band, H), (x - slope, H)], fill=INK)
    d.line((x + slope + band, 0, x - slope + band, H), fill=RED_LIGHT, width=6)
    return out


def transition(frame, prior, kind, local):
    if kind == "open":
        return Image.blend(Image.new("RGB", (W, H), NIGHT), frame, smooth(local / 10)) if local < 10 else frame
    if prior is None:
        return frame
    return ink_cut(prior, frame, local)


# ---------- Portada ----------

def cover(data):
    c = data["cover"]
    scene = {"images": [c["manga"], c["anime"]],
             "crops": [c.get("manga_crop", {}), c.get("anime_crop", {})]}
    frame = Image.new("RGB", (W, H), NIGHT)
    cut_top, cut_bottom = 1180, 820          # diagonal: izquierda baja, derecha alta
    m = manga_img(scene, (W, cut_top), push=0)
    a = anime_img(scene, (W, H - cut_bottom), push=0)
    mask_m = Image.new("L", (W, cut_top), 0)
    ImageDraw.Draw(mask_m).polygon([(0, 0), (W, 0), (W, cut_bottom), (0, cut_top)], fill=255)
    frame.paste(m, (0, 0), mask_m)
    mask_a = Image.new("L", (W, H - cut_bottom), 0)
    ImageDraw.Draw(mask_a).polygon([(0, cut_top - cut_bottom), (W, 0), (W, H - cut_bottom), (0, H - cut_bottom)],
                                   fill=255)
    frame.paste(a, (0, cut_bottom), mask_a)
    frame = frame.convert("RGBA")
    frame.alpha_composite(gradient((W, H), 200, 250, NIGHT))
    frame = frame.convert("RGB")
    d = ImageDraw.Draw(frame)
    d.line((0, cut_top, W, cut_bottom), fill=RED_LIGHT, width=12)
    masthead(d, data, CREAM)
    chip(d, (MARGIN, 214), label_of(data, {}, 0).upper(), PAPER, INK, 26)
    chip(d, (W - MARGIN, 214), label_of(data, {}, 1).upper(), "#ffffff", RED, 26, "r")
    title = c["title"].upper()
    size = fit_size(d, title, "display", 360, W - 2 * MARGIN, 150)
    d.text((MARGIN - 4, 1250 + size * .9), title, font=font("display", size), fill=CREAM, anchor="ls")
    y = 1250 + int(size * .9) + 150
    for line in c["question"].split("\n"):
        face = "italic" if line.startswith("*") else "serif"
        s = fit_size(d, line.replace("*", ""), face, 120, W - 2 * MARGIN, 70)
        rich_line(d, (MARGIN, y), line, face, s, CREAM, RED_LIGHT)
        y += int(s * 1.05)
    d.text((MARGIN, H - 110), c.get("tag", "DEL MANGA AL ANIME").upper(), font=font("mono", 28),
           fill=CREAM, anchor="ls")
    d.rectangle((W - MARGIN - 120, H - 128, W - MARGIN, H - 120), fill=RED_LIGHT)
    return add_grain(frame, 0, .03)


# ---------- Montaje ----------

def main():
    parser = cli()
    args = parser.parse_args()
    data, root = load_episode(parser, args, (3, 6))
    cover_data = data.get("cover")
    if cover_data:
        for key in ("manga", "anime"):
            if cover_data.get(key):
                cover_data[key] = str((root / cover_data[key]).resolve(strict=True))
    if args.cover:
        if not cover_data or not cover_data.get("manga") or not cover_data.get("anime"):
            parser.error("Añade al JSON un bloque cover con manga, anime, title y question.")
        args.cover.parent.mkdir(parents=True, exist_ok=True)
        cover(data).save(args.cover, optimize=True)
        print("Portada:", args.cover)
    try:
        voice, edges = episode_timing(data, root)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    scenes = data["scenes"]
    last = len(scenes) - 1
    kinds = ["open"] + ["cut"] * last
    audio = soundtrack(voice, edges, kinds)
    state = {"prior": None}

    def frame_at(i, index, local, count):
        scene = scenes[index]
        p = local / max(1, count - 1)
        t_local = local / FPS
        frame = LAYOUTS[layout_for(data, index)](data, scene, index, p, local, count / FPS)
        frame = statement(frame, scene, t_local)
        frame = caption(frame, scene, t_local, count / FPS)
        frame = add_grain(frame, i, .035)
        if index == last and count - local <= 14:
            frame = Image.blend(frame, Image.new("RGB", (W, H), NIGHT), smooth((14 - (count - local)) / 14))
        out = transition(frame, state["prior"], kinds[index], local)
        if local == count - 1:
            state["prior"] = frame
        return out

    encode(args, edges, audio, frame_at)
    print("Video:", args.output)


if __name__ == "__main__":
    main()

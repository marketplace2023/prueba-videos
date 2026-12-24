"""Base portable de Expediente Anime: fuentes, imagen, tiempos, audio y exportación."""
import argparse
import json
import math
import pathlib
import subprocess as sp
import tempfile
import wave
from bisect import bisect_right
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, FPS, SR = 1080, 1920, 30, 48000
HERE = pathlib.Path(__file__).resolve().parent
FONTS = HERE / "fuentes"


def smooth(v):
    p = max(0.0, min(1.0, v))
    return p * p * (3 - 2 * p)


def ease_out(v):
    p = max(0.0, min(1.0, v))
    return 1 - (1 - p) ** 3


@lru_cache(maxsize=128)
def font(face, px):
    files = {
        "display": "Anton-Regular.ttf",
        "serif": "DMSerifDisplay-Regular.ttf",
        "italic": "DMSerifDisplay-Italic.ttf",
        "mono": "IBMPlexMono-Medium.ttf",
        "body": "Archivo-Variable.ttf",
        "body-light": "Archivo-Variable.ttf",
    }
    f = ImageFont.truetype(str(FONTS / files[face]), px)
    if face == "body":
        f.set_variation_by_axes([720, 100])
    elif face == "body-light":
        f.set_variation_by_axes([500, 100])
    return f


def hexrgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def wrap(draw, text, face, size, width):
    f = font(face, size)
    rows = []
    for paragraph in text.splitlines():
        row = ""
        for word in paragraph.split():
            trial = f"{row} {word}".strip()
            if row and draw.textlength(trial.replace("*", ""), font=f) > width:
                rows.append(row)
                row = word
            else:
                row = trial
        rows.append(row)
    return rows


# ---------- Imagen ----------

@lru_cache(maxsize=24)
def source(path, age=0.0, tone=None):
    """Carga, reescala con nitidez; age envejece (0 = color, 1 = sepia); tone=("#tinta","#papel") entinta."""
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
    scale = max(1.0, 2160 / image.height)
    if scale > 1:
        image = image.resize((round(image.width * scale), round(image.height * scale)),
                             Image.Resampling.LANCZOS)
    image = image.filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
    if age > 0:
        gray = ImageOps.grayscale(image)
        sepia = ImageOps.colorize(gray, "#1d140c", "#f2e2c4", mid="#8a6a48")
        image = Image.blend(image, sepia, min(1.0, age))
    if tone:
        image = ImageOps.colorize(ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=.5),
                                  tone[0], tone[1])
    return image


def kenburns(path, size, focus=(.5, .5), zoom=0.0, age=0.0, drift=(0.0, 0.0), tone=None):
    """Encuadre con zoom suave. zoom 0 = encaje justo; drift desplaza el foco."""
    image = source(path, round(age, 3), tone)
    iw, ih = image.size
    tw, th = size
    base = max(tw / iw, th / ih)
    cw, ch = tw / (base * (1 + zoom)), th / (base * (1 + zoom))
    fx = min(1, max(0, focus[0] + drift[0]))
    fy = min(1, max(0, focus[1] + drift[1]))
    x0 = (iw - cw) * fx
    y0 = (ih - ch) * fy
    return image.resize(size, Image.Resampling.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


@lru_cache(maxsize=8)
def gradient(size, top, bottom, color="#06101a"):
    """Capa RGBA: sombra arriba (top 0-255) y abajo (bottom 0-255) con viñeta suave."""
    w, h = size
    col = np.zeros((h,), np.float32)
    y = np.arange(h) / h
    col = np.maximum(top * np.clip(1 - y / .42, 0, 1) ** 1.6,
                     bottom * np.clip((y - .48) / .52, 0, 1) ** 1.3)
    alpha = np.repeat(col[:, None], w, 1)
    x = np.arange(w) / w
    vig = (np.abs(x - .5) * 2) ** 3 * 70
    alpha = np.clip(alpha + vig[None, :], 0, 255).astype(np.uint8)
    layer = Image.new("RGBA", size, hexrgb(color) + (0,))
    layer.putalpha(Image.fromarray(alpha, "L"))
    return layer


@lru_cache(maxsize=4)
def grain(seed):
    rng = np.random.default_rng(seed)
    noise = rng.normal(128, 22, (H // 2, W // 2)).clip(0, 255).astype(np.uint8)
    return Image.fromarray(noise, "L").resize((W, H), Image.Resampling.BILINEAR).convert("RGB")


def add_grain(frame, i, amount=.045):
    return Image.blend(frame, grain(i % 4), amount)


def faded(layer, alpha):
    if alpha >= 1:
        return layer
    out = layer.copy()
    out.putalpha(layer.getchannel("A").point(lambda a: int(a * alpha)))
    return out


# ---------- Tiempos y audio ----------

def decode(path):
    data = sp.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                            "-f", "s16le", "pipe:1"])
    return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768


def episode_timing(data, root):
    """Devuelve (voz, bordes en fotogramas). Admite locución única o voz por escena."""
    scenes = data["scenes"]
    spf = SR // FPS
    if data.get("voice"):
        if any(s.get("voice") for s in scenes):
            raise ValueError("Usa una locución completa o archivos por escena, no ambos.")
        voice = decode((root / data["voice"]).resolve(strict=True))
        starts = [float(s.get("start", -1)) for s in scenes]
        if starts[0] != 0 or any(not math.isfinite(t) or t < 0 for t in starts):
            raise ValueError("Indica start en todas las escenas y empieza en 0.")
        tail = float(data.get("tail", .6))
        frames = math.ceil((len(voice) / SR + tail) * FPS)
        edges = [round(t * FPS) for t in starts] + [frames]
        if any(a >= b for a, b in zip(edges, edges[1:])):
            raise ValueError("Los inicios de escena deben ascender y quedar dentro del audio.")
        return np.pad(voice, (0, frames * spf - len(voice))), edges
    parts, edges = [], [0]
    for s in scenes:
        voice = decode((root / s["voice"]).resolve(strict=True)) if s.get("voice") else np.zeros(0, np.float32)
        duration = float(s.get("duration", max(3, len(voice) / SR + .5)))
        frames = round(duration * FPS)
        samples = frames * spf
        if len(voice) > samples:
            raise ValueError("La duración de la escena debe contener su locución.")
        lead = min(int(SR * .12), samples - len(voice))
        parts.append(np.pad(voice, (lead, samples - len(voice) - lead)))
        edges.append(edges[-1] + frames)
    return np.concatenate(parts), edges


def lowpass(x, k):
    c = np.cumsum(np.insert(x, 0, 0))
    y = (c[k:] - c[:-k]) / k
    return np.pad(y, (0, len(x) - len(y)))


def soundtrack(voice, edges, kinds, seed=7):
    """Cama musical tenue + efecto por corte. kinds[i] describe la entrada de la escena i."""
    n = len(voice)
    t = np.arange(n) / SR
    pad = (np.sin(2 * np.pi * 73.42 * t) + .5 * np.sin(2 * np.pi * 110 * t)
           + .25 * np.sin(2 * np.pi * 146.8 * t)) * (.75 + .25 * np.sin(t * .9))
    bed = .014 * pad
    rng = np.random.default_rng(seed)
    for i, b in enumerate(edges[1:-1], start=1):
        pos = b * SR // FPS
        kind = kinds[i]
        if kind == "rewind":
            # Barrido de cinta hacia atrás: ruido filtrado que crece hasta el corte.
            length = int(SR * .42)
            a = max(0, pos - length)
            env = np.linspace(0, 1, pos - a) ** 2.4
            noise = lowpass(rng.normal(0, 1, pos - a), 9)
            r = np.arange(pos - a) / SR
            tone = np.sin(2 * np.pi * (900 * r - 700 * r * r))
            bed[a:pos] += .05 * env * (noise * .8 + .4 * tone)
            thud = np.arange(min(n - pos, int(SR * .25))) / SR
            bed[pos:pos + len(thud)] += .09 * np.sin(2 * np.pi * 58 * thud) * np.exp(-thud * 16)
        elif kind == "cut":
            # Corte de tinta: papel que se rasga y un golpe grave.
            length = int(SR * .22)
            a = max(0, pos - length)
            env = np.linspace(0, 1, pos - a) ** 2
            bed[a:pos] += .06 * env * lowpass(rng.normal(0, 1, pos - a), 3)
            hit = np.arange(min(n - pos, int(SR * .5))) / SR
            body = np.sin(2 * np.pi * (95 * hit - 60 * hit * hit)) * np.exp(-hit * 9)
            bed[pos:pos + len(hit)] += .11 * body
        elif kind == "forward":
            length = int(SR * .9)
            a = max(0, pos - length)
            r = np.arange(pos - a) / SR
            env = (r / max(r[-1], 1e-6)) ** 3
            bed[a:pos] += .045 * env * np.sin(2 * np.pi * (220 * r + 160 * r * r))
            ring = np.arange(min(n - pos, int(SR * 2.4))) / SR
            chime = sum(np.sin(2 * np.pi * f * ring) for f in (523.25, 659.25, 783.99)) / 3
            bed[pos:pos + len(ring)] += .05 * chime * np.exp(-ring * 2.2)
    fade = np.minimum(1, t * 1.5) * np.minimum(1, (n / SR - t) * 1.2)
    return np.clip(.92 * voice + bed * fade, -1, 1)


# ---------- Exportación ----------

def cli():
    parser = argparse.ArgumentParser()
    parser.add_argument("--episode", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--cover", type=pathlib.Path, help="PNG de portada 1080×1920 (opcional)")
    parser.add_argument("--preview", action="store_true", help="MP4 de revisión 360×640")
    parser.add_argument("--frames", type=pathlib.Path, help="carpeta para guardar fotogramas de control")
    return parser


def load_episode(parser, args, expected):
    root = args.episode.resolve().parent
    data = json.loads(args.episode.read_text(encoding="utf-8-sig"))
    scenes = data["scenes"]
    if not expected[0] <= len(scenes) <= expected[1]:
        parser.error(f"Se esperan entre {expected[0]} y {expected[1]} escenas.")
    for s in scenes:
        if not s.get("title") or not s.get("images"):
            parser.error("Cada escena requiere title e images.")
        s["images"] = [str((root / p).resolve(strict=True)) for p in s["images"]]
    cover = data.get("cover")
    if cover and cover.get("image"):
        cover["image"] = str((root / cover["image"]).resolve(strict=True))
    return data, root


def encode(args, edges, audio, frame_at):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="expediente-anime-") as temp:
        mix = pathlib.Path(temp) / "mix.wav"
        with wave.open(str(mix), "wb") as out:
            out.setparams((1, 2, SR, 0, "NONE", "not compressed"))
            out.writeframes((audio * 32767).astype("<i2").tobytes())
        size = (360, 640) if args.preview else (W, H)
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-video_size", f"{W}x{H}", "-framerate", str(FPS), "-i", "pipe:0", "-i", str(mix),
               "-vf", f"scale={size[0]}:{size[1]}:flags=lanczos", "-c:v", "libx264",
               "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac",
               "-b:a", "160k", "-movflags", "+faststart", "-shortest", str(args.output)]
        if args.frames:
            args.frames.mkdir(parents=True, exist_ok=True)
        with sp.Popen(cmd, stdin=sp.PIPE) as encoder:
            for i in range(edges[-1]):
                index = bisect_right(edges, i) - 1
                frame = frame_at(i, index, i - edges[index], edges[index + 1] - edges[index])
                if args.frames and (i - edges[index]) == int((edges[index + 1] - edges[index]) * .7):
                    frame.save(args.frames / f"escena-{index + 1}.jpg", quality=88)
                encoder.stdin.write(frame.tobytes())
                if i and i % (FPS * 5) == 0:
                    print(f"{i / FPS:.0f} s renderizados", flush=True)
            encoder.stdin.close()
            if encoder.wait():
                raise sp.CalledProcessError(encoder.returncode, cmd)

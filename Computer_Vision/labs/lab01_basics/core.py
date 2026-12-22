from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageOps

EXIF_FIELDS = {
    271: "Производитель", 272: "Модель камеры", 306: "Дата и время",
    36867: "Дата съёмки", 274: "Ориентация", 305: "ПО",
    33434: "Выдержка, с", 33437: "Диафрагма", 34855: "ISO",
    37386: "Фокусное расстояние, мм", 315: "Автор",
    40962: "Ширина EXIF", 40963: "Высота EXIF",
}


@dataclass(frozen=True)
class Settings:
    brightness: float = 0.0   
    contrast: float = 1.0     
    saturation: float = 1.0   
    grayscale: bool = False
    linear_gain: float = 1.0
    linear_offset: float = 0.0
    gamma: float = 1.0
    rotation: int = 0         


def luminance(a: np.ndarray) -> np.ndarray:
    a = np.asarray(a, dtype=np.float32)
    if a.ndim == 2:
        return a
    return 0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]


def quantize(a: np.ndarray) -> np.ndarray:
    return np.rint(np.clip(a, 0, 255)).astype(np.uint8)


def normalize_image(image: Image.Image, source_depth: int | None = None) -> Image.Image:
    if image.mode.startswith("I;16") or (image.mode == "I" and source_depth == 16):
        a = np.asarray(image, dtype=np.float64)
        return Image.fromarray(quantize(a * (255.0 / 65535.0)))
    if image.mode in {"I", "F"}:
        a = np.asarray(image, dtype=np.float64)
        if not np.isfinite(a).all():
            raise ValueError("Изображение содержит бесконечные или неопределённые значения.")
        lo, hi = a.min(), a.max()
        if hi > lo:
            a = (a - lo) * (255.0 / (hi - lo))
        else:
            a = np.clip(a, 0, 255)
        return Image.fromarray(quantize(a))
    if image.mode in {"1", "L"} and "transparency" not in image.info:
        return image.convert("L")
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(background, rgba).convert("RGB")
    return image.convert("RGB")


def source_encoding(path: Path, image: Image.Image) -> tuple[str, str, int | None]:
    mode = image.mode
    fmt = image.format or "Неизвестен"
    modes = {"1": ("Двоичная", 1), "L": ("Градации серого", 8),
             "LA": ("Серая + Alpha", 16), "P": ("Индексированная", 8),
             "RGB": ("RGB", 24), "RGBA": ("RGBA", 32), "CMYK": ("CMYK", 32),
             "YCbCr": ("YCbCr", 24), "I": ("Целочисленная серая", 32),
             "F": ("Вещественная серая", 32)}
    model, depth = modes.get(mode, (mode, 16 if mode.startswith("I;16") else None))
    with path.open("rb") as stream:
        header = stream.read(32)
    if fmt == "PNG" and header[:8] == b"\x89PNG\r\n\x1a\n" and len(header) >= 26:
        bits, ctype = header[24:26]
        names = {0: ("Градации серого", 1), 2: ("RGB", 3),
                 3: ("Индексированная", 1), 4: ("Серая + Alpha", 2), 6: ("RGBA", 4)}
        model, channels = names.get(ctype, (model, len(image.getbands())))
        depth = bits * channels
        detail = f"{depth} бит/пиксель ({bits} бит/индекс)" if ctype == 3 else f"{depth} бит/пиксель ({bits} бит/отсчёт)"
    elif fmt == "BMP" and len(header) >= 30 and header[:2] == b"BM":
        depth = struct.unpack_from("<H", header, 28)[0]
        model = "Индексированная" if depth <= 8 else ("RGB / упакованные каналы" if depth != 32 else "RGB / 32-битная упаковка")
        detail = f"{depth} бит/пиксель (заголовок BMP)"
    elif fmt == "TIFF" and hasattr(image, "tag_v2"):
        tags = image.tag_v2
        bits = tags.get(258)
        n = int(tags.get(277, len(image.getbands())))
        if bits:
            bits = (bits,) if isinstance(bits, int) else tuple(bits)
            depth = sum(bits) if len(bits) > 1 else bits[0] * n
        detail = f"{depth} бит/пиксель (BitsPerSample)" if depth else "Не определена"
    elif fmt == "JPEG":
        bits = int(getattr(image, "bits", 8))
        depth = bits * len(image.getbands())
        detail = f"{depth} бит/пиксель ({bits} бит/компоненту)"
    elif fmt == "GIF":
        depth = None
        detail = "Индексированное; до 8 бит/индекс"
        model = "Индексированная"
    else:
        detail = f"{depth} бит/пиксель (по режиму декодера)" if depth else "Не определена"
    return model, detail, depth


def read_exif(image: Image.Image) -> dict[str, str]:
    exif_values: dict[int, object] = {}
    try:
        exif = image.getexif()
        exif_values.update(exif)
        try:
            exif_values.update(exif.get_ifd(34665))
        except (KeyError, TypeError, ValueError, OSError):
            pass
    except (ValueError, TypeError, OSError, SyntaxError):
        pass
    values = {}
    for tag, label in EXIF_FIELDS.items():
        value = exif_values.get(tag)
        if isinstance(value, bytes):
            value = value.decode("utf-8", errors="replace").rstrip("\x00")
        values[label] = str(value) if value is not None else "Нет данных"
    return values


def load_image(path: str | Path) -> tuple[Image.Image, dict[str, str], dict[str, str]]:
    path = Path(path)
    with Image.open(path) as source:
        source.load()
        model, encoding, depth = source_encoding(path, source)
        nbytes = path.stat().st_size
        info = {
            "Имя файла": path.name,
            "Размер на диске": f"{nbytes:,} байт ({nbytes / 1024:.2f} КиБ)".replace(",", " "),
            "Разрешение": f"{source.width} × {source.height} пикс.",
            "Глубина цвета": encoding,
            "Формат": source.format or "Неизвестен",
            "Цветовая модель": model,
            "Режим декодера": source.mode,
            "Число пикселей": str(source.width * source.height),
            "Кадров": str(getattr(source, "n_frames", 1)),
            "ICC-профиль": "Есть" if source.info.get("icc_profile") else "Нет",
        }
        exif = read_exif(source)
        oriented = ImageOps.exif_transpose(source)
        normalized = normalize_image(oriented, depth)
        info["Рабочий буфер"] = f"{normalized.width} × {normalized.height}, {normalized.mode}, {8 * len(normalized.getbands())} бит/пикс."
    return normalized, info, exif


def process(image: Image.Image, s: Settings) -> Image.Image:
    if s.gamma <= 0 or s.contrast < 0 or s.saturation < 0 or s.linear_gain < 0:
        raise ValueError("Некорректные коэффициенты коррекции.")
    if image.mode not in {"RGB", "L"}:
        raise ValueError("Ожидается нормализованный буфер RGB или L.")
    a = np.asarray(image, dtype=np.float32)
    if a.ndim == 3 and s.saturation != 1:
        y = luminance(a)[..., None]
        a = y + s.saturation * (a - y)
    a = np.clip(a + s.brightness * 255.0 / 100.0, 0.0, 255.0)
    a = np.clip((a - 127.5) * s.contrast + 127.5, 0.0, 255.0)
    if s.grayscale and a.ndim == 3:
        a = luminance(a)
    if a.ndim == 2:
        a = np.clip(s.linear_gain * a + s.linear_offset, 0.0, 255.0)
        a = 255.0 * np.power(a / 255.0, s.gamma)
    out = Image.fromarray(quantize(a))
    turns = s.rotation % 4
    if turns:
        out = out.transpose({1: Image.Transpose.ROTATE_270,
                             2: Image.Transpose.ROTATE_180,
                             3: Image.Transpose.ROTATE_90}[turns])
    return out


def histograms(image: Image.Image) -> dict[str, np.ndarray]:
    a = np.asarray(image, dtype=np.uint8)
    if a.ndim == 2:
        h = np.bincount(a.ravel(), minlength=256)
        return {"Y": h, "R": h.copy(), "G": h.copy(), "B": h.copy()}
    y = quantize(luminance(a))
    result = {"Y": np.bincount(y.ravel(), minlength=256)}
    for i, key in enumerate("RGB"):
        result[key] = np.bincount(a[..., i].ravel(), minlength=256)
    return result


def export_image(image: Image.Image, path: str | Path) -> None:
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
        raise ValueError("Выберите расширение PNG, JPEG, BMP или TIFF.")
    opts = {"quality": 95, "subsampling": 0} if ext in {".jpg", ".jpeg"} else {}
    if ext in {".tif", ".tiff"}:
        opts["compression"] = "tiff_lzw"
    image.save(path, **opts)

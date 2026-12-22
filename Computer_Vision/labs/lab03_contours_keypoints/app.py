"""
sample.jpg: Andrew Krizhanovsky (AKA MBG), Wikimedia Commons, public domain.
https://commons.wikimedia.org/wiki/File:Car_plate_with_partly_hidden_letters_and_numbers_2021_Russia.jpg
"""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cv2
import numpy as np
from PIL import Image, ImageTk, ImageOps


def canny(image, low=60, high=150):
    if not 0 <= low < high <= 255:
        raise ValueError("Пороги Canny: 0 ≤ нижний < верхний ≤ 255.")
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 1.0)
    return cv2.Canny(gray, low, high, L2gradient=True)


def roberts(image, threshold=30):
    if not 0 <= threshold <= 255:
        raise ValueError("Порог Робертса должен быть от 0 до 255.")
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY).astype(np.float32)
    padded = np.pad(gray, ((0, 1), (0, 1)), mode="edge")
    gx = padded[:-1, :-1] - padded[1:, 1:]
    gy = padded[:-1, 1:] - padded[1:, :-1]
    magnitude = np.hypot(gx, gy)
    return np.where(magnitude > threshold, 255, 0).astype(np.uint8)


def segment(image, k=5):
    if not 2 <= k <= 20:
        raise ValueError("Число кластеров должно быть от 2 до 20.")
    pixels = image.reshape(-1, 3).astype(np.float32)
    if len(pixels) < k:
        raise ValueError("В изображении меньше пикселей, чем кластеров.")
    rng = np.random.default_rng(42)
    sample = pixels if len(pixels) <= 40000 else pixels[rng.choice(len(pixels), 40000, replace=False)]
    cv2.setRNGSeed(42)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 60, 0.2)
    _, _, centers = cv2.kmeans(sample, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    labels = np.empty(len(pixels), dtype=np.int32)
    for start in range(0, len(pixels), 20000):
        block = pixels[start:start + 20000]
        distances = ((block[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        labels[start:start + len(block)] = distances.argmin(axis=1)
    result = np.rint(centers[labels]).clip(0, 255).astype(np.uint8).reshape(image.shape)
    return result, np.bincount(labels, minlength=k), centers


def sift(image, limit=200):
    if not 1 <= limit <= 2000:
        raise ValueError("Количество ключевых точек: от 1 до 2000.")
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    detector = cv2.SIFT_create(nfeatures=limit)
    points, descriptors = detector.detectAndCompute(gray, None)
    points = sorted(points, key=lambda p: p.response, reverse=True)[:limit]
    result = cv2.drawKeypoints(image, points, None, color=(255, 70, 40),
                               flags=cv2.DRAW_MATCHES_FLAGS_DRAW_RICH_KEYPOINTS)
    return result, len(points)


def find_plate(image):
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    h0, w0 = gray.shape
    scale = min(1.0, 1200 / max(h0, w0))
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = gray.shape
    if min(h, w) < 30:
        return None
    smooth = cv2.GaussianBlur(gray, (3, 3), 0)
    cascade = cv2.CascadeClassifier(str(Path(cv2.data.haarcascades) /
                                       "haarcascade_russian_plate_number.xml"))
    candidates = []
    if not cascade.empty():
        for x, y, bw, bh in cascade.detectMultiScale(smooth, 1.08, 4, minSize=(35, 10)):
            candidates.append((int(x), int(y), int(bw), int(bh), 1.0))

    _, bright = cv2.threshold(smooth, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((3, 9), np.uint8))
    edges = cv2.Canny(smooth, 50, 150)
    connected = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, np.ones((3, 15), np.uint8))
    blackhat = cv2.morphologyEx(smooth, cv2.MORPH_BLACKHAT, np.ones((5, 17), np.uint8))
    grad = cv2.convertScaleAbs(cv2.Sobel(blackhat, cv2.CV_32F, 1, 0, ksize=3))
    grad = cv2.morphologyEx(grad, cv2.MORPH_CLOSE, np.ones((5, 19), np.uint8))
    _, grad = cv2.threshold(grad, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    for mask in (bright, connected, grad):
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            x, y, bw, bh = cv2.boundingRect(c)
            if cv2.contourArea(c) < 0.3 * bw * bh:
                continue
            candidates.append((x, y, bw, bh, 0.0))

    best, score = None, -1.0
    accepted = []
    for x, y, bw, bh, source in candidates:
        ratio = bw / max(bh, 1)
        area = bw * bh / (w * h)
        if not (bw >= 35 and bh >= 10 and 2.0 <= ratio <= 6.5 and 0.0006 <= area <= (0.45 if source else 0.30)):
            continue
        roi = gray[y:y+bh, x:x+bw]
        core = roi[max(1, bh//5):max(2, 4*bh//5), max(1, bw//20):max(2, 19*bw//20)]
        if core.shape[1] < 2:
            continue
        contrast = float(np.percentile(core, 90) - np.percentile(core, 10))
        transitions = np.abs(np.diff(core.astype(np.float32), axis=1))
        density = float((transitions >= 25).mean())
        if contrast < 28 or not (0.02 if source else 0.035) <= density <= 0.65:
            continue
        value = (2.0 * source + 0.9 * min(contrast / 160, 1)
                 + 1.3 * min(density / 0.18, 1)
                 + 0.8 * (1 - min(abs(ratio - 4.3) / 3, 1)))
        accepted.append((value, (x, y, bw, bh), source))
        if value > score:
            best, score, best_source = (x, y, bw, bh), value, source
    if best is None or score < 1.7:
        return None
    x, y, bw, bh = best
    if best_source:
        inner = []
        for value, (a, b, ww, hh), source in accepted:
            if (not source and value >= 2.5 and ww >= 0.72*bw and hh >= 0.35*bh
                    and a >= x and b >= y and a+ww <= x+bw and b+hh <= y+bh
                    and 2.8 <= ww/hh <= 6.5):
                inner.append((value, (a, b, ww, hh)))
        if inner:
            _, (a, b, ww, hh) = max(inner)
            dx, dy = max(2, round(0.02*ww)), max(2, round(0.10*hh))
            x, y = max(0, a-dx), max(0, b-dy)
            bw, bh = min(w, a+ww+dx)-x, min(h, b+hh+dy)-y
    left, top = round(x / scale), round(y / scale)
    right, bottom = min(w0, round((x+bw) / scale)), min(h0, round((y+bh) / scale))
    return left, top, right-left, bottom-top


def mark_plate(image):
    box = find_plate(image)
    result = image.copy()
    if box is not None:
        x, y, w, h = box
        cv2.rectangle(result, (x, y), (x+w-1, y+h-1), (0, 220, 0),
                      max(2, round(max(image.shape[:2]) / 450)))
    return result, box


class App:
    def __init__(self, root):
        self.root = root
        root.title("Практическая работа № 3 — Контуры и ключевые точки")
        root.geometry("1150x680")
        root.minsize(860, 520)
        self.source = self.result = None
        self.photos = []
        self.operation = tk.StringVar(value="Canny")
        self.status = tk.StringVar(value="Откройте изображение.")
        self.filename = tk.StringVar(value="")
        self.low, self.high = tk.IntVar(value=60), tk.IntVar(value=150)
        self.threshold = tk.IntVar(value=30)
        self.k = tk.IntVar(value=5)
        self.limit = tk.IntVar(value=200)
        self.build()
        sample = Path(__file__).with_name("sample.jpg")
        if sample.exists():
            self.load(sample)

    def build(self):
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")
        ttk.Button(top, text="Открыть изображение", command=self.open).pack(side="left")
        ttk.Button(top, text="Сохранить результат", command=self.save).pack(side="left", padx=8)
        ttk.Button(top, text="Сброс", command=self.reset).pack(side="left")
        ttk.Label(top, textvariable=self.filename).pack(side="right")

        main = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)
        main.columnconfigure(2, weight=1)
        main.rowconfigure(0, weight=1)
        controls = ttk.Frame(main, padding=(4, 10, 12, 4))
        controls.grid(row=0, column=0, sticky="ns")
        ttk.Label(controls, text="Операция", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        selector = ttk.Combobox(controls, state="readonly", width=24, textvariable=self.operation,
                                values=("Canny", "Робертс", "K-means", "SIFT", "Автомобильный номер"))
        selector.pack(fill="x", pady=(5, 16))
        selector.bind("<<ComboboxSelected>>", self.update_controls)

        self.fields = []
        for title, variable, low, high, option in [
            ("Нижний порог Canny", self.low, 0, 254, "Canny"),
            ("Верхний порог Canny", self.high, 1, 255, "Canny"),
            ("Порог Робертса", self.threshold, 0, 255, "Робертс"),
            ("Число кластеров", self.k, 2, 20, "K-means"),
            ("Макс. точек SIFT", self.limit, 1, 2000, "SIFT")
        ]:
            row = ttk.Frame(controls)
            row.pack(fill="x", pady=6)
            label = ttk.Label(row, text=title)
            label.pack(side="left", padx=(0, 8))
            spin = ttk.Spinbox(row, from_=low, to=high, textvariable=variable, width=6)
            spin.pack(side="right")
            self.fields.append((spin, option))
        ttk.Button(controls, text="Применить", command=self.apply).pack(fill="x", pady=(22, 6))
        ttk.Label(controls, text="Каждая операция применяется\nк исходному изображению.",
                  justify="left").pack(anchor="w", pady=8)
        self.canvases = []
        for col, title in [(1, "Исходное изображение"), (2, "Результат")]:
            frame = ttk.LabelFrame(main, text=title, padding=4)
            frame.grid(row=0, column=col, sticky="nsew", padx=4)
            canvas = tk.Canvas(frame, bg="#e7e7e7", highlightthickness=0)
            canvas.pack(fill="both", expand=True)
            canvas.bind("<Configure>", lambda event: self.draw())
            self.canvases.append(canvas)
        ttk.Label(self.root, textvariable=self.status, padding=(10, 4)).pack(fill="x")
        self.update_controls()

    def update_controls(self, event=None):
        for widget, operation in self.fields:
            widget.configure(state="normal" if operation == self.operation.get() else "disabled")

    def open(self):
        path = filedialog.askopenfilename(filetypes=[("Изображения", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                                                     ("Все файлы", "*")])
        if path:
            self.load(path)

    def load(self, path):
        try:
            with Image.open(path) as im:
                self.source = np.asarray(ImageOps.exif_transpose(im).convert("RGB")).copy()
            self.result = self.source.copy()
            h, w = self.source.shape[:2]
            self.filename.set(f"{Path(path).name} — {w} × {h}")
            self.status.set("Изображение загружено.")
            self.draw()
        except Exception as exc:
            messagebox.showerror("Ошибка загрузки", str(exc))

    def draw(self):
        self.photos.clear()
        for canvas, array in zip(self.canvases, (self.source, self.result)):
            canvas.delete("all")
            if array is None:
                continue
            preview = Image.fromarray(array)
            w, h = canvas.winfo_width(), canvas.winfo_height()
            preview.thumbnail((max(1, w-8), max(1, h-8)), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(preview)
            self.photos.append(photo)
            canvas.create_image(w/2, h/2, image=photo)

    def apply(self):
        if self.source is None:
            messagebox.showinfo("Нет изображения", "Сначала откройте файл.")
            return
        op = self.operation.get()
        try:
            if op == "Canny":
                self.result = canny(self.source, self.low.get(), self.high.get())
                info = f"Граничных пикселей: {np.count_nonzero(self.result)}"
            elif op == "Робертс":
                self.result = roberts(self.source, self.threshold.get())
                info = f"Граничных пикселей: {np.count_nonzero(self.result)}"
            elif op == "K-means":
                self.result, counts, _ = segment(self.source, self.k.get())
                info = f"Задано кластеров: {len(counts)}; непустых: {np.count_nonzero(counts)}"
            elif op == "SIFT":
                self.result, count = sift(self.source, self.limit.get())
                info = f"Ключевых точек: {count}"
            else:
                self.result, box = mark_plate(self.source)
                info = (f"Номер: x={box[0]}, y={box[1]}, ширина={box[2]}, высота={box[3]}"
                        if box is not None else "Номер не найден.")
            self.draw()
            self.status.set(f"{op}. {info}")
        except Exception as exc:
            messagebox.showerror("Ошибка обработки", str(exc))

    def save(self):
        if self.result is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".png",
                    filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg"), ("BMP", "*.bmp")])
        if path:
            try:
                Image.fromarray(self.result).save(path)
                self.status.set(f"Сохранено: {path}")
            except Exception as exc:
                messagebox.showerror("Ошибка сохранения", str(exc))

    def reset(self):
        if self.source is not None:
            self.result = self.source.copy()
            self.draw()
            self.status.set("Результат сброшен.")


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()

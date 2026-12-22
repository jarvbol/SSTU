from pathlib import Path
from itertools import combinations
from time import perf_counter
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cv2
import numpy as np
from PIL import Image, ImageTk, ImageOps


DEMO = Path(__file__).with_name("demo.mp4")
MODES = ("Исходное видео", "Вычитание фона", "Замена фона",
         "Размытие объектов", "Оптический поток")


def load_image(path):
    with Image.open(path) as image:
        rgb = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def resize_limit(image, limit=1000):
    h, w = image.shape[:2]
    scale = min(1.0, limit / max(h, w))
    if scale < 1:
        return cv2.resize(image, (max(1, round(w*scale)), max(1, round(h*scale))),
                          interpolation=cv2.INTER_AREA)
    return image


def features(image):
    image = resize_limit(image)
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    if min(gray.shape) < 8:
        points, desc = [], None
    else:
        points, desc = cv2.SIFT_create(nfeatures=700).detectAndCompute(gray, None)
    thumb = cv2.resize(image, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    return image, points, desc, thumb


def ratio_matches(a, b):
    if a is None or b is None or len(a) < 2 or len(b) < 2:
        return []
    matcher = cv2.BFMatcher(cv2.NORM_L2)
    return [m for pair in matcher.knnMatch(a, b, k=2)
            if len(pair) == 2 for m, n in [pair] if m.distance < 0.75 * n.distance]


def similarity(a, b):
    _, p1, d1, t1 = a
    _, p2, d2, t2 = b
    reverse = {(m.trainIdx, m.queryIdx) for m in ratio_matches(d2, d1)}
    good = [m for m in ratio_matches(d1, d2) if (m.queryIdx, m.trainIdx) in reverse]
    inliers = []
    if len(good) >= 4:
        src = np.float32([p1[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
        dst = np.float32([p2[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
        _, mask = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
        if mask is not None:
            inliers = [m for m, take in zip(good, mask.ravel()) if take]
    geometric = (len(inliers) / max(12, min(len(p1), len(p2)))
                 if len(inliers) >= 6 and len(inliers) >= 0.35*len(good) else 0.0)
    appearance = 1.0 - float(np.mean(np.abs(t1 - t2))) / 255.0
    score = 0.8*geometric + 0.2*appearance
    return float(score), len(inliers), len(good), inliers


def most_similar(images):
    if not 4 <= len(images) <= 9:
        raise ValueError("Выберите от 4 до 9 изображений.")
    data = [features(image) for image in images]
    comparisons = []
    cv2.setRNGSeed(42)
    for i, j in combinations(range(len(images)), 2):
        score, n, good, matches = similarity(data[i], data[j])
        comparisons.append((score, i, j, n, good, matches))
    comparisons.sort(key=lambda item: item[0], reverse=True)
    return comparisons, data


def demo_images(path=DEMO):
    cap = cv2.VideoCapture(str(path))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise ValueError("Не удалось прочитать демо-видео.")
    h, w = frame.shape[:2]
    first = frame[:h//2, :w//2].copy()
    fh, fw = first.shape[:2]
    matrix = cv2.getRotationMatrix2D((fw/2, fh/2), 12, 0.93)
    second = cv2.warpAffine(first, matrix, (fw, fh), borderMode=cv2.BORDER_CONSTANT)
    second = np.clip(second.astype(np.float32)*1.08 + 8, 0, 255).astype(np.uint8)
    return [first, second, frame[:h//2, w//2:].copy(),
            frame[h//2:, :w//2].copy(), frame[h//2:, w//2:].copy()], [
                "Фрагмент 1", "Фрагмент 1 (поворот)", "Фрагмент 2", "Фрагмент 3", "Фрагмент 4"]


def demo_background(w, h):
    y = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    top = np.array([115, 77, 35], dtype=np.float32)
    bottom = np.array([205, 164, 94], dtype=np.float32)
    bg = np.broadcast_to(top*(1-y) + bottom*y, (h, w, 3)).copy().astype(np.uint8)
    for x in range(0, w, 48):
        cv2.line(bg, (x, 0), (x, h-1), (150, 120, 80), 1)
    for y in range(0, h, 48):
        cv2.line(bg, (0, y), (w-1, y), (150, 120, 80), 1)
    return bg


class VideoProcessor:
    def __init__(self):
        self.model = cv2.createBackgroundSubtractorMOG2(history=250, varThreshold=16,
                                                        detectShadows=True)
        self.previous = None
        self.frame = self.mask = None
        self._flow_previous = None
        self._flow = None
        self.index = 0

    def update(self, frame):
        self.frame = resize_limit(frame, 960)
        gray = cv2.cvtColor(self.frame, cv2.COLOR_BGR2GRAY)
        self.index += 1
        raw = self.model.apply(self.frame, learningRate=-1 if self.index <= 15 else 0.004)
        mask = np.where(raw == 255, 255, 0).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        self.mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        self._flow_previous = self.previous
        self._flow = None
        if self.previous is None or self.previous.shape != gray.shape:
            self.mask.fill(0)
        self.previous = gray

    @property
    def flow(self):
        if self.previous is None:
            return None
        if self._flow is None:
            if self._flow_previous is None or self._flow_previous.shape != self.previous.shape:
                self._flow = np.zeros((*self.previous.shape, 2), dtype=np.float32)
            else:
                self._flow = cv2.calcOpticalFlowFarneback(
                    self._flow_previous, self.previous, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        return self._flow

    def result(self, mode, strength=12, background=None):
        if self.frame is None:
            return None
        image = self.frame
        foreground = self.mask[..., None] > 0
        if mode == "Вычитание фона":
            return self.mask.copy()
        if mode == "Замена фона":
            h, w = image.shape[:2]
            bg = demo_background(w, h) if background is None else cv2.resize(background, (w, h))
            return np.where(foreground, image, bg).astype(np.uint8)
        if mode == "Размытие объектов":
            strength = max(0, min(25, int(strength)))
            k = 2*strength + 1
            blurred = cv2.GaussianBlur(image, (k, k), 0)
            return np.where(foreground, blurred, image).astype(np.uint8)
        if mode == "Оптический поток":
            return draw_flow(image, self.flow)
        return image.copy()


def draw_flow(image, flow, step=12):
    out = image.copy()
    h, w = image.shape[:2]
    for y in range(step//2, h, step):
        for x in range(step//2, w, step):
            u, v = map(float, flow[y, x])
            length = np.hypot(u, v)
            if not np.isfinite(length) or length < 0.7:
                continue
            factor = min(2.5, 45.0/length)
            end = (round(x + u*factor), round(y + v*factor))
            cv2.arrowedLine(out, (x, y), end, (0, 0, 0), 3, cv2.LINE_AA, tipLength=0.28)
            cv2.arrowedLine(out, (x, y), end, (50, 255, 50), 1, cv2.LINE_AA, tipLength=0.28)
    return out


class App:
    def __init__(self, root):
        self.root = root
        root.title("Практическая работа № 4 — Сопоставление изображений и видео")
        root.geometry("1180x700")
        root.minsize(880, 520)
        self.images = []
        self.names = []
        self.match_pair = None
        self.match_names = ("Первое изображение", "Второе изображение")
        self.match_points = []
        self.show_matches = tk.BooleanVar(value=True)
        self.match_photos = []
        self.video_photos = []
        self.capture = None
        self.video_path = None
        self.processor = VideoProcessor()
        self.background = None
        self.playing = False
        self.after_id = None
        self.fps = 10.0
        self.total = 0
        self.mode = tk.StringVar(value=MODES[1])
        self.strength = tk.DoubleVar(value=12)
        self.blur_text = tk.StringVar(value="12 · ядро 25 × 25")
        self.blur_redraw_id = None
        self.match_status = tk.StringVar(value="Выберите 4–9 изображений или демо-набор.")
        self.video_status = tk.StringVar(value="Откройте видео.")
        self.bg_status = tk.StringVar(value="Фон: демонстрационный")
        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=10, pady=10)
        self.match_tab = ttk.Frame(tabs, padding=10)
        self.video_tab = ttk.Frame(tabs, padding=10)
        tabs.add(self.match_tab, text="Сопоставление изображений")
        tabs.add(self.video_tab, text="Работа с видео")
        self.build_matching()
        self.build_video()
        tabs.bind("<<NotebookTabChanged>>", lambda e: self.pause() if tabs.select()==str(self.match_tab) else None)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def image_panels(self, parent, labels, callback):
        panel = ttk.Frame(parent)
        panel.pack(fill="both", expand=True, pady=8)
        panel.columnconfigure(0, weight=1, uniform="images")
        panel.columnconfigure(1, weight=1, uniform="images")
        panel.rowconfigure(0, weight=1)
        canvases = []
        frames = []
        for col, label in enumerate(labels):
            frame = ttk.LabelFrame(panel, text=label, padding=4)
            frame.grid(row=0, column=col, padx=4, sticky="nsew")
            canvas = tk.Canvas(frame, bg="#e7e7e7", highlightthickness=0, width=360, height=280)
            canvas.pack(fill="both", expand=True)
            canvas.bind("<Configure>", lambda e: callback())
            canvases.append(canvas)
            frames.append(frame)
        return canvases, frames

    def build_matching(self):
        top = ttk.Frame(self.match_tab)
        top.pack(fill="x")
        ttk.Button(top, text="Загрузить 4–9 изображений", command=self.choose_images).pack(side="left")
        ttk.Button(top, text="Демо-набор", command=self.load_demo_images).pack(side="left", padx=8)
        ttk.Button(top, text="Найти похожие", command=self.compare).pack(side="left")
        self.image_list = tk.Listbox(self.match_tab, height=4)
        self.image_list.pack(fill="x", pady=(10, 0))
        ttk.Checkbutton(top, text="Показать соответствия", variable=self.show_matches,
                        command=self.draw_matching).pack(side="left", padx=12)
        pair_frame = ttk.LabelFrame(self.match_tab, text="Наиболее похожая пара", padding=4)
        pair_frame.pack(fill="both", expand=True, pady=8)
        self.match_canvas = tk.Canvas(pair_frame, bg="#e7e7e7", highlightthickness=0,
                                     width=720, height=320)
        self.match_canvas.pack(fill="both", expand=True)
        self.match_canvas.bind("<Configure>", lambda e: self.draw_matching())
        ttk.Label(self.match_tab, textvariable=self.match_status, wraplength=1000).pack(fill="x")

    def choose_images(self):
        paths = filedialog.askopenfilenames(filetypes=[("Изображения", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp"),
                                                       ("Все файлы", "*")])
        if not paths:
            return
        if not 4 <= len(paths) <= 9:
            messagebox.showwarning("Количество", "Необходимо выбрать от 4 до 9 изображений.")
            return
        try:
            self.set_images([load_image(p) for p in paths], [Path(p).name for p in paths])
        except Exception as exc:
            messagebox.showerror("Ошибка загрузки", str(exc))

    def load_demo_images(self):
        try:
            self.set_images(*demo_images())
        except Exception as exc:
            messagebox.showerror("Ошибка", str(exc))

    def set_images(self, images, names):
        self.images, self.names = images, names
        self.match_pair = None
        self.match_points = []
        self.match_names = ("Первое изображение", "Второе изображение")
        self.image_list.delete(0, "end")
        for i, name in enumerate(names, 1):
            self.image_list.insert("end", f"{i}. {name}")
        self.match_status.set(f"Загружено изображений: {len(images)}. Нажмите «Найти похожие».")
        self.draw_matching()

    def compare(self):
        try:
            comparisons, data = most_similar(self.images)
            score, i, j, inliers, good, matches = comparisons[0]

            first, p1, _, _ = data[i]
            second, p2, _, _ = data[j]
            self.match_pair = (first, second)
            self.match_names = (self.names[i], self.names[j])

            if len(matches) > 60:
                indices = np.linspace(0, len(matches)-1, 60, dtype=int)
                matches = [matches[k] for k in indices]
            self.match_points = [(p1[m.queryIdx].pt, p2[m.trainIdx].pt) for m in matches]
            details = (f"Зелёные линии: {len(self.match_points)} из {inliers} соответствий."
                       if inliers else "Геометрические соответствия не найдены.")
            self.match_status.set(f"Лучшая пара: {i+1} и {j+1}. Оценка: {score:.3f}; "
                                  f"подтверждённых соответствий: {inliers} из {good}. "
                                  f"Проверено пар: {len(comparisons)}. {details}")
            self.draw_matching()
        except Exception as exc:
            messagebox.showerror("Ошибка сопоставления", str(exc))

    @staticmethod
    def display(canvas, image, photos):
        canvas.delete("all")
        if image is None:
            return
        if image.ndim == 3:
            image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        preview = Image.fromarray(image)
        w, h = canvas.winfo_width(), canvas.winfo_height()
        preview.thumbnail((max(1, w-8), max(1, h-8)), Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(preview)
        photos.append(photo)
        canvas.create_image(w/2, h/2, image=photo)

    def draw_matching(self):
        canvas = self.match_canvas
        canvas.delete("all")
        self.match_photos.clear()
        if self.match_pair is None:
            return
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if w < 40 or h < 44:
            return


        transforms = []
        half = w / 2
        for col, (image, name) in enumerate(zip(self.match_pair, self.match_names)):
            ih, iw = image.shape[:2]
            scale = min((half-18)/iw, (h-36)/ih)
            pw = max(1, round(iw*scale))
            ph = max(1, round(ih*scale))
            preview = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
            preview = preview.resize((pw, ph), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(preview, master=canvas)
            self.match_photos.append(photo)
            cx = (col+0.5)*half
            left, top = cx-pw/2, 29+(h-36-ph)/2
            canvas.create_image(left, top, image=photo, anchor="nw")
            canvas.create_text(cx, 13, text=name, width=max(1, int(half-16)),
                               fill="#333333", font=("TkDefaultFont", 10))
            transforms.append((left, top, pw/iw, ph/ih))

        if not self.show_matches.get():
            return

        def position(point, transform):
            x, y = point
            left, top, sx, sy = transform
            return left+x*sx, top+y*sy

        endpoints = [(position(a, transforms[0]), position(b, transforms[1]))
                     for a, b in self.match_points]
        for (x1, y1), (x2, y2) in endpoints:
            canvas.create_line(x1, y1, x2, y2, fill="#22cc44", width=1.4)
        for pair in endpoints:
            for x, y in pair:
                canvas.create_oval(x-3, y-3, x+3, y+3, outline="#073b13",
                                   width=3, fill="#60ff73")
                canvas.create_oval(x-3, y-3, x+3, y+3, outline="#60ff73", width=1)

    def build_video(self):
        row = ttk.Frame(self.video_tab)
        row.pack(fill="x")
        ttk.Button(row, text="Открыть видео", command=self.choose_video).pack(side="left")
        ttk.Button(row, text="Демо-видео", command=lambda: self.load_video(DEMO)).pack(side="left", padx=5)
        ttk.Button(row, text="Выбрать фон", command=self.choose_background).pack(side="left", padx=5)
        ttk.Button(row, text="Воспроизвести", command=self.play).pack(side="left", padx=5)
        ttk.Button(row, text="Пауза", command=self.pause).pack(side="left")
        ttk.Button(row, text="Сначала", command=self.restart).pack(side="left", padx=5)
        controls = ttk.Frame(self.video_tab)
        controls.pack(fill="x", pady=(10, 0))
        ttk.Label(controls, text="Режим:").pack(side="left")
        selector = ttk.Combobox(controls, values=MODES, textvariable=self.mode,
                                state="readonly", width=24)
        selector.pack(side="left", padx=5)
        selector.bind("<<ComboboxSelected>>", self.mode_changed)
        blur_controls = ttk.Frame(self.video_tab)
        blur_controls.pack(fill="x", pady=(6, 2))
        ttk.Label(blur_controls, text="Сила размытия:").pack(side="left")
        self.slider = ttk.Scale(blur_controls, from_=0, to=25, orient="horizontal",
                                variable=self.strength, command=self.blur_changed,
                                length=220)
        self.slider.pack(side="left", padx=8)
        ttk.Label(blur_controls, textvariable=self.blur_text, width=21).pack(side="left")
        ttk.Label(blur_controls, text="Перемещение ползунка включает размытие.").pack(side="left", padx=5)
        ttk.Label(self.video_tab, textvariable=self.bg_status).pack(anchor="w")
        self.video_canvases, _ = self.image_panels(
            self.video_tab, ["Исходный кадр", "Результат"], self.draw_video)
        ttk.Label(self.video_tab, textvariable=self.video_status, wraplength=1000).pack(fill="x")
        self.mode_changed()

    def choose_video(self):
        path = filedialog.askopenfilename(filetypes=[("Видео", "*.mp4 *.avi *.mov *.mkv *.m4v"),
                                                     ("Все файлы", "*")])
        if path:
            self.load_video(path)

    def load_video(self, path):
        self.pause()
        cap = cv2.VideoCapture(str(path))
        ok, frame = cap.read()
        if not ok:
            cap.release()
            messagebox.showerror("Ошибка видео", "Не удалось открыть или прочитать видео.")
            return
        if self.capture is not None:
            self.capture.release()
        self.capture = cap
        self.video_path = Path(path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        self.fps = fps if np.isfinite(fps) and fps > 0 else 25.0
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        self.total = int(total) if np.isfinite(total) and total > 0 else 0
        self.processor = VideoProcessor()
        self.processor.update(frame)
        self.draw_video()
        self.update_video_status()

    def choose_background(self):
        path = filedialog.askopenfilename(filetypes=[("Изображения", "*.jpg *.jpeg *.png *.bmp *.tif *.webp"),
                                                     ("Все файлы", "*")])
        if path:
            try:
                self.background = load_image(path)
                self.bg_status.set("Фон: " + Path(path).name)
                self.draw_video()
            except Exception as exc:
                messagebox.showerror("Ошибка фона", str(exc))

    def blur_strength(self):
        return max(0, min(25, round(self.strength.get())))

    def mode_changed(self, event=None):
        self.draw_video()
        self.update_video_status()

    def blur_changed(self, value=None):

        strength = self.blur_strength()
        k = 2*strength + 1
        self.blur_text.set(f"{strength} · ядро {k} × {k}")
        self.mode.set(MODES[3])

        if self.blur_redraw_id is None:
            self.blur_redraw_id = self.root.after_idle(self.redraw_blur)

    def redraw_blur(self):
        self.blur_redraw_id = None
        self.draw_video()
        self.update_video_status()

    def draw_video(self):
        self.video_photos.clear()
        if self.processor.frame is None:
            return
        result = self.processor.result(self.mode.get(), self.blur_strength(), self.background)
        for canvas, image in zip(self.video_canvases, (self.processor.frame, result)):
            self.display(canvas, image, self.video_photos)

    def update_video_status(self, suffix=""):
        p = self.processor
        if p.frame is None:
            return
        h, w = p.frame.shape[:2]
        percent = 100*np.count_nonzero(p.mask)/p.mask.size
        total = f"/{self.total}" if self.total else ""
        warmup = " | Инициализация фона" if p.index <= 15 else ""
        if self.mode.get() == MODES[3] and not np.any(p.mask):
            warmup += " | Нет выделенных объектов: продолжите воспроизведение."
        self.video_status.set(f"{self.video_path.name} — кадр {p.index}{total} | {w} × {h} | "
                              f"{self.fps:g} кадр/с | Передний план: {percent:.1f}%{warmup}{suffix}")

    def play(self):
        if self.capture is None or self.playing:
            return
        self.playing = True
        self.tick()

    def tick(self):
        self.after_id = None
        if not self.playing or self.capture is None:
            return
        start = perf_counter()
        ok, frame = self.capture.read()
        if not ok:
            self.playing = False
            self.update_video_status(" | Конец видео")
            return
        try:
            self.processor.update(frame)
            self.draw_video()
            self.update_video_status()
        except Exception as exc:
            self.playing = False
            messagebox.showerror("Ошибка обработки", str(exc))
            return
        delay = max(10, round(1000/self.fps - 1000*(perf_counter()-start)))
        self.after_id = self.root.after(delay, self.tick)

    def pause(self):
        self.playing = False
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None

    def restart(self):
        if self.video_path:
            self.load_video(self.video_path)

    def close(self):
        self.pause()
        if self.blur_redraw_id is not None:
            self.root.after_cancel(self.blur_redraw_id)
            self.blur_redraw_id = None
        if self.capture is not None:
            self.capture.release()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()

from pathlib import Path
import json
from time import perf_counter
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import cv2
import numpy as np
from PIL import Image, ImageTk, ImageOps

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"
DB_FILE = ROOT / "faces.json"
DEMO = ROOT / "demo.mp4"
DEFAULT_THRESHOLD = 0.363
DEMO_NAMES = ("Егор Летов", "Александр Розенбаум", "Владимир Высоцкий")
DEMO_FRAMES = (0, 48, 96)


def read_image(path):
    with Image.open(path) as img:
        return cv2.cvtColor(np.asarray(ImageOps.exif_transpose(img).convert("RGB")),
                            cv2.COLOR_RGB2BGR)


def limit_size(image, limit=960):
    h, w = image.shape[:2]
    scale = min(1.0, limit / max(h, w))
    if scale < 1:
        return cv2.resize(image, (max(1, round(w*scale)), max(1, round(h*scale))),
                          interpolation=cv2.INTER_AREA)
    return image


def normalize(vector):
    v = np.asarray(vector, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(v.astype(np.float64)))
    if v.size != 128 or not np.all(np.isfinite(v)) or not np.isfinite(norm) or norm < 1e-8:
        raise ValueError("Некорректный вектор признаков.")
    return (v.astype(np.float64) / norm).astype(np.float32)


class FaceEngine:
    def __init__(self):
        self.detector = cv2.FaceDetectorYN.create(str(MODELS / "yunet.onnx"), "",
                                                   (320, 320), 0.8, 0.3, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(str(MODELS / "sface.onnx"), "")

    def detect(self, image):
        h, w = image.shape[:2]
        if min(h, w) < 32:
            return []
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(image)
        if faces is None:
            return []
        return sorted(faces, key=lambda f: float(f[0]))

    def describe(self, image, face):
        aligned = self.recognizer.alignCrop(image, face)
        vector = normalize(self.recognizer.feature(aligned))
        return aligned, vector

    def enroll(self, image):
        image = limit_size(image)
        faces = self.detect(image)
        if len(faces) != 1:
            raise ValueError(f"Нужно ровно одно лицо. Найдено: {len(faces)}.")
        face = faces[0]
        x, y, w, h = face[:4]
        if min(w, h) < 48:
            raise ValueError("Лицо слишком маленькое (менее 48 пикселей).")
        if x < 0 or y < 0 or x+w > image.shape[1] or y+h > image.shape[0]:
            raise ValueError("Лицо частично выходит за границы изображения.")
        aligned, vector = self.describe(image, face)
        return image, face, aligned, vector

    def analyze(self, image):
        image = limit_size(image)
        results = []
        for face in self.detect(image):
            if min(face[2:4]) < 32:
                results.append((face, None))
                continue
            try:
                _, vector = self.describe(image, face)
            except (cv2.error, ValueError):
                vector = None
            results.append((face, vector))
        return image, results


class FaceDatabase:
    def __init__(self, path=DB_FILE):
        self.path = Path(path)
        self.profiles = {}
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data.get("version") != 1 or data.get("model") != "SFace-128":
                raise ValueError("Неизвестный формат базы лиц.")
            for name, vectors in data["profiles"].items():
                if not name.strip() or not vectors:
                    raise ValueError("Некорректный профиль в базе.")
                self.profiles[name] = [normalize(v) for v in vectors]

    def save(self, profiles):
        data = {"version": 1, "model": "SFace-128",
                "profiles": {name: [v.tolist() for v in vectors]
                             for name, vectors in profiles.items()}}
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.path)
        self.profiles = profiles

    def add(self, name, vectors):
        name = name.strip()
        if not name or len(name) > 60 or any(ord(ch) < 32 for ch in name):
            raise ValueError("Введите имя профиля длиной от 1 до 60 символов.")
        name = next((n for n in self.profiles if n.casefold() == name.casefold()), name)
        vectors = [normalize(v) for v in vectors]
        if not vectors:
            raise ValueError("Нет подходящих фотографий.")
        updated = dict(self.profiles)
        updated[name] = self.profiles.get(name, []) + vectors
        self.save(updated)
        return name

    def remove(self, name):
        updated = dict(self.profiles)
        if name in updated:
            del updated[name]
            self.save(updated)

    def best(self, vector):
        if vector is None or not self.profiles:
            return None, None
        query = normalize(vector)
        scores = [(name, max(float(np.clip(np.dot(query, ref), -1, 1)) for ref in refs))
                  for name, refs in self.profiles.items()]
        return max(scores, key=lambda item: item[1])

    def recognize(self, vector, threshold=DEFAULT_THRESHOLD):
        name, score = self.best(vector)
        return (name if score is not None and score >= threshold else None), score


def mark_face(image, face, label, color):
    x, y, w, h = map(int, face[:4])
    cv2.rectangle(image, (x, y), (x+w, y+h), color, 2, cv2.LINE_AA)
    for px, py in face[4:14].reshape(5, 2):
        cv2.circle(image, (round(float(px)), round(float(py))), 3, (0, 255, 255), -1)
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), _ = cv2.getTextSize(label, font, .55, 1)
    y0 = max(th+7, y)
    x0 = max(0, x)
    cv2.rectangle(image, (x0, y0-th-7), (x0+tw+8, y0), color, -1)
    cv2.putText(image, label, (x0+4, y0-4), font, .55, (255,255,255), 1, cv2.LINE_AA)


def annotate(image, results, db, threshold):
    view = image.copy()
    rows = []
    for idx, (face, vector) in enumerate(results, 1):
        name, score = db.recognize(vector, threshold)
        label = name if name else ("Неизвестно" if vector is not None else "Недостаточно данных")
        text = f"#{idx}" + (f"  {score:.3f}" if score is not None else "")
        color = (38, 140, 30) if name else (35, 85, 220)
        mark_face(view, face, text, color)
        rows.append((idx, label, "—" if score is None else f"{score:.3f}", f"{face[14]:.3f}"))
    return view, rows


class CameraEnrollment:
    def __init__(self, app, capture):
        self.app = app
        self.capture = capture
        self.after_id = None
        self.frame = None
        self.sample = None
        self.window = tk.Toplevel(app.root)
        self.window.title("Добавление профиля с камеры")
        self.window.transient(app.root)
        self.window.resizable(False, False)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())
        panel = ttk.Frame(self.window, padding=12)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text="Имя профиля (существующее имя добавит образец):").pack(anchor="w")
        self.name = tk.StringVar()
        entry = ttk.Entry(panel, textvariable=self.name)
        entry.pack(fill="x", pady=(4, 10))
        images = ttk.Frame(panel)
        images.pack(fill="x")
        left = ttk.LabelFrame(images, text="Камера / снимок")
        left.pack(side="left", padx=(0, 8))
        self.preview = tk.Canvas(left, width=480, height=360, bg="#e6e6e6", highlightthickness=0)
        self.preview.pack()
        right = ttk.LabelFrame(images, text="Выровненное лицо")
        right.pack(side="left", anchor="n")
        self.aligned = tk.Canvas(right, width=160, height=160, bg="#e6e6e6", highlightthickness=0)
        self.aligned.pack()
        self.status = tk.StringVar(value="Расположите одно лицо в кадре и нажмите «Сделать фото».")
        ttk.Label(panel, textvariable=self.status, wraplength=640).pack(fill="x", pady=8)
        buttons = ttk.Frame(panel)
        buttons.pack(fill="x")
        self.shot_button = ttk.Button(buttons, text="Сделать фото", command=self.take_photo, state="disabled")
        self.shot_button.pack(side="left")
        self.retry_button = ttk.Button(buttons, text="Переснять", command=self.retake, state="disabled")
        self.retry_button.pack(side="left", padx=6)
        self.save_button = ttk.Button(buttons, text="Сохранить профиль", command=self.save, state="disabled")
        self.save_button.pack(side="left")
        ttk.Button(buttons, text="Отмена", command=self.close).pack(side="right")
        self.window.grab_set()
        entry.focus_set()
        self.after_id = self.window.after(50, self.update_preview)

    def update_preview(self):
        self.after_id = None
        if self.capture is None or self.sample is not None:
            return
        ok, frame = self.capture.read()
        if ok and frame is not None:
            self.frame = frame
            self.app.draw_image(self.preview, frame)
            self.shot_button.config(state="normal")
            self.status.set("Расположите одно лицо в кадре и нажмите «Сделать фото».")
        else:
            self.frame = None
            self.shot_button.config(state="disabled")
            self.status.set("Нет кадра. Проверьте, что камера подключена и доступна.")
        self.after_id = self.window.after(40 if ok else 250, self.update_preview)

    def cancel_preview(self):
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
            self.after_id = None

    def take_photo(self):
        if self.frame is None:
            return
        try:
            im, face, aligned, vector = self.app.engine.enroll(self.frame.copy())
        except (ValueError, cv2.error) as exc:
            self.cancel_preview()
            self.frame = None
            self.shot_button.config(state="disabled")
            self.status.set(f"{exc} Поправьте положение и попробуйте снова.")
            self.after_id = self.window.after(1800, self.update_preview)
            return
        self.cancel_preview()
        self.sample = (im, face, aligned, vector)
        marked = im.copy()
        mark_face(marked, face, f"{face[14]:.3f}", (38, 140, 30))
        self.app.draw_image(self.preview, marked)
        self.app.draw_image(self.aligned, aligned, True)
        self.status.set("Лицо найдено. Проверьте снимок и сохраните профиль или переснимите.")
        self.shot_button.config(state="disabled")
        self.retry_button.config(state="normal")
        self.save_button.config(state="normal")

    def retake(self):
        self.sample = self.frame = None
        self.app.draw_image(self.aligned, None)
        self.retry_button.config(state="disabled")
        self.save_button.config(state="disabled")
        self.update_preview()

    def save(self):
        if self.sample is None:
            return
        im, face, aligned, vector = self.sample
        try:
            self.app.save_samples(self.name.get(), [vector], (im, face, aligned))
        except Exception as exc:
            messagebox.showerror("Добавление профиля", str(exc), parent=self.window)
            return
        self.close()

    def close(self):
        self.cancel_preview()
        if self.capture is not None:
            self.capture.release()
            self.capture = None
        self.frame = self.sample = None
        self.app.photos.pop(self.preview, None)
        self.app.photos.pop(self.aligned, None)
        self.app.enrollment = None
        self.window.destroy()


class App:
    def __init__(self, root):
        self.root = root
        root.title("Практическая работа № 5 — Распознавание лиц")
        root.geometry("1160x760")
        root.minsize(840, 600)
        self.engine = FaceEngine()
        self.db = FaceDatabase()
        self.capture = None
        self.enrollment = None
        self.source = ""
        self.playing = False
        self.after_id = None
        self.fps = 25.
        self.frame_index = 0
        self.frame = None
        self.results = []
        self.preview = None
        self.aligned = None
        self.photos = {}
        self.threshold = tk.DoubleVar(value=DEFAULT_THRESHOLD)
        self.threshold_text = tk.StringVar(value=f"{DEFAULT_THRESHOLD:.3f}")
        self.db_status = tk.StringVar(value="Добавьте фотографии человека с его согласия.")
        self.status = tk.StringVar(value="Откройте изображение, видео или камеру.")
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=10)
        self.db_tab = ttk.Frame(self.tabs, padding=10)
        self.rec_tab = ttk.Frame(self.tabs, padding=10)
        self.tabs.add(self.db_tab, text="База лиц")
        self.tabs.add(self.rec_tab, text="Распознавание")
        self.build_db()
        self.build_rec()
        self.refresh_db()
        self.tabs.bind("<<NotebookTabChanged>>", self.tab_changed)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def canvas(self, parent, title, callback, width=320, height=240):
        box = ttk.LabelFrame(parent, text=title, padding=4)
        box.pack(side="left", fill="both", expand=True, padx=4)
        canvas = tk.Canvas(box, bg="#e6e6e6", width=width, height=height, highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        canvas.bind("<Configure>", lambda _event: callback())
        return canvas

    def build_db(self):
        bar = ttk.Frame(self.db_tab)
        bar.pack(fill="x")
        ttk.Button(bar, text="Добавить фотографии", command=self.add_photos).pack(side="left")
        ttk.Button(bar, text="Добавить с камеры", command=self.add_camera).pack(side="left", padx=6)
        ttk.Button(bar, text="Удалить профиль", command=self.delete_profile).pack(side="left", padx=6)
        ttk.Button(bar, text="Демо-профили", command=self.add_demo).pack(side="left", padx=6)
        self.gallery = ttk.Treeview(self.db_tab, columns=("name","count"), show="headings", height=5)
        self.gallery.heading("name", text="Имя профиля")
        self.gallery.heading("count", text="Образцов")
        self.gallery.column("name", width=600, anchor="w")
        self.gallery.column("count", width=110, anchor="center")
        self.gallery.pack(fill="x", pady=8)
        panel = ttk.Frame(self.db_tab)
        panel.pack(fill="both", expand=True)
        self.original_canvas = self.canvas(panel, "Обнаружение и пять ориентиров", self.draw_db)
        self.aligned_canvas = self.canvas(panel, "Выровненное лицо — 112 × 112", self.draw_db)
        ttk.Label(self.db_tab, textvariable=self.db_status, wraplength=780).pack(fill="x", pady=8)

    def build_rec(self):
        bar = ttk.Frame(self.rec_tab)
        bar.pack(fill="x")
        for title, callback in [
            ("Фото", self.choose_photo), ("Видео", self.choose_video),
            ("Камера", lambda: self.open_stream(0)), ("Демо-видео", lambda: self.open_stream(DEMO)),
            ("Пуск", self.play), ("Пауза", self.pause), ("Стоп", self.stop),
        ]:
            ttk.Button(bar, text=title, command=callback).pack(side="left", padx=3)
        controls = ttk.Frame(self.rec_tab)
        controls.pack(fill="x", pady=(8, 4))
        ttk.Label(controls, text="Порог косинусного сходства:").pack(side="left")
        ttk.Scale(controls, from_=0.1, to=0.9, orient="horizontal", length=220,
                  variable=self.threshold, command=self.change_threshold).pack(side="left", padx=6)
        ttk.Label(controls, textvariable=self.threshold_text, width=6).pack(side="left")
        ttk.Button(controls, text="0,363", command=self.reset_threshold).pack(side="left")
        panel = ttk.Frame(self.rec_tab)
        panel.pack(fill="both", expand=True)
        self.rec_canvas = self.canvas(panel, "Результат — зелёный: совпадение, красный: неизвестное лицо",
                                      self.draw_rec, 720, 330)
        self.rec_table = ttk.Treeview(self.rec_tab, columns=("id","name","score","det"), show="headings", height=4)
        for col, title, width in [("id","№",60),("name","Результат",330),("score","Сходство",120),("det","Детектор",120)]:
            self.rec_table.heading(col, text=title)
            self.rec_table.column(col, width=width, anchor="w" if col=="name" else "center")
        self.rec_table.pack(fill="x", pady=6)
        ttk.Label(self.rec_tab, textvariable=self.status, wraplength=780).pack(fill="x")

    def draw_image(self, canvas, image, enlarge=False):
        canvas.delete("all")
        self.photos.pop(canvas, None)
        if image is None or min(canvas.winfo_width(), canvas.winfo_height()) < 8:
            return
        preview = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        w, h = canvas.winfo_width()-8, canvas.winfo_height()-8
        s = min(w/preview.width, h/preview.height)
        if not enlarge:
            s = min(s, 1)
        preview = preview.resize((max(1,round(preview.width*s)), max(1,round(preview.height*s))),
                                 Image.Resampling.LANCZOS)
        photo = ImageTk.PhotoImage(preview, master=canvas)
        self.photos[canvas] = photo
        canvas.create_image((w+8)/2, (h+8)/2, image=photo)

    def draw_db(self):
        self.draw_image(self.original_canvas, self.preview)
        self.draw_image(self.aligned_canvas, self.aligned, True)

    def refresh_db(self):
        self.gallery.delete(*self.gallery.get_children())
        for name, vectors in self.db.profiles.items():
            self.gallery.insert("", "end", values=(name, len(vectors)))
        if self.frame is not None:
            self.draw_rec()

    def register(self, name, images):
        vectors = []
        errors = []
        last = None
        for title, image in images:
            try:
                if isinstance(image, Exception):
                    raise image
                im, face, aligned, vector = self.engine.enroll(image)
                vectors.append(vector)
                last = im, face, aligned
            except Exception as exc:
                errors.append(f"{title}: {exc}")
        if not vectors:
            raise ValueError("\n".join(errors))
        self.save_samples(name, vectors, last, errors)

    def save_samples(self, name, vectors, last, errors=()):
        saved_name = self.db.add(name, vectors)
        im, face, aligned = last
        self.preview = im.copy()
        mark_face(self.preview, face, f"{face[14]:.3f}", (38,140,30))
        self.aligned = aligned
        self.refresh_db()
        self.draw_db()
        self.db_status.set(f"Профиль «{saved_name}»: добавлено {len(vectors)}; отклонено {len(errors)}. "
                           f"Всего профилей: {len(self.db.profiles)}.")
        if errors:
            messagebox.showwarning("Отклонённые фотографии", "\n".join(errors))

    def add_photos(self):
        name = simpledialog.askstring("Профиль", "Имя профиля (существующее имя добавит образцы):")
        if name is None:
            return
        paths = filedialog.askopenfilenames(filetypes=[("Изображения","*.jpg *.jpeg *.png *.bmp *.webp *.tiff"),("Все файлы","*")])
        if not paths:
            return
        images = []
        for path in paths:
            try:
                image = read_image(path)
            except Exception as exc:
                image = exc
            images.append((Path(path).name, image))
        try:
            self.register(name, images)
        except Exception as exc:
            messagebox.showerror("Добавление профиля", str(exc))

    def add_camera(self):
        if self.enrollment is not None:
            self.enrollment.window.lift()
            return
        self.stop()
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            cap.release()
            messagebox.showerror("Камера", "Не удалось открыть веб-камеру. Проверьте подключение и разрешения.")
            return
        try:
            self.enrollment = CameraEnrollment(self, cap)
        except Exception as exc:
            cap.release()
            messagebox.showerror("Камера", str(exc))

    def delete_profile(self):
        chosen = self.gallery.selection()
        if not chosen:
            messagebox.showinfo("База", "Выберите профиль в таблице.")
            return
        name = self.gallery.item(chosen[0],"values")[0]
        if messagebox.askyesno("Удаление", f"Удалить профиль «{name}» и все его векторы?"):
            try:
                self.db.remove(name)
                self.preview = self.aligned = None
                self.refresh_db()
                self.draw_db()
                self.db_status.set(f"Профиль «{name}» удалён.")
            except Exception as exc:
                messagebox.showerror("База", str(exc))

    def add_demo(self):
        include_third = messagebox.askyesno(
            "Демо-профили",
            "Добавить в базу всех трёх музыкантов?\n\n"
            "Да — Летов, Розенбаум и Высоцкий.\n"
            "Нет — только Летов и Розенбаум, чтобы проверить неизвестное лицо.",
            default="no", parent=self.root)
        count = 3 if include_third else 2
        cap = cv2.VideoCapture(str(DEMO))
        try:
            for name, index in zip(DEMO_NAMES[:count], DEMO_FRAMES[:count]):
                if any(n.casefold() == name.casefold() for n in self.db.profiles):
                    continue
                cap.set(cv2.CAP_PROP_POS_FRAMES, index)
                ok, image = cap.read()
                if not ok:
                    raise ValueError("Не удалось открыть демо-видео.")
                self.register(name, [(name, image)])
            self.db_status.set(
                f"Демо-профили готовы: {count}. Откройте «Демо-видео» во вкладке распознавания."
                + (" Высоцкий уже есть в базе; для проверки неизвестного лица удалите его профиль."
                   if not include_third and any(n.casefold() == DEMO_NAMES[2].casefold()
                                              for n in self.db.profiles) else ""))
        except Exception as exc:
            messagebox.showerror("Демо", str(exc))
        finally:
            cap.release()

    def choose_photo(self):
        path = filedialog.askopenfilename(filetypes=[("Изображения","*.jpg *.jpeg *.png *.bmp *.webp *.tiff"),("Все файлы","*")])
        if path:
            try:
                image = read_image(path)
                self.stop()
                self.source = Path(path).name
                self.process(image)
            except Exception as exc:
                messagebox.showerror("Фото", str(exc))

    def choose_video(self):
        path = filedialog.askopenfilename(filetypes=[("Видео","*.mp4 *.avi *.mov *.mkv *.m4v"),("Все файлы","*")])
        if path:
            self.open_stream(path)

    def open_stream(self, source):
        self.stop()
        cap = cv2.VideoCapture(source if isinstance(source,int) else str(source))
        if not cap.isOpened():
            cap.release()
            messagebox.showerror("Источник", "Не удалось открыть источник. Проверьте доступ к камере или выберите видеофайл.")
            return
        self.capture = cap
        self.source = "Веб-камера" if isinstance(source,int) else Path(source).name
        fps = cap.get(cv2.CAP_PROP_FPS)
        self.fps = float(fps) if np.isfinite(fps) and 1 <= fps <= 120 else 25.
        self.frame_index = 0
        self.play()

    def process(self, image):
        self.frame, self.results = self.engine.analyze(image)
        self.frame_index += 1
        self.draw_rec()

    def draw_rec(self):
        if self.frame is None:
            self.draw_image(self.rec_canvas,None)
            self.rec_table.delete(*self.rec_table.get_children())
            return
        view, rows = annotate(self.frame, self.results, self.db, self.threshold.get())
        self.draw_image(self.rec_canvas, view)
        self.rec_table.delete(*self.rec_table.get_children())
        for row in rows:
            self.rec_table.insert("", "end", values=row)
        self.status.set(f"{self.source} | кадр {self.frame_index} | лиц: {len(rows)} | профилей: {len(self.db.profiles)}"
                        + (" | база пуста" if not self.db.profiles else ""))

    def change_threshold(self, _value=None):
        self.threshold_text.set(f"{self.threshold.get():.3f}")
        if self.frame is not None:
            self.draw_rec()

    def reset_threshold(self):
        self.threshold.set(DEFAULT_THRESHOLD)
        self.change_threshold()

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
        ok, image = self.capture.read()
        if not ok:
            self.pause()
            self.capture.release()
            self.capture = None
            self.status.set(self.status.get() + " | Конец видео или источник недоступен.")
            return
        try:
            self.process(image)
        except Exception as exc:
            self.pause()
            messagebox.showerror("Обработка", str(exc))
            return
        delay = max(10, round(1000/self.fps - 1000*(perf_counter()-start)))
        self.after_id = self.root.after(delay, self.tick)

    def pause(self):
        self.playing = False
        if self.after_id is not None:
            self.root.after_cancel(self.after_id)
            self.after_id = None

    def stop(self):
        self.pause()
        if self.capture is not None:
            self.capture.release()
            self.capture = None
        self.frame = None
        self.results = []
        self.frame_index = 0
        self.draw_rec()
        self.status.set("Источник остановлен.")

    def tab_changed(self, _event):
        if self.tabs.select() == str(self.db_tab):
            if self.source == "Веб-камера" and self.capture is not None:
                self.stop()
            else:
                self.pause()

    def close(self):
        if self.enrollment is not None:
            self.enrollment.close()
        self.pause()
        if self.capture is not None:
            self.capture.release()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    try:
        App(root)
    except Exception as exc:
        messagebox.showerror("Ошибка запуска", str(exc))
        root.destroy()
    else:
        root.mainloop()

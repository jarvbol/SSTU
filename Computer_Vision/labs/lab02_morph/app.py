from pathlib import Path
from fractions import Fraction
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageTk, ImageOps


MORPH = ["Эрозия", "Дилатация", "Открытие", "Закрытие",
         "Градиент", "Цилиндр (Top Hat)", "Чёрная шляпа (Black Hat)"]
FILTERS = ["Повышение резкости", "Размытие в движении", "Тиснение",
           "Пользовательская матрица", "Медианная фильтрация"]
OPERATIONS = MORPH + FILTERS

SHARPEN = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]], dtype=float)
EMBOSS = np.array([[2, 1, 0], [1, 0, -1], [0, -1, -2]], dtype=float)


def parse_matrix(text, binary=False):
    lines = [row.split() for row in text.replace(";", "\n").splitlines() if row.strip()]
    if not lines or not lines[0] or any(len(row) != len(lines[0]) for row in lines):
        raise ValueError("Матрица должна быть непустой и прямоугольной.")
    try:
        a = np.array([[float(Fraction(v)) for v in row] for row in lines], dtype=np.float64)
    except (ValueError, ZeroDivisionError, OverflowError):
        raise ValueError("Введите числа через пробел (например, 0.5 или 1/9).")
    if not np.isfinite(a).all():
        raise ValueError("Элементы матрицы должны быть конечными числами.")
    if binary:
        if not np.isin(a, [0, 1]).all() or not a.any():
            raise ValueError("Структурный элемент: только 0 и 1, хотя бы одна единица.")
        return a.astype(bool)
    return a


def apply_operation(image, operation, footprint=None, kernel=None,
                    motion_length=19, median_size=3, grayscale=True):
    a = np.asarray(image.convert("L" if grayscale else "RGB"), dtype=np.float64)
    if operation in MORPH:
        if footprint is None:
            raise ValueError("Не задан структурный элемент.")
        footprint = np.asarray(footprint, dtype=bool)
        if footprint.ndim != 2 or not footprint.size or not footprint.any():
            raise ValueError("Структурный элемент должен быть непустой двумерной матрицей.")
    if operation == "Размытие в движении" and not 1 <= motion_length <= 501:
        raise ValueError("Длина размытия должна быть от 1 до 501.")
    if operation == "Медианная фильтрация" and (not 1 <= median_size <= 51 or median_size % 2 == 0):
        raise ValueError("Размер окна медианы должен быть нечётным от 1 до 51.")
    if operation == "Пользовательская матрица":
        if kernel is None:
            raise ValueError("Не задано ядро свёртки.")
        kernel = np.asarray(kernel, dtype=np.float64)
        if kernel.ndim != 2 or not kernel.size or not np.isfinite(kernel).all():
            raise ValueError("Ядро должно быть конечной непустой двумерной матрицей.")

    def transform(channel):
        if operation in MORPH:
            kw = {"footprint": footprint, "mode": "reflect"}
            if operation == "Эрозия":
                return ndi.grey_erosion(channel, **kw)
            if operation == "Дилатация":
                return ndi.grey_dilation(channel, **kw)
            if operation == "Открытие":
                return ndi.grey_opening(channel, **kw)
            if operation == "Закрытие":
                return ndi.grey_closing(channel, **kw)
            if operation == "Градиент":
                return ndi.grey_dilation(channel, **kw) - ndi.grey_erosion(channel, **kw)
            if operation == "Цилиндр (Top Hat)":
                return channel - ndi.grey_opening(channel, **kw)
            return ndi.grey_closing(channel, **kw) - channel
        if operation == "Повышение резкости":
            return ndi.convolve(channel, SHARPEN, mode="reflect")
        if operation == "Размытие в движении":
            mask = np.ones((1, motion_length), dtype=float) / motion_length
            return ndi.convolve(channel, mask, mode="reflect")
        if operation == "Тиснение":
            return ndi.convolve(channel, EMBOSS, mode="reflect") + 128
        if operation == "Пользовательская матрица":
            return ndi.convolve(channel, kernel, mode="reflect")
        if operation == "Медианная фильтрация":
            return ndi.median_filter(channel, size=median_size, mode="reflect")
        raise ValueError("Неизвестная операция.")

    result = transform(a) if a.ndim == 2 else np.stack([transform(a[..., i]) for i in range(3)], axis=-1)
    return Image.fromarray(np.rint(np.clip(result, 0, 255)).astype(np.uint8))


class App:
    def __init__(self, root):
        self.root = root
        root.title("Практическая работа № 2 — Морфологические преобразования")
        root.geometry("1150x700")
        root.minsize(900, 650)
        self.source = None
        self.result = None
        self.photos = []
        self.operation = tk.StringVar(value=MORPH[0])
        self.grayscale = tk.BooleanVar(value=True)
        self.motion = tk.StringVar(value="19")
        self.median = tk.StringVar(value="3")
        self.status = tk.StringVar(value="Откройте изображение.")
        self.label_name = tk.StringVar(value="Изображение не загружено")
        self.build()
        sample = Path(__file__).with_name("sample.png")
        if sample.exists():
            self.load(sample)

    def build(self):
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="x")
        ttk.Button(top, text="Открыть изображение", command=self.open).pack(side="left", padx=(0, 6))
        ttk.Button(top, text="Сохранить результат", command=self.save).pack(side="left", padx=6)
        ttk.Button(top, text="Сброс", command=self.reset).pack(side="left", padx=6)
        ttk.Label(top, textvariable=self.label_name).pack(side="right")
        main = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)
        main.columnconfigure(2, weight=1)
        main.rowconfigure(0, weight=1)
        controls = ttk.Frame(main, padding=(4, 4, 12, 4))
        controls.grid(row=0, column=0, sticky="ns")
        ttk.Label(controls, text="Операция", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
        selector = ttk.Combobox(controls, textvariable=self.operation, values=OPERATIONS,
                                state="readonly", width=29)
        selector.pack(fill="x", pady=(4, 10))
        selector.bind("<<ComboboxSelected>>", self.update_controls)
        ttk.Checkbutton(controls, text="Градации серого", variable=self.grayscale).pack(anchor="w", pady=(0, 10))
        ttk.Label(controls, text="Структурный элемент (0 и 1)").pack(anchor="w")
        self.foot = tk.Text(controls, width=29, height=9, font=("TkFixedFont", 10), wrap="none")
        self.foot.pack(fill="x", pady=(4, 3))
        self.foot.insert("1.0", "\n".join(["1 1 1 1 1 1 1 1 1"] * 9))
        self.shape = tk.StringVar(value="")
        ttk.Label(controls, textvariable=self.shape).pack(anchor="w")
        ttk.Label(controls, text="Ядро свёртки (числа / дроби)").pack(anchor="w", pady=(9, 0))
        self.kernel = tk.Text(controls, width=29, height=5, font=("TkFixedFont", 10), wrap="none")
        self.kernel.pack(fill="x", pady=(4, 5))
        self.kernel.insert("1.0", "1/9 1/9 1/9\n1/9 1/9 1/9\n1/9 1/9 1/9")
        row = ttk.Frame(controls)
        row.pack(fill="x", pady=(4, 2))
        ttk.Label(row, text="Длина размытия").pack(side="left")
        self.motion_entry = ttk.Entry(row, textvariable=self.motion, width=6)
        self.motion_entry.pack(side="right")
        row = ttk.Frame(controls)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Окно медианы").pack(side="left")
        self.median_entry = ttk.Entry(row, textvariable=self.median, width=6)
        self.median_entry.pack(side="right")
        ttk.Button(controls, text="Применить", command=self.apply).pack(fill="x", pady=(14, 4))
        ttk.Label(controls, text="Строки матриц — через перенос,\nэлементы — через пробел.\nОбработка от исходного файла.", justify="left").pack(anchor="w", pady=(4, 0))
        self.canvases = []
        for column, title in [(1, "Исходное изображение"), (2, "Результат")]:
            panel = ttk.LabelFrame(main, text=title, padding=6)
            panel.grid(row=0, column=column, sticky="nsew", padx=4)
            canvas = tk.Canvas(panel, bg="#e5e7eb", highlightthickness=0)
            canvas.pack(fill="both", expand=True)
            canvas.bind("<Configure>", lambda event: self.draw())
            self.canvases.append(canvas)
        self.foot.bind("<KeyRelease>", lambda event: self.update_shape())
        ttk.Label(self.root, textvariable=self.status, padding=(10, 4)).pack(fill="x")
        self.update_controls()

    def update_shape(self):
        try:
            a = parse_matrix(self.foot.get("1.0", "end"), binary=True)
            self.shape.set(f"Размер: {a.shape[0]} × {a.shape[1]}")
        except ValueError:
            self.shape.set("Проверьте матрицу")

    def update_controls(self, event=None):
        op = self.operation.get()
        self.foot.configure(state="normal" if op in MORPH else "disabled")
        self.kernel.configure(state="normal" if op == "Пользовательская матрица" else "disabled")
        self.motion_entry.configure(state="normal" if op == "Размытие в движении" else "disabled")
        self.median_entry.configure(state="normal" if op == "Медианная фильтрация" else "disabled")
        self.update_shape()

    def open(self):
        path = filedialog.askopenfilename(filetypes=[("Изображения", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp"), ("Все файлы", "*")])
        if path:
            self.load(path)

    def load(self, path):
        try:
            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im)
                if "A" in im.getbands() or "transparency" in im.info:
                    rgba = im.convert("RGBA")
                    im = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
                self.source = im.convert("L" if im.mode in ("1", "L") else "RGB")
            self.result = self.source.copy()
            self.label_name.set(f"{Path(path).name}   {self.source.width} × {self.source.height}")
            self.status.set("Изображение загружено.")
            self.draw()
        except Exception as exc:
            messagebox.showerror("Ошибка загрузки", str(exc))

    def draw(self):
        self.photos = []
        for canvas, im in zip(self.canvases, (self.source, self.result)):
            canvas.delete("all")
            if im is None:
                continue
            w, h = canvas.winfo_width(), canvas.winfo_height()
            preview = im.copy()
            preview.thumbnail((max(1, w-8), max(1, h-8)), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(preview)
            self.photos.append(photo)
            canvas.create_image(w/2, h/2, image=photo)

    def apply(self):
        if self.source is None:
            messagebox.showinfo("Нет изображения", "Сначала откройте файл.")
            return
        try:
            op = self.operation.get()
            footprint = parse_matrix(self.foot.get("1.0", "end"), True) if op in MORPH else None
            kernel = parse_matrix(self.kernel.get("1.0", "end")) if op == "Пользовательская матрица" else None
            length = int(self.motion.get()) if op == "Размытие в движении" else 19
            size = int(self.median.get()) if op == "Медианная фильтрация" else 3
            self.result = apply_operation(self.source, op, footprint, kernel, length, size,
                                          self.grayscale.get())
            self.draw()
            self.status.set(f"Выполнено: {op}. Размер результата: {self.result.width} × {self.result.height}.")
        except Exception as exc:
            messagebox.showerror("Ошибка обработки", str(exc))

    def reset(self):
        if self.source is not None:
            self.result = self.source.copy()
            self.draw()
            self.status.set("Результат сброшен.")

    def save(self):
        if self.result is None:
            messagebox.showinfo("Нет изображения", "Сначала откройте файл.")
            return
        path = filedialog.asksaveasfilename(defaultextension=".png",
                    filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg"), ("BMP", "*.bmp"), ("TIFF", "*.tiff")])
        if path:
            try:
                self.result.save(path)
                self.status.set(f"Сохранено: {path}")
            except Exception as exc:
                messagebox.showerror("Ошибка сохранения", str(exc))


if __name__ == "__main__":
    root = tk.Tk()
    app = App(root)
    root.mainloop()

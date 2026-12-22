from __future__ import annotations

import argparse
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageTk
from core import Settings, load_image, process, histograms, export_image

ROOT = Path(__file__).resolve().parent
CHANNEL_COLORS = {"Y": "#4b5563", "R": "#dc3545", "G": "#259346", "B": "#3778d6"}


class LabApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("ТКЗ · Практическая работа № 1 — Базовые параметры изображений")
        root.geometry("1420x870")
        root.minsize(1080, 780)
        root.configure(bg="#f1f4f8")
        style = ttk.Style(root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("TFrame", background="#f1f4f8")
        style.configure("Panel.TFrame", background="white")
        style.configure("TLabel", background="#f1f4f8", foreground="#1f2937", font=("TkDefaultFont", 10))
        style.configure("Panel.TLabel", background="white", foreground="#1f2937")
        style.configure("Heading.TLabel", background="white", foreground="#172c43", font=("TkDefaultFont", 12, "bold"))
        style.configure("Title.TLabel", font=("TkDefaultFont", 17, "bold"), foreground="#172c43")
        style.configure("TButton", padding=(8,5))
        style.configure("TCheckbutton", background="white")
        self.source = self.result = None
        self.source_path = None
        self.info = self.exif = {}
        self.original_hist = self.current_hist = None
        self.pending = None
        self.rotation = 0
        self.values = {}
        self.readouts = {}
        self.channel = tk.StringVar(value="Y")
        self.gray = tk.BooleanVar(value=False)
        self.status = tk.StringVar(value="Откройте изображение или встроенный пример.")
        self.result_size = tk.StringVar(value="—")
        self.photos = {}
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-o>", lambda _e: self.open_file())
        root.bind("<Control-s>", lambda _e: self.save_file())
        if root.tk.call("tk", "windowingsystem") == "aqua":
            root.bind("<Command-o>", lambda _e: self.open_file())
            root.bind("<Command-s>", lambda _e: self.save_file())

    def _build(self):
        toolbar = ttk.Frame(self.root, padding=(14,10))
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Базовые параметры изображений", style="Title.TLabel").pack(side="left")
        ttk.Button(toolbar, text="Открыть…", command=self.open_file).pack(side="right", padx=3)
        ttk.Button(toolbar, text="Пример JPEG", command=lambda: self.load(ROOT/"samples/scene_exif.jpg")).pack(side="right", padx=3)
        ttk.Button(toolbar, text="Сохранить…", command=self.save_file).pack(side="right", padx=3)
        main = ttk.Frame(self.root, padding=(12,0,12,8))
        main.pack(fill="both", expand=True)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)
        meta = ttk.Frame(main, style="Panel.TFrame", padding=10, width=270)
        meta.grid(row=0,column=0,sticky="nsew",padx=(0,8))
        meta.columnconfigure(0,weight=1)
        meta.rowconfigure(1,weight=1)
        ttk.Label(meta, text="Информация о файле", style="Heading.TLabel").grid(row=0,column=0,sticky="w",pady=(0,8))
        self.metadata = tk.Text(meta, width=31, wrap="word", borderwidth=0, bg="white", fg="#334155",
                                font=("TkDefaultFont", 10), padx=2, pady=2, spacing3=3, cursor="arrow")
        self.metadata.grid(row=1,column=0,sticky="nsew")
        scroll = ttk.Scrollbar(meta, orient="vertical", command=self.metadata.yview)
        scroll.grid(row=1,column=1,sticky="ns")
        self.metadata.configure(yscrollcommand=scroll.set,state="disabled")
        self.metadata.tag_configure("key",foreground="#53647a",font=("TkDefaultFont",9))
        self.metadata.tag_configure("header",foreground="#172c43",font=("TkDefaultFont",12,"bold"),spacing1=12, spacing3=6)
        center = ttk.Frame(main)
        center.grid(row=0,column=1,sticky="nsew")
        center.columnconfigure(0, weight=1, uniform="images")
        center.columnconfigure(1, weight=1, uniform="images")
        center.rowconfigure(0,weight=5,uniform="sections")
        center.rowconfigure(1,weight=3,uniform="sections")
        self.previews = []
        for i,title in enumerate(["Исходное изображение","Результат обработки"]):
            panel = ttk.Frame(center,style="Panel.TFrame",padding=10)
            panel.grid(row=0,column=i,sticky="nsew",padx=(0,4) if i==0 else (4,0),pady=(0,8))
            ttk.Label(panel,text=title,style="Heading.TLabel").pack(anchor="w",pady=(0,8))
            canvas = tk.Canvas(panel, bg="#edf1f5", highlightthickness=0)
            canvas.pack(fill="both",expand=True)
            canvas.bind("<Configure>",lambda _e: self.draw_previews())
            self.previews.append(canvas)
        hpanel = ttk.Frame(center,style="Panel.TFrame",padding=10)
        hpanel.grid(row=1,column=0,columnspan=2,sticky="nsew")
        hpanel.columnconfigure(0,weight=1,uniform="hist")
        hpanel.columnconfigure(1,weight=1,uniform="hist")
        hpanel.rowconfigure(2,weight=1)
        header=ttk.Frame(hpanel,style="Panel.TFrame")
        header.grid(row=0,column=0,columnspan=2,sticky="ew",pady=(0,8))
        ttk.Label(header,text="Гистограммы · общая шкала",style="Heading.TLabel").pack(side="left")
        selector=ttk.Combobox(header,textvariable=self.channel,state="readonly",values=["Y","R","G","B","RGB"],width=6)
        selector.pack(side="right")
        selector.bind("<<ComboboxSelected>>",lambda _e: self.draw_histograms())
        ttk.Label(header,text="Канал:",style="Panel.TLabel").pack(side="right",padx=6)
        self.hist_canvases=[]
        for i, title in enumerate(["До обработки","После обработки"]):
            ttk.Label(hpanel,text=title,style="Panel.TLabel").grid(row=1,column=i,sticky="w",padx=4)
            c=tk.Canvas(hpanel,bg="#fff",highlightthickness=0)
            c.grid(row=2,column=i,sticky="nsew",padx=3)
            c.bind("<Configure>",lambda _e: self.draw_histograms())
            self.hist_canvases.append(c)
        # Controls
        controls=ttk.Frame(main,style="Panel.TFrame",padding=10)
        controls.grid(row=0,column=2,sticky="ns",padx=(8,0))
        ttk.Label(controls,text="Преобразования",style="Heading.TLabel").pack(anchor="w",pady=(0,14))
        self._slider(controls,"brightness","Яркость, %",-100,100,0)
        self._slider(controls,"contrast","Контраст",0,3,1)
        self.sat_slider=self._slider(controls,"saturation","Насыщенность",0,3,1)
        ttk.Separator(controls).pack(fill="x",pady=12)
        ttk.Checkbutton(controls,text="Градации серого",variable=self.gray,command=self.schedule).pack(anchor="w",pady=(0,10))
        ttk.Label(controls,text="Линейная коррекция",style="Heading.TLabel").pack(anchor="w",pady=(0,6))
        self.gray_controls=[
            self._slider(controls,"linear_gain","Коэффициент a",0,3,1),
            self._slider(controls,"linear_offset","Смещение b",-255,255,0),
        ]
        ttk.Label(controls,text="Нелинейная коррекция",style="Heading.TLabel").pack(anchor="w",pady=(8,6))
        self.gray_controls.append(self._slider(controls,"gamma","Гамма γ",0.1,3,1))
        self.gray_hint=ttk.Label(controls,text="Доступно для серого изображения",style="Panel.TLabel",wraplength=186)
        self.gray_hint.pack(anchor="w",pady=(4,8))
        ttk.Separator(controls).pack(fill="x",pady=9)
        self.rotation_label=ttk.Label(controls,text="Поворот: 0°",style="Panel.TLabel")
        self.rotation_label.pack(anchor="w")
        ttk.Button(controls,text="Повернуть на 90°",command=self.rotate).pack(fill="x",pady=3)
        ttk.Button(controls,text="Сбросить изменения",command=self.reset).pack(fill="x",pady=3)
        ttk.Label(controls,textvariable=self.result_size,style="Panel.TLabel").pack(anchor="w",pady=(10,0))
        self._control_state()
        ttk.Label(self.root,textvariable=self.status,padding=(14,5)).pack(fill="x")

    def _slider(self,parent,key,label,lo,hi,default):
        row=ttk.Frame(parent,style="Panel.TFrame")
        row.pack(fill="x")
        ttk.Label(row,text=label,style="Panel.TLabel").pack(side="left")
        v=tk.DoubleVar(value=default)
        self.values[key]=v
        value=tk.StringVar(value=f"{default:g}")
        self.readouts[key]=value
        ttk.Label(row,textvariable=value,style="Panel.TLabel").pack(side="right")
        s=ttk.Scale(parent,from_=lo,to=hi,variable=v,orient="horizontal",length=205,command=lambda _v:self.schedule())
        s.pack(fill="x",pady=(2,12))
        return s

    def _control_state(self):
        native_gray = self.source is not None and self.source.mode=="L"
        active=self.gray.get() or native_gray
        for slider in self.gray_controls:
            slider.state(["!disabled"] if active else ["disabled"])
        self.sat_slider.state(["disabled"] if native_gray else ["!disabled"])
        self.gray_hint.configure(text="Коррекция активна" if active else "Включите градации серого")
        for key,var in self.values.items():
            self.readouts[key].set(f"{var.get():.0f}" if key in ("brightness","linear_offset") else f"{var.get():.2f}")

    def settings(self):
        return Settings(**{key: float(v.get()) for key,v in self.values.items()}, grayscale=self.gray.get(),rotation=self.rotation)

    def open_file(self):
        path=filedialog.askopenfilename(title="Открыть растровое изображение",
                    filetypes=[("Изображения","*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif *.webp"),("Все файлы","*")])
        if path:
            self.load(Path(path))

    def load(self,path):
        try:
            im, info, exif = load_image(path)
        except Exception as exc:
            messagebox.showerror("Ошибка загрузки",str(exc))
            return
        self.source, self.info, self.exif = im,info,exif
        self.source_path=Path(path)
        self.original_hist=histograms(im)
        self.metadata.config(state="normal")
        self.metadata.delete("1.0","end")
        for key,val in info.items():
            self.metadata.insert("end",key+"\n","key")
            self.metadata.insert("end",val+"\n")
        present=sum(v!="Нет данных" for v in exif.values())
        self.metadata.insert("end",f"EXIF · {present} полей\n","header")
        for key,val in exif.items():
            self.metadata.insert("end",key+"\n","key")
            self.metadata.insert("end",val+"\n")
        self.metadata.config(state="disabled")
        self.metadata.yview_moveto(0)
        self.reset()

    def reset(self):
        defaults=Settings()
        for key,var in self.values.items():
            var.set(getattr(defaults,key))
        self.gray.set(False)
        self.rotation=0
        self.rotation_label.configure(text="Поворот: 0°")
        self.refresh()

    def rotate(self):
        self.rotation=(self.rotation+1)%4
        self.rotation_label.configure(text=f"Поворот: {90*self.rotation}°")
        self.refresh()

    def schedule(self):
        self._control_state()
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.pending=self.root.after(75,self.refresh)

    def refresh(self):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending=None
        self._control_state()
        if self.source is None:
            return
        try:
            self.result=process(self.source,self.settings())
            self.current_hist=histograms(self.result)
            self.draw_previews()
            self.draw_histograms()
            self.result_size.set(f"Результат: {self.result.width} × {self.result.height}\n{self.result.mode}, {8*len(self.result.getbands())} бит/пикс.")
            self.status.set(f"{self.source_path.name}   •   Обработка исходного буфера, без накопления погрешности")
        except Exception as exc:
            self.status.set(f"Ошибка обработки: {exc}")

    def draw_previews(self):
        for i,(canvas,im) in enumerate(zip(self.previews,[self.source,self.result])):
            w,h=canvas.winfo_width(),canvas.winfo_height()
            canvas.delete("all")
            if w<5 or h<5:
                continue
            if im is None:
                canvas.create_text(w/2,h/2,text="Изображение не загружено",fill="#65758a")
                continue
            thumb=im.copy()
            thumb.thumbnail((max(1,w-12),max(1,h-12)),Image.Resampling.LANCZOS)
            self.photos[i]=ImageTk.PhotoImage(thumb)
            canvas.create_image(w/2,h/2,image=self.photos[i])

    def draw_histograms(self):
        keys=list("RGB") if self.channel.get()=="RGB" else [self.channel.get()]
        if self.original_hist is None or self.current_hist is None:
            return
        peak=max(1,max(int(h[k].max()) for h in [self.original_hist,self.current_hist] for k in keys))
        for c,values in zip(self.hist_canvases,[self.original_hist,self.current_hist]):
            c.delete("all")
            w,h=c.winfo_width(),c.winfo_height()
            left,right,top,bottom=58,w-12,12,h-32
            if right-left<10 or bottom-top<10:
                continue
            for fraction in [0,0.5,1]:
                yy=bottom-(bottom-top)*fraction
                c.create_line(left,yy,right,yy,fill="#e2e8f0")
                c.create_text(left-6,yy,text=f"{int(peak*fraction)}",anchor="e",fill="#53647a",font=("TkDefaultFont",8))
            c.create_line(left,top,left,bottom,right,bottom,fill="#94a3b8",width=1)
            for v in [0,64,128,192,255]:
                xx=left+v*(right-left)/255
                c.create_line(xx,bottom,xx,bottom+4,fill="#94a3b8")
                c.create_text(xx,bottom+13,text=str(v),fill="#53647a",font=("TkDefaultFont",8))
            for k in keys:
                points=[]
                for i,count in enumerate(values[k]):
                    xx=left+i*(right-left)/255
                    yy=bottom-(bottom-top)*int(count)/peak
                    points.extend([xx,yy])
                c.create_line(*points,fill=CHANNEL_COLORS[k],width=1.5)

    def save_file(self):
        if self.source is None:
            messagebox.showinfo("Нет изображения","Сначала откройте изображение.")
            return
        self.refresh()
        path=filedialog.asksaveasfilename(title="Сохранить обработанное изображение",defaultextension=".png",
                   initialfile=self.source_path.stem+"_processed.png",
                   filetypes=[("PNG","*.png"),("JPEG","*.jpg"),("BMP","*.bmp"),("TIFF","*.tiff")])
        if path:
            try:
                export_image(self.result,path)
                self.status.set(f"Сохранено: {path}")
            except Exception as exc:
                messagebox.showerror("Ошибка сохранения",str(exc))

    def close(self):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.root.destroy()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image",nargs="?",type=Path)
    args=parser.parse_args()
    root=tk.Tk()
    app=LabApp(root)
    app.load(args.image or ROOT/"samples/scene_exif.jpg")
    root.mainloop()

if __name__=="__main__":
    main()

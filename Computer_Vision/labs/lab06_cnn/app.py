#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gc
import io
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageOps
import train as base


ROOT = Path(__file__).resolve().parent
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 36_000_000
WEIGHT_KEYS = {"state_dict", "visual_state_dict", "ridge_weight",
               "ridge_bias", "text_prototypes"}


class Classifier:
    def __init__(self, directory, device_name):
        self.directory = directory.resolve()
        self.device_name = device_name
        self.lock = threading.Lock()
        self.name = None
        self.info = None
        self.model = None
        self.transform = None
        self.head = None
        self.device = None

    def files(self):
        if not self.directory.is_dir():
            return []
        paths = [p.name for p in self.directory.glob("*.pth")
                 if p.is_file() and p.resolve().parent == self.directory]
        return sorted(paths, key=lambda n: (
            not (n.startswith("clip_") and n.endswith("_best.pth")),
            not n.endswith("_best.pth"), n.lower()))

    def load(self, name):
        import torch
        if name not in self.files():
            raise ValueError("Выберите существующий файл .pth из папки models.")
        if self.name == name and self.model is not None:
            return self.info

        device = base.choose_device(torch, self.device_name)
        ckpt = torch.load(self.directory / name, map_location="cpu", weights_only=True)
        names = ckpt["class_names"]
        n = int(ckpt["num_classes"])
        if n < 2 or len(names) != n or len(ckpt["class_slugs"]) != n:
            raise ValueError("Некорректный список классов в файле модели.")

        version = ckpt.get("format_version")
        architecture = ckpt["architecture"]
        head = None
        if version == 1:
            if (ckpt.get("preprocessing") != "pad_square_corner_mean_bilinear"
                or tuple(ckpt["mean"]) != base.MEAN
                or tuple(ckpt["std"]) != base.STD):
                raise ValueError("Неизвестные параметры предобработки.")
            model, _ = base.build_model(architecture, n, pretrained=False)
            model.load_state_dict(ckpt["state_dict"], strict=True)
            transform = base.build_transform(int(ckpt["image_size"]), training=False)
        elif version == 2 and ckpt.get("kind") == "frozen_clip_cnn_ridge":
            import open_clip
            from train_clip import ClipTransform
            if ckpt.get("preprocessing") != "clip_pad_square_corner_mean_bicubic":
                raise ValueError("Неизвестные параметры предобработки CLIP.")
            encoder = open_clip.create_model(
                ckpt["open_clip_model"], pretrained=None,
                force_quick_gelu=ckpt["force_quick_gelu"])
            encoder.visual.load_state_dict(ckpt["visual_state_dict"], strict=True)
            model = encoder.visual
            del encoder
            transform = ClipTransform(ckpt["image_size"], ckpt["mean"], ckpt["std"])
            head = (ckpt["ridge_weight"].float().numpy(),
                    ckpt["ridge_bias"].float().numpy(),
                    ckpt["text_prototypes"].float().numpy(),
                    float(ckpt["text_weight"]))
        else:
            raise ValueError("Этот формат контрольной точки не поддерживается.")

        info = {k: v for k, v in ckpt.items() if k not in WEIGHT_KEYS}
        info.update(filename=name, inference_device=str(device))
        del ckpt
        model = model.eval().to(device)
        self.model, self.transform, self.head = model, transform, head
        self.name, self.info, self.device = name, info, device
        gc.collect()
        if device.type == "mps":
            torch.mps.empty_cache()
        elif device.type == "cuda":
            torch.cuda.empty_cache()
        return info

    def predict(self, name, image):
        import numpy as np
        import torch
        info = self.load(name)
        tensor = self.transform(image).unsqueeze(0).to(self.device)
        with torch.inference_mode():
            output = self.model(tensor).float()
            if self.head is None:
                probs = torch.softmax(output, dim=1).cpu().numpy()[0]
            else:
                from train_clip import unit, logits_for, softmax
                x = unit(output.cpu().numpy())
                probs = softmax(logits_for(x, *self.head))[0]
        if not np.isfinite(probs).all():
            raise ValueError("Модель вернула некорректные оценки.")
        order = np.argsort(-probs, kind="stable")
        return [{"name": info["class_names"][int(i)],
                 "slug": info["class_slugs"][int(i)],
                 "score": float(probs[i])} for i in order]


def decode_image(data):
    try:
        with Image.open(io.BytesIO(data)) as photo:
            if photo.width * photo.height > MAX_PIXELS:
                raise ValueError("Изображение слишком большое (максимум 36 Мп).")
            return ImageOps.exif_transpose(photo).convert("RGB")
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Не удалось открыть изображение. Используйте JPG, PNG, WEBP или BMP.") from exc


PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Классификация электронных компонентов</title>
<style>
:root{--bg:#edf1f5;--card:#fff;--ink:#202a36;--muted:#687585;--line:#dce3ea;--accent:#245b9e;--pale:#edf4fc}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,Segoe UI,Arial,sans-serif}
main{max-width:1120px;margin:auto;padding:30px 24px 48px}
header{margin-bottom:22px}
.kicker{color:var(--accent);font-weight:700;font-size:12px;letter-spacing:1.1px;text-transform:uppercase}
h1{font-size:28px;line-height:1.22;margin:7px 0 5px}
h2{font-size:19px;margin:0 0 14px}
h3{font-size:15px;margin:18px 0 8px}
p{margin:0 0 10px}
.muted,small{color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:19px;min-width:0}
.modelbar{display:flex;gap:12px;align-items:end;flex-wrap:wrap;margin-bottom:15px}
.modelbar label{flex:1;min-width:220px}
label{display:block;font-weight:600;font-size:13px}
select,button,.filebutton{font:inherit;border-radius:7px;padding:10px 13px}
select{display:block;width:100%;margin-top:5px;border:1px solid #aebccc;background:white;color:var(--ink)}
button,.filebutton{border:1px solid #c5d1e0;background:#fff;cursor:pointer;color:var(--ink);font-weight:600;text-align:center}
button.primary{background:var(--accent);border-color:var(--accent);color:white}
button:disabled,select:disabled,.filebutton:has(input:disabled){opacity:.55;cursor:not-allowed}
button:focus-visible,select:focus-visible,.filebutton:focus-within,summary:focus-visible{outline:3px solid #8cb4e5;outline-offset:2px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:15px;margin-bottom:15px}
.preview{background:#f6f8fb;border:1px dashed #aebccc;border-radius:8px;height:290px;display:flex;align-items:center;justify-content:center;overflow:hidden;text-align:center;color:var(--muted);padding:10px}
.preview img{width:100%;height:100%;object-fit:contain}
.actions{display:flex;gap:8px;align-items:center;margin-top:12px;flex-wrap:wrap}
.filebutton{position:relative;display:inline-block;overflow:hidden;flex:1}
.filebutton input{position:absolute;inset:0;opacity:0;width:100%;cursor:pointer}
.filename{font-size:12px;overflow-wrap:anywhere;margin-top:9px}
.result-name{font-size:19px;font-weight:750;color:var(--accent);line-height:1.3}
.result-main{background:var(--pale);border-radius:8px;padding:14px;margin-bottom:17px}
.score{font-size:30px;font-weight:750;font-variant-numeric:tabular-nums;color:var(--accent)}
.rank{margin:12px 0}
.rankline{display:flex;justify-content:space-between;gap:12px;font-size:13px;margin-bottom:5px}
.rankline b{white-space:nowrap;font-variant-numeric:tabular-nums}
.track{height:8px;background:#e4ebf3;border-radius:4px;overflow:hidden}
.fill{height:100%;background:#89a6c9;border-radius:4px}
.rank:first-child .fill{background:var(--accent)}
.notice{font-size:13px;background:#f5f7fa;border-radius:7px;padding:11px;margin-top:16px}
#status{min-height:24px;font-size:13px;color:var(--muted);overflow-wrap:anywhere}
#status.error{color:#aa2525}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border-bottom:1px solid var(--line);padding:9px 10px;text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{color:var(--muted);font-weight:600;background:#f7f9fc}
.scroll{overflow:auto}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:16px}
dl{margin:0;display:grid;grid-template-columns:minmax(105px,1fr) minmax(100px,1.5fr);font-size:13px}
dt,dd{border-bottom:1px solid var(--line);padding:7px 0;margin:0;overflow-wrap:anywhere}
dt{color:var(--muted);padding-right:8px}
details{margin-top:14px;border-top:1px solid var(--line);padding-top:11px}
summary{cursor:pointer;font-weight:650;color:var(--accent)}
details > .scroll{margin-top:9px}
[hidden]{display:none!important}
@media(max-width:740px){main{padding:15px}.grid,.cols{grid-template-columns:1fr}h1{font-size:23px}.preview{height:245px}.card{padding:15px}}
</style>
</head>
<body>
<main>
<header>
<div class="kicker">Теория компьютерного зрения / Лабораторная работа № 6</div>
<h1>Классификация электронных компонентов</h1>
<p class="muted">Распознавание радиодеталей на основе сверточных нейронных сетей.</p>
</header>
<section class="card modelbar">
<label for="models">Модель / контрольная точка<select id="models"><option>Поиск файлов...</option></select></label>
<button id="refresh">Обновить список</button>
<div id="status" role="status" aria-live="polite" style="flex-basis:100%">Подключение...</div>
</section>
<div class="grid">
<section class="card">
<h2>Изображение</h2>
<div class="preview"><span id="placeholder">Выберите фотографию отдельного компонента</span><img id="preview" alt="Загруженное изображение" hidden></div>
<div class="actions"><label class="filebutton">Выбрать файл<input type="file" id="file" accept="image/*,.bmp,.webp"></label><button class="primary" id="predict" disabled>Распознать</button></div>
<div class="filename muted" id="filename">Файл не выбран</div>
</section>
<section class="card">
<h2>Результат классификации</h2>
<p id="empty" class="muted">Загрузите изображение и нажмите «Распознать».</p>
<div id="results" hidden>
<div class="result-main"><small>Наиболее вероятный класс</small><div class="result-name" id="bestName"></div><div class="score" id="bestScore"></div></div>
<h3>Три наиболее вероятных класса</h3>
<div id="ranking"></div>
<details><summary>Все классы</summary><div class="scroll"><table><thead><tr><th>Класс</th><th>Оценка</th></tr></thead><tbody id="allScores"></tbody></table></div></details>
</div>
<div class="notice">Оценки уверенности получены из выходов модели и не являются откалиброванными вероятностями. Модель выбирает класс из известных ей категорий, даже если на фото другой объект. Для корректной работы используйте фото одной детали.</div>
</section>
</div>
<section class="card">
<h2>Информация о модели и обучении</h2>
<p class="muted" id="infoEmpty">Выберите сохранённую контрольную точку.</p>
<div id="info" hidden>
<div class="cols">
<div><h3>Параметры модели</h3><dl id="params"></dl></div>
<div><h3>Качество классификации</h3><div class="scroll"><table><thead><tr><th>Выборка</th><th>Accuracy</th><th>Macro F1</th><th>Top-3</th></tr></thead><tbody id="metrics"></tbody></table></div>
<p class="notice" id="metricNote"></p></div>
</div>
<details id="trainingDetails"><summary>Настройки обучения</summary><dl id="training"></dl></details>
<details id="historyDetails" hidden><summary id="historyTitle">Ход обучения</summary><div class="scroll"><table id="history"></table></div></details>
<details><summary>Классы и состав выборок</summary><div class="scroll"><table><thead><tr><th>Класс</th><th>Train</th><th>Val</th><th>Test</th><th>Верно на Test</th></tr></thead><tbody id="classes"></tbody></table></div></details>
</div>
</section>
</main>
<script>
const $=id=>document.getElementById(id);
const models=$('models'), file=$('file'), predict=$('predict'), refresh=$('refresh');
let photo=null, photoURL=null, busy=false, loaded=null;
const unknown='не измерено';
function pct(n){return Number.isFinite(n)?(n*100).toLocaleString('ru-RU',{minimumFractionDigits:1,maximumFractionDigits:1})+'%':unknown}
function num(n,d=3){return Number.isFinite(n)?n.toLocaleString('ru-RU',{maximumFractionDigits:d,minimumFractionDigits:d}):unknown}
function integer(n){return Number.isFinite(n)?n.toLocaleString('ru-RU'):'нет данных'}
function status(s,error=false){$('status').textContent=s;$('status').className=error?'error':''}
function controls(active){
  busy=active;models.disabled=active;refresh.disabled=active;file.disabled=active;
  predict.disabled=active||!photo||!loaded||loaded!==models.value;
}
function add(parent,tag,text){const el=document.createElement(tag);el.textContent=text;parent.append(el);return el}
function rows(id,values){const root=$(id);root.replaceChildren();for(const [key,value] of values){if(value===undefined||value===null)continue;add(root,'dt',key);add(root,'dd',String(value))}}
function tableRow(parent,values,head=false){const tr=document.createElement('tr');values.forEach(v=>add(tr,head?'th':'td',String(v??'нет данных')));parent.append(tr)}
function resetResult(message='Загрузите изображение и нажмите «Распознать».'){$('results').hidden=true;$('empty').hidden=false;$('empty').textContent=message}
function renderHistory(info){
  const table=$('history');table.replaceChildren();$('historyDetails').hidden=true;
  if(info.validation_candidates?.length){
    $('historyTitle').textContent='Подбор веса текстовых признаков по валидации';
    tableRow(table,['Вес текста','Val Accuracy','Val Macro F1','Val Top-3','Выбор'],true);
    for(const c of info.validation_candidates){
      tableRow(table,[num(c.text_weight,2),pct(c.validation.accuracy),num(c.validation.macro_f1),pct(c.validation.top3_accuracy),c.eligible===false?'Zero-shot (справочно)':c.text_weight===info.text_weight?'Выбрано':'']);
    }
  }else if(info.history?.length){
    $('historyTitle').textContent='История обучения по эпохам';
    tableRow(table,['Эпоха','Train Loss','Train Acc','Val Loss','Val Acc','Val F1',''],true);
    for(const e of info.history){
      tableRow(table,[e.epoch,num(e.train?.loss),pct(e.train?.accuracy),num(e.val?.loss),pct(e.val?.accuracy),num(e.val?.macro_f1),e.epoch===info.epoch?'Выбрано':'']);
    }
  }else return;
  $('historyDetails').hidden=false;
}
function renderInfo(i){
  const clip=i.format_version===2, adapt=i.adaptation;
  const arch=clip?'CLIP / '+i.open_clip_model:({resnet18:'ResNet18',mobilenet_v3_small:'MobileNetV3 Small'}[i.architecture]||i.architecture);
  rows('params',[
    ['Архитектура',arch],['Контрольная точка',i.filename],['Тип обучения',clip?'Фиксированные признаки + ridge и текстовые признаки':adapt?'Адаптация по источникам':'Дообучение CNN'],
    ['Предобучение',i.pretrained||'Нет'],['Размер входа',i.image_size+' × '+i.image_size],
    ['Классов',i.num_classes],['Параметров '+(clip?'кодировщика':'модели'),integer(i.parameter_count)],
    ['Обучаемых параметров ridge',clip?integer(i.supervised_parameters):null],
    ['Размер признаков',clip?i.feature_dim:null],
    ['Эпоха контрольной точки',clip?'Не применяется (ridge)':i.epoch],
    ['Эпох выполнено',clip?null:i.epochs_completed],['Базовая эпоха',adapt?.base_epoch],
    ['Датасет',i.dataset_version],['Устройство инференса',i.inference_device],
  ]);
  $('metrics').replaceChildren();
  for(const [name,m] of [['Train',i.train],['Validation',i.validation],['Test',i.test]])tableRow($('metrics'),[name,pct(m?.accuracy),num(m?.macro_f1),pct(m?.top3_accuracy)]);
  $('metricNote').textContent=(i.test?'Test: '+integer(i.test.samples??i.counts?.test)+' фото. Малый объём тестовой выборки ограничивает надёжность оценки.':'Для этой контрольной точки тестовые метрики не сохранены.')+
    (clip?' Модель выбрана по валидации. Сравнение с ResNet18 носит исследовательский характер.':' Train отражает оценки в процессе обучения.');
  const cfg=i.training_config||{};
  rows('training',[
    ['Метод',cfg.method||cfg.optimizer],['Размер батча',cfg.batch_size],['Устройство обучения',cfg.device],['Эпох запланировано',clip?null:cfg.epochs],['Заморозка (эпохи)',cfg.freeze_epochs],
    ['Learning rate (голова)',cfg.lr_head],['Learning rate (основа)',cfg.lr_backbone],['Label smoothing',cfg.label_smoothing],
    ['Коэффициент ridge',i.ridge_alpha],['Вес текста',i.text_weight],['Замороженный кодировщик',clip?'Да':null],
    ['Базовый checkpoint',adapt?.base_checkpoint],['Критерий выбора',i.selection_metric],['PyTorch',cfg.torch],
    ['torchvision',cfg.torchvision],['OpenCLIP',cfg.open_clip],
    ['Seed',cfg.seed],['Время обучения, с',i.elapsed_seconds],
    ['Train / Val / Test',i.counts?['train','val','test'].map(k=>integer(i.counts[k])).join(' / '):null],
    ['Исключённые классы',i.excluded_classes?.join(', ')||'Нет'],
  ]);
  renderHistory(i);
  $('classes').replaceChildren();
  for(let j=0;j<i.class_names.length;j++){
    const c=i.class_counts?.find(c=>c.slug===i.class_slugs[j]), cm=i.test?.confusion_matrix;
    const correct=cm?.[j]?.[j];tableRow($('classes'),[i.class_names[j],c?.train,c?.val,c?.test,Number.isFinite(correct)?correct+' / '+(c?.test??'?'):'нет данных']);
  }
  $('infoEmpty').hidden=true;$('info').hidden=false;
}
function renderResults(scores){
  $('bestName').textContent=scores[0].name;$('bestScore').textContent=pct(scores[0].score);
  $('ranking').replaceChildren();$('allScores').replaceChildren();
  scores.slice(0,3).forEach((r,j)=>{
    const item=document.createElement('div');item.className='rank';
    const line=document.createElement('div');line.className='rankline';
    add(line,'span',(j+1)+'. '+r.name);add(line,'b',pct(r.score));item.append(line);
    const track=document.createElement('div');track.className='track';
    const fill=document.createElement('div');fill.className='fill';fill.style.width=(r.score*100)+'%';track.append(fill);item.append(track);$('ranking').append(item);
  });
  scores.forEach(r=>tableRow($('allScores'),[r.name,pct(r.score)]));
  $('results').hidden=false;$('empty').hidden=true;
}
async function request(path,options={}){
  const response=await fetch(path,options);const data=await response.json();
  if(!response.ok)throw new Error(data.error||response.statusText);return data;
}
async function loadSelected(){
  loaded=null;resetResult(photo?'Нажмите «Распознать» для расчёта новой моделью.':undefined);
  $('info').hidden=true;$('infoEmpty').hidden=false;
  if(!models.value){status('В папке models нет файлов .pth.',true);return}
  controls(true);status('Загрузка модели '+models.value+'...');
  try{
    const data=await request('/api/load?model='+encodeURIComponent(models.value),{method:'POST',headers:{'X-Lab06':'1'}});
    renderInfo(data.info);loaded=models.value;status('Модель загружена · '+data.info.num_classes+' классов · '+data.info.inference_device);
  }catch(e){status('Ошибка загрузки: '+e.message,true)}
  finally{controls(false)}
}
async function refreshModels(){
  controls(true);loaded=null;$('info').hidden=true;$('infoEmpty').hidden=false;resetResult();
  try{
    const previous=models.value;const data=await request('/api/models');models.replaceChildren();
    for(const name of data.models){const o=add(models,'option',name);o.value=name}
    if(data.models.includes(previous))models.value=previous;
    if(!data.models.length){const o=add(models,'option','Нет контрольных точек');o.value='';status('Поместите обученные .pth файлы в папку models.',true);return}
    await loadSelected();
  }catch(e){status(e.message,true)}
  finally{controls(false)}
}
models.addEventListener('change',loadSelected);refresh.addEventListener('click',refreshModels);
file.addEventListener('change',()=>{
  if(!file.files.length)return;
  if(photoURL)URL.revokeObjectURL(photoURL);photo=null;photoURL=null;
  $('preview').hidden=true;$('placeholder').hidden=false;
  const next=file.files[0];
  if(next.size>20*1024*1024){$('filename').textContent='Файл должен быть не больше 20 МБ.';resetResult();controls(false);return}
  photo=next;photoURL=URL.createObjectURL(photo);
  $('preview').src=photoURL;$('preview').hidden=false;$('placeholder').hidden=true;$('filename').textContent=photo.name;
  resetResult('Изображение загружено. Нажмите «Распознать».');controls(false);
});
$('preview').addEventListener('error',()=>{$('preview').hidden=true;$('placeholder').hidden=false;$('placeholder').textContent='Предпросмотр этого формата недоступен';});
predict.addEventListener('click',async()=>{
  if(busy||!photo||!loaded)return;
  controls(true);resetResult('Вычисление предсказания...');status('Распознавание изображения...');
  try{
    const data=await request('/api/predict?model='+encodeURIComponent(loaded),{method:'POST',headers:{'X-Lab06':'1','Content-Type':'application/octet-stream'},body:photo});
    renderResults(data.scores);status('Распознавание завершено · '+data.width+' × '+data.height+' px · '+loaded);
  }catch(e){resetResult('Не удалось распознать изображение.');status(e.message,true)}
  finally{controls(false)}
});
refreshModels();
</script>
</body>
</html>"""


def handler_for(classifier):
    class Handler(BaseHTTPRequestHandler):
        def send_data(self, status, content, mime):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(content)

        def send_json(self, data, status=200):
            self.send_data(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                           "application/json; charset=utf-8")

        def local(self):
            port = self.server.server_port
            host = self.headers.get("Host", "")
            hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
            if host not in hosts:
                return False
            origin = self.headers.get("Origin")
            return not origin or origin == f"http://{host}"

        def do_GET(self):
            if not self.local():
                self.send_json({"error": "Доступ разрешён только с локального компьютера."}, 403)
                return
            route = urlsplit(self.path).path
            if route == "/":
                self.send_data(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif route == "/api/models":
                self.send_json({"models": classifier.files()})
            else:
                self.send_json({"error": "Страница не найдена."}, 404)

        def do_POST(self):
            if not self.local() or self.headers.get("X-Lab06") != "1":
                self.send_json({"error": "Недопустимый запрос."}, 403)
                return
            route = urlsplit(self.path)
            name = parse_qs(route.query).get("model", [""])[0]
            try:
                if route.path == "/api/load":
                    with classifier.lock:
                        info = classifier.load(name)
                    self.send_json({"info": info})
                elif route.path == "/api/predict":
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= MAX_IMAGE_BYTES:
                        raise ValueError("Выберите изображение размером до 20 МБ.")
                    self.connection.settimeout(30)
                    image = decode_image(self.rfile.read(size))
                    with classifier.lock:
                        scores = classifier.predict(name, image)
                    self.send_json({"scores": scores, "width": image.width, "height": image.height})
                else:
                    self.send_json({"error": "Страница не найдена."}, 404)
            except Exception as exc:
                print(f"Ошибка: {type(exc).__name__}: {exc}", flush=True)
                self.send_json({"error": str(exc)}, 400)

        def log_message(self, *args):
            pass

    return Handler


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models", type=Path, default=ROOT / "models")
    p.add_argument("--device", choices=["auto", "cpu", "mps", "cuda"], default="auto")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true")
    args = p.parse_args()
    classifier = Classifier(args.models, args.device)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(classifier)) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Приложение: {url}\nМодели: {classifier.directory}\nДля остановки нажмите Ctrl+C.", flush=True)
        if not args.no_browser:
            threading.Timer(0.3, webbrowser.open, args=(url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nПриложение остановлено.")


if __name__ == "__main__":
    main()

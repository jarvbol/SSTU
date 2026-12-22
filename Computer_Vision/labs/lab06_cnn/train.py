#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
SPLITS = ("train", "val", "test")
MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)
MODELS = ("resnet18", "mobilenet_v3_small")


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, default=Path("dataset_v4"))
    p.add_argument("--output", type=Path, default=Path("models"))
    p.add_argument("--model", choices=MODELS, default="resnet18")
    p.add_argument("--exclude", nargs="+", default=[], metavar="CLASS_SLUG")
    p.add_argument("--epochs", type=int, default=25)
    p.add_argument("--freeze-epochs", type=int, default=3)
    p.add_argument("--batch-size", type=int, default=32)
    p.add_argument("--image-size", type=int, default=224)
    p.add_argument("--workers", type=int, default=0, help="0 is a safe default for macOS")
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--patience", type=int, default=8)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--device", choices=("auto", "mps", "cuda", "cpu"), default="auto")
    p.add_argument("--no-pretrained", action="store_true")
    p.add_argument("--check-only", action="store_true", help="validate the metadata and split, without importing PyTorch")
    p.add_argument("--overwrite", action="store_true")
    a = p.parse_args()
    if min(a.epochs, a.batch_size, a.image_size, a.patience) <= 0 or min(a.workers, a.freeze_epochs) < 0 or not math.isfinite(a.lr) or a.lr <= 0:
        p.error("Invalid training settings")
    if a.image_size < 64:
        p.error("--image-size must be at least 64")
    if a.batch_size < 2:
        p.error("--batch-size must be at least 2")
    return a


def load_dataset(root, exclusions):
    root = root.resolve()
    summary = json.loads((root / "summary.json").read_text(encoding="utf-8-sig"))
    definitions = sorted(summary["classes"], key=lambda x: int(x["class_id"]))
    known = {c["slug"]: c for c in definitions}
    if len(known) != len(definitions):
        raise ValueError("Duplicate class definitions")
    unknown = set(exclusions) - set(known)
    if unknown:
        raise ValueError(f"Unknown class exclusion: {sorted(unknown)}")
    classes = [c for c in definitions if c["slug"] not in exclusions]
    ids = {c["slug"]: i for i, c in enumerate(classes)}
    if len(classes) < 20:
        raise ValueError("Lab 06 requires at least 20 classes.")
    rows = {s: [] for s in SPLITS}
    seen = set()
    seen_files = set()
    groups = defaultdict(set)
    actual = Counter()
    raw = (root / "metadata.csv").read_bytes()
    for x in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")):
        slug, split = x["class_slug"], x["split"]
        if slug not in known or split not in SPLITS:
            raise ValueError("Invalid class or split in metadata.csv")
        if int(x["class_id"]) != int(known[slug]["class_id"]):
            raise ValueError(f"Wrong class_id for {slug}")
        if x["class_name"] != known[slug]["name_ru"]:
            raise ValueError(f"Wrong class_name for {slug}")
        sha, group = x["pixel_sha256"], x["group_id"]
        if sha in seen or not sha or not group:
            raise ValueError(f"Duplicate hash or missing group in metadata: {sha}")
        seen.add(sha)
        groups[group].add(split)
        path = (root / x["path"]).resolve()
        folder = (root / split / slug).resolve()
        if root not in path.parents or folder not in path.parents or not path.is_file() or path in seen_files:
            raise ValueError(f"Missing, unsafe or repeated image path: {path}")
        seen_files.add(path)
        status = x.get("review_status")
        if status not in ("reviewed_eval", "reviewed_train", "electrocom61_train"):
            raise ValueError(f"Unapproved image: {path}")
        if split != "train" and (status != "reviewed_eval" or x["source"] not in ("commons", "openverse")):
            raise ValueError(f"Training-only image in {split}: {path}")
        actual[slug, split] += 1
        if slug not in ids:
            continue
        rows[split].append((path, ids[slug], group, x["source"], sha))
    if any(len(s) != 1 for s in groups.values()):
        raise ValueError("Specimen group leakage between splits")
    for slug, c in known.items():
        if any(actual[slug, s] != int(c[s]) for s in SPLITS):
            raise ValueError(f"Summary and metadata count mismatch: {slug}")
    if any(sum(actual[c["slug"], s] for c in definitions) != int(summary["counts"][s]) for s in SPLITS):
        raise ValueError("Dataset summary totals mismatch")
    print(f"Dataset {summary.get('version', '?')}; {len(classes)} classes; excluded: {', '.join(exclusions) or 'none'}")
    print(f"{'Class':38} {'Train':>7} {'Val':>5} {'Test':>5} {'Groups':>7}")
    incomplete = []
    for i,c in enumerate(classes):
        counts = [actual[c["slug"],s] for s in SPLITS]
        ng = len({x[2] for x in rows["train"] if x[1] == i})
        print(f"{c['slug']:38} {counts[0]:7d} {counts[1]:5d} {counts[2]:5d} {ng:7d}")
        if not all(counts):
            incomplete.append(c["slug"])
    print("Totals:", {s:len(rows[s]) for s in SPLITS})
    if incomplete:
        raise ValueError("Missing train/validation/test data: " + ", ".join(incomplete) +
                         ". Add real independent samples or explicitly use --exclude.")
    weak = [c["slug"] for c in classes if c["train"] < 30 or min(c["val"],c["test"]) < 5]
    if weak:
        print("WARNING: small training or evaluation sets:", ", ".join(weak))
        print("Metrics are estimates on a small independent holdout, not a reliable field accuracy guarantee.")
    return classes, rows, summary, hashlib.sha256(raw).hexdigest()


def sample_weights(records):
    per_group = Counter((r[1],r[2]) for r in records)
    groups = defaultdict(set)
    for _, label, group, _, _ in records:
        groups[label].add(group)
    return [1.0 / (per_group[label, group] * math.sqrt(len(groups[label])))
            for _, label, group, _, _ in records]


def metrics(confusion, top3_hits, loss_sum):
    n = len(confusion)
    total = sum(sum(row) for row in confusion)
    if total == 0:
        raise ValueError("Cannot evaluate an empty split")
    per_class = []
    for i in range(n):
        support = sum(confusion[i])
        predicted = sum(row[i] for row in confusion)
        tp = confusion[i][i]
        precision = tp/predicted if predicted else 0.0
        recall = tp/support if support else 0.0
        f1 = 2*precision*recall/(precision+recall) if precision+recall else 0.0
        per_class.append({"precision": precision, "recall": recall, "f1": f1, "support": support})
    supported = [x for x in per_class if x["support"]]
    return {
        "loss": float(loss_sum/total), "accuracy": sum(confusion[i][i] for i in range(n))/total,
        "top3_accuracy": top3_hits/total,
        "macro_f1": sum(x["f1"] for x in supported)/len(supported),
        "balanced_accuracy": sum(x["recall"] for x in supported)/len(supported),
        "samples": total, "per_class": per_class, "confusion_matrix": confusion,
    }


class ComponentDataset:
    def __init__(self, records, transform):
        self.records, self.transform = records, transform

    def __len__(self):
        return len(self.records)

    def __getitem__(self, index):
        from PIL import Image, ImageOps
        path, label, _, _, _ = self.records[index]
        try:
            with Image.open(path) as img:
                img = ImageOps.exif_transpose(img).convert("RGB")
                return self.transform(img), label
        except Exception as exc:
            raise RuntimeError(f"Cannot decode {path}: {exc}") from exc


class PadSquare:
    def __init__(self, size):
        self.size = size

    def __call__(self, img):
        from PIL import ImageOps, Image
        w, h = img.size
        corners = [img.getpixel(p) for p in ((0,0),(w-1,0),(0,h-1),(w-1,h-1))]
        fill = tuple(round(sum(c[i] for c in corners)/4) for i in range(3))
        thumb = ImageOps.contain(img, (self.size,self.size), Image.Resampling.BILINEAR)
        result = Image.new("RGB", (self.size,self.size), fill)
        result.paste(thumb, ((self.size-thumb.width)//2,(self.size-thumb.height)//2))
        return result


def build_transform(size, training=False):
    from torchvision import transforms as T
    steps = [PadSquare(size)]
    if training:
        steps += [
            T.RandomHorizontalFlip(), T.RandomVerticalFlip(),
            T.RandomAffine(20, translate=(0.05,0.05), scale=(0.90,1.03),
                           interpolation=T.InterpolationMode.BILINEAR, fill=(127,127,127)),
            T.RandomApply([T.ColorJitter(brightness=0.25, contrast=0.25, saturation=0.15, hue=0.025)], p=0.7),
        ]
    steps += [T.ToTensor(), T.Normalize(MEAN, STD)]
    return T.Compose(steps)


def build_model(architecture, n, pretrained=False):
    import torch.nn as nn
    from torchvision import models
    if architecture == "resnet18":
        model = models.resnet18(weights=models.ResNet18_Weights.DEFAULT if pretrained else None)
        model.fc = nn.Linear(model.fc.in_features, n)
        head = model.fc
    elif architecture == "mobilenet_v3_small":
        model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None)
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, n)
        head = model.classifier
    else:
        raise ValueError(f"Unsupported architecture: {architecture}")
    return model, head


def set_trainable(model, head, frozen):
    for param in model.parameters():
        param.requires_grad_(not frozen)
    for param in head.parameters():
        param.requires_grad_(True)


def run_epoch(model, loader, criterion, device, n, optimizer=None, head=None, frozen=False):
    import torch
    train = optimizer is not None
    if train and frozen:
        model.eval()
        head.train()
    else:
        model.train(train)
    confusion = torch.zeros((n,n), dtype=torch.int64)
    loss_sum = 0.0
    top3 = 0
    with torch.set_grad_enabled(train):
        for images, labels in loader:
            images = images.to(device)
            y = labels.to(device)
            if train:
                optimizer.zero_grad(set_to_none=True)
            logits = model(images)
            loss = criterion(logits, y)
            if not torch.isfinite(loss).item():
                raise RuntimeError("Nonfinite training/evaluation loss")
            if train:
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
                optimizer.step()
            out = logits.detach()
            pred = out.argmax(dim=1).cpu()
            best3 = out.topk(min(3,n), dim=1).indices.cpu()
            confusion += torch.bincount(labels*n + pred, minlength=n*n).reshape(n,n)
            top3 += int((best3 == labels[:,None]).any(dim=1).sum().item())
            loss_sum += loss.item()*labels.numel()
    return metrics(confusion.tolist(), top3, loss_sum)


def compact(result):
    return {k:v for k,v in result.items() if k not in ("confusion_matrix","per_class")}


def choose_device(torch, name):
    mps = getattr(torch.backends, "mps", None)
    if name == "auto":
        name = "cuda" if torch.cuda.is_available() else "mps" if mps is not None and mps.is_available() else "cpu"
    if name == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA unavailable")
    if name == "mps" and (mps is None or not mps.is_available()):
        raise ValueError("MPS unavailable. Try --device cpu.")
    return torch.device(name)


def state_cpu(model):
    return {k:v.detach().cpu().clone() for k,v in model.state_dict().items()}


def atomic_save(torch, data, path):
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        torch.save(data, tmp)
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def train(a, classes, rows, summary, digest):
    try:
        import torch
        import torchvision
        from torch import nn
        from torch.utils.data import DataLoader, WeightedRandomSampler
    except (ImportError, RuntimeError) as exc:
        raise RuntimeError("Install a compatible pair: python -m pip install torch torchvision pillow") from exc
    device = choose_device(torch,a.device)
    print(f"Device: {device} | torch {torch.__version__} | torchvision {torchvision.__version__}")
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    if device.type == "cuda":
        torch.cuda.manual_seed_all(a.seed)
    n = len(classes)
    folder = a.output.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    best_path = folder / f"{a.model}_best.pth"
    last_path = folder / f"{a.model}_last.pth"
    report_path = folder / f"{a.model}_metrics.json"
    if not a.overwrite and any(p.exists() for p in (best_path,last_path,report_path)):
        raise ValueError("Outputs already exist. Use --output for a new run or --overwrite to replace.")
    weights = sample_weights(rows["train"])
    sampler = WeightedRandomSampler(weights, len(weights), replacement=True,
                                    generator=torch.Generator().manual_seed(a.seed))
    loaders = {}
    for s in SPLITS:
        ds = ComponentDataset(rows[s],build_transform(a.image_size,s=="train"))
        kw = dict(batch_size=a.batch_size,num_workers=a.workers,pin_memory=device.type=="cuda")
        if s=="train":
            # Avoid a final one-image batch for BatchNorm.
            loaders[s] = DataLoader(ds, sampler=sampler,
                drop_last=(len(ds)%a.batch_size==1), **kw)
        else:
            loaders[s] = DataLoader(ds,shuffle=False,**kw)
    model, head = build_model(a.model,n,not a.no_pretrained)
    model = model.to(device)
    head_ids = {id(p) for p in head.parameters()}
    backbone = [p for p in model.parameters() if id(p) not in head_ids]
    optimizer = torch.optim.AdamW([
        {"params":backbone,"lr":a.lr/5},
        {"params":head.parameters(),"lr":a.lr},
    ], weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)
    warmup = min(a.freeze_epochs,max(a.epochs-1,0)) if not a.no_pretrained else 0
    history = []
    base = {
        "format_version":1,"architecture":a.model,"num_classes":n,
        "class_slugs":[c["slug"] for c in classes],
        "class_names":[c["name_ru"] for c in classes],
        "original_class_ids":[int(c["class_id"]) for c in classes],
        "image_size":a.image_size,"mean":list(MEAN),"std":list(STD),
        "preprocessing":"pad_square_corner_mean_bilinear",
        "pretrained":"ImageNet (torchvision DEFAULT)" if not a.no_pretrained else None,
        "dataset_version":summary.get("version"),"dataset_metadata_sha256":digest,
        "excluded_classes":list(a.exclude),"counts":{s:len(rows[s]) for s in SPLITS},
        "class_counts":[{"slug":c["slug"],"name":c["name_ru"],**{s:int(c[s]) for s in SPLITS}} for c in classes],
        "training_config":{"epochs":a.epochs,"freeze_epochs":warmup,"batch_size":a.batch_size,
                           "lr_head":a.lr,"lr_backbone":a.lr/5,"optimizer":"AdamW",
                           "label_smoothing":0.05,"sampler":"sqrt_group_count_balance","seed":a.seed,
                           "device":str(device),"torch":str(torch.__version__),"torchvision":str(torchvision.__version__)},
        "parameter_count":sum(p.numel() for p in model.parameters()),
        "selection_metric":"validation_macro_f1 (then validation_loss)",
    }
    best_score = (-1.0,float("-inf"))
    best_epoch = 0
    best_checkpoint = None
    begin = time.perf_counter()
    for epoch in range(1,a.epochs+1):
        frozen = epoch<=warmup
        set_trainable(model,head,frozen)
        progress = max(0,epoch-warmup-1)/max(1,a.epochs-warmup-1)
        lr_scale = 0.15+0.85*(1+math.cos(math.pi*progress))/2
        for group,lr in zip(optimizer.param_groups,(a.lr/5,a.lr)):
            group["lr"] = lr*lr_scale
        t = time.perf_counter()
        tr = run_epoch(model,loaders["train"],criterion,device,n,optimizer,head,frozen)
        val = run_epoch(model,loaders["val"],criterion,device,n)
        history.append({"epoch":epoch,"phase":"head" if frozen else "fine_tune",
                        "train":compact(tr),"val":compact(val),"seconds":round(time.perf_counter()-t,2)})
        ckpt={**base,"epoch":epoch,"epochs_completed":epoch,"validation":val,
              "train":compact(tr),"history":list(history),"state_dict":state_cpu(model)}
        score=(val["macro_f1"],-val["loss"])
        improved=score>best_score
        if improved:
            best_score,best_epoch=score,epoch
            best_checkpoint=ckpt
            atomic_save(torch,ckpt,best_path)
        atomic_save(torch,ckpt,last_path)
        print(f"{epoch:02d}/{a.epochs} {'head' if frozen else 'tune':4s} | "
              f"train loss {tr['loss']:.4f} acc {tr['accuracy']:.3f} | "
              f"val loss {val['loss']:.4f} acc {val['accuracy']:.3f} "
              f"F1 {val['macro_f1']:.3f} top3 {val['top3_accuracy']:.3f} | "
              f"{history[-1]['seconds']:.1f}s" + (" *" if improved else ""),flush=True)
        if epoch>warmup and epoch-max(best_epoch,warmup)>=a.patience:
            print("Early stopping (validation macro-F1)")
            break
    model.load_state_dict(best_checkpoint["state_dict"])
    test = run_epoch(model,loaders["test"],criterion,device,n)
    best_checkpoint.update(test=test, history=list(history),epochs_completed=len(history))
    atomic_save(torch,best_checkpoint,best_path)
    report={k:v for k,v in best_checkpoint.items() if k!="state_dict"}
    report["elapsed_seconds"]=round(time.perf_counter()-begin,2)
    tmp=report_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    os.replace(tmp,report_path)
    print(f"Best epoch {best_epoch}; test accuracy {test['accuracy']:.3f}; "
          f"macro F1 {test['macro_f1']:.3f}; balanced accuracy {test['balanced_accuracy']:.3f}; "
          f"top-3 {test['top3_accuracy']:.3f}")
    print(f"Saved: {best_path}, {last_path}, {report_path}")


def main():
    a=arguments()
    try:
        classes, rows, summary, digest=load_dataset(a.dataset,a.exclude)
        if a.check_only:
            print("Metadata/split validation passed (image decoding not checked).")
            return
        train(a,classes,rows,summary,digest)
    except (OSError,ValueError,RuntimeError,KeyError) as exc:
        print(f"ERROR: {exc}",file=sys.stderr)
        sys.exit(1)


if __name__=="__main__":
    main()

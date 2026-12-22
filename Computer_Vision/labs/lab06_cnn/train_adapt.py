#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

import train as base

WEB = {"commons", "openverse"}


def domain_weights(records, max_web_share=0.65):
    by_class = defaultdict(lambda: defaultdict(list))
    for i, r in enumerate(records):
        by_class[r[1]][r[2]].append(i)
    weights = [0.0] * len(records)
    stats = {}
    for label, groups in sorted(by_class.items()):
        web = []
        other = []
        for group, indices in groups.items():
            (web if any(records[i][3] in WEB for i in indices) else other).append(indices)
        n, nw, no = len(groups), len(web), len(other)
        mass = n**0.25
        natural = nw / n
        if nw == 0:
            share = 0.0
        elif no == 0:
            share = 1.0
        else:
            share = max(natural, min(max_web_share, 0.12*nw))
        for subset, fraction in ((web,share),(other,1.0-share)):
            if subset:
                for indices in subset:
                    weight = mass*fraction/(len(subset)*len(indices))
                    for i in indices:
                        weights[i] = weight
        stats[label] = {"groups":n,"web_groups":nw,"other_groups":no,
                        "web_group_sampling_share":share}
    if not all(math.isfinite(w) and w > 0 for w in weights):
        raise ValueError("Invalid domain weights")
    total = sum(weights)
    expected = sum(w for w,r in zip(weights,records) if r[3] in WEB)/total
    return weights, stats, expected


class DomainPad:
    def __init__(self, size):
        self.size = size

    def __call__(self, image):
        from PIL import Image
        w,h=image.size
        corners=[image.getpixel(p) for p in ((0,0),(w-1,0),(0,h-1),(w-1,h-1))]
        mean=tuple(round(sum(c[i] for c in corners)/4) for i in range(3))
        bound=max(1,round(self.size*random.uniform(0.80,1.0)))
        if random.random()<0.8:
            image=image.rotate(random.uniform(-35,35), resample=Image.Resampling.BILINEAR,
                               expand=True, fillcolor=mean)
        if random.random()<0.35:
            gray=random.randint(35,245)
            fill=(gray,gray,gray)
        else:
            fill=tuple(max(0,min(255,x+random.randint(-22,22))) for x in mean)
        factor=bound/max(image.size)
        fit=image.resize(tuple(max(1,round(d*factor)) for d in image.size),Image.Resampling.BILINEAR)
        out=Image.new("RGB",(self.size,self.size),fill)
        dx=self.size-fit.width
        dy=self.size-fit.height
        x=min(dx,max(0,dx//2+round(random.uniform(-0.16,0.16)*dx)))
        y=min(dy,max(0,dy//2+round(random.uniform(-0.16,0.16)*dy)))
        out.paste(fit,(x,y))
        return out


def training_transform(size):
    from torchvision import transforms as T
    return T.Compose([
        DomainPad(size), T.RandomHorizontalFlip(), T.RandomVerticalFlip(),
        T.RandomApply([T.ColorJitter(brightness=.35,contrast=.35,saturation=.2,hue=.025)],p=.8),
        T.RandomApply([T.GaussianBlur(kernel_size=3,sigma=(.1,1.3))],p=.12),
        T.ToTensor(), T.Normalize(base.MEAN,base.STD),
        T.RandomErasing(p=.08,scale=(.015,.055),ratio=(.5,2.),value=0.),
    ])


def arguments():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("dataset_v4"))
    p.add_argument("--checkpoint",type=Path,default=Path("models/resnet18_best.pth"))
    p.add_argument("--output-prefix",type=Path,default=None,
                   help="default: <checkpoint folder>/<architecture>_adapted")
    p.add_argument("--epochs",type=int,default=10)
    p.add_argument("--batch-size",type=int,default=32)
    p.add_argument("--samples-per-epoch",type=int,default=2048)
    p.add_argument("--web-share",type=float,default=.65)
    p.add_argument("--lr",type=float,default=1e-4,help="classifier LR; feature LR is 1/5")
    p.add_argument("--patience",type=int,default=4)
    p.add_argument("--workers",type=int,default=0)
    p.add_argument("--seed",type=int,default=43)
    p.add_argument("--device",choices=("auto","mps","cuda","cpu"),default="auto")
    p.add_argument("--overwrite",action="store_true")
    a=p.parse_args()
    if min(a.epochs,a.patience)<=0 or min(a.batch_size,a.samples_per_epoch)<2 or a.workers<0:
        p.error("Invalid training settings")
    if not 0<a.web_share<1 or not math.isfinite(a.lr) or a.lr<=0:
        p.error("Invalid web share or LR")
    return a


def run(a):
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, WeightedRandomSampler

    ckpt=torch.load(a.checkpoint,map_location="cpu",weights_only=True)
    if ckpt.get("format_version")!=1 or ckpt.get("architecture") not in base.MODELS:
        raise ValueError("Unsupported checkpoint")
    if ckpt.get("adaptation") is not None:
        raise ValueError("Use the original best checkpoint, not an already adapted one.")
    excluded=ckpt["excluded_classes"]
    classes,rows,summary,digest=base.load_dataset(a.dataset,excluded)
    if digest!=ckpt["dataset_metadata_sha256"] or summary.get("version")!=ckpt["dataset_version"]:
        raise ValueError("Checkpoint and dataset metadata differ. Use the original dataset_v4.")
    if ([c["slug"] for c in classes]!=ckpt["class_slugs"]
        or [c["name_ru"] for c in classes]!=ckpt["class_names"]
        or len(classes)!=ckpt["num_classes"]):
        raise ValueError("Class mapping differs from checkpoint")
    if (ckpt.get("preprocessing")!="pad_square_corner_mean_bilinear"
        or tuple(ckpt["mean"])!=base.MEAN or tuple(ckpt["std"])!=base.STD):
        raise ValueError("Checkpoint preprocessing differs from train.py")
    prefix=a.output_prefix or a.checkpoint.parent/f'{ckpt["architecture"]}_adapted'
    path=Path(str(prefix)+"_best.pth").resolve()
    report_path=Path(str(prefix)+"_metrics.json").resolve()
    if path==a.checkpoint.resolve():
        raise ValueError("Adapted output must not replace the source checkpoint.")
    if not a.overwrite and (path.exists() or report_path.exists()):
        raise ValueError("Adaptation outputs already exist; choose --output-prefix or --overwrite.")
    path.parent.mkdir(parents=True,exist_ok=True)
    device=base.choose_device(torch,a.device)
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    if device.type=="cuda":
        torch.cuda.manual_seed_all(a.seed)
    n=len(classes)
    size=int(ckpt["image_size"])
    weights,stats,web_share=domain_weights(rows["train"],a.web_share)
    natural=sum(r[3] in WEB for r in rows["train"])/len(rows["train"])
    print(f"Device: {device}; raw web fraction: {natural:.1%}; expected after sampling: {web_share:.1%}")
    for i,c in enumerate(classes):
        s=stats[i]
        print(f"{c['slug']:38} web groups {s['web_groups']:3}/{s['groups']:<3} "
              f"web group share {s['web_group_sampling_share']:.0%}")
    draws=max(2,a.samples_per_epoch)
    sampler=WeightedRandomSampler(weights,draws,replacement=True,
                                  generator=torch.Generator().manual_seed(a.seed))
    loaders={}
    for split in base.SPLITS:
        ds=base.ComponentDataset(rows[split],training_transform(size) if split=="train" else base.build_transform(size,False))
        kw={"batch_size":a.batch_size,"num_workers":a.workers,"pin_memory":device.type=="cuda"}
        if split=="train":
            loaders[split]=DataLoader(ds,sampler=sampler,drop_last=draws%a.batch_size==1,**kw)
        else:
            loaders[split]=DataLoader(ds,shuffle=False,**kw)
    model,head=base.build_model(ckpt["architecture"],n,False)
    model.load_state_dict(ckpt["state_dict"],strict=True)
    model=model.to(device)


    for parameter in model.parameters():
        parameter.requires_grad_(False)
    blocks=(model.layer3,model.layer4) if ckpt["architecture"]=="resnet18" else (model.features[-6:],)
    for block in (*blocks,head):
        for parameter in block.parameters():
            parameter.requires_grad_(True)
    head_ids={id(p) for p in head.parameters()}
    feature_params=[p for p in model.parameters() if p.requires_grad and id(p) not in head_ids]
    optimizer=torch.optim.AdamW([{"params":feature_params,"lr":a.lr/5},
                                 {"params":head.parameters(),"lr":a.lr}],weight_decay=3e-4)
    criterion=nn.CrossEntropyLoss(label_smoothing=.05)
    start=time.perf_counter()
    initial=base.run_epoch(model,loaders["val"],criterion,device,n)
    print(f"Baseline | val acc {initial['accuracy']:.3f} F1 {initial['macro_f1']:.3f} "
          f"top3 {initial['top3_accuracy']:.3f}")
    history=[{"epoch":0,"phase":"baseline","train":None,"val":base.compact(initial),"seconds":0.0}]
    # Require a meaningful increase of Macro F1, not merely lower cross entropy.
    best_score=initial["macro_f1"]
    best_epoch=0
    best_state=None
    best_val=initial
    best_train=None
    for epoch in range(1,a.epochs+1):
        factor=.2+.8*(1+math.cos(math.pi*(epoch-1)/max(a.epochs-1,1)))/2
        for group,lr in zip(optimizer.param_groups,(a.lr/5,a.lr)):
            group["lr"]=factor*lr
        t=time.perf_counter()
        tr=base.run_epoch(model,loaders["train"],criterion,device,n,optimizer,head)
        val=base.run_epoch(model,loaders["val"],criterion,device,n)
        history.append({"epoch":epoch,"phase":"domain_adaptation","train":base.compact(tr),
                        "val":base.compact(val),"seconds":round(time.perf_counter()-t,2)})
        improved=val["macro_f1"]>best_score+1e-6
        if improved:
            best_score=val["macro_f1"]
            best_epoch=epoch
            best_state=base.state_cpu(model)
            best_val=val
            best_train=base.compact(tr)
        print(f"{epoch:02d}/{a.epochs} | train loss {tr['loss']:.4f} acc {tr['accuracy']:.3f} | "
              f"val loss {val['loss']:.4f} acc {val['accuracy']:.3f} F1 {val['macro_f1']:.3f} "
              f"top3 {val['top3_accuracy']:.3f} | {history[-1]['seconds']:.1f}s"
              +(" *" if improved else ""),flush=True)
        if epoch-best_epoch>=a.patience:
            print("Early stopping: no improvement of validation Macro F1.")
            break
    adaptation={
        "base_checkpoint":a.checkpoint.name,"base_epoch":int(ckpt["epoch"]),
        "improved_validation_macro_f1":best_state is not None,
        "selected_epoch":best_epoch,"initial_validation":initial,"history":history,
        "web_photo_fraction_raw":natural,"web_photo_fraction_expected":web_share,
        "sampling_by_class":{classes[i]["slug"]:s for i,s in stats.items()},
        "epochs_requested":a.epochs,"epochs_completed":len(history)-1,
        "samples_per_epoch":draws,"web_share_cap":a.web_share,"lr_head":a.lr,
        "lr_features":a.lr/5,"seed":a.seed,"batch_size":a.batch_size,"device":str(device),
        "test_note":"Exploratory comparison on the existing test split; never used for epoch selection.",
    }
    if best_state is None:
        selected={**ckpt,"adaptation":adaptation}
        selected["validation"]=initial
        if "test" not in selected:
            model.load_state_dict(ckpt["state_dict"],strict=True)
            selected["test"]=base.run_epoch(model,loaders["test"],criterion,device,n)
        selected["selected_checkpoint"]=str(a.checkpoint)
        print("Adaptation did not improve validation Macro F1. Baseline retained.")
        if path.exists():
            path.unlink()
    else:
        model.load_state_dict(best_state,strict=True)
        test=base.run_epoch(model,loaders["test"],criterion,device,n)
        selected={**ckpt,"state_dict":best_state,"validation":best_val,"test":test,
                  "train":best_train,"epoch":best_epoch,"epochs_completed":len(history)-1,
                  "base_history":ckpt.get("history",[]),"history":history,"adaptation":adaptation,
                  "selected_checkpoint":str(path)}
        base.atomic_save(torch,selected,path)
        print(f"Saved: {path}")
    report={k:v for k,v in selected.items() if k!="state_dict"}
    report["adaptation_elapsed_seconds"]=round(time.perf_counter()-start,2)
    tmp=report_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(report_path)
    test=selected["test"]
    print(f"Selected adaptation epoch {best_epoch}; test acc {test['accuracy']:.3f}; "
          f"macro F1 {test['macro_f1']:.3f}; top3 {test['top3_accuracy']:.3f}")
    print(f"Saved: {report_path}")


if __name__=="__main__":
    try:
        run(arguments())
    except (OSError,ValueError,RuntimeError,KeyError,ImportError) as exc:
        print(f"ERROR: {exc}",file=sys.stderr)
        sys.exit(1)

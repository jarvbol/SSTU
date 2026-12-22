#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import train as base

ENCODERS = {
    "convnext": ("convnext_base_w", "laion2b_s13b_b82k", False),
    "rn50": ("RN50", "openai", True),
}
WEB = {"commons", "openverse"}
DESCRIPTIONS = {
    "01_axial_resistor": [
        "through-hole axial lead resistor with a small cylindrical body and colored resistance bands",
        "axial fixed resistor, with one wire extending from each end of the beige or blue body",
        "axially leaded carbon film or metal film resistor",
    ],
    "02_glass_diode": [
        "axial lead glass diode, transparent reddish or orange glass cylinder with a cathode band",
        "small glass packaged silicon signal diode like 1N4148 or germanium detector diode",
        "through-hole glass encapsulated semiconductor rectifier diode with wires at both ends",
    ],
    "03_plastic_diode": [
        "axial lead rectifier diode with an opaque black plastic or epoxy cylindrical body and silver cathode stripe",
        "through-hole plastic packaged silicon diode like 1N4007, with wire leads at both ends",
        "black molded axial semiconductor diode",
    ],
    "05_axial_capacitor": [
        "axial lead capacitor, cylindrical capacitor with a metal wire coming out of each opposite end",
        "axial electrolytic or paper capacitor with two opposite wire leads and printed capacitance",
        "vintage cylindrical Soviet axial capacitor with voltage and capacitance marked on the body",
    ],
    "06_radial_electrolytic": [
        "radial lead aluminum electrolytic capacitor, upright cylindrical aluminum can with both leads on the same end",
        "polarized radial electrolytic capacitor with a striped sleeve and scored metal top",
        "two-pin cylindrical radial electrolytic capacitor",
    ],
    "07_ceramic_disc": [
        "ceramic disc capacitor, flat round ceramic disk with two parallel wire leads",
        "small orange brown or blue circular ceramic disc capacitor",
        "through-hole radial ceramic disc capacitor",
    ],
    "08_film_capacitor": [
        "plastic film capacitor, rectangular box-shaped two-pin polyester or polypropylene capacitor",
        "nonpolarized radial film capacitor with two wire leads on the same side",
        "dipped polyester film capacitor or rectangular metallized film capacitor",
    ],
    "09_trimmer": [
        "small trimmer potentiometer, preset adjustable resistor with a screwdriver adjustment slot",
        "PCB trimpot, miniature three-pin adjustable resistor with recessed screw adjustment",
        "multi-turn rectangular trimmer resistor or small rotary preset potentiometer",
    ],
    "10_potentiometer": [
        "rotary potentiometer with a long metal or plastic control shaft and three terminals",
        "panel mount variable resistor with a knurled shaft for a knob",
        "large rotary volume control potentiometer",
    ],
    "11_transistor_to92": [
        "TO-92 transistor with a small black semicylindrical plastic body, flat front and three wire leads",
        "through-hole bipolar transistor in a TO-92 package, three legs",
        "small three-pin semiconductor transistor TO92",
    ],
    "12_transistor_to220": [
        "TO-220 power transistor or MOSFET in a flat black rectangular three-pin package with metal heat sink tab",
        "through-hole TO220 semiconductor transistor with mounting hole in metal tab",
        "power transistor TO-220 package, three long leads",
    ],
    "13_led": [
        "through-hole light emitting diode LED with a colored transparent domed plastic lens and two wire leads",
        "small red green yellow or clear round 5mm LED lamp",
        "two-pin radial light-emitting semiconductor diode",
    ],
    "14_photoresistor": [
        "light dependent resistor LDR photoresistor with a serpentine zigzag pattern on a round flat sensing face",
        "two-lead cadmium sulfide photocell with exposed meandering conductive track",
        "photoresistor light sensor in a round ceramic or metal package",
    ],
    "15_crystal": [
        "quartz crystal resonator in a small oval elongated metal can with two pins",
        "two-terminal quartz crystal oscillator resonator frequency reference component in a metal package",
        "vintage quartz frequency resonator in a glass envelope or metal can, marked in kHz or MHz",
    ],
    "16_relay": [
        "electromechanical relay with a rectangular plastic or metal case, switching contacts and coil",
        "PCB electromagnetic relay, cube-shaped multi-pin electrical switch",
        "electromagnetic relay with exposed copper coil and mechanical armature or transparent housing",
    ],
    "17_transformer": [
        "electrical transformer with laminated iron core and insulated copper windings",
        "small power or pulse transformer for an electronic circuit, ferrite core with primary and secondary windings",
        "isolated toroidal or EI core electrical transformer with winding terminals",
    ],
    "18_dip_ic": [
        "DIP dual inline integrated circuit microchip with two parallel rows of metal pins",
        "black rectangular through-hole dual in-line IC chip with many legs",
        "ceramic or plastic DIP packaged integrated circuit, notch or pin one marker",
    ],
    "19_fuse": [
        "glass cartridge fuse, cylindrical glass tube with metal end caps and thin fuse wire",
        "ceramic cylindrical electrical fuse or miniature glass tube fuse",
        "electrical sacrificial overcurrent protection fuse, including blade fuse",
    ],
    "20_tact_switch": [
        "small tactile momentary push button switch with square metal or plastic housing and four pins",
        "PCB tact switch with small central black actuator",
        "miniature through-hole tactile pushbutton microswitch",
    ],
    "21_piezo_buzzer": [
        "piezoelectric buzzer with round black cylindrical housing, a sound hole in the top and two pins",
        "piezoelectric sounder with circular brass piezo ceramic disc",
        "small electronic piezo buzzer or piezoelectric transducer",
    ],
    "22_terminal_block": [
        "screw terminal block, green or black plastic wire connector with metal screw clamps",
        "PCB terminal block for connecting wires, multiple rectangular screw terminals",
        "electrical screw terminal strip with separated wiring positions",
    ],
}


def unit(x):
    x=np.asarray(x,dtype=np.float32)
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-8)


def domain_weights(records):
    groups=defaultdict(lambda:defaultdict(list))
    for i,r in enumerate(records):
        groups[r[1]][r[2]].append(i)
    w=np.zeros(len(records),dtype=np.float64)
    for _,members in groups.items():
        web,other=[],[]
        for idx in members.values():
            (web if any(records[i][3] in WEB for i in idx) else other).append(idx)
        nw,no=len(web),len(other)
        if not nw:
            share=0.0
        elif not no:
            share=1.0
        else:
            share=max(nw/(nw+no),min(.5,.10*nw))
        for domain,mass in ((web,share),(other,1-share)):
            if domain:
                for idx in domain:
                    w[idx]=mass/(len(domain)*len(idx))
    if np.any(w<=0) or not np.isfinite(w).all():
        raise ValueError("Invalid training weights")
    return w*(len(w)/w.sum())


def fit_ridge(x,y,w,n,alpha=3.0):
    x=np.asarray(x,dtype=np.float64)
    y=np.asarray(y,dtype=np.int64)
    w=np.asarray(w,dtype=np.float64)
    targets=np.eye(n,dtype=np.float64)[y]
    mx=np.average(x,axis=0,weights=w)
    my=np.average(targets,axis=0,weights=w)
    xc=x-mx
    yc=targets-my
    gram=xc.T@(xc*w[:,None])
    gram.flat[::gram.shape[0]+1]+=alpha
    coef=np.linalg.solve(gram,xc.T@(yc*w[:,None]))
    intercept=my-mx@coef
    return coef.astype(np.float32),intercept.astype(np.float32)


def standardize(scores):
    scores=np.asarray(scores,dtype=np.float32)
    centered=scores-scores.mean(axis=-1,keepdims=True)
    return centered/np.maximum(centered.std(axis=-1,keepdims=True),1e-6)


def logits_for(x,coef,bias,text,weight):
    supervised=standardize(x@coef+bias)
    semantic=standardize(x@text.T)
    return 2.0*((1-weight)*supervised+weight*semantic)


def softmax(z):
    shifted=z-z.max(axis=-1,keepdims=True)
    p=np.exp(shifted)
    return p/p.sum(axis=-1,keepdims=True)


def evaluate(z,y,n):
    y=np.asarray(y,dtype=np.int64)
    pred=z.argmax(axis=1)
    cm=np.bincount(y*n+pred,minlength=n*n).reshape(n,n)
    top=np.argsort(-z,axis=1,kind="stable")[:,:min(3,n)]
    hits=int((top==y[:,None]).any(axis=1).sum())
    p=softmax(z)
    loss=float(-np.log(np.maximum(p[np.arange(len(y)),y],1e-12)).sum())
    return base.metrics(cm.tolist(),hits,loss)


class ClipTransform:
    def __init__(self,size,mean,std):
        self.size=int(size)
        self.mean=tuple(mean)
        self.std=tuple(std)

    def __call__(self,im):
        import torch
        from PIL import Image
        from torchvision.transforms import functional as F
        im=im.convert("RGB")
        w,h=im.size
        corners=[im.getpixel(p) for p in ((0,0),(w-1,0),(0,h-1),(w-1,h-1))]
        fill=tuple(round(sum(c[i] for c in corners)/4) for i in range(3))
        scale=self.size/max(w,h)
        thumb=im.resize((max(1,round(w*scale)),max(1,round(h*scale))),Image.Resampling.BICUBIC)
        canvas=Image.new("RGB",(self.size,self.size),fill)
        canvas.paste(thumb,((self.size-thumb.width)//2,(self.size-thumb.height)//2))
        return F.normalize(F.to_tensor(canvas),self.mean,self.std)


def encoder_cfg(open_clip,model):
    if hasattr(open_clip,"get_model_preprocess_cfg"):
        cfg=open_clip.get_model_preprocess_cfg(model)
    else:
        cfg=getattr(model.visual,"preprocess_cfg",{}) or {}
    size=cfg.get("size") or getattr(model.visual,"image_size")
    if isinstance(size,(list,tuple)):
        if len(size)<2 or size[-1]!=size[-2]:
            raise ValueError(f"Expected square encoder input, got {size}")
        size=size[-1]
    mean=cfg.get("mean") or getattr(model.visual,"image_mean",(0.48145466,0.4578275,0.40821073))
    std=cfg.get("std") or getattr(model.visual,"image_std",(0.26862954,0.26130258,0.27577711))
    return int(size),list(mean),list(std)


def encode_rows(torch,model,records,transform,device,batch_size,workers,split):
    from torch.utils.data import DataLoader
    dataset=base.ComponentDataset(records,transform)
    loader=DataLoader(dataset,batch_size=batch_size,shuffle=False,num_workers=workers,
                      pin_memory=device.type=="cuda")
    vectors=[]
    labels=[]
    start=time.perf_counter()
    with torch.inference_mode():
        for images,y in loader:
            z=model.encode_image(images.to(device)).float().cpu().numpy()
            vectors.append(unit(z))
            labels.append(y.numpy())
            done=sum(len(v) for v in vectors)
            if done==len(dataset) or len(vectors)%20==0:
                print(f"Encode {split}: {done}/{len(dataset)} ({time.perf_counter()-start:.1f}s)",flush=True)
    x=np.concatenate(vectors)
    y=np.concatenate(labels)
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite visual embeddings")
    return x,y


def text_prototypes(torch,open_clip,model,model_name,classes,device):
    tokenizer=open_clip.get_tokenizer(model_name)
    prompts=[]
    slices=[]
    for c in classes:
        start=len(prompts)
        descriptions=DESCRIPTIONS.get(c["slug"])
        if not descriptions:
            raise ValueError(f"No fixed description for {c['slug']}")
        for d in descriptions:
            prompts.extend([f"a photo of {d}.",f"a close-up image of {d}."])
        slices.append(slice(start,len(prompts)))
    vectors=[]
    with torch.inference_mode():
        for i in range(0,len(prompts),32):
            tokens=tokenizer(prompts[i:i+32]).to(device)
            vectors.append(unit(model.encode_text(tokens).float().cpu().numpy()))
    embeddings=np.concatenate(vectors)
    return unit(np.stack([embeddings[s].mean(axis=0) for s in slices])),prompts


def checkpoint_predict(path,photo,device_name="auto"):
    import torch
    import open_clip
    from PIL import Image,ImageOps
    ckpt=torch.load(path,map_location="cpu",weights_only=True)
    if ckpt.get("format_version")!=2 or ckpt.get("kind")!="frozen_clip_cnn_ridge":
        raise ValueError("Not a train_clip.py checkpoint")
    device=base.choose_device(torch,device_name)
    model=open_clip.create_model(ckpt["open_clip_model"],pretrained=None,
                                 force_quick_gelu=ckpt["force_quick_gelu"])
    model.visual.load_state_dict(ckpt["visual_state_dict"],strict=True)
    visual=model.visual.eval().to(device)
    del model
    transform=ClipTransform(ckpt["image_size"],ckpt["mean"],ckpt["std"])
    with Image.open(photo) as src:
        image=ImageOps.exif_transpose(src).convert("RGB")
    with torch.inference_mode():
        x=unit(visual(transform(image)[None].to(device)).float().cpu().numpy())
    prob=softmax(logits_for(x,ckpt["ridge_weight"].numpy(),ckpt["ridge_bias"].numpy(),
                           ckpt["text_prototypes"].numpy(),ckpt["text_weight"]))[0]
    return [(ckpt["class_names"][int(i)],float(prob[i])) for i in np.argsort(-prob)[:3]]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",type=Path,default=Path("dataset_v4"))
    p.add_argument("--exclude",nargs="+",default=["04_axial_inductor"])
    p.add_argument("--encoder",choices=ENCODERS,default="convnext")
    p.add_argument("--batch-size",type=int,default=16)
    p.add_argument("--workers",type=int,default=0)
    p.add_argument("--alpha",type=float,default=3.0)
    p.add_argument("--device",choices=("auto","mps","cuda","cpu"),default="auto")
    p.add_argument("--output",type=Path,default=Path("models"))
    p.add_argument("--overwrite",action="store_true")
    p.add_argument("--predict",type=Path,default=None,metavar="IMAGE")
    p.add_argument("--checkpoint",type=Path,default=None)
    a=p.parse_args()
    if a.batch_size<1 or a.workers<0 or not math.isfinite(a.alpha) or a.alpha<=0:
        p.error("Invalid batch size, workers, or ridge alpha")
    if a.predict:
        cp=a.checkpoint or a.output/f"clip_{a.encoder}_best.pth"
        for name,prob in checkpoint_predict(cp,a.predict,a.device):
            print(f"{prob:.1%}  {name}")
        print("Scores are uncalibrated softmax estimates, not guarantees.")
        return

    import torch
    import open_clip
    classes,rows,summary,digest=base.load_dataset(a.dataset,a.exclude)
    device=base.choose_device(torch,a.device)
    a.output.mkdir(parents=True,exist_ok=True)
    cp=a.output/f"clip_{a.encoder}_best.pth"
    report_path=a.output/f"clip_{a.encoder}_metrics.json"
    if not a.overwrite and (cp.exists() or report_path.exists()):
        raise ValueError("Output already exists. Use --overwrite or another --output.")
    name,tag,quick=ENCODERS[a.encoder]
    print(f"Loading OpenCLIP {name}, pretrained={tag}; device={device}.",flush=True)
    start=time.perf_counter()
    model,_,_=open_clip.create_model_and_transforms(name,pretrained=tag,
                     force_quick_gelu=quick,device=device,precision="fp32")
    model.eval()
    for param in model.parameters():
        param.requires_grad_(False)
    size,mean,std=encoder_cfg(open_clip,model)
    transform=ClipTransform(size,mean,std)
    print(f"Input: {size} x {size}; frozen visual CNN; "
          f"{sum(p.numel() for p in model.visual.parameters()):,} visual parameters.",flush=True)

    text,prompts=text_prototypes(torch,open_clip,model,name,classes,device)
    x_train,y_train=encode_rows(torch,model,rows["train"],transform,device,a.batch_size,a.workers,"train")
    x_val,y_val=encode_rows(torch,model,rows["val"],transform,device,a.batch_size,a.workers,"val")
    n=len(classes)
    w=domain_weights(rows["train"])
    coef,bias=fit_ridge(x_train,y_train,w,n,a.alpha)
    print(f"Feature dimension: {x_train.shape[1]}; supervised head fitted.",flush=True)

    candidates=[]
    for text_weight in (0.,.25,.5,.75,1.):
        val=evaluate(logits_for(x_val,coef,bias,text,text_weight),y_val,n)
        candidates.append((text_weight,val))
        print(f"Validation text_weight={text_weight:.2f} | acc {val['accuracy']:.3f} "
              f"F1 {val['macro_f1']:.3f} top3 {val['top3_accuracy']:.3f}"
              +("  (zero-shot reference only)" if text_weight==1. else ""),flush=True)
    weight,validation=max((v for v in candidates if v[0]<1.),
        key=lambda v:(v[1]["macro_f1"],v[1]["accuracy"],-v[0]))
    print(f"Selected text_weight={weight:.2f} from validation only.",flush=True)
    x_test,y_test=encode_rows(torch,model,rows["test"],transform,device,a.batch_size,a.workers,"test")
    test=evaluate(logits_for(x_test,coef,bias,text,weight),y_test,n)
    train=evaluate(logits_for(x_train,coef,bias,text,weight),y_train,n)
    report={
        "format_version":2,"kind":"frozen_clip_cnn_ridge",
        "architecture":f"clip_{a.encoder}","open_clip_model":name,
        "pretrained":tag,"force_quick_gelu":quick,
        "num_classes":n,"class_slugs":[c["slug"] for c in classes],
        "class_names":[c["name_ru"] for c in classes],
        "original_class_ids":[int(c["class_id"]) for c in classes],
        "excluded_classes":a.exclude,"dataset_version":summary["version"],
        "dataset_metadata_sha256":digest,
        "counts":{s:len(rows[s]) for s in base.SPLITS},
        "class_counts":[{"slug":c["slug"],"name":c["name_ru"],**{s:int(c[s]) for s in base.SPLITS}} for c in classes],
        "image_size":size,"mean":mean,"std":std,"preprocessing":"clip_pad_square_corner_mean_bicubic",
        "feature_dim":int(x_train.shape[1]),"parameter_count":sum(p.numel() for p in model.visual.parameters()),
        "supervised_parameters":int(coef.size+bias.size),"frozen_encoder":True,
        "text_weight":weight,"ridge_alpha":a.alpha,"prompts":prompts,
        "validation_candidates":[{"text_weight":v,"validation":base.compact(m),"eligible":v<1.} for v,m in candidates],
        "selection_metric":"validation macro F1; accuracy; smaller text weight",
        "train":base.compact(train),"validation":validation,"test":test,
        "training_config":{"method":"weighted closed-form ridge on fixed CLIP image embeddings",
                           "batch_size":a.batch_size,"device":str(device),
                           "torch":str(torch.__version__),"open_clip":str(getattr(open_clip,"__version__","unknown"))},
        "elapsed_seconds":round(time.perf_counter()-start,2),
        "test_note":"Same small test split as ResNet18 experiments; comparison is exploratory. "
                    "Overlap with external pretraining cannot be ruled out.",
        "score_note":"Softmax over standardized fused scores; not calibrated probabilities.",
    }
    ckpt={**report,"visual_state_dict":{k:v.detach().cpu() for k,v in model.visual.state_dict().items()},
          "ridge_weight":torch.from_numpy(coef),"ridge_bias":torch.from_numpy(bias),
          "text_prototypes":torch.from_numpy(text)}
    base.atomic_save(torch,ckpt,cp)
    tmp=report_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    os.replace(tmp,report_path)
    print(f"Test accuracy {test['accuracy']:.3f} | macro F1 {test['macro_f1']:.3f} "
          f"| balanced accuracy {test['balanced_accuracy']:.3f} | top-3 {test['top3_accuracy']:.3f}")
    print(f"Saved: {cp}, {report_path}")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,RuntimeError,KeyError,ImportError) as exc:
        raise SystemExit(f"ERROR: {exc}") from exc

"""Local vision models on the occlusion test (4AFC, the same 182 images as the human web test).

Stronger and better-matched baselines than the plain CLIP run in run_ai.py:

  models     clip     CLIP ViT-L/14 (OpenAI)                 image-text and image-image
             siglip2  SigLIP 2 SO400M/16 @ 384 px (Google)    image-text and image-image, much better zero-shot
             dinov3   DINOv3 ViT-L/16 (Meta)                  image-image only (no text), strongest visual features

  view       full     the whole photo, letterboxed to a square (CLIP's default centre crop would cut off
                      the sides); zoom 1 and 2 like the webpage
             crop     a fixed 400 x 400 px square at the right edge of the book, where every object sticks
                      out (the same square for every image, i.e. "looking at the book" like a person does);
                      zoom 2 = a 200 x 200 square starting at the book edge, inside what the 2x webpage view shows

  reference  none     text only: "a photo of a <name>" (not for dinov3)
             training the 4 training examples per item that humans see (OTHER models), as a prototype =
                      mean embedding of the 4 examples
             images   one render of the SAME model as in the test (upper bound, not comparable to humans)

The 4 options are scored by cosine similarity, softmax over the 4 -> chosen answer and p_correct. The models
are deterministic and order-free, so every image is scored once per condition. Rows are written in the
run_ai.py CSV format to ai_detection/results/local_<model>-<view>.csv, so summarize.py and compare.py read them.

Usage (repo root, RPZ venv):
    python ai_detection/run_local.py                      # all models, views and references
    python ai_detection/run_local.py --models siglip2 --views crop
"""

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_ai import (FIELDS, IMAGES, LETTERS, RESULTS, build_trials, english, reference_image,  # noqa: E402
                    training_tiles)

CROP_BOX = (1000, 156, 1400, 556)     # in the 1920 x 1080 renders: right edge of the book + where objects stick out
CROP_BOX_2X = (1045, 270, 1245, 470)  # zoom 2: half the size, starting just left of the book edge (x ~1060)
TEMPLATES = ["a photo of a {}.", "a black and white photo of a {}.", "a photo of a {} on a table.",
             "a {} partially hidden behind a book."]
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


def letterbox(im: Image.Image) -> Image.Image:
    """Pad to a square (mid grey) so the model's preprocessing does not crop anything away."""
    im = im.convert("RGB")
    s = max(im.size)
    out = Image.new("RGB", (s, s), (128, 128, 128))
    out.paste(im, ((s - im.width) // 2, (s - im.height) // 2))
    return out


def crop_box(size, zoom: int) -> tuple:
    """CROP_BOX at zoom 1; at zoom 2 CROP_BOX_2X, half the size, anchored at the book edge (inside the 2x view)."""
    return CROP_BOX if zoom == 1 else CROP_BOX_2X


def test_view(image_id: str, view: str, zoom: int) -> Image.Image:
    im = ImageOps.grayscale(Image.open(IMAGES / f"{image_id}.webp"))
    if view == "crop":
        return im.crop(crop_box(im.size, zoom)).convert("RGB")
    if zoom != 1:
        w, h = im.size
        cw, ch = w / zoom, h / zoom
        im = im.crop((round((w - cw) / 2), round((h - ch) / 2), round((w + cw) / 2), round((h + ch) / 2)))
    return letterbox(im)


# ---------------------------------------------------------------- encoders

class OpenClipEncoder:
    has_text = True

    def __init__(self, arch: str, pretrained: str):
        import open_clip
        self.net, _, self.preprocess = open_clip.create_model_and_transforms(arch, pretrained=pretrained)
        self.net.eval().to(DEVICE)
        self.tokenizer = open_clip.get_tokenizer(arch)

    @torch.no_grad()
    def images(self, ims):
        x = torch.stack([self.preprocess(im) for im in ims]).to(DEVICE)
        return torch.nn.functional.normalize(self.net.encode_image(x).float(), dim=-1)

    @torch.no_grad()
    def texts(self, names):
        """Prompt ensemble: mean of the normalised embeddings of all templates, per name."""
        out = []
        for name in names:
            t = self.tokenizer([tpl.format(name.lower()) for tpl in TEMPLATES]).to(DEVICE)
            e = torch.nn.functional.normalize(self.net.encode_text(t).float(), dim=-1).mean(0)
            out.append(torch.nn.functional.normalize(e, dim=-1))
        return torch.stack(out)


class TimmEncoder:
    has_text = False

    def __init__(self, name: str):
        import timm
        self.net = timm.create_model(name, pretrained=True, num_classes=0).eval().to(DEVICE)
        cfg = timm.data.resolve_data_config({}, model=self.net)
        cfg["crop_pct"] = 1.0                     # images are already square: resize only, no crop
        self.preprocess = timm.data.create_transform(**cfg)

    @torch.no_grad()
    def images(self, ims):
        x = torch.stack([self.preprocess(im) for im in ims]).to(DEVICE)
        return torch.nn.functional.normalize(self.net(x).float(), dim=-1)


MODELS = {
    "clip": lambda: OpenClipEncoder("ViT-L-14-quickgelu", "openai"),
    "siglip2": lambda: OpenClipEncoder("ViT-SO400M-16-SigLIP2-384", "webli"),
    "dinov3": lambda: TimmEncoder("vit_large_patch16_dinov3.lvd1689m"),
}
MODEL_LABEL = {"clip": "clip-ViT-L-14", "siglip2": "siglip2-so400m-384", "dinov3": "dinov3-vitl16"}


# ---------------------------------------------------------------- run

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    parser.add_argument("--views", nargs="+", default=["full", "crop"], choices=["full", "crop"])
    parser.add_argument("--references", nargs="+", default=["none", "training", "images", "both"],
                        choices=["none", "training", "images", "both"])
    args = parser.parse_args()

    trials = build_trials({"zoom": [1, 2], "reference": ["none"], "thinking": ["off"], "rotation": [0]}, 1)
    items = sorted({o for t in trials for o in t["options"]})
    for key in args.models:
        enc = MODELS[key]()
        # Reference embeddings per item (independent of the test image).
        refs = {}
        if enc.has_text and "none" in args.references:
            refs["none"] = dict(zip(items, enc.texts([english(i) for i in items])))
        if "training" in args.references:
            refs["training"] = {i: torch.nn.functional.normalize(
                enc.images([letterbox(t) for t in training_tiles(i)]).mean(0), dim=-1) for i in items}
        if "both" in args.references:            # 4 training examples + the exact model, one prototype
            refs["both"] = {i: torch.nn.functional.normalize(enc.images([letterbox(t) for t in training_tiles(i)] + [letterbox(reference_image(i))]).mean(0), dim=-1)
                            for i in items}
        if "images" in args.references:
            refs["images"] = dict(zip(items, enc.images([letterbox(reference_image(i)) for i in items])))
        scale = 100.0                                  # softmax temperature for the 4-way choice
        for view in args.views:
            todo = trials
            out = RESULTS / f"local_{MODEL_LABEL[key]}-{view}.csv"
            feats = {}
            for k in range(0, len(todo), 16):
                batch = todo[k:k + 16]
                e = enc.images([test_view(t["image_id"], view, t["zoom"]) for t in batch])
                feats.update({(t["image_id"], t["zoom"]): e[j] for j, t in enumerate(batch)})
            rows = []
            for ref, table in refs.items():
                for t in todo:
                    target = torch.stack([table[o] for o in t["options"]])
                    probs = (scale * feats[(t["image_id"], t["zoom"])] @ target.T).softmax(-1).tolist()
                    ci = t["options"].index(t["correct_answer"])
                    chosen = int(np.argmax(probs))
                    rows.append({**t, "timestamp": datetime.now().isoformat(timespec="seconds"), "backend": "local",
                                 "model": f"{MODEL_LABEL[key]}/{view}", "model_version": MODEL_LABEL[key],
                                 "reference": ref, "options": "|".join(t["options"]),
                                 "correct_letter": LETTERS[ci], "chosen_letter": LETTERS[chosen],
                                 "chosen_answer": t["options"][chosen], "is_correct": int(chosen == ci),
                                 "p_correct": round(probs[ci], 4), "probs": "|".join(f"{p:.4f}" for p in probs)})
            with out.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
            acc = {f"{r}@{z}x": np.mean([x["is_correct"] for x in rows if x["reference"] == r and x["zoom"] == z])
                   for r in refs for z in (1, 2)}
            print(f"{MODEL_LABEL[key]:20} {view:5} " + "  ".join(f"{r} {a:.0%}" for r, a in acc.items())
                  + f"  -> {out.relative_to(RESULTS.parent.parent)}")
        del enc
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()

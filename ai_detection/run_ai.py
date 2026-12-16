"""Run the occlusion recognition trials on AI models (4AFC, the same images as the human test).

Every image is asked in all combinations of these conditions:
  zoom       1, 2          centre crop, as the webpage zooms the stimulus
  reference  none          only the item names
             images        one unoccluded render per item, of the SAME model as in the test. DO NOT RUN:
                           people never see this alone (asked only with --reference images)
             training      what humans see on the training screen before each block: per item 4
                           photos of OTHER models (static/images/training/examples/<object>/), sent as
                           4 separate images so each one looks like a normal single-object photo
             both          training photos + one photo of the exact test model per item: what people
                           know once every object of the block has appeared in the test at least
                           once (compare with those trials of people only)
  thinking   off, on       only for models that can think (not CLIP)
  rotation   0-3           cyclic rotation of the A-D order, so the correct answer is in every
                           position once -> position bias cancels out and can be measured
  repeat     0..N-1        repeated samples (temperature 1) to measure answer consistency

Images are grayscale, as in the human test. Results are appended to
ai_detection/results/<backend>_<model>.csv after every answer, so a run can be stopped
(or hit a rate limit) and started again: trials already in the CSV are skipped.

Usage (from the repo root, with the RPZ venv python):
    python ai_detection/run_ai.py clip
    python ai_detection/run_ai.py claude --model sonnet --limit 10
    python ai_detection/run_ai.py gemini --model gemini-2.5-flash --repeats 3
    python ai_detection/run_ai.py claude --dry-run          # only print the plan and one prompt
"""

import argparse
import base64
import csv
import fnmatch
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "webpage"))
from generate_sequence import OBJECT_NAMES, load_categories, load_images  # noqa: E402
from translations import ITEM_NAMES  # noqa: E402

IMAGES = ROOT / "webpage" / "static" / "images"
TRAINING = IMAGES / "training"
RESULTS = Path(__file__).resolve().parent / "results"
KEYS = Path(__file__).resolve().parent / "api_keys"

LETTERS = "ABCD"
TEST_WIDTH = 1280       # test image width sent to the model (source renders are 1920x1080)
REFERENCE_WIDTH = 640   # width of each reference (training) image
TRAINING_WIDTH = 512    # width of each training example image
TRAINING_EXAMPLES_MAX = 4  # as on the webpage (app.py)
ORDER_SEED = 0          # trials are asked in a fixed shuffled order, so a partial run covers all conditions

SYSTEM_PROMPT = "You are a participant in a visual object recognition experiment."
QUESTION = ("In the test image, one of the objects listed below is partially hidden behind a book. "
            "Which object is it?\n{options}\n"
            "Answer with a single letter (A, B, C or D).")

FIELDS = ["timestamp", "backend", "model", "model_version", "image_id", "object", "correct_answer",
          "occlusion_percentage", "key_parts_shown", "zoom", "reference", "thinking", "rotation", "repeat",
          "options", "correct_letter", "chosen_letter", "chosen_answer", "is_correct", "p_correct", "probs",
          "input_tokens", "output_tokens", "thinking_tokens", "latency_ms", "response"]
KEY_FIELDS = ["image_id", "zoom", "reference", "thinking", "rotation", "repeat"]


# ---------------------------------------------------------------- stimuli

def english(item: str) -> str:
    return ITEM_NAMES["en"].get(item, item)


def test_image(image_id: str, zoom: int) -> Image.Image:
    """Grayscale stimulus; zoom crops the centre like the webpage's CSS scale() + overflow: hidden."""
    im = ImageOps.grayscale(Image.open(IMAGES / f"{image_id}.webp"))
    if zoom != 1:
        w, h = im.size
        cw, ch = w / zoom, h / zoom
        im = im.crop((round((w - cw) / 2), round((h - ch) / 2), round((w + cw) / 2), round((h + ch) / 2)))
    return resize(im, TEST_WIDTH)


def reference_image(item: str) -> Image.Image:
    obj = next(o for o, name in OBJECT_NAMES.items() if name == item)
    return resize(ImageOps.grayscale(Image.open(TRAINING / f"{obj}.webp")), REFERENCE_WIDTH)


def training_tiles(item: str) -> list[Image.Image]:
    obj = next(o for o, name in OBJECT_NAMES.items() if name == item)
    files = sorted((TRAINING / "examples" / obj).glob("*.webp"))[:TRAINING_EXAMPLES_MAX]
    return [ImageOps.grayscale(Image.open(f)) for f in files] or [reference_image(item)]


def resize(im: Image.Image, width: int) -> Image.Image:
    return im.resize((width, round(im.height * width / im.width)), Image.LANCZOS) if im.width > width else im


def build_trials(conditions: dict, repeats: int, patterns: list[str] | None = None) -> list[dict]:
    """patterns: only images whose id or image_path matches one of these globs.
    Without patterns: the series images, i.e. the 182 images of the human web test (app.py IMAGE_SET = "series")."""
    categories = load_categories()
    trials = []
    entries = [e for e in load_images()
               if (e.get("series") or patterns) and not patterns or patterns and any(fnmatch.fnmatch(e["id"], p) or fnmatch.fnmatch(e["image_path"], p)
                                      for p in patterns)]
    for entry in entries:
        correct = OBJECT_NAMES[entry["object"]]
        category = next(c for c in categories if correct in c)  # all 4 items of the category = the 4 options
        for zoom in conditions["zoom"]:
            for reference in conditions["reference"]:
                for thinking in conditions["thinking"]:
                    for rotation in conditions["rotation"]:
                        for repeat in range(repeats):
                            options = category[rotation:] + category[:rotation]
                            trials.append({
                                "image_id": entry["id"], "object": entry["object"], "correct_answer": correct,
                                "occlusion_percentage": entry["occlusion_percentage"],
                                "key_parts_shown": entry["key_parts_shown"],
                                "zoom": zoom, "reference": reference, "thinking": thinking,
                                "rotation": rotation, "repeat": repeat, "options": options,
                            })
    # All first repeats before any second one; within that a fixed random order.
    random.Random(ORDER_SEED).shuffle(trials)
    trials.sort(key=lambda t: t["repeat"])
    return trials


def prompt_parts(trial: dict) -> list[tuple[str, object]]:
    """The prompt as a list of ("text", str) / ("image", PIL.Image) parts."""
    parts = []
    if trial["reference"] == "images":
        parts.append(("text", "These are the four objects that can appear in the test:"))
        for letter, item in zip(LETTERS, trial["options"]):
            parts += [("text", f"{letter}) {english(item)}"), ("image", reference_image(item))]
    if trial["reference"] in ("training", "both"):
        parts.append(("text", "Before the test you see examples of the four objects that can appear in it. "
                              "Each object is shown in four photos, each photo of a different model of that "
                              "kind of object, one object per photo:"))
        for letter, item in zip(LETTERS, trial["options"]):
            tiles = training_tiles(item)
            parts.append(("text", f"{letter}) {english(item)} ({len(tiles)} example photos)"))
            parts += [("image", resize(t, TRAINING_WIDTH)) for t in tiles]
    if trial["reference"] == "both":
        parts.append(("text", "During the test you have already seen each of the four objects. These are the exact "
                              "objects used in the test, one photo each, not hidden:"))
        for letter, item in zip(LETTERS, trial["options"]):
            parts += [("text", f"{letter}) {english(item)}"), ("image", reference_image(item))]
    parts += [("text", "Test image:"), ("image", test_image(trial["image_id"], trial["zoom"]))]
    options = "\n".join(f"{letter}) {english(item)}" for letter, item in zip(LETTERS, trial["options"]))
    parts.append(("text", QUESTION.format(options=options)))
    return parts


def parse_letter(text: str) -> str:
    text = (text or "").strip()
    if text[:1] in LETTERS and (len(text) == 1 or not text[1].isalnum()):
        return text[0]
    found = re.findall(r"\b([ABCD])\b", text)
    return found[-1] if found else ""


def png_base64(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- backends

class StopRun(Exception):
    """Unrecoverable for now (auth, rate/usage limit): stop, the run can be resumed later."""


class ClaudeCLI:
    """Claude through the Claude Code CLI in headless mode, i.e. on the user's subscription.

    Own system prompt, no tools, no settings/CLAUDE.md/MCP/skills, run in an empty temp folder,
    so the model sees only our prompt.

    Thinking cannot be switched off completely through the CLI: the model thinks adaptively and
    still uses some thinking tokens on image prompts. thinking=off therefore means "as little as
    possible" (thinking disabled in settings, effort low), thinking=on means effort high. The real
    number of thinking tokens is recorded for every trial. The thinking text itself is not
    returned by the CLI (only an empty block), so the _thinking.jsonl log stays empty for Claude.
    """
    can_think = True

    def __init__(self, model: str):
        self.model = model
        self.workdir = tempfile.mkdtemp(prefix="ksy_claude_")

    def ask(self, parts, thinking: str) -> dict:
        content = []
        for kind, value in parts:
            if kind == "text":
                content.append({"type": "text", "text": value})
            else:
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                            "data": png_base64(value)}})
        message = {"type": "user", "message": {"role": "user", "content": content}}
        # Drop variables of a surrounding Claude Code session (e.g. when started from the desktop app),
        # so the CLI runs as a plain standalone call with the user's own login.
        keep = {"CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"}
        env = {k: v for k, v in os.environ.items()
               if k in keep or not (k.startswith("CLAUDE") or k.startswith("ANTHROPIC"))}
        if thinking == "off":
            env["MAX_THINKING_TOKENS"] = "0"
        cmd = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--system-prompt", SYSTEM_PROMPT, "--tools", "", "--setting-sources", "", "--strict-mcp-config",
               "--disable-slash-commands", "--no-session-persistence", "--model", self.model,
               "--settings", json.dumps({"alwaysThinkingEnabled": thinking == "on"}),
               "--effort", "high" if thinking == "on" else "low"]
        proc = subprocess.run(cmd, input=json.dumps(message) + "\n", capture_output=True, text=True,
                              encoding="utf-8", env=env, cwd=self.workdir, timeout=600)
        version, thoughts, result = "", [], None
        for line in proc.stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "system" and event.get("model"):
                version = event["model"]
            elif event.get("type") == "assistant":
                thoughts += [b.get("thinking", "") for b in event["message"]["content"] if b["type"] == "thinking"]
            elif event.get("type") == "result":
                result = event
        if result is None or result.get("is_error"):
            detail = (result or {}).get("result") or proc.stderr[-500:] or "no result"
            raise StopRun(f"Claude CLI failed: {detail}")
        usage = result.get("usage", {})
        return {"text": result.get("result", ""), "model_version": version,
                "input_tokens": usage.get("input_tokens", 0) + usage.get("cache_read_input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0),
                "output_tokens": usage.get("output_tokens"),
                "thinking_tokens": (usage.get("output_tokens_details") or {}).get("thinking_tokens"),
                "thinking_text": "\n".join(thoughts)}


class Gemini:
    """Google Gemini API; key from ai_detection/api_keys/gemini.txt (--key gemini_2 for gemini_2.txt; or GEMINI_API_KEY)."""
    can_think = True

    def __init__(self, model: str):
        from google import genai
        key_file = KEYS / f"{os.environ.get('KSY_GEMINI_KEY', 'gemini')}.txt"
        key = os.environ.get("GEMINI_API_KEY") or (key_file.read_text(encoding="utf-8").strip()
                                                   if key_file.exists() else "")
        if not key:
            raise StopRun(f"No Gemini key: put it in {key_file} (see api_keys/readme.md)")
        self.client = genai.Client(api_key=key)
        self.model = model
        # Gemini 3+ models set thinking by level, and not every model has every level:
        # "off" uses the lowest level the model accepts, "on" uses "high".
        self.levels = {"off": ["minimal", "low"], "on": ["high"]}

    def ask(self, parts, thinking: str) -> dict:
        from google.genai import errors, types
        contents = [value for _, value in parts]  # the SDK accepts str and PIL images directly
        attempt = 0
        while True:
            level = self.levels[thinking][0]
            config = types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT, temperature=1.0,
                thinking_config=types.ThinkingConfig(thinking_level=level, include_thoughts=True))
            try:
                resp = self.client.models.generate_content(model=self.model, contents=contents, config=config)
                break
            except errors.APIError as e:
                if e.code == 400 and "level" in (e.message or "").lower() and len(self.levels[thinking]) > 1:
                    self.levels[thinking].pop(0)       # level not supported by this model: try the next one
                    continue
                if e.code in (429, 500, 503) and attempt < 5:   # rate limit / overloaded: wait and retry
                    attempt += 1
                    time.sleep(20 * attempt)
                    continue
                raise StopRun(f"Gemini API error {e.code}: {e.message}")
        usage = resp.usage_metadata
        text, thoughts = [], []
        for part in (resp.candidates[0].content.parts or []) if resp.candidates else []:
            (thoughts if getattr(part, "thought", False) else text).append(part.text or "")
        return {"text": "".join(text), "model_version": resp.model_version or self.model,
                "input_tokens": usage.prompt_token_count, "output_tokens": usage.candidates_token_count,
                "thinking_tokens": usage.thoughts_token_count or 0, "thinking_text": "\n".join(thoughts)}


class Clip:
    """CLIP zero-shot: probabilities of the 4 options from image-text (or image-reference) similarity.

    Deterministic and order-free, so only rotation 0, repeat 0 and thinking off are run.
    reference=none compares with "a photo of a <name>", reference=images with the 4 training renders.
    """
    can_think = False

    def __init__(self, model: str):
        import open_clip
        import torch
        arch, pretrained = model.split(":")
        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.net, _, self.preprocess = open_clip.create_model_and_transforms(arch, pretrained=pretrained)
        self.net.eval().to(self.device)
        self.tokenizer = open_clip.get_tokenizer(arch)
        self.model = model

    def embed_images(self, images):
        batch = self.torch.stack([self.preprocess(im.convert("RGB")) for im in images]).to(self.device)
        with self.torch.no_grad():
            return self.torch.nn.functional.normalize(self.net.encode_image(batch), dim=-1)

    def score(self, trial: dict) -> list[float]:
        query = self.embed_images([test_image(trial["image_id"], trial["zoom"])])
        if trial["reference"] == "images":
            targets = self.embed_images([reference_image(item) for item in trial["options"]])
        elif trial["reference"] in ("training", "both"):   # mean embedding of the training examples (+ exact model)
            targets = self.torch.stack([self.embed_images(training_tiles(item) + ([reference_image(item)] if trial["reference"] == "both" else [])).mean(0)
                                        for item in trial["options"]])
            targets = self.torch.nn.functional.normalize(targets, dim=-1)
        else:
            tokens = self.tokenizer([f"a photo of a {english(item).lower()}" for item in trial["options"]])
            with self.torch.no_grad():
                targets = self.torch.nn.functional.normalize(self.net.encode_text(tokens.to(self.device)), dim=-1)
        logits = self.net.logit_scale.exp() * query @ targets.T
        return logits.softmax(dim=-1)[0].tolist()


BACKENDS = {"claude": (ClaudeCLI, "sonnet"), "gemini": (Gemini, "gemini-3.5-flash"),
            "clip": (Clip, "ViT-L-14-quickgelu:openai")}


# ---------------------------------------------------------------- run

def shards(base: str) -> list[Path]:
    """All result files of one backend + model: <base>.csv and every <base>__<tag>.csv (one per person / machine)."""
    return [p for p in [RESULTS / f"{base}.csv", *sorted(RESULTS.glob(f"{base}__*.csv"))] if p.exists()]


def read_rows(base: str) -> list[dict]:
    rows = []
    for path in shards(base):
        with path.open(encoding="utf-8", newline="") as f:
            rows += list(csv.DictReader(f))
    return rows


def done_keys(base: str) -> set:
    """Trials already answered in ANY shard, so people never repeat each other's work."""
    return {tuple(row[k] for k in KEY_FIELDS) for row in read_rows(base)}


def run_trial(backend, trial: dict) -> dict:
    correct_letter = LETTERS[trial["options"].index(trial["correct_answer"])]
    start = time.time()
    if isinstance(backend, Clip):
        probs = backend.score(trial)
        chosen = LETTERS[max(range(4), key=probs.__getitem__)]
        answer = {"text": chosen, "model_version": backend.model, "thinking_text": ""}
        extra = {"p_correct": round(probs[LETTERS.index(correct_letter)], 4),
                 "probs": "|".join(f"{p:.4f}" for p in probs)}
    else:
        answer = backend.ask(prompt_parts(trial), trial["thinking"])
        chosen = parse_letter(answer["text"])
        extra = {}
    row = {k: trial[k] for k in KEY_FIELDS + ["object", "correct_answer", "occlusion_percentage", "key_parts_shown"]}
    row.update({
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "model_version": answer.get("model_version", ""),
        "options": "|".join(trial["options"]),
        "correct_letter": correct_letter, "chosen_letter": chosen,
        "chosen_answer": trial["options"][LETTERS.index(chosen)] if chosen else "",
        "is_correct": int(chosen == correct_letter),
        "input_tokens": answer.get("input_tokens", ""), "output_tokens": answer.get("output_tokens", ""),
        "thinking_tokens": answer.get("thinking_tokens", ""),
        "latency_ms": round((time.time() - start) * 1000),
        "response": (answer["text"] or "").replace("\n", "\\n")[:500],
        **extra,
    })
    return row | {"thinking_text": answer.get("thinking_text", "")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("backend", choices=BACKENDS)
    parser.add_argument("--model", help="Model name (default depends on the backend).")
    parser.add_argument("--repeats", type=int, default=1,
                        help="Samples per condition; the 4 rotations already give 4 answers per image (CLIP always 1).")
    parser.add_argument("--zoom", type=int, nargs="+", default=[1, 2])
    parser.add_argument("--reference", nargs="+", default=["none", "training"], choices=["none", "images", "training", "both"])
    parser.add_argument("--thinking", nargs="+", default=["off", "on"], choices=["off", "on"])
    parser.add_argument("--rotations", type=int, nargs="+", default=[0, 1, 2, 3])
    parser.add_argument("--images", nargs="+", metavar="GLOB",
                        help='Only images whose id or image_path matches, e.g. "book_*_s[0-9][0-9]" (all series '
                             'renders) or "book_spoon_*".')
    parser.add_argument("--pair-with", metavar="REFERENCE/THINKING[@ZOOM]",
                        help="Only ask trials whose image + rotation already has an answer in this condition "
                             "(e.g. none/on, or training/on@1 to pair 2x zoom answers with 1x ones), so every new "
                             "answer has a matched pair for a paired comparison. Without @ZOOM the zoom must match too.")
    parser.add_argument("--key", help="Gemini only: use api_keys/<KEY>.txt instead of api_keys/gemini.txt, e.g. "
                                      "--key gemini_2 (each free Google Cloud project has its own daily limit)")
    parser.add_argument("--tag", help="Write to results/<backend>_<model>__<tag>.csv instead of the shared file, e.g. "
                                      "your name. Trials in every file of that model count as done, so several people "
                                      "can run tests at once and commit without git conflicts.")
    parser.add_argument("--limit", type=int, help="Ask at most this many new trials in this run.")
    parser.add_argument("--sleep", type=float, default=0, help="Seconds to wait between calls.")
    parser.add_argument("--until", metavar="HH:MM",
                        help="Stop starting new trials at this local time (the next such time, e.g. 02:00).")
    parser.add_argument("--dry-run", action="store_true", help="Print the plan and the first prompt, ask nothing.")
    args = parser.parse_args()

    cls, default_model = BACKENDS[args.backend]
    model = args.model or default_model
    conditions = {"zoom": args.zoom, "reference": args.reference, "thinking": args.thinking,
                  "rotation": args.rotations}
    repeats = args.repeats
    if not cls.can_think:
        conditions.update(thinking=["off"], rotation=[0])
        repeats = 1

    RESULTS.mkdir(exist_ok=True)
    base = f"{args.backend}_{re.sub(r'[^A-Za-z0-9.-]+', '-', model)}"
    out = RESULTS / (f"{base}__{re.sub(r'[^A-Za-z0-9-]+', '-', args.tag)}.csv" if args.tag else f"{base}.csv")
    trials = build_trials(conditions, repeats, args.images)
    done = done_keys(base)
    todo = [t for t in trials if tuple(str(t[k]) for k in KEY_FIELDS) not in done]
    if args.pair_with:
        cond, _, pzoom = args.pair_with.partition("@")
        ref, think = cond.split("/")
        have = {(r["image_id"], r["rotation"], pzoom or r["zoom"]) for r in read_rows(base)
                if r["reference"] == ref and r["thinking"] == think and (not pzoom or r["zoom"] == pzoom)}
        todo = [t for t in todo if (t["image_id"], str(t["rotation"]), pzoom or str(t["zoom"])) in have]
    if args.limit is not None:
        todo = todo[:args.limit]
    print(f"{args.backend} / {model}: {len(trials)} trials, {len(done)} already in the CSV, "
          f"{len(todo)} to ask now -> {out.relative_to(ROOT)}")

    if args.dry_run:
        if todo:
            print("\nFirst prompt:", json.dumps({k: v for k, v in todo[0].items()}, ensure_ascii=False))
            for kind, value in prompt_parts(todo[0]):
                print(f"  [{kind}]", value if kind == "text" else f"image {value.size[0]}x{value.size[1]}")
        return

    deadline = None
    if args.until:
        hour, minute = map(int, args.until.split(":"))
        deadline = datetime.now().replace(hour=hour, minute=minute, second=0, microsecond=0)
        if deadline <= datetime.now():
            deadline += timedelta(days=1)
        print(f"Stops starting new trials at {deadline:%Y-%m-%d %H:%M}.")
    if args.key:
        os.environ["KSY_GEMINI_KEY"] = args.key
    backend = cls(model)
    thinking_log = out.with_name(out.stem + "_thinking.jsonl")
    new_file = not out.exists()
    with out.open("a", encoding="utf-8", newline="") as f, \
            (thinking_log.open("a", encoding="utf-8") if cls.can_think else open(os.devnull, "w")) as log:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        if new_file:
            writer.writeheader()
        correct = 0
        for i, trial in enumerate(todo, 1):
            if deadline and datetime.now() >= deadline:
                print(f"\nStopped after {i - 1} trials: reached --until {args.until}.\n"
                      "Run the same command again to continue.")
                break
            try:
                row = run_trial(backend, trial)
            except StopRun as e:
                print(f"\nStopped after {i - 1} trials: {e}\nRun the same command again to continue.")
                break
            row.update(backend=args.backend, model=model)
            writer.writerow(row)
            f.flush()
            if row["thinking_text"]:
                log.write(json.dumps({**{k: row[k] for k in KEY_FIELDS}, "thinking": row["thinking_text"]},
                                     ensure_ascii=False) + "\n")
                log.flush()
            correct += row["is_correct"]
            print(f"[{i}/{len(todo)}] {row['image_id']} zoom={row['zoom']} ref={row['reference']} "
                  f"think={row['thinking']} rot={row['rotation']} rep={row['repeat']}: "
                  f"{row['chosen_letter'] or '?'} ({'ok' if row['is_correct'] else 'wrong'}) "
                  f"think_tokens={row['thinking_tokens']}  [{correct}/{i} correct]")
            if args.sleep:
                time.sleep(args.sleep)


if __name__ == "__main__":
    main()

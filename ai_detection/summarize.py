"""Print a quick summary of the AI results in ai_detection/results/*.csv.

Usage:
    python ai_detection/summarize.py                  # all images
    python ai_detection/summarize.py --images "book_hammer_s*" "book_pliers_s*"

Per model: accuracy by condition (reference x thinking x zoom) and by object, position bias
(how often each letter is chosen, chance = 25 %) and mean thinking tokens.
"""

import argparse
import csv
import fnmatch
import json
from collections import Counter, defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
DATABASE = Path(__file__).resolve().parent.parent / "renders" / "occlusion_database.json"
OCCLUSION = {e["id"]: e["occlusion_percentage"]
             for e in json.loads(DATABASE.read_text(encoding="utf-8"))["images"]}


def pct(values) -> str:
    return f"{100 * sum(values) / len(values):5.1f} % ({sum(values)}/{len(values)})" if values else "-"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", nargs="+", metavar="GLOB", help="Only these image ids.")
    args = parser.parse_args()

    for path in sorted(RESULTS.glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f)
                    if not args.images or any(fnmatch.fnmatch(r["image_id"], p) for p in args.images)]
        if not rows:
            continue
        print(f"\n=== {path.stem}  ({len(rows)} answers, {len({r['image_id'] for r in rows})} images)")
        print(f"  overall              {pct([int(r['is_correct']) for r in rows])}")

        by_condition = defaultdict(list)
        for r in rows:
            by_condition[(r["reference"], r["thinking"], r["zoom"])].append(int(r["is_correct"]))
        print("  reference thinking zoom")
        for (reference, thinking, zoom), values in sorted(by_condition.items()):
            print(f"  {reference:9} {thinking:8} {zoom:4} {pct(values)}")

        by_object = defaultdict(list)
        for r in rows:
            by_object[r["object"]].append(int(r["is_correct"]))
        print("  object:", ", ".join(f"{o} {100 * sum(v) / len(v):.0f} %" for o, v in sorted(by_object.items())))

        if len({r["rotation"] for r in rows}) > 1:
            chosen = Counter(r["chosen_letter"] or "?" for r in rows)
            print("  letters chosen:", ", ".join(f"{k} {100 * chosen[k] / len(rows):.0f} %" for k in "ABCD?" if chosen[k]))
            by_position = defaultdict(list)
            for r in rows:
                by_position[r["correct_letter"]].append(int(r["is_correct"]))
            print("  accuracy when correct answer is:",
                  ", ".join(f"{k} {100 * sum(v) / len(v):.0f} %" for k, v in sorted(by_position.items())))

        # Occlusion is looked up in the database, so rows written before it was filled in count too.
        by_occlusion = defaultdict(list)
        for r in rows:
            occlusion = OCCLUSION.get(r["image_id"])
            if occlusion is not None:
                by_occlusion[occlusion].append(r)
        if by_occlusion:
            print("  occlusion %   accuracy           mean thinking tokens")
            for occlusion, group in sorted(by_occlusion.items()):
                tok = [int(r["thinking_tokens"]) for r in group if r["thinking_tokens"] not in ("", None)]
                print(f"  {occlusion:5.1f}       {pct([int(r['is_correct']) for r in group]):18}"
                      f" {sum(tok) / len(tok):.0f}" if tok else "")

        tokens = [int(r["thinking_tokens"]) for r in rows if r["thinking_tokens"] not in ("", None)]
        if tokens:
            by_correct = defaultdict(list)
            for r in rows:
                if r["thinking_tokens"]:
                    by_correct[r["is_correct"]].append(int(r["thinking_tokens"]))
            print(f"  thinking tokens: mean {sum(tokens) / len(tokens):.0f}"
                  + "".join(f", {'correct' if k == '1' else 'wrong'} {sum(v) / len(v):.0f}"
                            for k, v in sorted(by_correct.items(), reverse=True)))


if __name__ == "__main__":
    main()

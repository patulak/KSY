import shutil
from pathlib import Path

RENDERS_DIR = Path(__file__).resolve().parent
DESTINATION = Path(r"C:\Users\patul\Desktop\KSY\docs\images")


def main():
    DESTINATION.mkdir(parents=True, exist_ok=True)

    moved = 0

    for source in sorted(RENDERS_DIR.rglob("*_compressed.webp")):
        target = DESTINATION / f"{source.parent.name}_{source.name.replace('_compressed', '')}"

        if target.exists():
            print(f"Skipping (already exists): {source.name}")
            continue

        shutil.copy(str(source), str(target))
        print(f"Moved: {source.relative_to(RENDERS_DIR)}")
        moved += 1

    print(f"\nDone. Moved {moved} images.")


if __name__ == "__main__":
    main()
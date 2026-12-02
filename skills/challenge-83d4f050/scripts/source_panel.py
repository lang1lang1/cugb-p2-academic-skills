"""Preview a source page or extract a rectangle measured on its preview."""
import argparse
import io
import subprocess
from pathlib import Path

from PIL import Image


def source_panel(source, page=1, xyxy=None):
    if not source.is_file():
        raise FileNotFoundError(f"missing source: {source}")
    if page < 1:
        raise ValueError("page numbers start at 1")
    scale = 1
    if source.suffix.lower() == ".pdf":
        scale = 1 if xyxy is None else 2
        result = subprocess.run(["pdftoppm", "-f", str(page), "-l", str(page), "-singlefile",
                                 "-r", str(144 * scale), "-png", str(source)], capture_output=True)
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace").strip() or f"cannot render page {page}")
        image = Image.open(io.BytesIO(result.stdout))
    else:
        image = Image.open(source)
        if page != 1:
            raise ValueError("supply a single source image, or a PDF page")
    with image:
        if xyxy is None:
            return image.copy()
        left, top, right, bottom = xyxy
        width, height = image.size
        if not (0 <= left < right <= (width + scale - 1) // scale and
                0 <= top < bottom <= (height + scale - 1) // scale):
            raise ValueError(f"crop {xyxy} outside source preview")
        return image.crop((left * scale, top * scale, min(right * scale, width), min(bottom * scale, height)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--crop", nargs=4, type=int, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source_panel(args.source, args.page, args.crop).save(args.out)

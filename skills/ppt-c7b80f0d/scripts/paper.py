"""Read a paper by physical PDF page and render verifiable crops of its figures."""
import argparse
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image


def pages(path):
    tool = shutil.which("pdftotext")
    if tool:
        data = subprocess.run([tool, "-enc", "UTF-8", str(path), "-"],
                              check=True, stdout=subprocess.PIPE).stdout.decode("utf-8")
        return data.replace("\r\n", "\n").rstrip("\f").split("\f")
    try:
        from pypdf import PdfReader
    except ImportError:
        import fitz
        with fitz.open(path) as doc:
            return [page.get_text() for page in doc]
    return [page.extract_text() or "" for page in PdfReader(str(path)).pages]


def image_of_page(path, page, dpi):
    if page < 1:
        raise ValueError("PDF pages start at 1")
    tool = shutil.which("pdftoppm")
    if tool:
        with tempfile.TemporaryDirectory() as folder:
            prefix = Path(folder) / "page"
            subprocess.run([tool, "-f", str(page), "-l", str(page), "-r", str(dpi),
                            "-singlefile", "-png", str(path), str(prefix)], check=True)
            with Image.open(prefix.with_suffix(".png")) as img:
                return img.convert("RGB")
    try:
        import pypdfium2 as pdfium
    except ImportError:
        import fitz
        with fitz.open(path) as doc:
            pix = doc[page - 1].get_pixmap(dpi=dpi, alpha=False, colorspace=fitz.csRGB)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    with pdfium.PdfDocument(str(path)) as doc, doc[page - 1] as pdf_page:
        return pdf_page.render(scale=dpi / 72).to_pil().convert("RGB")


def panel(path, page, crop, dpi=200):
    im = image_of_page(path, page, dpi)
    l, t, r, b = crop
    if not 0 <= l < r <= 1 or not 0 <= t < b <= 1:
        raise ValueError("crop must be [left, top, right, bottom] as fractions of the displayed PDF page")
    bounds = tuple(round(v * size) for v, size in zip(crop, [im.width, im.height] * 2))
    piece = im.crop(bounds)
    buf = io.BytesIO()
    piece.save(buf, format="PNG")
    buf.seek(0)
    return buf, {"material": Path(path).name, "pdf_page": page, "crop_ltrb_fraction": crop,
                 "source_page_pixels": list(im.size), "cropped_pixels": list(piece.size), "dpi": dpi}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["read", "page"])
    cli.add_argument("pdf", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--page", type=int)
    cli.add_argument("--dpi", type=int, default=130)
    a = cli.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.mode == "page":
        if a.page is None:
            cli.error("page mode needs --page")
        image_of_page(a.pdf, a.page, a.dpi).save(a.out)
    else:
        data = pages(a.pdf)
        a.out.write_text("\n".join(f"\n[[PDF page {i}]]\n{p.strip()}\n"
                                      for i, p in enumerate(data, 1)), encoding="utf-8")
        print(f"{len(data)} PDF pages, empty text pages: {[i for i, p in enumerate(data, 1) if not p.strip()]}")


if __name__ == "__main__":
    main()

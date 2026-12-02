#!/usr/bin/env python3
"""Render the completed PPTX with PowerPoint or LibreOffice, then rasterize its PDF."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def render(deck, out, poppler=None, dpi=130):
    deck = Path(deck).resolve(strict=True)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    tool = poppler or shutil.which("pdftoppm")
    with tempfile.TemporaryDirectory(prefix="deck-render-") as directory:
        temp = Path(directory)
        pdf = temp / (deck.stem + ".pdf")
        if os.name == "nt":
            script = """
$ErrorActionPreference = 'Stop'
$app = New-Object -ComObject PowerPoint.Application
$copy = $app.Presentations.Open($env:LECTURE_RENDER_DECK,-1,0,0)
try { $copy.SaveCopyAs($env:LECTURE_RENDER_PDF,32); Write-Output ("PowerPoint " + $app.Version) } finally { $copy.Close() }
"""
            env = dict(os.environ, LECTURE_RENDER_DECK=str(deck), LECTURE_RENDER_PDF=str(pdf))
            proc = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                  check=True, env=env, stdout=subprocess.PIPE, text=True)
            renderer = proc.stdout.strip()
        else:
            soffice = shutil.which("soffice") or shutil.which("libreoffice")
            if not soffice:
                raise RuntimeError("no LibreOffice renderer available; use the case renderer if supplied")
            renderer = subprocess.check_output([soffice, "--version"], text=True).strip()
            subprocess.run([soffice, "-env:UserInstallation=" + (temp / "profile").as_uri(),
                            "--headless", "--convert-to", "pdf", "--outdir", str(temp), str(deck)], check=True)
        if not pdf.is_file() or not pdf.stat().st_size:
            raise RuntimeError("the presentation application produced no PDF")
        if tool:
            subprocess.run([str(tool), "-r", str(dpi), "-png", str(pdf), str(temp / "page")], check=True)
        else:
            try:
                import pypdfium2
            except ImportError as error:
                raise RuntimeError("PNG export needs Poppler pdftoppm or pypdfium2 and Pillow") from error
            with pypdfium2.PdfDocument(str(pdf)) as document:
                for number in range(len(document)):
                    with document[number] as page:
                        page.render(scale=dpi / 72).to_pil().save(temp / f"page-{number + 1}.png")
        color_pages = sorted(temp.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
        if not color_pages:
            raise RuntimeError("the exported PDF produced no slide images")
        shutil.copyfile(pdf, out / pdf.name)
        for number, page in enumerate(color_pages, 1):
            shutil.copyfile(page, out / f"slide-{number:02}.png")
        record = {"source": deck.name, "office_renderer": renderer, "pdf": pdf.name,
                  "rasterizer": Path(tool).name if tool else "pypdfium2", "dpi": dpi, "rendered_pages": len(color_pages)}
        (out / "render-record.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(color_pages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pdftoppm", type=Path)
    parser.add_argument("--dpi", type=int, default=130)
    args = parser.parse_args()
    print(f"Rendered {render(args.deck, args.out, args.pdftoppm, args.dpi)} native PPTX slides")


if __name__ == "__main__":
    main()

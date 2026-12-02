"""Export the actual editable SVG to vector PDF and a print-resolution PNG."""
import argparse
import html
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def browser_export(source, out, dpi):
    candidates = [shutil.which(name) for name in ('chromium', 'chromium-browser', 'google-chrome', 'chrome', 'msedge')]
    for var in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        if var in os.environ:
            candidates.extend(Path(os.environ[var]) / name for name in
                              ('Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'))
    browser = next((str(path) for path in candidates if path and Path(path).is_file()), None)
    poppler = shutil.which('pdftoppm')
    if not browser or not poppler:
        raise RuntimeError('Install Inkscape, rsvg-convert, CairoSVG or Chromium with pdftoppm to export the SVG.')
    root = ET.parse(source).getroot()
    view = root.get('viewBox', '').replace(',', ' ').split()
    lengths = []
    for index, name in enumerate(('width', 'height')):
        value = root.get(name, '')
        match = re.fullmatch(r'\s*([\d.]+)\s*(px|mm|cm|pt|pc|in)?\s*', value)
        if match:
            lengths.append(match[1] + (match[2] or 'px'))
        elif len(view) == 4:
            lengths.append(str(float(view[index + 2])) + 'px')
        else:
            raise ValueError(f'SVG needs an explicit physical {name} or viewBox for print export')
    width, height = lengths
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        page = temp / 'figure.html'
        css = f'@page{{size:{width} {height};margin:0}}html,body,img{{margin:0;width:{width};height:{height};display:block}}'
        page.write_text('<meta charset="utf-8"><style>' + css + '</style><img src="' +
                        html.escape(source.as_uri(), quote=True) + '">', encoding='utf-8')
        args = [browser, '--headless', '--disable-gpu', '--no-pdf-header-footer', '--no-first-run',
                '--allow-file-access-from-files', '--user-data-dir=' + str(temp / 'profile')]
        if hasattr(os, 'geteuid') and os.geteuid() == 0:
            args.append('--no-sandbox')
        pdf = temp / 'page.pdf'
        subprocess.run([*args, '--print-to-pdf=' + str(pdf), page.as_uri()], capture_output=True, check=True)
        subprocess.run([poppler, '-singlefile', '-png', '-r', str(dpi), str(pdf), str(temp / 'page')], check=True)
        shutil.copyfile(pdf, out / 'figure.pdf')
        shutil.copyfile(temp / 'page.png', out / 'figure.png')


def render(source, out, dpi):
    source, out = Path(source).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    inkscape, rsvg = shutil.which('inkscape'), shutil.which('rsvg-convert')
    if inkscape:
        for suffix in ('pdf', 'png'):
            subprocess.run([inkscape, str(source), '--export-area-page', f'--export-dpi={dpi}',
                            '--export-filename=' + str(out / ('figure.' + suffix))], check=True)
    elif rsvg:
        for suffix in ('pdf', 'png'):
            density = ['-z', str(dpi / 96)] if suffix == 'png' else []
            subprocess.run([rsvg, '-f', suffix, *density, '-o', str(out / ('figure.' + suffix)), str(source)], check=True)
    else:
        try:
            import cairosvg
        except (ImportError, OSError):
            browser_export(source, out, dpi)
            return
        cairosvg.svg2pdf(url=str(source), write_to=str(out / 'figure.pdf'))
        cairosvg.svg2png(url=str(source), write_to=str(out / 'figure.png'), scale=dpi / 96)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('svg', type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--dpi', type=int, default=300)
    a = p.parse_args()
    render(a.svg, a.out, a.dpi)

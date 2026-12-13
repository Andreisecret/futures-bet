"""Build paper/raport.pdf from the LaTeX source. See --help for the two engines."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PRINT_CSS = """
@page {
    size: A4; margin: 20mm 20mm 19mm;
    @top-left {content: "BVB     /     BET26DEC"; font: bold 8pt Arial; color: #00796e; letter-spacing: 1.1pt;}
    @top-right {content: "MICROSTRUCTURĂ     •     DECEMBRIE 2026"; font: 7.6pt Arial; color: #526c7e;}
    @bottom-left {content: "PRIMELE 10 ȘEDINȚE     /     26 NOV.  –  11 DEC. 2026"; font: 7.2pt Arial; color: #526c7e;}
    @bottom-right {content: counter(page) "    /    " counter(pages); font: bold 8pt Arial; color: #00796e;}
}
* {box-sizing:border-box;}
body {margin:0; color:#152e40; font:11.6pt/1.36 Cambria, Georgia, serif;}
p {margin:6pt 0;}
h1,h2,h3 {font-family:Arial,sans-serif; text-align:left; break-after:avoid; line-height:1.13;}
h1 {text-wrap:balance; color:#14334a; font-size:20pt; margin:0 0 11pt; letter-spacing:-.4pt; border-top: 1.1pt solid #00796e; padding-top:11pt;}
h2 {font-size:13pt; margin:13pt 0 5pt; color:#00796e;}
strong {font-weight:bold; color:#14334a;}
em {font-style:italic;}
figure {margin:8pt 0 5pt; text-align:center; break-inside:avoid;}
img {display:block; width:100%;margin:0 auto;}
table {width:100%;border-collapse:collapse; margin:9pt 0; font:10pt/1.2 Arial,sans-serif; font-variant-numeric:tabular-nums;}
th,td {padding:4.3pt 5pt; border-bottom:.6pt solid #dfe7eb;}
th {background:#e3f2f0;color:#00665d;}
thead {border-top:1pt solid #008579;}
tr, math {break-inside:avoid;}
a {color:#006d65; text-decoration:underline; text-underline-offset:2pt;}
math[display="block"] {margin:6pt 0;}
.page-break {display:block; break-after:page;}
code {font:9.6pt Consolas, monospace;}
"""


def convert_figures(node, source_dir, temp, pdftoppm):
    """Translate Pandoc's TeX-specific image widths and explicit page breaks."""
    if isinstance(node, list):
        for item in node:
            convert_figures(item, source_dir, temp, pdftoppm)
        return
    if not isinstance(node, dict):
        return
    kind, content = node.get("t"), node.get("c")
    if kind in {"RawBlock", "RawInline"} and content[0] == "latex":
        if content[1].strip() in {r"\clearpage", r"\newpage", r"\pagebreak"}:
            node["c"] = ["html", '<span class="page-break"></span>']
    if kind == "Image":
        attr, _, target = content
        image = (source_dir / target[0]).resolve(strict=True)
        if image.suffix.lower() == ".pdf":
            dest = temp / (image.stem + ".png")
            if not dest.exists():
                if not pdftoppm:
                    raise SystemExit("Install Poppler or pass --pdftoppm to render included PDF figures.")
                subprocess.run([pdftoppm, "-f", "1", "-l", "1", "-singlefile", "-scale-to",
                                "2100", "-png", str(image), str(dest.with_suffix(""))], check=True)
            image = dest
        target[0] = image.as_uri()
        for pair in attr[2]:
            if pair[0] == "width":
                width = re.fullmatch(r"([\d.]*?)\\(?:linewidth|textwidth|columnwidth)", pair[1])
                if width:
                    pair[1] = f"{100 * float(width[1] or 1):g}%"
    for subnode in node.values():
        convert_figures(subnode, source_dir, temp, pdftoppm)


def print_html(html_file):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # Conda places Qt's DLLs, plugins and helper outside the PyQt6 package.
    qt_root = Path(sys.prefix) / "Library"
    if os.name == "nt" and (qt_root / "bin" / "Qt6Core.dll").exists():
        os.environ["PATH"] = str(qt_root / "bin") + os.pathsep + os.environ["PATH"]
        qt_lib = qt_root / "lib" / "qt6"
        os.environ.setdefault("QT_PLUGIN_PATH", str(qt_lib / "plugins"))
        os.environ.setdefault("QTWEBENGINEPROCESS_PATH", str(qt_lib / "QtWebEngineProcess.exe"))

    from PyQt6.QtCore import QMarginsF, QTimer, QUrl
    from PyQt6.QtGui import QPageLayout, QPageSize
    from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    from PyQt6.QtWidgets import QApplication

    app = QApplication(["BET futures"])
    profile = QWebEngineProfile()
    page = QWebEnginePage(profile)
    layout = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                         QMarginsF(20, 20, 20, 19), QPageLayout.Unit.Millimeter)
    result = []

    def done(data):
        result.append(bytes(data))
        app.quit()

    def loaded(ok):
        if ok:
            page.printToPdf(done, layout)
        else:
            app.quit()

    page.loadFinished.connect(loaded)
    page.load(QUrl.fromLocalFile(str(html_file)))
    QTimer.singleShot(60_000, app.quit)
    app.exec()
    if not result or not result[0].startswith(b"%PDF"):
        raise SystemExit("Qt WebEngine could not print the report.")
    return result[0]


def render_pandoc(source, temp, pandoc, pdftoppm):
    if not pandoc:
        raise SystemExit("Install Pandoc or supply its executable with --pandoc.")
    ast = subprocess.check_output([pandoc, "-f", "latex+raw_tex", "-t", "json", source.name],
                                  cwd=source.parent)
    doc = json.loads(ast)
    convert_figures(doc, source.parent, temp, pdftoppm)
    css = temp / "print.css"
    css.write_text(PRINT_CSS, encoding="utf-8")
    html = temp / "report.html"
    subprocess.run([pandoc, "-f", "json", "-t", "html5", "--standalone", "--mathml",
                    "--metadata", "lang=ro", "--css", css.name, "-o", str(html)],
                   input=json.dumps(doc).encode(), cwd=temp, check=True)
    return print_html(html)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "paper" / "raport.tex")
    parser.add_argument("--engine", choices=["auto", "xelatex", "pandoc"], default="auto",
                        help="Prefer XeLaTeX when available, otherwise use Pandoc and Qt WebEngine.")
    parser.add_argument("--pandoc", default=shutil.which("pandoc"))
    parser.add_argument("--pdftoppm", default=shutil.which("pdftoppm"))
    parser.add_argument("--qt-single-process", action="store_true",
                        help="Use Qt's single-process software renderer for the local print job.")
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    with tempfile.TemporaryDirectory() as work:
        temp = Path(work)
        xelatex = shutil.which("xelatex")
        if args.engine == "xelatex" or (args.engine == "auto" and xelatex):
            if not xelatex:
                parser.error("xelatex is missing from PATH")
            cmd = [xelatex, "-halt-on-error", "-interaction=nonstopmode",
                   f"-output-directory={temp}", source.name]
            for _ in range(2):
                subprocess.run(cmd, check=True, cwd=source.parent)
            pdf = (temp / source.with_suffix(".pdf").name).read_bytes()
        else:
            if args.qt_single_process:
                options = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
                os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (options + " --single-process --disable-gpu").strip()
                os.environ.setdefault("QT_QUICK_BACKEND", "software")
            pdf = render_pandoc(source, temp, args.pandoc, args.pdftoppm)
        output = source.with_suffix(".pdf")
        output.write_bytes(pdf)
        print(output)


if __name__ == "__main__":
    main()

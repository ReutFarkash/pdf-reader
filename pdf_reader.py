#!/usr/bin/env python3
"""
pdf-reader: Extract text and render page images from any PDF.

Handles both structured PDFs (native text extraction) and image-based/scanned
PDFs (OCR via tesseract). Outputs a clean markdown text file and per-page PNG
images that can be read by Claude Code or any other tool.

Usage:
    python pdf_reader.py <pdf_path> [options]

See --help for full options.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

import fitz  # pymupdf
import pytesseract
from PIL import Image


# Pages with fewer characters than this are treated as image-based and OCR'd.
MIN_CHARS_PER_PAGE = 50


def parse_page_range(spec: str, total: int) -> list[int]:
    """Parse a page range string like '1,3-5,7' into 0-based page indices."""
    indices = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            indices.extend(range(int(a) - 1, int(b)))
        else:
            indices.append(int(part) - 1)
    return [i for i in indices if 0 <= i < total]


def render_page_image(page: fitz.Page, dpi: int) -> Image.Image:
    """Render a PDF page to a PIL Image at the given DPI."""
    matrix = fitz.Matrix(dpi / 72, dpi / 72)
    pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB)
    return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)


def extract_page_text(page: fitz.Page, img: Image.Image) -> tuple[str, str]:
    """
    Extract text from a page, falling back to OCR if native text is sparse.

    Returns (text, source) where source is 'native', 'ocr', or 'empty'.
    """
    text = page.get_text("text").strip()
    if len(text) >= MIN_CHARS_PER_PAGE:
        return text, "native"
    try:
        ocr_text = pytesseract.image_to_string(img).strip()
    except Exception:
        return "", "empty"
    source = "ocr" if ocr_text else "empty"
    return ocr_text, source


def process_pdf(
    pdf_path: Path,
    out_dir: Path,
    dpi: int = 150,
    page_indices: Optional[list[int]] = None,
) -> dict:
    """
    Process a PDF file: extract text and render page images.

    Args:
        pdf_path:     Path to the input PDF.
        out_dir:      Directory to write output files to (created if needed).
        dpi:          Resolution for page image rendering.
        page_indices: 0-based list of pages to process. None means all pages.

    Returns:
        A dict describing the output: paths to the text file, images, and
        per-page extraction stats.
    """
    doc = fitz.open(str(pdf_path))
    total_pages = len(doc)

    if page_indices is None:
        page_indices = list(range(total_pages))

    stem = pdf_path.stem
    out_dir.mkdir(parents=True, exist_ok=True)

    text_file = out_dir / f"{stem}_text.md"
    image_files: list[Path] = []
    page_summaries: list[dict] = []

    with open(text_file, "w", encoding="utf-8") as tf:
        tf.write(f"# {pdf_path.name}\n\n")
        tf.write(f"**Pages rendered:** {len(page_indices)} of {total_pages}\n\n")
        tf.write("---\n\n")

        for idx in page_indices:
            page = doc[idx]
            page_num = idx + 1
            img = render_page_image(page, dpi)

            img_file = out_dir / f"{stem}_p{page_num:03d}.png"
            img.save(str(img_file), "PNG", optimize=True)
            image_files.append(img_file)

            text, source = extract_page_text(page, img)

            tf.write(f"## Page {page_num}\n\n")
            if source == "empty":
                tf.write("_(no text extracted — page may be blank or unreadable)_\n\n")
            else:
                tf.write(f"_{source} extraction_\n\n")
                tf.write(text)
                tf.write("\n\n")
            tf.write("---\n\n")

            page_summaries.append(
                {
                    "page": page_num,
                    "source": source,
                    "chars": len(text),
                    "image": str(img_file),
                }
            )

    doc.close()

    result = {
        "pdf": str(pdf_path),
        "total_pages": total_pages,
        "pages_processed": len(page_indices),
        "text_file": str(text_file),
        "image_files": [str(f) for f in image_files],
        "pages": page_summaries,
    }

    summary_file = out_dir / f"{stem}_summary.json"
    with open(summary_file, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    return result


def print_summary(result: dict) -> None:
    sources: dict[str, int] = {}
    for p in result["pages"]:
        sources[p["source"]] = sources.get(p["source"], 0) + 1
    src_summary = ", ".join(f"{v} {k}" for k, v in sources.items())

    print("\n=== PDF Reader Output ===")
    print(f"PDF:     {result['pdf']}")
    print(f"Pages:   {result['pages_processed']} of {result['total_pages']} processed  ({src_summary})")
    print(f"\nText file (read this first):")
    print(f"  {result['text_file']}")
    print(f"\nPage images (view for layout):")
    for img in result["image_files"]:
        print(f"  {img}")
    print("========================\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract text and render page images from a PDF.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python pdf_reader.py document.pdf
  python pdf_reader.py document.pdf --pages 1-5
  python pdf_reader.py document.pdf --out-dir /tmp/output --dpi 200
        """,
    )
    parser.add_argument("pdf", help="Path to the PDF file")
    parser.add_argument(
        "--out-dir",
        help="Output directory (default: .pdf_reader_<name>/ next to the PDF)",
    )
    parser.add_argument(
        "--dpi",
        type=int,
        default=150,
        help="Render resolution in DPI (default: 150; use 200-300 for dense layouts)",
    )
    parser.add_argument(
        "--pages",
        help="Page range to process, e.g. '1-3,5' (default: all pages)",
    )
    args = parser.parse_args()

    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.exists():
        print(f"ERROR: File not found: {pdf_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = (
        Path(args.out_dir).expanduser().resolve()
        if args.out_dir
        else pdf_path.parent / f".pdf_reader_{pdf_path.stem}"
    )

    page_indices = None
    if args.pages:
        doc = fitz.open(str(pdf_path))
        total = len(doc)
        doc.close()
        page_indices = parse_page_range(args.pages, total)

    result = process_pdf(pdf_path, out_dir, args.dpi, page_indices)
    print_summary(result)


if __name__ == "__main__":
    main()

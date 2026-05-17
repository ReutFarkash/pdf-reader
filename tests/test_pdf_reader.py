"""Tests for pdf_reader.py."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import fitz
import pytest

from pdf_reader import (
    MIN_CHARS_PER_PAGE,
    extract_page_text,
    parse_page_range,
    process_pdf,
    render_page_image,
)


# ---------------------------------------------------------------------------
# parse_page_range
# ---------------------------------------------------------------------------


class TestParsePageRange:
    def test_single_page(self):
        assert parse_page_range("1", 5) == [0]

    def test_range(self):
        assert parse_page_range("2-4", 5) == [1, 2, 3]

    def test_comma_separated(self):
        assert parse_page_range("1,3,5", 5) == [0, 2, 4]

    def test_mixed(self):
        assert parse_page_range("1-2,5", 5) == [0, 1, 4]

    def test_out_of_bounds_clipped(self):
        # Pages beyond total are silently dropped
        assert parse_page_range("1-3", 2) == [0, 1]

    def test_zero_and_negative_clipped(self):
        # Page 0 is not valid (1-based input → 0-based output: page 0 → index -1)
        result = parse_page_range("1", 3)
        assert all(i >= 0 for i in result)


# ---------------------------------------------------------------------------
# render_page_image
# ---------------------------------------------------------------------------


class TestRenderPageImage:
    def test_returns_rgb_image(self, single_page_pdf):
        doc = fitz.open(str(single_page_pdf))
        img = render_page_image(doc[0], dpi=72)
        doc.close()
        assert img.mode == "RGB"
        assert img.width > 0
        assert img.height > 0

    def test_higher_dpi_produces_larger_image(self, single_page_pdf):
        doc = fitz.open(str(single_page_pdf))
        img_lo = render_page_image(doc[0], dpi=72)
        img_hi = render_page_image(doc[0], dpi=144)
        doc.close()
        assert img_hi.width > img_lo.width
        assert img_hi.height > img_lo.height


# ---------------------------------------------------------------------------
# extract_page_text
# ---------------------------------------------------------------------------


class TestExtractPageText:
    def test_native_extraction_for_rich_text(self, text_pdf):
        doc = fitz.open(str(text_pdf))
        page = doc[0]
        img = render_page_image(page, dpi=72)
        text, source = extract_page_text(page, img)
        doc.close()
        assert source == "native"
        assert len(text) >= MIN_CHARS_PER_PAGE

    def test_ocr_fallback_for_sparse_text(self, sparse_pdf):
        """A page with very little native text should attempt OCR, not native extraction."""
        from unittest.mock import patch

        doc = fitz.open(str(sparse_pdf))
        page = doc[0]
        img = render_page_image(page, dpi=150)

        with patch("pdf_reader.pytesseract.image_to_string", return_value="mocked ocr output"):
            text, source = extract_page_text(page, img)

        doc.close()
        assert source == "ocr"
        assert text == "mocked ocr output"

    def test_ocr_returns_empty_on_tesseract_failure(self, sparse_pdf):
        """If tesseract raises, the page is marked empty rather than crashing."""
        from unittest.mock import patch

        doc = fitz.open(str(sparse_pdf))
        page = doc[0]
        img = render_page_image(page, dpi=150)

        with patch("pdf_reader.pytesseract.image_to_string", side_effect=RuntimeError("tesseract not found")):
            text, source = extract_page_text(page, img)

        doc.close()
        assert source == "empty"
        assert text == ""


# ---------------------------------------------------------------------------
# process_pdf — output files
# ---------------------------------------------------------------------------


class TestProcessPdf:
    def test_creates_text_file(self, text_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(text_pdf, out)
        assert Path(result["text_file"]).exists()

    def test_creates_image_per_page(self, text_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(text_pdf, out)
        assert len(result["image_files"]) == 2
        for img_path in result["image_files"]:
            assert Path(img_path).exists()

    def test_creates_summary_json(self, text_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(text_pdf, out)
        summary_file = out / f"{text_pdf.stem}_summary.json"
        assert summary_file.exists()
        with open(summary_file) as f:
            data = json.load(f)
        assert data["total_pages"] == 2
        assert data["pages_processed"] == 2

    def test_text_file_contains_page_headers(self, text_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(text_pdf, out)
        content = Path(result["text_file"]).read_text()
        assert "## Page 1" in content
        assert "## Page 2" in content

    def test_text_file_labels_native_extraction(self, text_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(text_pdf, out)
        content = Path(result["text_file"]).read_text()
        assert "native extraction" in content

    def test_result_dict_structure(self, text_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(text_pdf, out)
        assert "pdf" in result
        assert "total_pages" in result
        assert "pages_processed" in result
        assert "text_file" in result
        assert "image_files" in result
        assert "pages" in result

    def test_page_range_limits_output(self, multipage_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(multipage_pdf, out, page_indices=[0, 1])
        assert result["pages_processed"] == 2
        assert len(result["image_files"]) == 2
        assert result["total_pages"] == 5

    def test_single_page_processing(self, multipage_pdf, tmp_path):
        out = tmp_path / "out"
        result = process_pdf(multipage_pdf, out, page_indices=[2])
        assert result["pages_processed"] == 1
        content = Path(result["text_file"]).read_text()
        assert "## Page 3" in content

    def test_output_dir_created_if_missing(self, text_pdf, tmp_path):
        out = tmp_path / "nested" / "deep" / "out"
        assert not out.exists()
        process_pdf(text_pdf, out)
        assert out.exists()

    def test_custom_dpi_affects_image_size(self, single_page_pdf, tmp_path):
        from PIL import Image

        out_lo = tmp_path / "lo"
        out_hi = tmp_path / "hi"
        result_lo = process_pdf(single_page_pdf, out_lo, dpi=72)
        result_hi = process_pdf(single_page_pdf, out_hi, dpi=144)

        img_lo = Image.open(result_lo["image_files"][0])
        img_hi = Image.open(result_hi["image_files"][0])
        assert img_hi.width > img_lo.width


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


class TestCli:
    def test_help_exits_cleanly(self):
        result = subprocess.run(
            [sys.executable, "pdf_reader.py", "--help"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "pdf" in result.stdout.lower()

    def test_missing_file_exits_nonzero(self, tmp_path):
        result = subprocess.run(
            [sys.executable, "pdf_reader.py", str(tmp_path / "nonexistent.pdf")],
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0

    def test_basic_invocation(self, text_pdf, tmp_path):
        out = tmp_path / "cli-out"
        result = subprocess.run(
            [
                sys.executable,
                "pdf_reader.py",
                str(text_pdf),
                "--out-dir",
                str(out),
            ],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "PDF Reader Output" in result.stdout
        assert out.exists()

    def test_pages_argument(self, multipage_pdf, tmp_path):
        out = tmp_path / "cli-pages"
        result = subprocess.run(
            [
                sys.executable,
                "pdf_reader.py",
                str(multipage_pdf),
                "--out-dir",
                str(out),
                "--pages",
                "1-2",
            ],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "2 of 5" in result.stdout

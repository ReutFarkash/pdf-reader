"""Pytest fixtures: generates test PDFs programmatically using pymupdf."""

from __future__ import annotations

import pytest
import fitz
from pathlib import Path


def _make_pdf(path: Path, pages: list[str]) -> Path:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    doc.save(str(path))
    doc.close()
    return path


@pytest.fixture
def text_pdf(tmp_path: Path) -> Path:
    """Two-page PDF with enough text for native extraction."""
    content = "Sample text content for testing. " * 10  # well above MIN_CHARS_PER_PAGE
    return _make_pdf(
        tmp_path / "text.pdf",
        [f"Page 1\n{content}", f"Page 2\n{content}"],
    )


@pytest.fixture
def single_page_pdf(tmp_path: Path) -> Path:
    """Single-page PDF with native text."""
    return _make_pdf(
        tmp_path / "single.pdf",
        ["Hello, world!\n" + "Content. " * 10],
    )


@pytest.fixture
def sparse_pdf(tmp_path: Path) -> Path:
    """PDF with almost no text — triggers OCR fallback path."""
    return _make_pdf(tmp_path / "sparse.pdf", ["Hi"])


@pytest.fixture
def multipage_pdf(tmp_path: Path) -> Path:
    """Five-page PDF for page-range tests."""
    pages = [f"Page {i}\n" + "Content. " * 10 for i in range(1, 6)]
    return _make_pdf(tmp_path / "multipage.pdf", pages)

# Claude Code Skill: pdf-read

> Drop this file into your Claude Code skills directory to teach Claude how to
> use `pdf_reader.py` automatically whenever you hand it a PDF.

**Trigger:** Any time a PDF file is provided, mentioned by path, or the user asks to read/analyze a PDF.

**Purpose:** Reliably extract text and page images from any PDF, including scanned/image-based ones where Claude's native Read tool fails or produces garbled output.

---

## When to use this skill

Use instead of the native `Read` tool for PDFs whenever:
- The user provides a PDF path explicitly
- The user says "read this PDF" / "here's a PDF" / "can you look at this PDF"
- A previous attempt with `Read` on a PDF produced empty, garbled, or incomplete text
- The PDF is likely scanned (contract, form, document photo)

The native `Read` tool is fine for simple structured PDFs (code-generated, modern). Use this skill when there's any doubt.

---

## Setup

```bash
# Install dependencies (in your project venv or globally)
pip install pymupdf pytesseract pillow

# Install tesseract (macOS)
brew install tesseract

# Install tesseract (Ubuntu/Debian)
sudo apt install tesseract-ocr
```

---

## Execution

### Step 1 — Run the extractor

```bash
python /path/to/pdf_reader.py "<pdf_path>" --out-dir /tmp/pdf-reader
```

Options:
- `--pages 1-3,5` — specific pages only (use for large PDFs, process in chunks)
- `--dpi 200` — higher resolution (use if default images look blurry or OCR quality is poor)
- `--out-dir` — output directory; use a writable temp location

The command prints a summary with exact file paths. Note them.

### Step 2 — Read the text file

Use the `Read` tool on `{stem}_text.md`. This contains all extracted text, organized by page, with a note on whether each page used native extraction or OCR.

### Step 3 — View images as needed

Use the `Read` tool on individual `{stem}_p{N:03d}.png` files to see layout, figures, tables, or anything visual. Spot-check based on what the user needs — you don't need to read every page image.

---

## Large PDFs (>10 pages)

Process in chunks with `--pages`:
1. Run `--pages 1-10` first, read the text, assess what the user needs
2. Run additional page ranges on demand — don't batch-render the whole document upfront

---

## Interpreting the output

Each page in `_text.md` is labeled with the extraction source:
- `native extraction` — structured PDF, high-quality text
- `ocr extraction` — image-based page, OCR'd via tesseract; may have minor errors in numbers or formatting
- `(no text extracted)` — blank or unreadable page

For OCR pages: read the image alongside the text to catch any OCR errors.

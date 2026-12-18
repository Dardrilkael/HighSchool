#!/usr/bin/env python3
from collections import defaultdict
from pathlib import Path
import hashlib, re, subprocess, tempfile

ROOT = Path(".")
OUT = ROOT / "PDF_CONTENT_AUDIT.md"
records = []
byte_dups = defaultdict(list)
text_dups = defaultdict(list)

def run(args):
    return subprocess.run(args, capture_output=True, text=True, errors="replace")

def normalize(text):
    return re.sub(r"\s+", " ", text).strip().casefold()

for path in sorted(ROOT.rglob("*.pdf")):
    if ".git" in path.parts:
        continue
    rel = path.as_posix()
    raw = path.read_bytes()
    byte_hash = hashlib.sha256(raw).hexdigest()
    byte_dups[byte_hash].append(rel)
    info = run(["pdfinfo", str(path)])
    info_text = info.stdout if info.returncode == 0 else info.stderr
    pages = re.search(r"^Pages:\s*(.+)$", info_text, re.M)
    title = re.search(r"^Title:\s*(.*)$", info_text, re.M)
    author = re.search(r"^Author:\s*(.*)$", info_text, re.M)
    extracted = run(["pdftotext", "-f", "1", "-l", "2", "-layout", str(path), "-"])
    first_text = extracted.stdout if extracted.returncode == 0 else ""
    ocr_used = False
    if len(normalize(first_text)) < 100:
        ocr_used = True
        with tempfile.TemporaryDirectory(prefix="pdf-audit-") as tmp:
            prefix = str(Path(tmp) / "page")
            rendered = run(["pdftoppm", "-f", "1", "-l", "2", "-r", "120", "-png", str(path), prefix])
            images = sorted(Path(tmp).glob("page-*.png"))
            ocr_pages = []
            for image in images:
                result = run(["tesseract", str(image), "stdout", "-l", "por+eng"])
                if result.returncode == 0:
                    ocr_pages.append(result.stdout)
            if ocr_pages:
                first_text = "\n[OCR: scanned page]\n".join(ocr_pages)
            elif rendered.returncode != 0:
                first_text = "[OCR unavailable: " + rendered.stderr.strip() + "]"
    first_text = first_text.replace("\x00", " ")
    first_text = re.sub(r"[ \t]+", " ", first_text)
    first_text = re.sub(r"\n{3,}", "\n\n", first_text).strip()
    first_text = first_text[:2600] + (" ...[truncated]" if len(first_text) > 2600 else "")
    full = run(["pdftotext", "-layout", str(path), "-"])
    full_text = normalize(full.stdout) if full.returncode == 0 else ""
    if len(full_text) > 300:
        text_dups[hashlib.sha256(full_text.encode("utf-8")).hexdigest()].append(rel)
    records.append((rel, len(raw), pages.group(1).strip() if pages else "?", title.group(1).strip() if title else "", author.group(1).strip() if author else "", byte_hash, ocr_used, first_text))

with OUT.open("w", encoding="utf-8") as f:
    f.write("# Temporary PDF content audit\n\n")
    f.write(f"PDF count: {len(records)}. First two pages extracted; scanned PDFs received OCR. Original PDFs were not modified.\n\n")
    f.write("## Exact byte-identical duplicates\n\n")
    groups = [v for v in byte_dups.values() if len(v) > 1]
    if not groups:
        f.write("None found.\n\n")
    else:
        for group in groups:
            f.write("- " + " = ".join(group) + "\n")
        f.write("\n")
    f.write("## Same extracted text across entire PDFs\n\n")
    groups = [v for v in text_dups.values() if len(v) > 1]
    if not groups:
        f.write("None found.\n\n")
    else:
        for group in groups:
            f.write("- " + " = ".join(group) + "\n")
        f.write("\n")
    f.write("## Per-file first-page evidence\n")
    for rel, size, pages, title, author, digest, ocr_used, body in records:
        f.write(f"\n### {rel}\n")
        f.write(f"- Size: {size} bytes | Pages: {pages} | SHA-256: {digest}")
        if ocr_used:
            f.write(" | OCR used")
        f.write("\n")
        if title:
            f.write(f"- PDF title: {title}\n")
        if author:
            f.write(f"- PDF author: {author}\n")
        f.write("\n--- EXTRACTED TEXT ---\n")
        f.write(body or "[No extractable text on first two pages]")
        f.write("\n")
print(f"Wrote {OUT} with {len(records)} PDFs.")

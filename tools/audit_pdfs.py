#!/usr/bin/env python3
from collections import defaultdict
from pathlib import Path
import hashlib, re, subprocess

ROOT = Path(".")
OUT = ROOT / "PDF_CONTENT_AUDIT.md"
records = []
dups = defaultdict(list)

def run(args):
    return subprocess.run(args, capture_output=True, text=True, errors="replace")

for path in sorted(ROOT.rglob("*.pdf")):
    if ".git" in path.parts:
        continue
    rel = path.as_posix()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    dups[digest].append(rel)
    info = run(["pdfinfo", str(path)])
    info_text = info.stdout if info.returncode == 0 else info.stderr
    pages = re.search(r"^Pages:\s*(.+)$", info_text, re.M)
    title = re.search(r"^Title:\s*(.*)$", info_text, re.M)
    author = re.search(r"^Author:\s*(.*)$", info_text, re.M)
    extracted = run(["pdftotext", "-f", "1", "-l", "2", "-layout", str(path), "-"])
    body = extracted.stdout if extracted.returncode == 0 else "[TEXT EXTRACTION ERROR] " + extracted.stderr
    body = body.replace("\x00", " ")
    body = re.sub(r"[ \t]+", " ", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    body = body[:2600] + (" ...[truncated]" if len(body) > 2600 else "")
    records.append((rel, path.stat().st_size, pages.group(1).strip() if pages else "?", title.group(1).strip() if title else "", author.group(1).strip() if author else "", digest, body))

with OUT.open("w", encoding="utf-8") as f:
    f.write("# Temporary PDF content audit\n\n")
    f.write(f"PDF count: {len(records)}. First two pages extracted with Poppler; source PDFs were not modified.\n\n")
    f.write("## Exact byte-identical duplicates\n\n")
    groups = [v for v in dups.values() if len(v) > 1]
    if not groups:
        f.write("None found.\n\n")
    else:
        for group in groups:
            f.write("- " + " = ".join(group) + "\n")
        f.write("\n")
    f.write("## Per-file first-page evidence\n")
    for rel, size, pages, title, author, digest, body in records:
        f.write(f"\n### {rel}\n")
        f.write(f"- Size: {size} bytes | Pages: {pages} | SHA-256: {digest}\n")
        if title: f.write(f"- PDF title: {title}\n")
        if author: f.write(f"- PDF author: {author}\n")
        f.write("\n--- EXTRACTED TEXT ---\n")
        f.write(body or "[No extractable text on first two pages]")
        f.write("\n")
print(f"Wrote {OUT} with {len(records)} PDFs.")

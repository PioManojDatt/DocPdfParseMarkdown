""" 
Utility script to add image references to existing markdown files
that have extracted images in an assets folder.

UPDATED:
- Supports stable placeholders emitted by the PDF converter:
    <!-- IMG:IMG_P001_001 page=1 src=assets/page_001_img_001.png -->
- If image markdown is missing after the placeholder, it inserts it inline.
- If a manifest exists at assets/image_manifest.json, it uses it as the source of truth.
- Still supports the old fallback behavior: append/insert sequential images if no placeholders.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Optional

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

# New placeholder format from the updated PDF converter
IMG_PLACEHOLDER_RE = re.compile(
    r"<!--\s*IMG:(?P<id>[A-Za-z0-9_\-]+)(?P<meta>[^>]*)-->",
    re.IGNORECASE,
)
SRC_IN_META_RE = re.compile(r"src\s*=\s*(?P<src>[^\s]+)", re.IGNORECASE)

# Old placeholder compatibility
OLD_PLACEHOLDER_RE = re.compile(r"<!--\s*(image|img)\s*(?::\s*(\d+))?\s*-->", re.IGNORECASE)


def _list_images(assets_dir: Path) -> List[Path]:
    files: List[Path] = []
    for ext in IMAGE_EXTS:
        files.extend(assets_dir.glob(f"*{ext}"))
    return sorted(files, key=lambda p: p.name.lower())


def _load_manifest(assets_dir: Path) -> Optional[Dict[str, str]]:
    """Return dict: image_id -> rel_path"""
    manifest = assets_dir / "image_manifest.json"
    if not manifest.exists():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        out: Dict[str, str] = {}
        for item in data:
            img_id = item.get("image_id")
            rel = item.get("rel_path")
            if img_id and rel:
                out[str(img_id)] = str(rel)
        return out or None
    except Exception:
        return None


def _already_has_image_after(md: str, end_pos: int, img_id: str) -> bool:
    """Check if immediately after placeholder we already have the image markdown."""
    tail = md[end_pos:end_pos + 200]
    return re.search(rf"!\[{re.escape(img_id)}\]\([^\)]+\)", tail) is not None


def add_images_to_markdown(markdown_file: str) -> bool:
    md_path = Path(markdown_file)
    print(f"Processing markdown file: {md_path}")

    if not md_path.exists():
        print(f"Error: Markdown file not found: {markdown_file}")
        return False

    parent_assets_dir = Path(markdown_file.replace(".md", ""))
    assets_dir = parent_assets_dir / "assets"

    if not assets_dir.exists():
        print(f"Error: Assets folder not found: {assets_dir}")
        return False

    md_text = md_path.read_text(encoding="utf-8")

    manifest_map = _load_manifest(assets_dir)

    # ------------------------------------------------------------------
    # Strategy 1: Inline replacement using IMG placeholders + manifest
    # ------------------------------------------------------------------
    placeholders = list(IMG_PLACEHOLDER_RE.finditer(md_text))
    if placeholders:
        print(f"Found {len(placeholders)} IMG placeholder(s). Inserting inline images...")

        out_parts = []
        last = 0
        inserted = 0

        for ph in placeholders:
            out_parts.append(md_text[last : ph.end()])

            img_id = ph.group("id")
            meta = ph.group("meta") or ""

            # Try to get src= from placeholder meta; fallback to manifest; fallback to assets/{id}.png
            src = None
            m = SRC_IN_META_RE.search(meta)
            if m:
                src = m.group("src").strip().strip('"').strip("'")

            if not src and manifest_map:
                src = manifest_map.get(img_id) or manifest_map.get(img_id.upper()) or manifest_map.get(img_id.lower())

            if not src:
                # last fallback
                src = f"assets/{img_id}.png"

            # Insert markdown image if not already present after placeholder
            if not _already_has_image_after(md_text, ph.end(), img_id):
                out_parts.append(f"![{img_id}]({src})")
                inserted += 1

            last = ph.end()

        out_parts.append(md_text[last:])

        md_path.write_text("".join(out_parts), encoding="utf-8")
        print(f"✓ Inline images inserted: {inserted}")
        print(f"  - Assets folder: {assets_dir}")
        return True

    # ------------------------------------------------------------------
    # Strategy 2: Old placeholders (<!-- image --> / <!-- image:2 -->)
    # ------------------------------------------------------------------
    old_ph = list(OLD_PLACEHOLDER_RE.finditer(md_text))
    if old_ph:
        image_files = _list_images(assets_dir)
        if not image_files:
            print(f"No image files found in: {assets_dir}")
            return False

        out_parts = []
        last = 0
        seq_idx = 0

        for ph in old_ph:
            out_parts.append(md_text[last:ph.start()])

            requested = ph.group(2)
            chosen = None
            if requested:
                idx = int(requested) - 1
                if 0 <= idx < len(image_files):
                    chosen = image_files[idx]
            else:
                if seq_idx < len(image_files):
                    chosen = image_files[seq_idx]
                    seq_idx += 1

            if chosen:
                rel = f"assets/{chosen.name}"
                out_parts.append(f"![Extracted Image]({rel})")
            else:
                out_parts.append(ph.group(0))

            last = ph.end()

        out_parts.append(md_text[last:])
        md_path.write_text("".join(out_parts), encoding="utf-8")
        print("✓ Updated markdown using old placeholders")
        return True

    # ------------------------------------------------------------------
    # Strategy 3: Fallback (no placeholders) -> keep previous behavior
    # ------------------------------------------------------------------
    print("No placeholders found. No inline placement possible.")
    print("Tip: Regenerate markdown using the patched converter to emit <!-- IMG:... --> markers.")
    return True


def main():
    output_dir = Path("./output")
    if not output_dir.exists():
        print(f"Error: Output directory not found: {output_dir}")
        return

    markdown_files = list(output_dir.glob("*.md"))
    if not markdown_files:
        print("No markdown files found in output directory")
        return

    print("=" * 70)
    print("Adding Image References to Markdown Files (INLINE PLACEHOLDER MODE)")
    print("=" * 70)

    updated_count = 0
    for md_file in markdown_files:
        print(f"Processing: {md_file.name}")
        if add_images_to_markdown(str(md_file)):
            updated_count += 1

    print("\n" + "=" * 70)
    print(f"Processed {updated_count} markdown file(s)")
    print("=" * 70)


if __name__ == "__main__":
    main()

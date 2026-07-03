"""
Unified Markdown Converter for PDF, DOCX, and legacy DOC files
Preserves images, logos, and all content with proper markdown formatting where supported
"""

import codecs
import io
import os
import logging
import shutil
import subprocess
import tempfile
import json
import re
import regex
from pathlib import Path
from typing import Tuple, Optional, Dict, List
from collections import defaultdict
from dataclasses import dataclass

# PDF/DOCX/DOC libraries
try:
    import pymupdf4llm
except ImportError:
    pymupdf4llm = None

import pdfplumber
import mammoth
import ftfy
import fitz  # PyMuPDF

# Markdown libraries
from markdownify import MarkdownConverter
try:
    from marker.schema import BlockTypes
    from marker.renderers.markdown import get_formatted_table_text
except ImportError:
    BlockTypes = None
    get_formatted_table_text = None


@dataclass
class ConversionResult:
    """Result of markdown conversion"""
    markdown_content: str
    images_dir: Optional[str]
    image_count: int
    success: bool
    error_message: Optional[str] = None


@dataclass
class ImageManifestEntry:
    """Metadata used to place an extracted PDF image back into Markdown."""
    image_id: str
    rel_path: str
    page_number: int  # 1-based
    bbox: Tuple[float, float, float, float]
    anchor_text: str  # text immediately above image (best-effort)


class Markdownify(MarkdownConverter):
    """Enhanced Markdown converter with math and table support"""
    
    def __init__(self, inline_math_delimiters, block_math_delimiters, image_handler=None, **kwargs):
        super().__init__(**kwargs)
        self.inline_math_delimiters = inline_math_delimiters
        self.block_math_delimiters = block_math_delimiters
        self.image_handler = image_handler

    def convert_img(self, el, text, parent_tags):
        """Convert images to markdown format"""
        src = el.get('src', '')
        alt = el.get('alt', 'image')
        
        if src:
            # If it's already a relative path (from extracted images), use as-is
            if not src.startswith('data:') and not src.startswith('http'):
                return f"![{alt}]({src})\n\n"
            # If it's a data URI or URL, try to handle it
            elif self.image_handler:
                image_path = self.image_handler.handle_image(src, alt, el)
                if image_path:
                    return f"![{alt}]({image_path})\n\n"
        
        return ""  # Fallback if no valid source

    def convert_p(self, el, text, convert_as_inline):
        hyphens = r'-—¬'
        has_continuation = el.has_attr('class') and 'has-continuation' in el['class']
        if has_continuation:
            block_type = BlockTypes[el['block-type']]
            if block_type in [BlockTypes.TextInlineMath, BlockTypes.Text]:
                if regex.compile(rf'.*[\p{{Ll}}|\d][{hyphens}]\s?$', regex.DOTALL).match(text):
                    return regex.split(rf"[{hyphens}]\s?$", text)[0]
                return f"{text} "
            if block_type == BlockTypes.ListGroup:
                return f"{text}"
        return f"{text}\n\n" if text else ""

    def convert_math(self, el, text, convert_as_inline):
        block = (el.has_attr('display') and el['display'] == 'block')
        if block:
            return "\n" + self.block_math_delimiters[0] + text + self.block_math_delimiters[1] + "\n"
        else:
            return " " + self.inline_math_delimiters[0] + text + self.inline_math_delimiters[1] + " "

    def convert_table(self, el, text, convert_as_inline):
        """Enhanced table conversion"""
        total_rows = len(el.find_all('tr'))
        colspans = []
        rowspan_cols = defaultdict(int)
        
        for i, row in enumerate(el.find_all('tr')):
            row_cols = rowspan_cols[i]
            for cell in row.find_all(['td', 'th']):
                colspan = int(cell.get('colspan', 1))
                row_cols += colspan
                for r in range(int(cell.get('rowspan', 1)) - 1):
                    rowspan_cols[i + r] += colspan
            colspans.append(row_cols)
        
        total_cols = max(colspans) if colspans else 0
        grid = [[None for _ in range(total_cols)] for _ in range(total_rows)]

        for row_idx, tr in enumerate(el.find_all('tr')):
            col_idx = 0
            for cell in tr.find_all(['td', 'th']):
                while col_idx < total_cols and grid[row_idx][col_idx] is not None:
                    col_idx += 1

                # Use get_formatted_table_text if available, otherwise use basic extraction
                if get_formatted_table_text:
                    value = get_formatted_table_text(cell)
                else:
                    value = cell.get_text()
                
                value = re.sub(r'</?(p|em|strong)>', '', value)
                value = value.replace("\n", " ").replace("|", " ").strip()

                rowspan = int(cell.get('rowspan', 1))
                colspan = int(cell.get('colspan', 1))

                if col_idx >= total_cols:
                    continue

                for r in range(rowspan):
                    for c in range(colspan):
                        try:
                            if r == 0 and c == 0:
                                grid[row_idx][col_idx] = value
                            else:
                                grid[row_idx + r][col_idx + c] = ''
                        except IndexError:
                            logging.warning(f"Overflow in columns: {col_idx + c} >= {total_cols}")
                            continue

                col_idx += colspan

        markdown_lines = []
        col_widths = [0] * total_cols
        
        for row in grid:
            for col_idx, cell in enumerate(row):
                if cell is not None:
                    col_widths[col_idx] = max(col_widths[col_idx], len(str(cell)))

        add_header_line = lambda: markdown_lines.append('|' + '|'.join('-' * (width + 2) for width in col_widths) + '|')

        added_header = False
        for i, row in enumerate(grid):
            is_empty_line = all(cell == '' or cell is None for cell in row)
            if is_empty_line and i == 0:
                continue
            if is_empty_line:
                continue

            line = []
            for col_idx, cell in enumerate(row):
                if cell is None:
                    cell = ''
                padding = col_widths[col_idx] - len(str(cell))
                line.append(f" {cell}{' ' * padding} ")
            markdown_lines.append('|' + '|'.join(line) + '|')

            if not added_header and any(cell for cell in row):
                add_header_line()
                added_header = True

        if total_rows == 1:
            add_header_line()

        table_md = '\n'.join(markdown_lines)
        return "\n\n" + table_md + "\n\n"

    def convert_a(self, el, text, convert_as_inline):
        """Convert links with proper escaping"""
        text = self.escape(text)
        text = re.sub(r"([\[\]()])", r"\\\1", text)
        return super().convert_a(el, text, convert_as_inline)

    def convert_span(self, el, text, convert_as_inline):
        """Convert spans while preserving IDs"""
        if el.get("id"):
            return f'<span id="{el["id"]}">{text}</span>'
        return text

    def escape(self, text):
        text = super().escape(text)
        if self.options.get('escape_dollars'):
            text = text.replace('$', r'\$')
        return text


class ImageHandler:
    """Handles image extraction and management"""

    def __init__(self, output_base_path: str):
        self.output_base_path = output_base_path
        self.images_dir = os.path.join(output_base_path, 'assets')
        self.image_counter = 0
        os.makedirs(self.images_dir, exist_ok=True)

    def handle_image(self, src: str, alt: str, element) -> Optional[str]:
        """Handle image extraction from element data (DOCX/HTML pipeline)."""
        try:
            image_data = None

            # Check for embedded image data
            if hasattr(element, '_element') and hasattr(element._element, 'image'):
                image_data = element._element.image
            elif hasattr(element, 'get'):
                src_attr = element.get('src', '')
                if src_attr.startswith('data:image'):
                    image_data = self._decode_data_uri(src_attr)

            if image_data:
                return self._save_image(image_data, alt)

            return None
        except Exception as e:
            logging.warning(f"Failed to handle image: {e}")
            return None

    def _decode_data_uri(self, data_uri: str) -> Optional[bytes]:
        """Decode base64 data URI"""
        try:
            import base64
            parts = data_uri.split(',')
            if len(parts) == 2:
                return base64.b64decode(parts[1])
        except Exception as e:
            logging.warning(f"Failed to decode data URI: {e}")
        return None

    def _save_image(self, image_data: bytes, alt: str, filename: Optional[str] = None) -> Optional[str]:
        """Save image to disk and return relative path.

        If filename is provided, the image will be stored using that name (made unique if needed).
        """
        try:
            self.image_counter += 1
            image_format = self._detect_image_format(image_data)

            if filename:
                filename = filename.strip().replace(' ', '_')
                if not re.search(r"\.[a-zA-Z0-9]+$", filename):
                    filename = f"{filename}.{image_format}"
            else:
                filename = f"image_{self.image_counter}.{image_format}"

            filepath = os.path.join(self.images_dir, filename)

            # Make unique if exists
            if os.path.exists(filepath):
                stem = Path(filename).stem
                ext = Path(filename).suffix
                k = 2
                while True:
                    candidate = os.path.join(self.images_dir, f"{stem}_{k}{ext}")
                    if not os.path.exists(candidate):
                        filepath = candidate
                        filename = Path(candidate).name
                        break
                    k += 1

            with open(filepath, 'wb') as f:
                f.write(image_data)

            return f"assets/{filename}"
        except Exception as e:
            logging.error(f"Failed to save image: {e}")
            return None

    def _detect_image_format(self, data: bytes) -> str:
        """Detect image format from bytes"""
        # Signature-based detection
        if data.startswith(b'\x89PNG'):
            return 'png'
        if data.startswith(b'\xff\xd8'):
            return 'jpg'
        if data.startswith(b'GIF87a') or data.startswith(b'GIF89a'):
            return 'gif'
        if data.startswith(b'RIFF') and b'WEBP' in data[:16]:
            return 'webp'
        return 'png'


class UnifiedMarkdownConverter:
    """Universal converter for PDF, DOCX, and legacy DOC to Markdown with image preservation"""
    
    def __init__(self, output_dir: Optional[str] = None):
        """
        Initialize the converter
        
        Args:
            output_dir: Directory to save images and converted files
        """
        self.output_dir = output_dir or tempfile.mkdtemp()
        self.inline_math_delimiters: Tuple[str, str] = ("$", "$")
        self.block_math_delimiters: Tuple[str, str] = ("$$", "$$")
        self.style_map = """
            p[style-name='Section Title'] => h1:fresh
            p[style-name='Subsection Title'] => h2:fresh
        """
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
    
    def convert(self, file_content: bytes, filename: str, file_type: Optional[str] = None) -> ConversionResult:
        """
        Convert PDF, DOCX, or legacy DOC to Markdown
        
        Args:
            file_content: File content as bytes
            filename: Original filename (used to detect type if not provided)
            file_type: 'pdf', 'docx', or 'doc' (auto-detected from filename if not provided)
        
        Returns:
            ConversionResult object with markdown content and image information
        """
        try:
            # Detect file type
            if not file_type:
                file_type = self._detect_file_type(filename)
            
            file_type = file_type.lower()
            
            if file_type == 'pdf':
                return self._convert_pdf(file_content, filename)
            elif file_type == 'docx':
                return self._convert_docx(file_content, filename)
            elif file_type == 'doc':
                return self._convert_doc(file_content, filename)
            else:
                return ConversionResult(
                    markdown_content="",
                    images_dir=None,
                    image_count=0,
                    success=False,
                    error_message=f"Unsupported file type: {file_type}"
                )
        except Exception as e:
            self.logger.error(f"Conversion error: {e}")
            return ConversionResult(
                markdown_content="",
                images_dir=None,
                image_count=0,
                success=False,
                error_message=str(e)
            )
    
    def _detect_file_type(self, filename: str) -> str:
        """Detect file type from filename"""
        ext = Path(filename).suffix.lower()
        if ext == '.pdf':
            return 'pdf'
        elif ext == '.docx':
            return 'docx'
        elif ext == '.doc':
            return 'doc'
        return 'unknown'
    
    def _convert_pdf(self, file_content: bytes, filename: str) -> ConversionResult:
        """Convert PDF to Markdown with image placeholders for exact inline mapping."""
        try:
            base_name = Path(filename).stem
            file_output_dir = os.path.join(self.output_dir, base_name)
            os.makedirs(file_output_dir, exist_ok=True)

            # Extract images + placement manifest
            image_handler = ImageHandler(file_output_dir)
            image_entries = self._extract_pdf_images(file_content, image_handler)

            # Convert PDF to markdown
            markdown_text = self._pdf_to_markdown_pymupdf(file_content)
            markdown_text = self._cleanup_markdown(markdown_text)

            # Insert placeholders (and inline image references) using anchor-based mapping
            if image_entries:
                markdown_text = self._insert_pdf_images_inline(markdown_text, image_entries, embed_images=True)

            images_dir = image_handler.images_dir if image_entries else None

            return ConversionResult(
                markdown_content=markdown_text,
                images_dir=images_dir,
                image_count=len(image_entries),
                success=True,
            )
        except Exception as e:
            self.logger.error(f"PDF conversion error: {e}")
            return ConversionResult(
                markdown_content="",
                images_dir=None,
                image_count=0,
                success=False,
                error_message=str(e),
            )

    def _extract_pdf_images(self, file_content: bytes, image_handler: ImageHandler) -> List[ImageManifestEntry]:
        """Extract images from PDF and return manifest entries for inline placement."""
        entries: List[ImageManifestEntry] = []
        try:
            pdf_document = fitz.open(stream=file_content, filetype="pdf")

            for page_index in range(len(pdf_document)):
                page = pdf_document[page_index]
                page_number = page_index + 1

                image_list = page.get_images(full=True)
                if not image_list:
                    continue

                # Words for anchor discovery
                words = page.get_text("words")

                for local_idx, img_info in enumerate(image_list, start=1):
                    try:
                        xref = img_info[0]

                        # Bounding box for where the image appears on the page
                        bbox = (0.0, 0.0, 0.0, 0.0)
                        try:
                            rects = page.get_image_rects(xref)
                            if rects:
                                r = rects[0]
                                bbox = (float(r.x0), float(r.y0), float(r.x1), float(r.y1))
                        except Exception:
                            pass

                        # Extract image bytes
                        pix = fitz.Pixmap(pdf_document, xref)
                        if pix.n - pix.alpha < 4:
                            image_data = pix.tobytes("png")
                        else:
                            pix = fitz.Pixmap(fitz.csRGB, pix)
                            image_data = pix.tobytes("png")

                        image_id = f"IMG_P{page_number:03d}_{local_idx:03d}"
                        filename = f"page_{page_number:03d}_img_{local_idx:03d}.png"
                        rel_path = image_handler._save_image(image_data, image_id, filename=filename)
                        if not rel_path:
                            continue

                        # Anchor text = last line of text directly above the image (best-effort)
                        anchor_text = ""
                        if bbox != (0.0, 0.0, 0.0, 0.0) and words:
                            x0, y0, x1, y1 = bbox
                            cand = []
                            for w in words:
                                wx0, wy0, wx1, wy1, wt = w[0], w[1], w[2], w[3], w[4]
                                if wy1 <= y0 + 2:
                                    if (wx1 >= x0 - 5) and (wx0 <= x1 + 5):
                                        cand.append(w)
                            if cand:
                                max_y = max(w[3] for w in cand)
                                line_words = [w for w in cand if abs(w[3] - max_y) < 3.0]
                                line_words.sort(key=lambda w: w[0])
                                take = line_words[-12:]
                                anchor_text = " ".join(w[4] for w in take).strip()

                        entries.append(
                            ImageManifestEntry(
                                image_id=image_id,
                                rel_path=rel_path,
                                page_number=page_number,
                                bbox=bbox,
                                anchor_text=anchor_text,
                            )
                        )
                    except Exception as e:
                        self.logger.warning(f"Failed to extract image xref={img_info[0]}: {e}")

            pdf_document.close()
        except Exception as e:
            self.logger.warning(f"Error extracting PDF images: {e}")

        # Write manifest for downstream processing/debugging
        try:
            manifest_path = os.path.join(image_handler.images_dir, "image_manifest.json")
            with open(manifest_path, "w", encoding="utf-8") as f:
                json.dump([entry.__dict__ for entry in entries], f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.logger.warning(f"Failed to write image manifest: {e}")

        return entries

    def _pdf_to_markdown_pymupdf(self, file_content: bytes) -> str:
        """Convert PDF to markdown using pymupdf4llm or fallback to pdfplumber"""
        try:
            # Try using pymupdf4llm if available
            if pymupdf4llm:
                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
                    temp_file.write(file_content)
                    temp_path = temp_file.name
                
                md_text = pymupdf4llm.to_markdown(
                    temp_path,
                    hdr_info=True,
                    table_strategy='lines_strict'
                )
                
                # Clean up temporary file
                try:
                    os.unlink(temp_path)
                except:
                    pass
                
                return md_text
            else:
                # Fallback: use pdfplumber for text extraction
                return self._pdf_to_markdown_pdfplumber(file_content)
        except Exception as e:
            self.logger.warning(f"PyMuPDF4LLM conversion error: {e}, trying fallback")
            return self._pdf_to_markdown_pdfplumber(file_content)
    
    def _pdf_to_markdown_pdfplumber(self, file_content: bytes) -> str:
        """Fallback PDF to markdown conversion using pdfplumber"""
        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as temp_file:
                temp_file.write(file_content)
                temp_path = temp_file.name
            
            md_text = ""
            with pdfplumber.open(temp_path) as pdf:
                for page_num, page in enumerate(pdf.pages, 1):
                    md_text += f"## Page {page_num}\n\n"
                    
                    # Extract text
                    text = page.extract_text()
                    if text:
                        md_text += text + "\n\n"
                    
                    # Extract tables
                    tables = page.extract_tables()
                    if tables:
                        for table in tables:
                            md_text += "| " + " | ".join(str(cell) for cell in table[0]) + " |\n"
                            md_text += "|" + "|".join(["---"] * len(table[0])) + "|\n"
                            for row in table[1:]:
                                md_text += "| " + " | ".join(str(cell) for cell in row) + " |\n"
                            md_text += "\n"
            
            try:
                os.unlink(temp_path)
            except:
                pass
            
            return md_text
        except Exception as e:
            self.logger.error(f"Pdfplumber conversion error: {e}")
            return ""
    
    def _convert_doc(self, file_content: bytes, filename: str) -> ConversionResult:
        """
        Convert legacy Microsoft Word .doc files to Markdown.

        Preferred path:
            1. Use LibreOffice/OpenOffice in headless mode to convert .doc -> .docx.
            2. Reuse the existing DOCX pipeline, including Mammoth-based image extraction.

        Fallback path:
            If LibreOffice/OpenOffice is not installed, try text-only extraction with
            antiword/catdoc when available. Images and rich formatting are not preserved
            in this fallback.
        """
        try:
            converter_cmd = self._find_office_converter()

            if converter_cmd:
                with tempfile.TemporaryDirectory() as temp_dir:
                    temp_path = Path(temp_dir)
                    input_path = temp_path / filename
                    input_path.write_bytes(file_content)

                    cmd = [
                        converter_cmd,
                        "--headless",
                        "--convert-to",
                        "docx",
                        "--outdir",
                        str(temp_path),
                        str(input_path),
                    ]
                    completed = subprocess.run(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        check=False,
                        timeout=120,
                    )

                    converted_path = temp_path / f"{Path(filename).stem}.docx"
                    if completed.returncode != 0 or not converted_path.exists():
                        stdout = completed.stdout.decode("utf-8", errors="ignore").strip()
                        stderr = completed.stderr.decode("utf-8", errors="ignore").strip()
                        raise RuntimeError(
                            "LibreOffice/OpenOffice failed to convert DOC to DOCX. "
                            f"stdout={stdout!r}; stderr={stderr!r}"
                        )

                    return self._convert_docx(converted_path.read_bytes(), converted_path.name)

            # Text-only fallback for systems without LibreOffice/OpenOffice.
            fallback = self._extract_doc_text_fallback(file_content, filename)
            if fallback is not None:
                return ConversionResult(
                    markdown_content=self._cleanup_markdown(ftfy.fix_text(fallback)),
                    images_dir=None,
                    image_count=0,
                    success=True,
                )

            return ConversionResult(
                markdown_content="",
                images_dir=None,
                image_count=0,
                success=False,
                error_message=(
                    "Legacy .doc support requires LibreOffice/OpenOffice for full conversion. "
                    "Install 'libreoffice' or 'soffice' in PATH. For text-only fallback, "
                    "install 'antiword' or 'catdoc'."
                ),
            )
        except Exception as e:
            self.logger.error(f"DOC conversion error: {e}")
            return ConversionResult(
                markdown_content="",
                images_dir=None,
                image_count=0,
                success=False,
                error_message=str(e),
            )

    def _find_office_converter(self) -> Optional[str]:
        """Return a LibreOffice/OpenOffice executable if one is available."""
        for executable in ("soffice", "libreoffice", "openoffice"):
            found = shutil.which(executable)
            if found:
                return found
        return None

    def _extract_doc_text_fallback(self, file_content: bytes, filename: str) -> Optional[str]:
        """Extract plain text from a .doc file using antiword or catdoc if installed."""
        extractor = shutil.which("antiword") or shutil.which("catdoc")
        if not extractor:
            return None

        with tempfile.TemporaryDirectory() as temp_dir:
            input_path = Path(temp_dir) / filename
            input_path.write_bytes(file_content)
            completed = subprocess.run(
                [extractor, str(input_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=120,
            )
            if completed.returncode != 0:
                stderr = completed.stderr.decode("utf-8", errors="ignore").strip()
                raise RuntimeError(f"{Path(extractor).name} failed to extract DOC text: {stderr}")
            return completed.stdout.decode("utf-8", errors="replace")

    def _convert_docx(self, file_content: bytes, filename: str) -> ConversionResult:
        """Convert DOCX to Markdown with image preservation"""
        try:
            # Create output directory for this file
            base_name = Path(filename).stem
            file_output_dir = os.path.join(self.output_dir, base_name)
            os.makedirs(file_output_dir, exist_ok=True)
            
            # Create image handler
            image_handler = ImageHandler(file_output_dir)
            
            # Convert DOCX to HTML and extract images
            file_stream = io.BytesIO(file_content)
            
            # Use mammoth with custom image handler
            def image_converter(image):
                try:
                    image_bytes = image.read()
                    filename = self._get_image_filename(image)
                    image_path = image_handler._save_image(image_bytes, filename)
                    if image_path:
                        return f'<img src="{image_path}" />'
                except Exception as e:
                    self.logger.warning(f"Failed to convert image: {e}")
                return ""
            
            file_stream.seek(0)
            result = mammoth.convert_to_html(
                file_stream,
                style_map=self.style_map,
                convert_image=mammoth.images.img_element(image_converter)
            )
            
            html_content = result.value
            
            # Convert HTML to Markdown
            md_cls = Markdownify(
                heading_style="ATX",
                bullets="-",
                escape_misc=False,
                escape_underscores=True,
                escape_asterisks=True,
                escape_dollars=True,
                sub_symbol="<sub>",
                sup_symbol="<sup>",
                inline_math_delimiters=self.inline_math_delimiters,
                block_math_delimiters=self.block_math_delimiters,
                image_handler=image_handler
            )
            
            markdown_content = md_cls.convert(html_content)
            
            # Clean up the markdown
            markdown_content = self._cleanup_markdown(markdown_content)
            
            # Fix encoding issues
            decoded_text = codecs.decode(markdown_content, 'unicode_escape')
            markdown_text = ftfy.fix_text(decoded_text)
            
            images_dir = image_handler.images_dir if image_handler.image_counter > 0 else None
            
            return ConversionResult(
                markdown_content=markdown_text,
                images_dir=images_dir,
                image_count=image_handler.image_counter,
                success=True
            )
        except Exception as e:
            self.logger.error(f"DOCX conversion error: {e}")
            return ConversionResult(
                markdown_content="",
                images_dir=None,
                image_count=0,
                success=False,
                error_message=str(e)
            )
    
    def _get_image_filename(self, image) -> str:
        """Extract filename from mammoth image object"""
        try:
            if hasattr(image, 'filename') and image.filename:
                return image.filename
            return "image"
        except:
            return "image"
    
    def _cleanup_markdown(self, text: str) -> str:
        """Clean up markdown content"""
        # Remove excessive newlines
        text = re.sub(r'\n{3,}', '\n\n', text)
        text = re.sub(r'(\n\s){3,}', '\n\n', text)
        
        # Remove table separator lines from PDF extraction
        pattern = re.compile(r'^\|.*Col\d.*\|$|^\|---.*\|$', re.MULTILINE)
        text = pattern.sub('', text)
        
        return text.strip()
    
    def _anchor_to_regex(self, anchor: str) -> Optional[re.Pattern]:
        """Convert an anchor string into a tolerant regex that matches across whitespace/punctuation."""
        anchor = (anchor or "").strip()
        if not anchor:
            return None
        tokens = re.findall(r"[\w]+", anchor)
        if len(tokens) < 3:
            return None
        pattern = r"\b" + r"\W+".join(map(re.escape, tokens)) + r"\b"
        try:
            return re.compile(pattern, re.IGNORECASE)
        except re.error:
            return None

    def _insert_pdf_images_inline(self, markdown_text: str, entries: List[ImageManifestEntry], embed_images: bool = True) -> str:
        """Insert stable placeholders (and optionally image markdown) near the detected anchor text."""
        if not entries:
            return markdown_text

        out = markdown_text

        def sort_key(e: ImageManifestEntry):
            x0, y0, x1, y1 = e.bbox
            return (e.page_number, y0, x0)

        for entry in sorted(entries, key=sort_key):
            placeholder = f"<!-- IMG:{entry.image_id} page={entry.page_number} src={entry.rel_path} -->\n"
            image_md = f"![{entry.image_id}]({entry.rel_path})\n" if embed_images else ""
            payload = "\n" + placeholder + image_md + "\n"

            rx = self._anchor_to_regex(entry.anchor_text)
            if rx:
                m = rx.search(out)
                if m:
                    insert_at = m.end()
                    out = out[:insert_at] + payload + out[insert_at:]
                    continue

            # Fallback: insert after a "Page N" heading if present, else append
            page_header_rx = re.compile(rf"^\s*#+\s*page\s+{entry.page_number}\s*$", re.IGNORECASE | re.MULTILINE)
            mh = page_header_rx.search(out)
            if mh:
                insert_at = mh.end()
                out = out[:insert_at] + payload + out[insert_at:]
            else:
                out += payload

        return out

    def _insert_image_references(self, markdown_text: str, image_paths: List[str]) -> str:
        """Insert extracted image references into markdown"""
        if not image_paths:
            return markdown_text
        
        # Add images section at the end
        images_section = "\n\n## Images\n\n"
        for idx, image_path in enumerate(image_paths, 1):
            images_section += f"![Extracted Image {idx}]({image_path})\n\n"
        
        return markdown_text + images_section
    
    def save_markdown(self, markdown_content: str, filename: str, output_dir: Optional[str] = None) -> str:
        """
        Save markdown content to file
        
        Args:
            markdown_content: Markdown content to save
            filename: Output filename
            output_dir: Output directory (defaults to self.output_dir)
        
        Returns:
            Path to saved file
        """
        output_dir = output_dir or self.output_dir
        os.makedirs(output_dir, exist_ok=True)
        
        output_path = os.path.join(output_dir, filename)
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(markdown_content)
        
        self.logger.info(f"Markdown saved to {output_path}")
        return output_path

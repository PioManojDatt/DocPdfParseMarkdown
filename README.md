# Unified Markdown Converter

A comprehensive, production-ready Markdown converter that transforms **PDF, DOCX, and legacy DOC** files into clean, well-formatted Markdown while preserving images, logos, formatting, and document content where supported.

## Features

✅ **Universal Format Support**
- PDF conversion with layout-aware Markdown generation
- DOCX conversion with formatting and embedded image preservation
- Legacy DOC support via DOC → DOCX conversion using LibreOffice/OpenOffice
- Text-only DOC fallback using `antiword` or `catdoc` when LibreOffice/OpenOffice is unavailable
- Automatic file type detection for `.pdf`, `.docx`, and `.doc`

✅ **Image & Media Preservation**
- Extracts images, logos, and embedded graphics from supported formats
- Saves images to an organized `assets` folder
- Generates proper Markdown image links
- Supports common image formats including PNG, JPG, GIF, and WEBP

✅ **Content Preservation**
- Tables with Markdown formatting
- Headers, paragraphs, and text styling
- Lists and nested structures
- Mathematical equations, inline and block where supported
- Hyperlinks and cross-references
- Code blocks and formatting

✅ **Production Ready**
- Comprehensive error handling
- Logging and diagnostics
- Batch processing support
- Azure Blob Storage integration
- Type hints for IDE support
- Backward-compatible conversion APIs

## Installation

### Requirements

- Python 3.8+
- Python dependencies listed in `requirement.txt`
- LibreOffice/OpenOffice recommended for full legacy `.doc` support

### Setup

```bash
# Install Python dependencies
pip install -r requirement.txt

# Linux: recommended for full .doc support
sudo apt-get update
sudo apt-get install libreoffice -y

# Optional Linux text-only fallback for .doc files
sudo apt-get install antiword catdoc -y
```

> **Note:** `.doc` is a legacy binary Word format. For best results, install LibreOffice or OpenOffice so the converter can first convert `.doc` files to `.docx`, then reuse the DOCX conversion pipeline. Without LibreOffice/OpenOffice, `.doc` conversion may fall back to plain-text extraction only, without images or rich formatting.

## Usage

### Option 1: Single File Conversion

```python
from unified_markdown_converter import UnifiedMarkdownConverter

# Initialize converter
converter = UnifiedMarkdownConverter(output_dir="./output")

# Read file: PDF, DOCX, or DOC
with open("document.doc", "rb") as f:
    file_content = f.read()

# Convert
result = converter.convert(file_content, "document.doc")

if result.success:
    print("Conversion successful!")
    print(f"Images extracted: {result.image_count}")
    print(f"Images saved to: {result.images_dir}")

    # Save markdown
    converter.save_markdown(result.markdown_content, "document.md")
else:
    print(f"Error: {result.error_message}")
```

### Option 2: Batch Processing

```python
from example_usage import batch_convert

# Convert all PDF, DOCX, and DOC files in a directory
results = batch_convert(
    input_directory="./documents",
    output_directory="./markdown_output"
)

print(f"Successful: {len(results['successful'])}")
print(f"Failed: {len(results['failed'])}")
```

### Option 3: Azure Blob Storage Integration

```python
from convert import get_file_markdown_content

# With Azure blob client
result = get_file_markdown_content("document.doc", blob_client)

# Returns dictionary with:
# {
#     "markdown_content": str,
#     "images_dir": str or None,
#     "image_count": int,
#     "filename": str
# }
```

### Option 4: Legacy API, Backward Compatible

```python
from convert import get_pdf_file_markdown_content, get_word_file_markdown_content

# Convert PDF
markdown = get_pdf_file_markdown_content("document.pdf", blob_client)

# Convert DOCX or DOC
markdown = get_word_file_markdown_content("document.docx", blob_client)
markdown = get_word_file_markdown_content("document.doc", blob_client)
```

## Output Structure

```text
output_directory/
├── document_name/
│   ├── assets/
│   │   ├── image_1.png
│   │   ├── image_2.jpg
│   │   └── ...
│   └── document_name.md
└── another_document/
    ├── assets/
    └── ...
```

## Conversion Details

### PDF Processing

1. **Extraction**: Uses `pymupdf4llm` for layout-aware Markdown generation when available.
2. **Images**: Extracts images from PDF pages using PyMuPDF.
3. **Preservation**: Maintains document structure, headers, and formatting where possible.
4. **Cleanup**: Removes extraction artifacts such as excessive whitespace and table separators.

### DOCX Processing

1. **Conversion**: Uses `mammoth` to convert DOCX to HTML with image extraction.
2. **Images**: Captures embedded images and saves them separately.
3. **Formatting**: Converts styles to Markdown headings, emphasis, and lists.
4. **Tables**: Preserves table structure with Markdown syntax where possible.

### DOC Processing

1. **Primary path**: Uses LibreOffice/OpenOffice in headless mode to convert `.doc` to `.docx`.
2. **Reuse DOCX pipeline**: After conversion, the generated `.docx` is processed with the existing DOCX converter.
3. **Image preservation**: Images are preserved when LibreOffice/OpenOffice successfully converts them into the intermediate `.docx`.
4. **Fallback path**: If LibreOffice/OpenOffice is unavailable, the converter attempts text-only extraction using `antiword` or `catdoc`.
5. **Fallback limitation**: Text-only fallback does not preserve images, tables, or rich formatting.

## API Reference

### UnifiedMarkdownConverter

```python
class UnifiedMarkdownConverter:
    def __init__(self, output_dir: Optional[str] = None):
        """Initialize converter with optional output directory."""

    def convert(
        self,
        file_content: bytes,
        filename: str,
        file_type: Optional[str] = None
    ) -> ConversionResult:
        """
        Convert a file to Markdown.

        Args:
            file_content: File bytes.
            filename: Original filename used for type detection.
            file_type: "pdf", "docx", "doc", or None for auto-detect.

        Returns:
            ConversionResult object.
        """

    def save_markdown(
        self,
        markdown_content: str,
        filename: str,
        output_dir: Optional[str] = None
    ) -> str:
        """Save Markdown to file and return output path."""
```

### ConversionResult

```python
@dataclass
class ConversionResult:
    markdown_content: str        # Generated Markdown
    images_dir: Optional[str]    # Path to images folder
    image_count: int             # Number of extracted images
    success: bool                # Whether conversion succeeded
    error_message: Optional[str] # Error details if failed
```

## Performance & Limitations

### Performance

- Single-page PDF: approximately 1-2 seconds
- Multi-page PDF, around 100 pages: approximately 30-60 seconds
- DOCX document: approximately 1-5 seconds
- DOC document: depends on LibreOffice/OpenOffice conversion time, generally similar to DOCX after conversion
- Batch processing: processes multiple files sequentially

### Limitations

- PDF files larger than 100 MB may require significant memory.
- Scanned PDFs, image-only PDFs, and documents without extractable text will produce limited Markdown text unless OCR is added separately.
- Complex PDF forms may not convert perfectly.
- Some advanced Word formatting may be simplified.
- Legacy `.doc` image and formatting preservation depends on LibreOffice/OpenOffice conversion quality.
- If `.doc` processing uses `antiword` or `catdoc`, output is plain text only.

## Error Handling

The converter provides detailed error information:

```python
result = converter.convert(file_content, filename)

if not result.success:
    print(f"Conversion failed: {result.error_message}")
    # Possible errors:
    # - "Unsupported file type"
    # - PDF parsing errors
    # - DOCX parsing errors
    # - DOC conversion errors
    # - LibreOffice/OpenOffice not installed for full DOC support
    # - Image extraction failures
```

## Logging

Enable detailed logging to diagnose issues:

```python
import logging

# Enable debug logging
logging.basicConfig(level=logging.DEBUG)

# Now converter will log detailed information
result = converter.convert(file_content, filename)
```

## Examples

### Example 1: Convert PDF with Images

```python
from unified_markdown_converter import UnifiedMarkdownConverter

converter = UnifiedMarkdownConverter()

with open("report.pdf", "rb") as f:
    result = converter.convert(f.read(), "report.pdf")

if result.success:
    converter.save_markdown(result.markdown_content, "report.md")
    print(f"Report converted with {result.image_count} images")
```

### Example 2: Convert DOCX and Preserve Formatting

```python
from unified_markdown_converter import UnifiedMarkdownConverter

converter = UnifiedMarkdownConverter(output_dir="./converted")

with open("document.docx", "rb") as f:
    result = converter.convert(f.read(), "document.docx")

if result.success:
    path = converter.save_markdown(result.markdown_content, "document.md")
    print(f"Converted to: {path}")
    print(f"Images: {result.images_dir}")
```

### Example 3: Convert Legacy DOC

```python
from unified_markdown_converter import UnifiedMarkdownConverter

converter = UnifiedMarkdownConverter(output_dir="./converted")

with open("legacy_document.doc", "rb") as f:
    result = converter.convert(f.read(), "legacy_document.doc")

if result.success:
    path = converter.save_markdown(result.markdown_content, "legacy_document.md")
    print(f"Converted to: {path}")
    print(f"Images extracted: {result.image_count}")
else:
    print(f"DOC conversion failed: {result.error_message}")
```

### Example 4: Batch Processing with Error Handling

```python
from pathlib import Path
from unified_markdown_converter import UnifiedMarkdownConverter

converter = UnifiedMarkdownConverter(output_dir="./markdown_output")
doc_folder = Path("./documents")

files = (
    list(doc_folder.glob("*.pdf"))
    + list(doc_folder.glob("*.docx"))
    + list(doc_folder.glob("*.doc"))
)

for doc_file in files:
    with open(doc_file, "rb") as f:
        result = converter.convert(f.read(), doc_file.name)

    if result.success:
        converter.save_markdown(result.markdown_content, f"{doc_file.stem}.md")
        print(f"✓ {doc_file.name}")
    else:
        print(f"✗ {doc_file.name}: {result.error_message}")
```

## Troubleshooting

### Issue: `.doc` conversion fails

- Install LibreOffice or OpenOffice and ensure `soffice`, `libreoffice`, or `openoffice` is available in `PATH`.
- On Linux, install LibreOffice with:

```bash
sudo apt-get install libreoffice -y
```

- For text-only fallback, install:

```bash
sudo apt-get install antiword catdoc -y
```

### Issue: `.doc` converted but images are missing

- Confirm LibreOffice/OpenOffice is installed.
- If the converter used `antiword` or `catdoc`, images will not be extracted because those are text-only fallback tools.
- Try opening and saving the file manually as `.docx`, then rerun conversion if the original `.doc` is damaged or very old.

### Issue: Images not extracted from PDF

- Some PDFs store images in complex ways; the converter attempts extraction but may miss some.
- Check the `assets` folder for extracted images.
- Enable logging to see extraction details.

### Issue: Markdown formatting looks wrong

- Some complex formatting may not translate perfectly to Markdown.
- Review the generated Markdown and edit as needed.
- Tables may need adjustment for complex layouts.

### Issue: Out of memory on large files

- Process large files individually instead of batch.
- Consider splitting very large documents before conversion.

### Issue: DOCX images not showing

- Ensure the `assets` folder is in the same directory as the Markdown file.
- Check that image paths in Markdown are relative, for example: `![](assets/image.png)`.

## Advanced Configuration

### Custom Output Directory Structure

```python
converter = UnifiedMarkdownConverter(output_dir="/custom/path")
converter.save_markdown(content, "output.md", output_dir="/another/path")
```

### Handling Multiple Files

```python
from pathlib import Path
from unified_markdown_converter import UnifiedMarkdownConverter

converter = UnifiedMarkdownConverter()

files = ["doc1.pdf", "doc2.docx", "doc3.doc"]

for filename in files:
    with open(filename, "rb") as f:
        result = converter.convert(f.read(), filename)

    if result.success:
        converter.save_markdown(result.markdown_content, f"{Path(filename).stem}.md")
```

## Dependencies

- `pymupdf4llm`: PDF to Markdown conversion
- `PyMuPDF` / `fitz`: PDF processing and image extraction
- `pdf2docx`: PDF to DOCX conversion, if used by your pipeline
- `mammoth`: DOCX to HTML conversion
- `markdownify`: HTML to Markdown conversion
- `pdfplumber`: PDF text extraction with layout
- `ftfy`: Text encoding fixes
- `python-dotenv`: Environment configuration
- `marker-pdf`: Advanced PDF processing, if installed
- `LibreOffice` / `OpenOffice`: full legacy `.doc` conversion support
- `antiword` / `catdoc`: optional text-only `.doc` fallback

## License

This converter maintains compatibility with the existing codebase and is designed for integration with Azure Functions and Cosmos DB.

## Support & Updates

For issues or enhancements:

1. Check the troubleshooting section above.
2. Enable logging for diagnostic information.
3. Review error messages in `ConversionResult`.
4. Check image extraction logs and the generated `assets` folder.
5. For `.doc` issues, verify LibreOffice/OpenOffice installation and availability in `PATH`.

---

**Version**: 2.1 (Unified + Legacy DOC Support)  
**Status**: Production Ready  
**Last Updated**: 2026-07-03

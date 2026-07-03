"""
Example usage of the Unified Markdown Converter
Demonstrates conversion of PDF, DOCX, and DOC files to Markdown with image preservation
"""

import os
from pathlib import Path
from unified_markdown_converter_with_doc_support import UnifiedMarkdownConverter


def example_convert_file(input_file_path: str, output_dir: str = None):
    """
    Convert a PDF, DOCX, or DOC file to Markdown
    
    Args:
        input_file_path: Path to the PDF or DOCX file
        output_dir: Output directory (optional)
    """
    
    # Initialize converter
    converter = UnifiedMarkdownConverter(output_dir=output_dir)
    
    # Read file
    with open(input_file_path, 'rb') as f:
        file_content = f.read()
    
    filename = os.path.basename(input_file_path)
    
    print(f"\n{'='*60}")
    print(f"Converting: {filename}")
    print(f"{'='*60}")
    
    # Convert file
    result = converter.convert(file_content, filename)
    
    if result.success:
        print(f"✓ Conversion successful!")
        print(f"  - Markdown size: {len(result.markdown_content)} characters")
        print(f"  - Images extracted: {result.image_count}")
        if result.images_dir:
            print(f"  - Images saved to: {result.images_dir}")
        
        # Save markdown to file
        output_filename = Path(filename).stem + ".md"
        output_path = converter.save_markdown(
            result.markdown_content,
            output_filename,
            converter.output_dir
        )
        print(f"  - Markdown saved to: {output_path}")
        
        # Show preview
        preview_lines = result.markdown_content.split('\n')[:20]
        print(f"\nPreview (first 20 lines):")
        print("-" * 60)
        print('\n'.join(preview_lines))
        print("-" * 60)
        
        return output_path, result.images_dir
    else:
        print(f"✗ Conversion failed!")
        print(f"  Error: {result.error_message}")
        return None, None


def batch_convert(input_directory: str, output_directory: str = None):
    """
    Convert all PDF, DOCX, and DOC files in a directory
    
    Args:
        input_directory: Directory containing PDF/DOCX/DOC files
        output_directory: Output directory for converted files
    """
    
    converter = UnifiedMarkdownConverter(output_dir=output_directory)
    
    input_dir = Path(input_directory)
    if not input_dir.exists():
        print(f"Error: Input directory '{input_directory}' does not exist")
        return
    
    # Find all PDF, DOCX, and DOC files
    files_to_convert = (
        list(input_dir.glob('*.pdf'))
        + list(input_dir.glob('*.docx'))
        + list(input_dir.glob('*.doc'))
    )
    
    if not files_to_convert:
        print(f"No PDF, DOCX, or DOC files found in '{input_directory}'")
        return
    
    print(f"\nFound {len(files_to_convert)} files to convert")
    
    results = {
        'successful': [],
        'failed': []
    }
    
    for file_path in files_to_convert:
        try:
            with open(file_path, 'rb') as f:
                file_content = f.read()
            
            result = converter.convert(file_content, file_path.name)
            
            if result.success:
                output_path = converter.save_markdown(
                    result.markdown_content,
                    file_path.stem + ".md",
                    converter.output_dir
                )
                results['successful'].append({
                    'filename': file_path.name,
                    'output': output_path,
                    'images': result.image_count
                })
                print(f"✓ {file_path.name} -> {Path(output_path).name} ({result.image_count} images)")
            else:
                results['failed'].append({
                    'filename': file_path.name,
                    'error': result.error_message
                })
                print(f"✗ {file_path.name} - Error: {result.error_message}")
        
        except Exception as e:
            results['failed'].append({
                'filename': file_path.name,
                'error': str(e)
            })
            print(f"✗ {file_path.name} - Exception: {e}")
    
    # Summary
    print(f"\n{'='*60}")
    print(f"Conversion Summary")
    print(f"{'='*60}")
    print(f"Successful: {len(results['successful'])}")
    print(f"Failed: {len(results['failed'])}")
    print(f"Output directory: {converter.output_dir}")
    
    return results


if __name__ == "__main__":
    # Example 1: Convert a single file
    # Uncomment and modify the path to test with your file
    example_convert_file("Ansarif_Resume.doc", "./output")
    # example_convert_file("path/to/your/file.docx")
    
    # Example 2: Batch convert files from a directory
    # Uncomment and modify the path to test with your directory
    # batch_convert("path/to/documents", output_directory="path/to/output")
    print("Unified Markdown Converter - Usage Examples")

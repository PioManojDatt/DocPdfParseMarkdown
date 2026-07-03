import logging
from azure.core.exceptions import ResourceNotFoundError
from unified_markdown_converter_with_doc_support import UnifiedMarkdownConverter

# Initialize the unified converter
_converter = UnifiedMarkdownConverter()

def get_file_markdown_content(filename: str, file_client: bytes, output_dir: str = None):
    """
    Universal converter for PDF and DOCX files to Markdown with image preservation
    
    Args:
        filename: Original filename (used to detect file type)
        file_client: File client object with download_file() method
        output_dir: Output directory for converted files and images
    
    Returns:
        Dictionary with markdown content and image information
    
    Raises:
        ResourceNotFoundError: If file not found or conversion fails
    """
    try:
        # Read the file content
        download = file_client.download_file()
        download_content = download.readall()
        
        # Convert using unified converter
        result = _converter.convert(download_content, filename)
        
        if not result.success:
            raise ResourceNotFoundError(f'Conversion failed: {result.error_message}')
        
        return {
            'markdown_content': result.markdown_content,
            'images_dir': result.images_dir,
            'image_count': result.image_count,
            'filename': filename
        }
    
    except ResourceNotFoundError as re:
        logging.error(f"The specified blob does not exist.: {re}")
        raise ResourceNotFoundError(f'The specified blob does not exist. {re}: {filename}')
    except Exception as e:
        logging.error(f"Exception in processing file: {e}")
        raise ResourceNotFoundError(f'Exception in processing file: {e}: {filename}')


def get_pdf_file_markdown_content(filename: str, file_client: bytes):
    """
    Convert PDF to Markdown with image preservation
    
    Args:
        filename: PDF filename
        file_client: File client object with download_file() method
    
    Returns:
        Markdown content as string
    """
    result = get_file_markdown_content(filename, file_client)
    return result['markdown_content']


def get_word_file_markdown_content(filename: str, file_client: bytes):
    """
    Convert DOCX to Markdown with image preservation
    
    Args:
        filename: DOCX filename
        file_client: File client object with download_file() method
    
    Returns:
        Markdown content as string
    """
    result = get_file_markdown_content(filename, file_client)
    return result['markdown_content']

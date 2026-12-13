import os
import json
import hashlib
import pdfplumber
import docx
from io import BytesIO
from googleapiclient.http import MediaIoBaseDownload
from src.logger import logger
from src.clients import get_drive_client

CACHE_DIR = ".knowledge_cache"
META_FILE = os.path.join(CACHE_DIR, "meta.json")
TEXT_FILE = os.path.join(CACHE_DIR, "parsed_text.txt")

def generate_metadata_hash(files_metadata: list) -> str:
    """
    Generate an MD5 hash representing the state of the Drive folder based on modified times.
    """
    # Sort by ID to ensure consistent hashing regardless of list order
    sorted_files = sorted(files_metadata, key=lambda x: x['id'])
    # Extract only relevant fields for caching logic to prevent unnecessary invalidation
    relevant_meta = [{"id": f["id"], "modifiedTime": f.get("modifiedTime")} for f in sorted_files]
    meta_string = json.dumps(relevant_meta, sort_keys=True)
    return hashlib.md5(meta_string.encode('utf-8')).hexdigest()

def list_drive_files(service, folder_id: str) -> list:
    """
    List PDF and Word files in the specified Drive folder.
    """
    query = (
        f"'{folder_id}' in parents and trashed = false and "
        "(mimeType = 'application/pdf' or "
        "mimeType = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')"
    )
    results = service.files().list(
        q=query,
        fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
        pageSize=100
    ).execute()
    return results.get('files', [])

def download_drive_file(service, file_id: str) -> BytesIO:
    """
    Download a file from Google Drive into memory.
    """
    request = service.files().get_media(fileId=file_id)
    fh = BytesIO()
    downloader = MediaIoBaseDownload(fh, request)
    done = False
    while done is False:
        status, done = downloader.next_chunk()
    fh.seek(0)
    return fh

def parse_pdf(file_stream: BytesIO) -> str:
    """
    Extract text from a PDF file stream using pdfplumber.
    """
    text = []
    with pdfplumber.open(file_stream) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text.append(page_text)
    return "\n".join(text)

def parse_docx(file_stream: BytesIO) -> str:
    """
    Extract text from a Word document stream using python-docx.
    """
    doc = docx.Document(file_stream)
    text = [paragraph.text for paragraph in doc.paragraphs if paragraph.text]
    return "\n".join(text)

def load_knowledge_base() -> tuple[str, bool]:
    """
    Main knowledge loader.
    Downloads and parses all supported documents in the configured Google Drive folder.
    Uses local cache if Drive metadata hasn't changed.
    
    Returns:
        tuple: (concatenated_text: str, total_failure: bool)
    """
    folder_id = os.getenv('DRIVE_FOLDER_ID')
    if not folder_id:
        logger.error("DRIVE_FOLDER_ID is not set in environment variables.")
        return "", True
        
    try:
        service = get_drive_client()
        files = list_drive_files(service, folder_id)
    except Exception as e:
        logger.error(f"Failed to list files in Google Drive folder {folder_id}.", exc_info=True)
        return "", True

    if not files:
        logger.warning(f"No PDF or Word documents found in Google Drive folder {folder_id}.")
        return "", True

    current_meta_hash = generate_metadata_hash(files)
    
    # Check cache
    if os.path.exists(META_FILE) and os.path.exists(TEXT_FILE):
        try:
            with open(META_FILE, 'r', encoding='utf-8') as f:
                cached_meta = json.load(f)
            if cached_meta.get('hash') == current_meta_hash:
                logger.info("Knowledge base cache hit. Loading parsed text from cache.")
                with open(TEXT_FILE, 'r', encoding='utf-8') as f:
                    return f.read(), False
        except Exception as e:
            logger.warning("Failed to read knowledge cache. Proceeding to fetch from Drive.", exc_info=True)

    logger.info("Knowledge base cache miss or invalid. Fetching and parsing from Drive.")
    
    concatenated_text = []
    successful_docs = 0
    
    for file in files:
        file_id = file.get('id')
        file_name = file.get('name')
        mime_type = file.get('mimeType')
        
        logger.info(f"Processing knowledge document: {file_name}")
        
        try:
            file_stream = download_drive_file(service, file_id)
            
            if mime_type == 'application/pdf':
                extracted_text = parse_pdf(file_stream)
            elif mime_type == 'application/vnd.openxmlformats-officedocument.wordprocessingml.document':
                extracted_text = parse_docx(file_stream)
            else:
                logger.warning(f"Unsupported file type for {file_name}: {mime_type}")
                continue
                
            if extracted_text and extracted_text.strip():
                concatenated_text.append(f"--- Document: {file_name} ---\n{extracted_text.strip()}\n")
                successful_docs += 1
            else:
                logger.warning(f"No text extracted from document: {file_name}")
                
        except Exception as e:
            logger.error(f"Partial document parsing failure: Failed to process document {file_name}", exc_info=True)
            continue
            
    if successful_docs == 0:
        logger.error("Total document parsing failure: Could not parse any knowledge documents.")
        return "", True
        
    final_text = "\n".join(concatenated_text)
    
    # Save to cache
    os.makedirs(CACHE_DIR, exist_ok=True)
    try:
        with open(TEXT_FILE, 'w', encoding='utf-8') as f:
            f.write(final_text)
        with open(META_FILE, 'w', encoding='utf-8') as f:
            json.dump({'hash': current_meta_hash, 'files': files}, f)
        logger.info("Successfully updated knowledge base cache.")
    except Exception as e:
        logger.error("Failed to write knowledge cache.", exc_info=True)
        
    return final_text, False

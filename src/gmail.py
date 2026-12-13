import base64
import os
from src.logger import logger

REQUIRED_LABELS = ['Agent-Processed', 'Agent-Skipped', 'Agent-Drafted', 'Needs-Human']
LABEL_CACHE = {}

def get_or_create_labels(service) -> dict:
    """
    Fetch all labels from the user's Gmail and cache their internal IDs.
    If any required labels don't exist, create them.
    """
    if LABEL_CACHE:
        return LABEL_CACHE

    try:
        results = service.users().labels().list(userId='me').execute()
        labels = results.get('labels', [])
        
        existing_labels = {label['name']: label['id'] for label in labels}
        
        for label_name in REQUIRED_LABELS:
            if label_name in existing_labels:
                LABEL_CACHE[label_name] = existing_labels[label_name]
            else:
                logger.info(f"Gmail label '{label_name}' not found. Creating it...")
                label_object = {
                    'name': label_name,
                    'labelListVisibility': 'labelShow',
                    'messageListVisibility': 'show'
                }
                created_label = service.users().labels().create(userId='me', body=label_object).execute()
                LABEL_CACHE[label_name] = created_label['id']
                logger.info(f"Successfully created label '{label_name}' with ID {created_label['id']}")
                
        return LABEL_CACHE
    except Exception as e:
        logger.error("Failed to fetch or create Gmail labels.", exc_info=True)
        raise e

def query_threads(service, window_hours=24) -> list:
    """
    Find threads matching the query: newer_than:{window_hours}h -label:Agent-Processed
    """
    query = f"newer_than:{window_hours}h -label:Agent-Processed"
    logger.info(f"Querying Gmail for threads: {query}")
    try:
        results = service.users().threads().list(userId='me', q=query).execute()
        threads = results.get('threads', [])
        logger.info(f"Found {len(threads)} thread(s) matching query.")
        return threads
    except Exception as e:
        logger.error("Failed to query Gmail threads.", exc_info=True)
        return []

def get_thread_details(service, thread_id: str) -> dict:
    """
    Fetch full thread details. 
    Returns None if a draft already exists in the thread to prevent collision.
    """
    try:
        thread = service.users().threads().get(userId='me', id=thread_id).execute()
        
        # Guard: Check if draft exists in this thread
        for message in thread.get('messages', []):
            if 'DRAFT' in message.get('labelIds', []):
                logger.info(f"Thread {thread_id} already contains a draft. Skipping entirely.")
                return None
                
        return thread
    except Exception as e:
        logger.error(f"Failed to get thread details for {thread_id}.", exc_info=True)
        raise e

def _extract_plain_text_body(parts: list) -> str:
    """
    Recursively extract plain text body from email multipart payloads.
    """
    body = ""
    for part in parts:
        if part.get('mimeType') == 'text/plain':
            data = part.get('body', {}).get('data')
            if data:
                body += base64.urlsafe_b64decode(data).decode('utf-8')
        elif 'parts' in part:
            body += _extract_plain_text_body(part['parts'])
    return body

def extract_message_content(thread: dict) -> tuple[str, str, str]:
    """
    Parse thread messages to identify the unread message requiring a response.
    Finds the last unread message (or falls back to the last message).
    
    Returns:
        tuple: (message_id, subject, plain_text_body)
    """
    messages = thread.get('messages', [])
    if not messages:
        return None, None, None

    # Identify the target message (prefer the last unread message)
    target_message = None
    for msg in reversed(messages):
        if 'UNREAD' in msg.get('labelIds', []):
            target_message = msg
            break
            
    if not target_message:
        target_message = messages[-1]

    message_id = target_message['id']
    payload = target_message.get('payload', {})
    
    # Extract subject
    subject = "No Subject"
    headers = payload.get('headers', [])
    for header in headers:
        if header['name'].lower() == 'subject':
            subject = header['value']
            break
            
    # Extract body
    body = ""
    if payload.get('mimeType') == 'text/plain':
        data = payload.get('body', {}).get('data')
        if data:
            body = base64.urlsafe_b64decode(data).decode('utf-8')
    elif 'parts' in payload:
        body = _extract_plain_text_body(payload['parts'])
        
    return message_id, subject, body

def apply_labels_to_thread(service, thread_id: str, label_names: list):
    """
    Apply the specified label names to a thread. 
    Ensures labels are cached/created first.
    """
    if not LABEL_CACHE:
        get_or_create_labels(service)
        
    label_ids = [LABEL_CACHE[name] for name in label_names if name in LABEL_CACHE]
    
    if not label_ids:
        logger.warning(f"No valid label IDs found for {label_names}")
        return
        
    try:
        service.users().threads().modify(
            userId='me',
            id=thread_id,
            body={'addLabelIds': label_ids}
        ).execute()
        logger.info(f"Successfully applied labels {label_names} to thread {thread_id}")
    except Exception as e:
        logger.error(f"Failed to apply labels {label_names} to thread {thread_id}.", exc_info=True)
        raise e

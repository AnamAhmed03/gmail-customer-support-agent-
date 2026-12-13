import os
import base64
import email
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid
from src.logger import logger
from src.gmail import apply_labels_to_thread

ANSWER_NOT_FOUND_SIGNAL = "ANSWER_NOT_FOUND"

DRAFTING_SYSTEM_PROMPT = """
You are a customer support agent. Your job is to write a reply to the customer's email.

STRICT RULES:
1. Answer using ONLY the knowledge documents provided below. Do not use any outside knowledge.
2. If the answer to the customer's question is NOT contained in the provided documents, respond with exactly this string and nothing else: ANSWER_NOT_FOUND
3. Do not invent, assume, or extrapolate any facts not present in the documents.
4. Do not include any AI disclaimer, signature, or indication that you are an AI.
5. Write in a respectful, professional tone — even if the customer's email is angry or escalatory.
6. Reply only with the body of the email. Do not include a subject line, greeting header, or sign-off unless it flows naturally from the documents.
"""

def build_drafting_prompt(knowledge_text: str, subject: str, email_body: str) -> str:
    return (
        f"=== KNOWLEDGE DOCUMENTS ===\n{knowledge_text}\n\n"
        f"=== CUSTOMER EMAIL ===\n"
        f"Subject: {subject}\n\n"
        f"{email_body}"
    )

def call_drafting_llm(groq_client, knowledge_text: str, subject: str, email_body: str) -> str:
    """
    Call the stronger Groq model to draft a reply.
    Returns the raw LLM output string.
    """
    model = os.getenv('DRAFT_MODEL', 'llama-3.3-70b-versatile')
    user_prompt = build_drafting_prompt(knowledge_text, subject, email_body)

    response = groq_client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": DRAFTING_SYSTEM_PROMPT.strip()},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.3,
        max_tokens=1024
    )
    return response.choices[0].message.content.strip()

def is_answer_not_found(output: str) -> bool:
    """
    Check if the LLM signaled it cannot answer.
    """
    return ANSWER_NOT_FOUND_SIGNAL.lower() in output.lower()

def _get_last_message_headers(thread: dict) -> tuple[str, str, str]:
    """
    Extract the Message-ID, From, and Subject from the last message in a thread.
    Needed to construct a proper RFC 2822 reply referencing the thread.
    """
    messages = thread.get('messages', [])
    if not messages:
        return None, None, "No Subject"

    last_message = messages[-1]
    headers = last_message.get('payload', {}).get('headers', [])
    header_map = {h['name'].lower(): h['value'] for h in headers}

    message_id = header_map.get('message-id')
    sender = header_map.get('from')
    subject = header_map.get('subject', 'No Subject')

    return message_id, sender, subject

def create_gmail_draft(gmail_service, thread: dict, draft_body: str) -> str:
    """
    Creates a Gmail draft in the thread using the Gmail API.
    Formats the message as RFC 2822, referencing the last message for proper threading.

    Returns the created draft's ID.
    """
    thread_id = thread['id']
    in_reply_to_msg_id, original_sender, subject = _get_last_message_headers(thread)

    # Compose the RFC 2822 reply
    mime_msg = MIMEText(draft_body, 'plain', 'utf-8')

    # Add Re: prefix if not already present
    reply_subject = subject if subject.lower().startswith('re:') else f"Re: {subject}"
    mime_msg['Subject'] = reply_subject
    mime_msg['To'] = original_sender or ''
    mime_msg['Date'] = formatdate(localtime=True)
    mime_msg['Message-ID'] = make_msgid()

    if in_reply_to_msg_id:
        mime_msg['In-Reply-To'] = in_reply_to_msg_id
        mime_msg['References'] = in_reply_to_msg_id

    raw_message = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode('utf-8')

    draft = gmail_service.users().drafts().create(
        userId='me',
        body={
            'message': {
                'raw': raw_message,
                'threadId': thread_id
            }
        }
    ).execute()

    return draft['id']

def handle_drafting(gmail_service, groq_client, thread: dict, subject: str,
                    email_body: str, knowledge_text: str, knowledge_failed: bool):
    """
    Executes the full drafting flow for a thread that has passed triage.

    - If knowledge_failed is True: skip LLM entirely and flag as Needs-Human.
    - Otherwise: call LLM, validate output, create draft or flag as Needs-Human.
    """
    thread_id = thread['id']

    # Total knowledge failure fallback — no LLM call
    if knowledge_failed:
        logger.warning(f"Thread {thread_id}: Knowledge base failed to load. Flagging as Needs-Human.")
        apply_labels_to_thread(gmail_service, thread_id, ['Needs-Human', 'Agent-Processed'])
        return

    try:
        logger.info(f"Thread {thread_id}: Calling drafting LLM...")
        raw_output = call_drafting_llm(groq_client, knowledge_text, subject, email_body)
    except Exception as e:
        logger.error(f"Thread {thread_id}: Drafting LLM call failed.", exc_info=True)
        apply_labels_to_thread(gmail_service, thread_id, ['Needs-Human', 'Agent-Processed'])
        return

    # Hallucination guard — output validation
    if not raw_output or is_answer_not_found(raw_output):
        logger.info(f"Thread {thread_id}: LLM returned ANSWER_NOT_FOUND. Flagging as Needs-Human.")
        apply_labels_to_thread(gmail_service, thread_id, ['Needs-Human', 'Agent-Processed'])
        return

    # Create Gmail draft
    try:
        draft_id = create_gmail_draft(gmail_service, thread, raw_output)
        logger.info(f"Thread {thread_id}: Draft created successfully (draft_id={draft_id}).")
        apply_labels_to_thread(gmail_service, thread_id, ['Agent-Drafted', 'Agent-Processed'])
    except Exception as e:
        logger.error(f"Thread {thread_id}: Failed to create Gmail draft.", exc_info=True)
        apply_labels_to_thread(gmail_service, thread_id, ['Needs-Human', 'Agent-Processed'])

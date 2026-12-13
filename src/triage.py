import os
import json
from src.logger import logger
from src.gmail import apply_labels_to_thread

TRIAGE_SYSTEM_PROMPT = """
You are an email triage assistant. Your job is to classify incoming emails into one of two categories: 'CUSTOMER_QUERY' or 'SKIP'.

Classification Rules:
- SKIP: Newsletters, marketing campaigns, automated receipts/invoices, system notifications, calendar invites, internal team emails, no-reply addresses with no actionable question.
- CUSTOMER_QUERY: Any email asking a question, requesting support, seeking clarification, or requiring a response grounded in company knowledge.

You must output your response in strict JSON format. Do not include any markdown formatting, backticks, or other text outside the JSON object.
Format: {"classification": "CUSTOMER_QUERY" | "SKIP", "reason": "A brief 1-sentence reason for this classification."}
"""

def triage_email(groq_client, subject: str, body: str) -> dict:
    """
    Call the Groq API to triage the email. Expects strict JSON output.
    Body is truncated to stay within the free-tier TPM limit of llama-3.1-8b-instant.
    """
    model = os.getenv('TRIAGE_MODEL', 'llama-3.1-8b-instant')

    # Truncate body to ~3,000 characters (~750 tokens) to stay well within
    # the 6,000 TPM free-tier limit (system prompt + response consume the rest)
    MAX_BODY_CHARS = 3000
    if len(body) > MAX_BODY_CHARS:
        body = body[:MAX_BODY_CHARS] + "\n[... email truncated for length ...]"

    user_prompt = f"Subject: {subject}\n\nBody:\n{body}"
    
    try:
        response = groq_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": TRIAGE_SYSTEM_PROMPT.strip()},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"},
            temperature=0.0, # Deterministic classification
            max_tokens=150
        )
        
        result_content = response.choices[0].message.content
        result_json = json.loads(result_content)
        
        classification = result_json.get('classification', 'SKIP')
        reason = result_json.get('reason', 'No reason provided.')
        
        return {'classification': classification, 'reason': reason}
    except Exception as e:
        logger.error("Failed to call Groq API for triage or failed to parse JSON.", exc_info=True)
        return {'classification': 'ERROR', 'reason': str(e)}

def handle_triage(gmail_service, groq_client, thread_id: str, subject: str, body: str) -> bool:
    """
    Executes the triage flow.
    Returns:
        bool: True if CUSTOMER_QUERY (should proceed to drafting), False otherwise.
    """
    logger.info(f"Triaging thread {thread_id}...")
    triage_result = triage_email(groq_client, subject, body)
    
    classification = triage_result.get('classification')
    reason = triage_result.get('reason')
    
    logger.info(f"Triage result for {thread_id}: {classification} - {reason}")
    
    if classification == 'SKIP':
        apply_labels_to_thread(gmail_service, thread_id, ['Agent-Skipped', 'Agent-Processed'])
        return False
    elif classification == 'CUSTOMER_QUERY':
        # Thread passes triage. Do not apply labels yet; allow Drafting Engine to handle success/failure state.
        return True
    else:
        # Fallback for unexpected LLM output or API failure
        logger.warning(f"Unexpected triage classification for {thread_id}: {classification}. Flagging for human review.")
        apply_labels_to_thread(gmail_service, thread_id, ['Needs-Human', 'Agent-Processed'])
        return False

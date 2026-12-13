import os
import time
import sys
from dotenv import load_dotenv

from src.logger import logger
from src.clients import get_gmail_client, get_groq_client
from src.knowledge import load_knowledge_base
from src.gmail import (
    get_or_create_labels,
    query_threads,
    get_thread_details,
    extract_message_content,
    apply_labels_to_thread
)
from src.triage import handle_triage
from src.drafting import handle_drafting

# Load .env for local development (no-op in GitHub Actions where env vars are injected)
load_dotenv()

# ---------------------------------------------------------------------------
# Exponential backoff retry decorator
# ---------------------------------------------------------------------------
def retry_with_backoff(func, max_attempts=3, base_delay=2):
    """
    Retry a callable up to max_attempts times with exponential backoff.
    Designed for transient Groq API rate limits and timeouts.
    Raises the last exception if all attempts fail.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            return func()
        except Exception as e:
            if attempt == max_attempts:
                logger.error(f"All {max_attempts} retry attempts failed.", exc_info=True)
                raise e
            delay = base_delay ** attempt
            logger.warning(f"Attempt {attempt} failed: {e}. Retrying in {delay}s...")
            time.sleep(delay)


# ---------------------------------------------------------------------------
# Main agent entrypoint
# ---------------------------------------------------------------------------
def main():
    # ---- Counters ----
    stats = {
        "total_fetched": 0,
        "skipped_existing_draft": 0,
        "skipped_no_content": 0,
        "triage_skip": 0,
        "drafted": 0,
        "needs_human": 0,
        "errors": 0
    }

    window_hours = int(os.getenv('GMAIL_QUERY_WINDOW_HOURS', 24))

    # ---- Authenticate — hard fail on auth errors ----
    logger.info("Initialising API clients...")
    gmail_service = get_gmail_client()
    groq_client = get_groq_client()

    # ---- Ensure required Gmail labels exist ----
    logger.info("Ensuring Gmail labels exist...")
    get_or_create_labels(gmail_service)

    # ---- Load knowledge base ----
    logger.info("Loading knowledge base from Google Drive...")
    knowledge_text, knowledge_failed = load_knowledge_base()
    if knowledge_failed:
        logger.warning("Knowledge base failed to load. All CUSTOMER_QUERY threads will be flagged as Needs-Human.")

    # ---- Fetch candidate threads ----
    threads = query_threads(gmail_service, window_hours)
    stats["total_fetched"] = len(threads)

    if not threads:
        logger.info("No new threads to process. Exiting.")
        _log_summary(stats)
        return

    # ---- Process each thread ----
    for thread_stub in threads:
        thread_id = thread_stub['id']

        try:
            # Fetch full thread & guard against existing drafts
            thread = get_thread_details(gmail_service, thread_id)
            if thread is None:
                # Thread has an existing draft — skip without labelling
                stats["skipped_existing_draft"] += 1
                continue

            # Extract the target message content
            message_id, subject, body = extract_message_content(thread)
            if not subject and not body:
                logger.warning(f"Thread {thread_id}: Could not extract message content. Skipping.")
                stats["skipped_no_content"] += 1
                continue

            # ---- Triage ----
            def _triage():
                return handle_triage(gmail_service, groq_client, thread_id, subject, body)

            is_customer_query = retry_with_backoff(_triage)

            if not is_customer_query:
                # handle_triage already applied labels for SKIP / error cases
                stats["triage_skip"] += 1
                continue

            # ---- Drafting ----
            def _draft():
                return handle_drafting(
                    gmail_service,
                    groq_client,
                    thread,
                    subject,
                    body,
                    knowledge_text,
                    knowledge_failed
                )

            retry_with_backoff(_draft)

            # Determine outcome for stats by inspecting which labels were applied
            # (handle_drafting applies labels internally; we infer from thread re-fetch)
            thread_after = gmail_service.users().threads().get(
                userId='me', id=thread_id, format='minimal'
            ).execute()
            applied_label_ids = set()
            for msg in thread_after.get('messages', []):
                applied_label_ids.update(msg.get('labelIds', []))

            from src.gmail import LABEL_CACHE
            if LABEL_CACHE.get('Agent-Drafted') in applied_label_ids:
                stats["drafted"] += 1
            else:
                stats["needs_human"] += 1

        except Exception as e:
            # Thread-level failure: log and continue. Do NOT apply Agent-Processed
            # so this thread is retried on the next hourly run.
            logger.error(
                f"Unrecoverable error processing thread {thread_id}. "
                f"It will be retried next run.",
                exc_info=True
            )
            stats["errors"] += 1
            continue

    _log_summary(stats)


def _log_summary(stats: dict):
    logger.info(
        "Agent run complete.",
        extra={
            "extra_data": {
                "summary": {
                    "total_fetched": stats["total_fetched"],
                    "skipped_existing_draft": stats["skipped_existing_draft"],
                    "skipped_no_content": stats["skipped_no_content"],
                    "triage_skip": stats["triage_skip"],
                    "drafted": stats["drafted"],
                    "needs_human": stats["needs_human"],
                    "errors": stats["errors"]
                }
            }
        }
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # Catastrophic failure (auth, config) — exit non-zero to alert GitHub Actions
        logger.critical(f"Catastrophic agent failure: {e}", exc_info=True)
        sys.exit(1)

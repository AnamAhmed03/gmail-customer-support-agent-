# Implementation Tasks: Gmail Customer Support Agent

## Phase 1: Project Setup & Infrastructure
- [x] Initialize Python environment and create `requirements.txt` (dependencies: `google-api-python-client`, `google-auth-oauthlib`, `groq`, `pdfplumber` or `PyPDF2`, `python-docx`).
- [x] Create the GitHub Actions workflow file (`.github/workflows/agent.yml`) with the hourly cron schedule.
- [x] Configure GitHub Actions to use `actions/cache` for the `.knowledge_cache` directory.
- [x] Set up environment variable mapping in the workflow for secrets (`GOOGLE_*`, `GROQ_API_KEY`) and variables (`DRIVE_FOLDER_ID`, models).
- [x] Implement a structured JSON logging utility that redacts sensitive email body content.

## Phase 2: Authentication & Integrations
- [x] Implement Google OAuth 2.0 credential loading using the refresh token from environment variables.
- [x] Handle token refresh failures by throwing a hard exception (to fail the GitHub Action and notify the admin).
- [x] Initialize the Gmail API client (`https://www.googleapis.com/auth/gmail.modify` scope).
- [x] Initialize the Google Drive API client (`https://www.googleapis.com/auth/drive.readonly` scope).
- [x] Initialize the Groq API client using the provided API key.

## Phase 3: Knowledge Base Retrieval & Parsing
- [x] Implement function to list files in the specified `DRIVE_FOLDER_ID`.
- [x] Implement MD5 hash generation for Drive files based on their `modifiedTime`.
- [x] Implement PDF parsing function to extract plain text from `.pdf` files.
- [x] Implement Word parsing function to extract plain text from `.docx` files.
- [x] Create the main knowledge loader function to concatenate text from all successfully parsed documents.
- [x] Implement error handling for partial document parsing failures (log and continue).
- [x] Implement error handling for total document parsing failure (set a global flag to fail open).

## Phase 4: Gmail Querying & Thread Filtering
- [x] Implement function to fetch and cache internal Gmail label IDs for `Agent-Processed`, `Agent-Skipped`, `Agent-Drafted`, and `Needs-Human` (create them if they don't exist).
- [x] Implement query function to find threads matching `newer_than:24h -label:Agent-Processed`.
- [x] Implement function to fetch full thread details and check for any existing drafts (if draft exists, skip entirely).
- [x] Implement logic to parse thread messages and identify the unread message(s) requiring response (extract subject and plain-text body).
- [x] Implement a utility function to apply/remove Gmail labels on a given thread.

## Phase 5: Triage Engine
- [x] Construct the system prompt for the Groq `llama-3.1-8b-instant` triage model.
- [x] Implement the triage API call expecting strict JSON output: `{"classification": "CUSTOMER_QUERY|SKIP", "reason": "..."}`.
- [x] Implement triage flow: if `SKIP`, apply `Agent-Skipped` and `Agent-Processed` labels.
- [x] Implement triage flow: if `CUSTOMER_QUERY`, pass the thread to the Drafting Engine.

## Phase 6: Drafting Engine & Hallucination Guard
- [x] Construct the system prompt for the Groq `llama-3.3-70b-versatile` drafting model, including the concatenated knowledge base, thread context, and strict `ANSWER_NOT_FOUND` instructions.
- [x] Implement the drafting API call.
- [x] Implement output validation to check if the response equals or contains `ANSWER_NOT_FOUND`.
- [x] Implement draft creation logic: format an RFC 2822 email referencing the last message in the thread and call `users.drafts.create`.
- [x] Implement drafting success flow: apply `Agent-Drafted` and `Agent-Processed` labels.
- [x] Implement hallucination guard fallback: if `ANSWER_NOT_FOUND` or invalid output, apply `Needs-Human` and `Agent-Processed` labels.
- [x] Implement total knowledge failure fallback: immediately apply `Needs-Human` without calling the LLM.

## Phase 7: Orchestration & Error Handling
- [x] Develop the main execution loop in `agent.py` tying all phases together.
- [x] Implement exponential backoff retries (max 3 attempts) for Groq API timeouts or rate limits.
- [x] Implement thread-level exception handling to log errors and skip `Agent-Processed` application, allowing the thread to be retried on the next hourly run.
- [x] Consolidate logging counts (processed, skipped, drafted, flagged, errors) at the end of the script.

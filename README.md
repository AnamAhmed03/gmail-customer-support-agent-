# 📬 Email Automation Agent — Gmail Customer Support Bot

An automated Gmail customer support agent that monitors your business inbox, triages incoming emails, and drafts replies grounded exclusively in your company knowledge documents — all without sending a single email autonomously.

Every draft appears as a native Gmail draft inside the conversation thread, ready for human review, editing, and sending.

## ✨ Features

- **Hourly inbox monitoring** via GitHub Actions cron (`0 * * * *`)
- **Smart triage** — distinguishes customer queries from newsletters, receipts, and automated notifications using a lightweight LLM
- **Knowledge-grounded drafting** — replies are generated using only your PDF/Word knowledge documents (no hallucinated facts)
- **Human-in-the-loop** — creates native Gmail drafts in-thread; never sends autonomously
- **Hallucination guard** — flags unanswerable emails as `Needs-Human` instead of inventing answers
- **Zero-infrastructure state** — thread state is tracked entirely via Gmail labels (no database, Redis, or local JSON)
- **Privacy-first** — logs redact email content; credentials live in GitHub Secrets

## 🏗️ Architecture

```
┌─────────────────┐
│ GitHub Actions  │  (cron: hourly)
│  Ubuntu Runner  │
└────────┬────────┘
         │
    ┌────┴────┬──────────────┐
    ▼         ▼              ▼
┌───────┐ ┌──────────┐ ┌──────────┐
│ Gmail │ │ Google   │ │ Groq API │
│ API   │ │ Drive API│ │ (Free)   │
└───────┘ └──────────┘ └──────────┘
```

**Data flow:**
1. GitHub Actions triggers the agent hourly
2. Knowledge documents (PDF/Word) are fetched from a Google Drive folder and cached
3. Gmail is searched for threads matching `newer_than:24h -label:Agent-Processed`
4. Each unread message is triaged: `CUSTOMER_QUERY` or `SKIP`
5. Customer queries are drafted by a stronger LLM using only the knowledge base
6. If the answer isn't in the documents, the thread is labeled `Needs-Human` (no draft created)
7. Successful drafts are created natively in Gmail and labeled `Agent-Drafted`

## 🛠️ Tech Stack

| Layer | Technology |
|-------|------------|
| Language | Python 3.11 |
| Gmail integration | Gmail API (`google-api-python-client`) |
| Knowledge source | Google Drive API |
| LLM provider | Groq (`llama-3.1-8b-instant` for triage, `llama-3.3-70b-versatile` for drafting) |
| Document parsing | `pdfplumber`, `python-docx` |
| Env management | `python-dotenv` |
| Orchestration | GitHub Actions (cron + cache) |

## 📁 Project Structure

```
Email Automation Agent/
├── .github/
│   └── workflows/agent.yml      # GitHub Actions hourly cron
├── .knowledge_cache/            # Cached parsed knowledge documents
├── .env.example                 # Environment variable template
├── .gitignore
├── PRD_Gmail_Customer_Support_Agent.md   # Product requirements
├── requirements.txt
├── README.md
└── src/
    ├── agent.py                 # Main orchestration entry point
    ├── clients.py               # Gmail & Drive API clients
    ├── drafting.py              # LLM drafting logic
    ├── gmail.py                 # Gmail search, labels, draft creation
    ├── knowledge.py             # Knowledge doc fetching & parsing
    ├── logger.py                # Structured (redacted) logging
    └── triage.py                # LLM triage classification
```

## 🚀 Getting Started

### Prerequisites

- Python 3.11+
- A Google Cloud project with Gmail API and Drive API enabled
- OAuth 2.0 credentials (Installed App) for a consumer `@gmail.com` account
- A Groq API key (free tier works)
- A Google Drive folder containing your knowledge documents (PDF/Word)

### 1. Clone the repository

```bash
git clone https://github.com/your-username/email-automation-agent.git
cd email-automation-agent
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

| Variable | Description |
|----------|-------------|
| `GOOGLE_CLIENT_ID` | OAuth client ID from Google Cloud Console |
| `GOOGLE_CLIENT_SECRET` | OAuth client secret |
| `GOOGLE_REFRESH_TOKEN` | OAuth refresh token (obtained once via OAuth flow) |
| `GROQ_API_KEY` | Groq API key |
| `DRIVE_FOLDER_ID` | Google Drive folder ID containing knowledge documents |
| `TRIAGE_MODEL` | (optional) Groq model for triage, default `llama-3.1-8b-instant` |
| `DRAFT_MODEL` | (optional) Groq model for drafting, default `llama-3.3-70b-versatile` |
| `GMAIL_QUERY_WINDOW_HOURS` | (optional) Lookback window, default `24` |

### 4. Run locally

```bash
python src/agent.py
```

### 5. Deploy to GitHub Actions

Push to GitHub and add the following **Repository Secrets** and **Variables** in `Settings > Secrets and variables > Actions`:

**Secrets:**
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REFRESH_TOKEN`
- `GROQ_API_KEY`

**Variables:**
- `DRIVE_FOLDER_ID`

The workflow (`.github/workflows/agent.yml`) runs every hour and can also be triggered manually via `workflow_dispatch`.

## 🏷️ State Management (Gmail Labels)

State is tracked entirely through Gmail labels — no database required.

| Label | Meaning |
|-------|---------|
| `Agent-Processed` | Thread has been evaluated (prevents re-processing) |
| `Agent-Skipped` | Non-customer email (newsletter, receipt, notification) |
| `Agent-Drafted` | A Gmail draft reply was created |
| `Needs-Human` | Agent could not answer from knowledge base |

## 🔒 Security & Privacy

- All credentials are stored in encrypted GitHub Secrets
- The GitHub runner is ephemeral — no email content is persisted after the run
- Logs contain only thread IDs and outcome categories (no customer names or email bodies)
- OAuth scopes are minimal: Gmail modify + Drive readonly (no delete, no Drive write)
- The agent **never sends emails** — all output is a draft for human review

## 📈 Roadmap / Future Work

- Attachment handling (screenshots, PDFs sent by customers)
- Multi-turn conversation support (reopened threads)
- Escalation detection for hostile or legal-threat emails
- Chunked RAG with citation verification if knowledge base grows beyond context limits
- Daily token health-check with Slack/email alerting

## 📄 License

MIT License. See `LICENSE` for details.

---

Built with ❤️ for teams who want AI-assisted support without losing human control.
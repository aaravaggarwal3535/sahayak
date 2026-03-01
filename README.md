# Sahayak — Agentic Bureaucracy Navigator

Sahayak (सहायक, "helper") is a voice-first AI assistant that helps rural Indian citizens navigate government bureaucracy. It uses a **multi-agent LangGraph pipeline** powered by Amazon Bedrock (Claude 3 Haiku) to understand spoken queries, retrieve scheme information, auto-fill government portal forms, and verify identity documents — all through a simple conversational interface.

---

## Architecture

```
┌──────────────┐     REST / SSE      ┌──────────────────────────────────────┐
│  React + Vite │ ◄──────────────────► │  FastAPI  (sahayak.server)           │
│  (frontend/)  │                     │                                      │
└──────────────┘                     │  ┌──────────────────────────────────┐ │
                                     │  │  LangGraph StateGraph            │ │
                                     │  │                                  │ │
                                     │  │  classify (Supervisor)           │ │
                                     │  │      ├── researcher (RAG)        │ │
                                     │  │      ├── doer (Playwright)       │ │
                                     │  │      ├── verifier (Textract)     │ │
                                     │  │      └── clarify                 │ │
                                     │  │  synthesise → response           │ │
                                     │  └──────────────────────────────────┘ │
                                     └──────────────────────────────────────┘
                                          │            │            │
                                    Amazon Bedrock  OpenSearch   DynamoDB
                                    (Claude 3)      (RAG store)  (sessions)
```

### Agents

| Agent | Role | Key Tech |
|---|---|---|
| **Supervisor** | Classifies user intent and routes to the right worker | Bedrock LLM |
| **Researcher** | Answers questions about government schemes via RAG | OpenSearch vector search |
| **Doer** | Auto-fills and submits forms on government portals | Playwright (headless Chromium) |
| **Verifier** | Validates identity documents (Aadhaar, PAN, etc.) | Amazon Textract + fraud-detection ML |

---

## Tech Stack

**Backend:** Python · FastAPI · LangGraph · LangChain · Amazon Bedrock · Playwright  
**Frontend:** React 19 · Vite · Web Speech API (STT/TTS)  
**Infrastructure:** Docker · AWS (Bedrock, DynamoDB, OpenSearch, Textract)

---

## Project Structure

```
sahayak/                  # Python backend
├── server.py             # FastAPI app & REST endpoints
├── graph.py              # LangGraph StateGraph assembly
├── supervisor.py         # Supervisor agent (intent classification + routing)
├── state.py              # Shared Pydantic state model
├── llm.py                # Centralized Bedrock LLM factory
├── agents/
│   ├── researcher.py     # RAG-based Q&A agent
│   ├── doer.py           # Web automation agent
│   └── verifier.py       # Document verification agent
└── automation/
    └── browser.py        # Playwright browser helpers

frontend/                 # React SPA
├── src/
│   ├── components/       # ChatWindow, VoiceInput, FormFillPanel, etc.
│   ├── hooks/            # useSpeechRecognition
│   ├── services/         # API client
│   └── utils/            # TTS helpers

infra/                    # Deployment scripts & IAM policies
```

---

## Getting Started

### Prerequisites

- Python 3.12+
- Node.js 18+
- AWS account with Bedrock access enabled (Claude 3 Haiku)

### 1. Clone & configure

```bash
git clone https://github.com/aaravaggarwal3535/sahayak.git
cd sahayak
```

Create a `.env` file in the project root (see `.env.example` below):

```env
AWS_ACCESS_KEY_ID=<your-key>
AWS_SECRET_ACCESS_KEY=<your-secret>
AWS_DEFAULT_REGION=ap-south-1

BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0

API_HOST=0.0.0.0
API_PORT=8000
CORS_ORIGINS=http://localhost:5173

DYNAMO_TABLE_NAME=sahayak-sessions

OPENSEARCH_ENDPOINT=https://your-opensearch-domain.ap-south-1.es.amazonaws.com
OPENSEARCH_INDEX=sahayak-schemes
```

### 2. Backend

```bash
pip install -r requirements.txt
playwright install chromium
uvicorn sahayak.server:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev          # → http://localhost:5173
```

### 4. Docker (optional)

```bash
docker build -t sahayak .
docker run -p 8000:8000 --env-file .env sahayak
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/chat` | Send a text/voice query, get agent response |
| `POST` | `/upload` | Upload a document for verification |
| `GET` | `/health` | Health check |

---

## Roadmap

- [ ] Wire up OpenSearch vector retriever for Researcher agent
- [ ] Integrate Amazon Textract for Verifier agent
- [ ] Add SageMaker fraud-detection model
- [ ] DynamoDB session persistence
- [ ] Multi-language TTS output (Hindi, Tamil, Bengali)
- [ ] Deploy to AWS App Runner / ECS Fargate

---

## License

MIT

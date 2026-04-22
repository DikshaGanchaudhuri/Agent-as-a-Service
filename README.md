<div align="center">

<br />

# 🤖 Agent as a Service

**A production-ready multi-agent AI system exposed as a REST API.**  
Built with FastAPI · LangGraph · Ollama · Redis — runs entirely on one's own machine.

<br />

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-0.2-FF4B4B?style=flat-square)
![Ollama](https://img.shields.io/badge/Ollama-local-000000?style=flat-square)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?style=flat-square&logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?style=flat-square&logo=docker&logoColor=white)

<br />

</div>

---

## What Is This?

Most AI tools lock you into a chat interface. This project packages a reasoning AI agent behind a standard REST API — so any app, script, or service can send it a task over HTTP and get a structured result back.

The agent doesn't just call an LLM and return text. It **reasons**, decides which tools to use, calls them, evaluates the results, and keeps going until the task is done — just like a human working through a problem step by step.

The LLM runs locally via Ollama.

---

## Architecture

```
Client (curl / app / script)
         │
         │  HTTP  +  JWT Bearer Token
         ▼
┌──────────────────────────────────────────────────────┐
│                   FastAPI Application                │
│          Middleware: auth · logging · CORS           │
├──────────────────────────────────────────────────────┤
│                  Supervisor Agent                    │
│         Reads the task → routes to specialist        │
│                                                      │
│   ┌─────────────────┐  ┌──────────────────────────┐  │
│   │  ResearchAgent  │  │      CoderAgent          │  │
│   │  · web_search   │  │  · python_executor       │  │
│   │  · fetch_url    │  │  · calculate             │  │
│   └─────────────────┘  └──────────────────────────┘  │
│                                                      │
│   ┌─────────────────────────────────────────────┐    │
│   │               SQLAgent                      │    │
│   │   · list_db_tables  ·  sql_query            │    │
│   └─────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────┘
         │                        │
         ▼                        ▼
    Ollama (llama3.2)          Redis
    Local LLM inference    Task store · Memory · Stream buffer
```

---

## Features

| Feature | Details |
|---------|---------|
| **Multi-agent routing** | Supervisor automatically delegates to the best specialist agent |
| **3 specialist agents** | Research, Coder, SQL — each with their own tools and system prompt |
| **9 tools** | Web search, URL reader, Python executor, calculator, SQL query, table inspector, HTTP caller, file reader, datetime |
| **JWT authentication** | Every endpoint is protected — login once, use the token across requests |
| **Redis task store** | Tasks persist across server restarts with automatic TTL expiry |
| **Conversation memory** | Pass a `session_id` to give the agent memory across multiple calls |
| **SSE streaming** | Watch the agent's response appear token by token in real time |
| **Sync + async modes** | Wait for short tasks or fire-and-poll for long ones |
| **Fully local** | No external AI API keys required — runs on your own hardware |
| **Docker ready** | One command brings up the full stack |

---

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| API framework | [FastAPI](https://fastapi.tiangolo.com) | HTTP server, validation, OpenAPI docs |
| Agent framework | [LangGraph](https://langchain-ai.github.io/langgraph) | ReAct reasoning loop, tool orchestration |
| LLM runtime | [Ollama](https://ollama.com) | Runs `llama3.2` locally |
| Task/memory store | [Redis](https://redis.io) | Persistence, streaming buffer, TTL |
| Data validation | [Pydantic v2](https://docs.pydantic.dev) | Request/response schemas |
| Authentication | [python-jose](https://github.com/mpdavis/python-jose) | JWT signing and verification |
| Logging | [structlog](https://www.structlog.org) | Structured, JSON-ready log output |
| Web search | [duckduckgo-search](https://github.com/deedy5/duckduckgo_search) | No API key needed |
| Streaming | [sse-starlette](https://github.com/sysid/sse-starlette) | Server-Sent Events |
| Database | SQLAlchemy + SQLite | SQL agent demo database |

---

## Project Structure

```
agent-as-a-service/
├── app/
│   ├── main.py
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes/
│   │       ├── auth.py
│   │       ├── agent.py
│   │       └── health.py
│   ├── agent/
│   │   ├── graph.py
│   │   ├── tools.py
│   │   └── prompts.py
│   ├── core/
│   │   ├── config.py
│   │   ├── auth.py
│   │   ├── logger.py
│   │   ├── redis_client.py
│   │   ├── task_store.py
│   │   ├── memory.py
│   │   └── stream_buffer.py
│   └── models/
│       └── schemas.py
├── scripts/
│   └── seed_db.py
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_health.py
│   └── test_agent.py
├── uploads/
├── docker-compose.yml
├── Dockerfile
├── Makefile
├── requirements.txt
└── .env.example
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- [Ollama](https://ollama.com/download) installed
- Docker (for Redis — no native install needed)

### 1. Clone and install

```bash
git clone https://github.com/DikshaGanchaudhuri/Agent-as-a-Service.git
cd agent-as-a-service

python -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Open `.env` and set your JWT secret key:
```bash
# Generate a secure key
python -c "import secrets; print(secrets.token_hex(32))"
```

Paste the output as the value of `JWT_SECRET_KEY` in `.env`.

### 3. Start Redis

```bash
docker run -d --name agent-redis -p 6379:6379 redis:7-alpine
```

### 4. Pull the LLM

```bash
ollama pull llama3.2
```

### 5. Seed the demo database

```bash
python scripts/seed_db.py
```

### 6. Run

```bash
make dev
```

Open **http://localhost:8000/docs** to explore the full interactive API.

---

## API Reference

### Authentication

All agent endpoints require a JWT token.

```bash
# 1. Get a token
curl -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=admin&password=secret123"

# 2. Use the token
curl http://localhost:8000/api/v1/agent/... \
  -H "Authorization: Bearer <your_token>"
```

### Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `POST` | `/api/v1/auth/token` | ✗ | Get JWT access token |
| `GET` | `/api/v1/health` | ✗ | Service + dependency health |
| `POST` | `/api/v1/agent/run` | ✓ | Run agent, wait for result |
| `POST` | `/api/v1/agent/run-async` | ✓ | Queue task, get `task_id` |
| `GET` | `/api/v1/agent/stream/{task_id}` | ✓ | Stream tokens via SSE |
| `GET` | `/api/v1/agent/task/{task_id}` | ✓ | Poll async task status |
| `GET` | `/api/v1/agent/tasks` | ✓ | List recent tasks |
| `GET` | `/api/v1/agent/conversation/{session_id}` | ✓ | Get conversation history |
| `DELETE` | `/api/v1/agent/conversation/{session_id}` | ✓ | Clear conversation history |

### Request body

```json
{
  "task": "Search for the latest developments in quantum computing",
  "task_type": "research",
  "agent": "supervisor",
  "session_id": "user-abc-session-1",
  "stream": false,
  "context": {}
}
```

| Field | Options | Default | Description |
|-------|---------|---------|-------------|
| `task` | any string | required | The task for the agent to perform |
| `task_type` | `general` `research` `code` `sql` `summarize` `workflow` | `general` | Hint for the supervisor |
| `agent` | `supervisor` `research` `coder` `sql` | `supervisor` | Force a specific agent or let supervisor decide |
| `session_id` | any string | `null` | Pass the same value across calls to enable memory |
| `stream` | `true` `false` | `false` | Enable SSE streaming (use with `/run-async`) |

---

## Usage Examples

### Research task

```bash
curl -X POST http://localhost:8000/api/v1/agent/run \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "task": "Find the top 3 Python web frameworks in 2025 and compare their performance",
    "agent": "research"
  }'
```

### SQL query

```bash
curl -X POST http://localhost:8000/api/v1/agent/run \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "task": "Show me the top 3 products by total revenue from the sales table",
    "agent": "sql"
  }'
```

### Python execution

```bash
curl -X POST http://localhost:8000/api/v1/agent/run \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "task": "Write and run code to generate the first 15 Fibonacci numbers",
    "agent": "coder"
  }'
```

### Conversation memory

```bash
# Turn 1
curl -X POST http://localhost:8000/api/v1/agent/run \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"task": "My name is Arjun and I am building an AI portfolio project.", "session_id": "session-1"}'

# Turn 2 — agent remembers turn 1
curl -X POST http://localhost:8000/api/v1/agent/run \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"task": "What is my name and what am I building?", "session_id": "session-1"}'
```

### Real-time streaming

```bash
# Step 1 — queue the task with stream: true
TASK_ID=$(curl -s -X POST http://localhost:8000/api/v1/agent/run-async \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"task": "Explain how transformers work in deep learning", "stream": true}' \
  | python -c "import sys,json; print(json.load(sys.stdin)['task_id'])")

# Step 2 — watch tokens arrive live
curl -N "http://localhost:8000/api/v1/agent/stream/$TASK_ID" \
  -H "Authorization: Bearer $TOKEN"
```

---

## Running Tests

```bash
make test
```

Tests mock the agent and Redis — no Ollama or Redis instance needed to run the test suite.

```
tests/test_auth.py    — JWT login, token validation, protected route enforcement
tests/test_health.py  — Health endpoint shape
tests/test_agent.py   — Sync run, async run, task polling, task listing
```

---

## Docker Deployment

Bring up the full stack (API + Redis + Ollama) with one command:

```bash
docker-compose up --build -d

# Pull the model inside the Ollama container
docker exec agent-ollama ollama pull llama3.2
```

Services:

| Service | Port | Description |
|---------|------|-------------|
| API | `8000` | FastAPI application |
| Redis | `6379` | Task store and memory |
| Ollama | `11434` | Local LLM runtime |

---

## Configuration

All configuration is via environment variables in `.env`:

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `llama3.2` | Model to use |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection string |
| `JWT_SECRET_KEY` | — | Secret for signing JWTs — generate with `secrets.token_hex(32)` |
| `JWT_EXPIRE_MINUTES` | `60` | Token lifetime |
| `DEMO_USERS` | `admin:secret123` | Comma-separated `user:pass` pairs |
| `TASK_TTL_SECONDS` | `3600` | How long task results stay in Redis |
| `MEMORY_TTL_SECONDS` | `86400` | How long conversation history is retained |
| `MAX_ITERATIONS` | `10` | Max agent reasoning steps per task |
| `APP_ENV` | `development` | `development` or `production` |
| `SQLITE_DB_PATH` | `./demo.db` | Path to the SQLite demo database |

---

## Available Make Commands

```bash
make dev
make run
make test
make seed-db
make redis-up
make docker-up
make docker-down
make pull-model
```

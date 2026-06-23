# Global Audience Intelligence Agent

## 1. Project overview

The Global Audience Intelligence Agent is a web application that lets marketers ask plain-English questions about global markets and audience reach, and receive AI-powered answers grounded in real population and geography data. It solves the problem digital advertising companies like InMarket face when scoping campaigns: quickly understanding which regions and countries offer the largest addressable audiences before launching media buys.

## 2. Architecture

The application has three layers that communicate in a chain:

- **MCP Server (port 8000)** — A FastAPI microservice that wraps country population and geography data. This is the only layer that calls external data APIs directly. It exposes clean endpoints for country data and region summaries.
- **Agent Backend (port 8001)** — A LangChain-powered AI agent using Ollama (local, free). It receives marketer questions, fetches real data from the MCP server, reasons over the results, and returns strategic answers.
- **Frontend (port 3000)** — A React dashboard chat interface where users type questions and view AI responses.

Data flows: Frontend → Agent Backend → MCP Server → External country data API.

## 3. Prerequisites

- **Python 3.12** (recommended; 3.11+ may work)
- **Node.js 18+**
- **[Ollama](https://ollama.com)** installed locally (free LLM — no API key required)

> **Note:** The original REST Countries v3.1 API has been deprecated. The MCP server attempts v3.1 first, then falls back to [geocoded.me](https://api.geocoded.me) so the app continues to return real country data without any API key.

## 4. Environment variables

Copy the example env file before starting the agent backend:

```bash
cp agent-backend/.env.example agent-backend/.env
```

| Variable | Description |
|----------|-------------|
| `MCP_SERVER_URL` | URL of the MCP server (default: `http://localhost:8000`) |
| `OLLAMA_BASE_URL` | URL of your local Ollama instance (default: `http://localhost:11434`) |
| `OLLAMA_MODEL` | Ollama model name (default: `llama3.2`) |

No paid LLM API key is required — Ollama runs entirely on your machine.

## 5. Setup — step 1: MCP server

Open **Terminal 1**:

```bash
cd mcp-server
python3.12 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --port 8000 --reload
```

Verify: open http://localhost:8000/health — should return `{"status":"ok"}`

## 6. Setup — step 2: Ollama + Agent backend

Install Ollama from [ollama.com](https://ollama.com), then pull the model:

```bash
ollama pull llama3.2
```

Ollama runs automatically in the background after install. If needed, start it manually with `ollama serve`.

Open **Terminal 2**:

```bash
cd agent-backend
cp .env.example .env
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --port 8001 --reload
```

Verify: open http://localhost:8001/health — should return `{"status":"ok"}`

## 7. Setup — step 3: Frontend

Open **Terminal 3**:

```bash
cd frontend
npm install
npm start
```

App opens automatically at http://localhost:3000

## 8. How to use

Open http://localhost:3000, type a question about global markets or click a suggestion button, and the AI agent will answer using real-time data.

All three services must be running simultaneously:
- MCP Server → port 8000
- Agent Backend → port 8001
- Frontend → port 3000

## 9. Example questions

- "Which region has the largest total population?"
- "Compare Europe vs Asia in terms of audience size"
- "What are the top 5 countries by population?"
- "Which countries in South America should we target first?"
- "What is the total reachable population in English-speaking markets?"

## 10. Project structure

```
global-audience-agent/
├── mcp-server/          # FastAPI wrapper for country data (port 8000)
│   ├── main.py
│   └── requirements.txt
├── agent-backend/       # Ollama AI agent (port 8001)
│   ├── main.py
│   ├── requirements.txt
│   ├── .env.example
│   └── .env             # local only — not committed to git
├── frontend/            # React dashboard UI (port 3000)
│   ├── package.json
│   └── src/
├── README.md
├── .env.example
└── .gitignore
```

## 11. Troubleshooting

| Problem | Fix |
|---------|-----|
| `Address already in use` on port 8000/8001 | Service is already running — check http://localhost:8000/health |
| Chat returns an error | Ensure MCP server (8000) and agent backend (8001) are both running |
| `pip install` fails on macOS | Use a virtual environment: `python3.12 -m venv venv` |
| Slow first response | Normal — Ollama loads the model on first use (15–30 seconds) |
| Metrics cards show "—" | MCP server is not running on port 8000 |

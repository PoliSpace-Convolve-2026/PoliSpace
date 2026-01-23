# PoliSpace - Emergency Response Automation System

PoliSpace is an AI-powered Multi-Agent System (MAS) that automates emergency response operations for police departments. Built for the Qdrant-sponsored Convolve 4.0 Hackathon.

> ** For detailed technical documentation, see [TECHNICAL_OVERVIEW.md](TECHNICAL_OVERVIEW.md)**

## Core Summary

PoliSpace addresses three critical challenges in emergency dispatch:

| Challenge | Solution |
|-----------|----------|
| **Speed** | Dual LLM architecture - Fast response + thoughtful analysis in parallel |
| **Accuracy** | Vector similarity search finds related cases for context-aware decisions |
| **Coordination** | Multi-agent workflow automates resource allocation and investigation |

### System Capabilities

```
911 Call → AI Dispatch → Resource Allocation → Investigation → Role-Based Reports
```

**Key Technologies**:
- **LangGraph**: Multi-agent orchestration (5 specialized agents)
- **Qdrant**: Vector database for similarity search (Sinkhorn algorithm)
- **Neo4j**: Knowledge graph for entity relationships
- **Jina Embeddings v4**: Unified latent space for text/image (1024-dim)
- **OpenAI/Gemini/Gemma**: Flexible LLM provider support

## Quick Start

### Prerequisites
- Python 3.9+
- Node.js 18+
- Docker (for local Qdrant/Neo4j)

### 1. Clone & Install

```bash
git clone https://github.com/PoliSpace-Convolve-2026/PoliSpace.git
cd PoliSpace
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
```

Edit `.env`:
```bash
# LLM Provider
LLM_PROVIDER=openai
OPENAI_API_KEY=your_openai_key
# Or use Gemini/Gemma
GOOGLE_API_KEY=your_google_key

# Embeddings
JINA_API_KEY=your_jina_key

# Qdrant
QDRANT_HOST=localhost
QDRANT_PORT=6333

# Neo4j (optional)
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password
```

### 3. Start Services

```bash
# Qdrant
docker run -p 6333:6333 qdrant/qdrant

# Neo4j (optional)
docker run -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j
```

### 4. Seed Data

```bash
# Fast seeding with pre-computed embeddings (recommended)
python data/seed_locations_from_embeddings.py

# Seed sample cases
python data/seed_cases_efficient.py
```

### 5. Run Application

```bash
# Terminal 1: Backend
cd backend/api && python main.py
# API at http://localhost:8000

# Terminal 2: Frontend
cd frontend && npm install && npm run dev
# UI at http://localhost:3000
```

## Key Features

### Multi-Agent Workflow

| Agent | Role |
|-------|------|
| **Emergency Call Agent** | Dual LLM (fast + thoughtful) for 911 call handling |
| **Immediate Trigger Agent** | Automated resource allocation |
| **Alert Agent** | Pattern detection and anomaly alerts |
| **Investigator Module** | 4 specialized investigators (Detail, Evidence, Witness, Pattern) |
| **Summary Agent** | Role-based summaries (Superintendent, Detective, Constable, Dispatcher, PR) |

### Advanced Similarity Search

- **Sinkhorn Algorithm**: Multi-evidence optimal transport comparison
- **Vector Search**: Jina Embeddings v4 with task-specific modes
- **Knowledge Graph Context**: Neo4j enrichment for similar cases

### Location Intelligence

- **Interactive Map**: Manhattan bounding box with 610+ locations
- **Vector Search**: Find locations from vague descriptions ("near the coffee shop")
- **Resource Visualization**: Real-time resource positions

### Voice Agent (Gemini Live)

- **Real-time Voice**: Native audio integration with Gemini 2.5 Flash
- **4-Layer Architecture**: Voice → Shadow Transcript → Trigger → Backend
- **Function Calling**: Automated dispatch trigger

## Architecture

```
 
 Next.js 14 Gemini Live Voice 
 Frontend Agent 
 
 
 

 FastAPI Backend 
 
 LangGraph Workflow 
 Emergency → Trigger → Alert → Invest 
 ↓ 
 Summary 
 

 
 
 
 Qdrant Neo4j 
 Vector DB Knowledge Graph 
 
```

## Project Structure

```
PoliSpace/
 agents/ # LangGraph agents
 backend/ # FastAPI API
 frontend/ # Next.js 14 frontend
 kb/ # Knowledge base (Qdrant/Neo4j)
 data/ # Seeding scripts
 utils/ # Shared utilities
 README.md # This file
 TECHNICAL_OVERVIEW.md # Detailed technical docs
 ARCHITECTURE.md # System architecture
 SECURITY.md # Security information
```

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | Next.js 14, TypeScript, TailwindCSS, Leaflet |
| **Backend** | FastAPI, LangGraph, Python 3.9+ |
| **Vector DB** | Qdrant |
| **Graph DB** | Neo4j |
| **Embeddings** | Jina Embeddings v4 |
| **LLMs** | OpenAI (GPT-4o), Google (Gemini, Gemma) |

## Documentation

- **[TECHNICAL_OVERVIEW.md](TECHNICAL_OVERVIEW.md)** - Detailed system documentation
- **[ARCHITECTURE.md](ARCHITECTURE.md)** - Component architecture
- **[SECURITY.md](SECURITY.md)** - Security patches and considerations
- **[frontend/README.md](frontend/README.md)** - Frontend setup
- **[backend/README.md](backend/README.md)** - Backend API docs
- **[data/README.md](data/README.md)** - Data seeding guide

## Security

All known security vulnerabilities have been patched. See [SECURITY.md](SECURITY.md) for details.

## Contributing

Contributions welcome! Please open an issue or PR.

## License

MIT License - see LICENSE file for details.

---

**Built with for emergency response automation | Qdrant Convolve 4.0 Hackathon**

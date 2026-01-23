# PoliSpace Technical Overview

## Problem Statement: Multi-Agent System for Emergency Response

PoliSpace is an AI-powered Multi-Agent System (MAS) designed to automate and enhance emergency response operations for police departments. The system addresses key challenges in emergency dispatch: rapid response coordination, intelligent resource allocation, comprehensive investigation support, and transparent stakeholder communication.

### Key Challenges Addressed

1. **Speed & Accuracy**: 911 dispatchers must make split-second decisions while accurately extracting critical information
2. **Resource Optimization**: Coordinating multiple emergency resources (police, ambulance, fire, SWAT) efficiently
3. **Investigation Support**: Connecting related cases, evidence analysis, and pattern detection
4. **Stakeholder Communication**: Providing role-appropriate information to different personnel levels

---

## System Architecture

### High-Level Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                      CLIENT LAYER                                │
│  ┌───────────────────┐     ┌────────────────────────────────┐   │
│  │   Next.js 14      │     │  Gemini Live Voice Agent       │   │
│  │   Web Frontend    │     │  (Native Audio Integration)    │   │
│  │   - Dashboard     │     │  - Real-time voice dispatch    │   │
│  │   - Case Detail   │     │  - Shadow transcript           │   │
│  │   - Location Map  │     │  - Function calling triggers   │   │
│  └────────┬──────────┘     └─────────────┬──────────────────┘   │
└───────────┼─────────────────────────────┼───────────────────────┘
            │ REST API / WebSocket         │ API Trigger
            ▼                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    BACKEND LAYER (FastAPI)                       │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                 LangGraph Workflow Engine                   │ │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │ │
│  │  │ Emergency   │→ │ Immediate   │→ │    Alert Agent      │ │ │
│  │  │ Call Agent  │  │ Trigger     │  │ (Pattern Detection) │ │ │
│  │  │ (Dual LLM)  │  │ Agent       │  └──────────┬──────────┘ │ │
│  │  └─────────────┘  └─────────────┘             ▼            │ │
│  │                                    ┌─────────────────────┐ │ │
│  │  ┌─────────────────────────────────│ Investigator Module │ │ │
│  │  │                                 │ (4 Specialists)     │ │ │
│  │  │  ┌──────────┐ ┌──────────┐     └──────────┬──────────┘ │ │
│  │  │  │ Detail   │ │ Evidence │                 ▼            │ │
│  │  │  │ Invest.  │ │ Invest.  │      ┌─────────────────────┐ │ │
│  │  │  └──────────┘ └──────────┘      │   Summary Agent     │ │ │
│  │  │  ┌──────────┐ ┌──────────┐      │  (Role-Based Views) │ │ │
│  │  │  │ Witness  │ │ Pattern  │      └─────────────────────┘ │ │
│  │  │  │ Invest.  │ │ Invest.  │                              │ │
│  │  │  └──────────┘ └──────────┘                              │ │
│  │  └─────────────────────────────────────────────────────────┘ │
│  └────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
            │                              │
            ▼                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     DATA LAYER                                   │
│  ┌────────────────────┐          ┌────────────────────────────┐ │
│  │  Qdrant Vector DB  │          │    Neo4j Graph Database    │ │
│  │  - Cases           │          │    - Knowledge Graph       │ │
│  │  - Evidence        │◄────────►│    - Entity Relationships  │ │
│  │  - Locations       │          │    - Evidence Files        │ │
│  │  - Resources       │          │    - Location Graph        │ │
│  │  - Investigations  │          └────────────────────────────┘ │
│  └────────────────────┘                                         │
│           │                                                     │
│           ▼ Jina Embeddings v4 (1024-dim, Task-Based)          │
│  ┌────────────────────┐                                         │
│  │   Embedding Layer  │  retrieval.passage → storage            │
│  │   Unified Latent   │  retrieval.query  → search              │
│  │   Space (Text/Img) │                                         │
│  └────────────────────┘                                         │
└─────────────────────────────────────────────────────────────────┘
```

---

## Core Components Deep Dive

### 1. Multi-Agent Workflow (LangGraph)

The system uses LangGraph for agent orchestration with a deterministic workflow:

```
User Input → Emergency Call Agent → Immediate Trigger Agent → Alert Agent → Investigator Module → Summary Agent
```

#### Emergency Call Agent (Dual LLM Architecture)

**Purpose**: Handle 911 call intake with minimal latency while ensuring thorough analysis

**Implementation**:
- **Fast LLM** (gpt-4o-mini / gemini-flash): Immediate response to caller, gathers minimum required info
- **Thoughtful LLM** (gpt-4o / gemini-pro): Parallel background analysis for resource allocation

**Flow**:
1. Fast LLM responds immediately (< 500ms response time)
2. Extracts: location, emergency type, urgency indicators
3. When sufficient info collected, stores case in Qdrant
4. Launches Thoughtful LLM in background (non-blocking)
5. Thoughtful LLM uses similar cases for context-aware resource allocation
6. Complete transcript stored as evidence for future similarity searches

**Code Location**: `agents/emergency_call_agent.py`

#### Immediate Trigger Agent

**Purpose**: Automated resource allocation and authority notification

**Capabilities**:
- Resource types: Police, Ambulance, Fire Truck, SWAT, Bomb Squad, K-9 Unit, Helicopter
- Authority levels: Dispatch Center, Police Commissioner, Fire Chief, Hospital, FBI/Homeland Security
- Protocol-based allocation using Qdrant similarity search

**Code Location**: `agents/immediate_trigger_agent.py`

#### Alert Agent

**Purpose**: Pattern detection and anomaly identification

**Detects**:
- Geographic clusters of incidents
- Temporal patterns (recurring times)
- Modus operandi similarities
- Resource insufficiency warnings

**Code Location**: `agents/alert_agent.py`

#### Investigator Module (4 Specialists)

**Purpose**: Comprehensive case analysis using specialized investigation perspectives

| Investigator | Focus Area | Outputs |
|-------------|------------|---------|
| Detail Investigator | Minute details from transcripts | Times, names, descriptions, emotional states |
| Evidence Investigator | Physical evidence analysis | Evidence connections, forensic recommendations |
| Witness Investigator | Witness information processing | Direct vs. hearsay, follow-up questions |
| Pattern Investigator | Cross-case pattern analysis | Geographic patterns, modus operandi, Neo4j context |

**Code Location**: `agents/investigator_module.py`

#### Summary Agent

**Purpose**: Role-appropriate information synthesis

**Roles Supported**:
- **Superintendent**: High-level overview, all resources, authorities notified
- **Detective**: Investigation details, evidence, leads, similar cases
- **Constable**: Action items, scene location, safety protocols
- **Dispatcher**: Unit status, response tracking
- **Public Relations**: Public-safe information, media talking points

**Code Location**: `agents/summary_agent.py`

---

### 2. Knowledge Graph Agent

**Purpose**: Extract entities and relationships from case data for graph-based analysis

**Entity Types Extracted**:
- Person, Location, Object, Event, Outcome, Organization, Vehicle, Weapon

**Relationship Types**:
- VICTIM_OF, WITNESS_TO, OCCURRED_AT, PERPETRATED, RESCUED
- REPORTED, RESULTED_IN, LOCATED_AT, POSSESSED_BY, USED_IN

**LLM-Based Extraction**:
- Uses structured prompts to extract entities from evidence text
- Avoids duplicate nodes through careful analysis
- Merges similar entities based on semantic matching

**Code Location**: `agents/knowledge_graph_agent.py`

---

### 3. Vector Database Integration (Qdrant)

#### Collections

| Collection | Purpose | Schema |
|-----------|---------|--------|
| `cases` | Emergency case records | case_id, type, urgency, location, description, created_at |
| `evidence` | Multimodal evidence | case_id, evidence_type, description, file_path, timestamp |
| `locations` | Geographic locations | osm_id, name, category, latitude, longitude, description |
| `resources` | Emergency resources | unit_id, type, status, lat, lon, capacity |
| `investigations` | Investigation findings | case_id, investigator, findings, timestamp |
| `protocols` | Response protocols | protocol_name, situation_type, urgency_triggers |

#### Embedding Strategy

Uses **Jina Embeddings v4** with task-specific modes:
- `retrieval.passage`: For storing data (optimized for document indexing)
- `retrieval.query`: For searching (optimized for query matching)

**Benefits**:
- 1024-dimensional vectors with matryoshka support
- 32768 token context length
- Unified latent space for text and images

#### Similarity Search

**Sinkhorn Algorithm** (Optimal Transport):
- Multi-evidence comparison using entropy-regularized optimal transport
- Compares cases based on ALL evidence, not single embedding
- Provides more nuanced similarity scores

**Traditional Search**:
- Single case embedding comparison
- Faster for simple queries
- Filtered by emergency_type, urgency_level

**Code Location**: `kb/knowledge_base.py`, `kb/sinkhorn.py`

---

### 4. Location Intelligence

#### Manhattan Bounding Box Integration

The system uses OpenStreetMap data for the Chelsea/NoMad area of Manhattan:
- Bounding Box: (40.7434743, -73.9920497) to (40.7465625, -73.9880697)
- 610+ pre-computed location embeddings
- Categories: POIs, Buildings, Streets, Localities, Cycle Paths, Intersections

#### Location Search Flow

```
Caller Description → Jina Embedding → Qdrant Vector Search → Top-K Locations with Confidence Scores
```

**Use Cases**:
- Extract location from vague 911 descriptions ("near the coffee shop on 6th Avenue")
- Match caller location to known landmarks
- Identify nearest resources for dispatch

#### Location Map Component

Interactive map visualization:
- Leaflet/OpenStreetMap integration
- Color-coded location markers by category
- Resource markers by type (police, ambulance, fire truck, etc.)
- Vector similarity search with confidence scores displayed

**Code Location**: `frontend/components/map/LocationMap.tsx`, `backend/api/main.py` (map endpoints)

---

### 5. Voice Agent Integration (Gemini Live)

#### 4-Layer Architecture

| Layer | Component | Purpose |
|-------|-----------|---------|
| Layer 1 | Voice Interface (Gemini 2.5 Flash Native Audio) | Real-time voice interaction with caller |
| Layer 2 | Shadow Transcript | In-memory buffer for complete conversation |
| Layer 3 | Trigger | Function calling to dispatch when emergency confirmed |
| Layer 4 | Brain | Backend processing with existing PoliSpace workflow |

**Flow**:
1. Gemini Live handles real-time voice conversation
2. Function calling triggers dispatch with extracted info
3. Transcript sent to backend for full processing
4. Backend workflow runs asynchronously

**Code Location**: `frontend/hooks/useLiveVoiceAgent.ts`

---

## API Reference

### Case Management

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/cases/new` | POST | Create new emergency case |
| `/api/cases` | GET | List all cases |
| `/api/cases/{case_id}/state` | GET | Complete case state |
| `/api/cases/{case_id}/summary` | GET | Role-based summary |
| `/api/cases/{case_id}/similar` | GET | Similar cases |

### Emergency Calls

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/calls/{case_id}/start` | POST | Start emergency call |
| `/api/calls/{case_id}/message` | POST | Send message (AI response) |
| `/api/calls/{case_id}/end` | POST | End call (triggers investigation) |
| `/api/calls/{case_id}/voice-transcript` | POST | Submit voice transcript |

### Evidence

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/cases/{case_id}/evidence` | POST | Submit evidence (multipart) |
| `/api/cases/{case_id}/evidence` | GET | List evidence |
| `/api/evidence/{evidence_id}/file` | GET | Download evidence file |

### Location Map

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/map/data` | GET | Complete map data |
| `/api/map/locations` | GET | All seeded locations |
| `/api/map/resources` | GET | All resources with coordinates |
| `/api/map/search/locations` | POST | Vector similarity search |

### WebSocket

| Endpoint | Description |
|----------|-------------|
| `/api/ws/cases/{case_id}` | Real-time case updates |

---

## Data Seeding

### Case Seeding (`seed_cases_efficient.py`)

**Full Pipeline Process**:
1. Create case in Neo4j and Qdrant
2. Store case embedding (Jina v4)
3. Extract entities using LLM (Knowledge Graph Agent)
4. Store evidence with embeddings
5. Generate all role-based summaries
6. 1-minute wait between cases (API rate limiting)

**Case Locations**: Manhattan/Chelsea area with real addresses
- 156 West 27th Street, Chelsea
- 220 West 26th Street, Flower District
- 310 5th Avenue, NoMad
- etc.

### Location Seeding

**Pre-computed Embeddings**:
- `osm_embeddings_complete.json`: 610 location embeddings
- `neo4j_graph_fixed.json`: 3075 spatial relationships

**Performance**:
- 30-60 seconds (vs 15-20 minutes with API calls)
- Zero API costs
- Reproducible results

---

## Technology Stack

### Backend
- **Language**: Python 3.9+
- **API Framework**: FastAPI
- **Agent Orchestration**: LangGraph 0.3.27
- **Vector Database**: Qdrant 1.9.0
- **Graph Database**: Neo4j 5.25.0
- **LLMs**: OpenAI (GPT-4o, GPT-4o-mini), Google (Gemini, Gemma)
- **Embeddings**: Jina Embeddings v4
- **Algorithms**: Sinkhorn (optimal transport)

### Frontend
- **Framework**: Next.js 14 (App Router)
- **Language**: TypeScript (strict mode)
- **Styling**: TailwindCSS
- **Maps**: Leaflet + react-leaflet + OpenStreetMap
- **Real-time**: WebSocket
- **State**: React hooks

---

## Security

- Role-based access control
- Sensitive information filtering for public-facing roles
- Secure evidence storage in Neo4j
- Audit trail of all actions
- Updated dependencies (10 vulnerabilities fixed)

See `SECURITY.md` for detailed vulnerability patches.

---

## Deployment

### Development
```bash
# Backend
cd backend/api && python main.py

# Frontend
cd frontend && npm run dev
```

### Production
- Qdrant Cloud for vector database
- Neo4j Aura for graph database
- Vercel for frontend
- Cloud Run/ECS for backend

---

## Performance Metrics

| Operation | Time |
|-----------|------|
| Message response (Fast LLM) | < 500ms |
| Similarity search (Sinkhorn) | 500ms - 2s |
| Case seeding (full pipeline) | 15-20s per case |
| Location seeding (pre-computed) | 30-60s total |
| Evidence embedding | < 100ms |

---

## Future Enhancements

1. **Real-time Voice**: Whisper API integration for live audio streaming
2. **Predictive Analytics**: ML models for resource prediction
3. **Mobile App**: Field officer mobile interface
4. **Integration APIs**: Connect with existing CAD systems
5. **Advanced Graph Visualization**: Interactive Neo4j browser integration

---

## References

- [LangGraph Documentation](https://langchain-ai.github.io/langgraph/)
- [Qdrant Documentation](https://qdrant.tech/documentation/)
- [Jina Embeddings](https://jina.ai/embeddings/)
- [Neo4j Documentation](https://neo4j.com/docs/)
- [Next.js Documentation](https://nextjs.org/docs)

---

**Version**: 2.0.0  
**Last Updated**: January 2026  
**Built for**: Qdrant-sponsored Convolve 4.0 Hackathon

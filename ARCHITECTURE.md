# PoliSpace Architecture

## System Overview

PoliSpace is a multi-agent emergency response automation system built with LangGraph, Qdrant, and Jina Embeddings v4 API. The system automates the emergency call response workflow, from initial 911 call intake through resource allocation, investigation, and reporting.

## Core Components

### 1. Knowledge Base (Qdrant)

The Knowledge Base is the central data storage and retrieval system, implemented using Qdrant vector database.

**Collections:**
- `cases`: Emergency cases with metadata and embeddings
- `evidence`: Multimodal evidence (text, images)
- `protocols`: Police protocols and procedures
- `resources`: Resource information and availability
- `investigations`: Investigation findings and updates

**Key Features:**
- All data stored with Jina Embeddings v4 (1024-dimensional with matryoshka)
- Task-specific embeddings: retrieval.passage for storage, retrieval.query for search
- 32768 token context length with automatic truncation
- Cosine similarity for semantic search
- Filtered searches by type, urgency, location
- Payload storage for rich metadata
- Controlled storage limits per case

**API Methods:**
- `store_case()`: Store new emergency case
- `store_evidence()`: Store evidence with multimodal embeddings
- `search_similar_cases()`: Find similar historical cases
- `get_relevant_protocols()`: Retrieve applicable protocols
- `store_investigation_update()`: Store investigator findings

### 2. Embeddings Module (Jina v4 API)

Provides unified embeddings for text and image data in the same latent space using Jina Embeddings v4 API.

**Features:**
- Text embedding via Jina API with task-specific modes
- Image embedding via Jina API (URL-based)
- Multimodal embedding combining text and images
- 1024-dimensional vectors with matryoshka support
- retrieval.passage task for storing evidence
- retrieval.query task for searching
- Automatic input truncation for context length
- 32768 token context window

**Supported Modalities:**
- Text (call transcripts, descriptions, evidence descriptions)
- Images (via URLs, photos, screenshots)
- Future: Local image file support with upload/conversion

### 3. Agent System (LangGraph)

#### Agent Workflow

```
User Input → Emergency Call Agent → Immediate Trigger Agent → Alert Agent → Investigator Module → Summary Agent
```

#### Individual Agents

**Emergency Call Agent:**
- Dual LLM approach (new workflow):
  - Fast LLM (gpt-4o-mini): Immediate response to caller, gathers minimum required information
  - Thinking LLM (gpt-4o-mini): Resource allocation using similar cases, runs in parallel
- New workflow:
  1. Fast LLM talks with user and gathers minimum information (type, location, urgency)
  2. When sufficient info collected, stores case in cases container
  3. Performs similarity search to find similar past cases
  4. Launches thinking LLM in background thread (non-blocking)
  5. Thinking LLM uses similar cases for context to allocate resources
  6. Complete call transcript stored in evidence for future similarity searches
- Protocol awareness
- Stores conversation in Qdrant
- Retrieves similar cases for context

**Immediate Trigger Agent:**
- Resource allocation based on:
  - Emergency type
  - Urgency level
  - Location
  - Similar case analysis
  - Protocol recommendations
- Authority notification:
  - Dispatch center
  - Police commissioner (critical cases)
  - Fire chief (fires)
  - Hospitals (medical)
  - FBI/Homeland Security (terrorism)
- Simulated dispatch system

**Alert Agent:**
- Pattern detection across cases
- Anomaly identification
- Resource sufficiency checks
- Missing information alerts
- High-priority incident flagging

**Investigator Module:**
Four specialized investigators:

1. **Detail Investigator:**
   - Analyzes minute details from transcripts
   - Identifies times, names, descriptions
   - Notes emotional states and background sounds

2. **Evidence Investigator:**
   - Analyzes physical evidence
   - Identifies connections between evidence
   - Recommends forensic analysis
   - Suggests additional evidence collection

3. **Witness Investigator:**
   - Analyzes witness information
   - Distinguishes direct observation from hearsay
   - Identifies additional witness sources
   - Generates follow-up questions

4. **Pattern Investigator:**
   - Analyzes similar cases
   - Identifies geographic/temporal patterns
   - Detects modus operandi
   - Recommends investigation directions

All findings stored in Qdrant with embeddings.

**Summary Agent:**
Generates role-specific summaries:

- **Superintendent:** High-level overview, resources, authorities
- **Detective:** Investigation details, evidence, leads
- **Constable:** Action items, immediate tasks
- **Dispatcher:** Unit status, response tracking
- **Public Relations:** Public-safe information, media points

### 4. State Management

**EmergencyState TypedDict:**
```python
{
    "case_id": str,
    "timestamp": str,
    "call_transcript": str,
    "emergency_type": str,
    "urgency_level": str,
    "location": str,
    "required_resources": List[str],
    "similar_cases": List[Dict],
    "relevant_protocols": List[Dict],
    "actions_taken": List[Dict],
    "resources_allocated": List[Dict],
    "authorities_alerted": List[str],
    "evidence_collected": List[Dict],
    "investigation_updates": List[Dict],
    "messages": List[Dict],
    "summaries": Dict[str, str],
    "current_agent": str,
    "next_agent": str,
    "workflow_complete": bool
}
```

State flows through LangGraph workflow, each agent updating relevant fields.

### 5. User Interface (Streamlit)

**Features:**
- Multi-tab interface:
  - **Emergency Call:** Chat interface for 911 calls
  - **Summary:** Role-based case summaries
  - **Investigation:** Evidence upload and management
  - **Actions & Resources:** Resource tracking, actions log
  
- Real-time updates
- Role selection for appropriate information access
- Visual indicators for urgency levels
- Alert display for anomalies

**Design Philosophy:**
- Clean, professional emergency dispatch aesthetic
- Color-coded urgency levels
- Clear action cards
- Responsive layout

## Data Flow

### Emergency Call Flow

```
1. User types emergency message
   ↓
2. Message added to state
   ↓
3. Emergency Call Agent processes:
   - Fast LLM generates response
   - Thoughtful LLM extracts information
   - State updated with extracted data
   - Conversation embedded and stored in Qdrant
   - Similar cases retrieved
   ↓
4. If sufficient info gathered:
   ↓
5. Immediate Trigger Agent:
   - Retrieves relevant protocols from Qdrant
   - Allocates resources
   - Alerts authorities
   - Logs all actions
   ↓
6. Alert Agent:
   - Checks for patterns
   - Validates resources
   - Raises alerts if needed
   ↓
7. Investigator Module:
   - All 4 investigators analyze in parallel
   - Findings embedded and stored in Qdrant
   ↓
8. Summary Agent:
   - Generates role-specific summaries
   - State marked as complete
   ↓
9. UI displays updated state
```

### Evidence Upload Flow

```
1. User uploads evidence (image/audio/video/document)
   ↓
2. Evidence metadata + description provided
   ↓
3. System generates Jina v4 embedding (retrieval.passage task)
   ↓
4. Evidence stored in Qdrant with case_id
   ↓
5. Investigator Module re-runs with new evidence
   ↓
6. Investigation updates stored in Qdrant
   ↓
7. UI refreshes with new findings
```

## Qdrant Integration Details

### Why Qdrant?

1. **Vector Search:** Fast similarity search for case matching
2. **Filtered Queries:** Combine vector similarity with metadata filters
3. **Scalability:** Handles large volumes of emergency data
4. **Payload Storage:** Rich metadata without separate database
5. **Real-time:** Fast retrieval for agent context
6. **Cloud Option:** Easy deployment with Qdrant Cloud

### Collection Schemas

**Cases Collection:**
```python
{
    "vectors": 1024-dim Jina Embeddings v4 (retrieval.passage task),
    "payload": {
        "case_id": str,
        "emergency_type": str,
        "urgency_level": str,
        "location": str,
        "description": str,  # Full case description with conversation
        "created_at": ISO datetime,
        "type": "case"
    }
}
```

**Evidence Collection:**
```python
{
    "vectors": 1024-dim Jina v4 embedding (retrieval.passage task),
    "payload": {
        "case_id": str,
        "evidence_type": str (text/image/call_transcript),
        "description": str,
        "file_path": Optional[str],
        "timestamp": ISO datetime,
        ... additional metadata
    }
}
```

**Protocols Collection:**
```python
{
    "vectors": 1024-dim Jina v4 embedding (retrieval.passage task),
    "payload": {
        "protocol_name": str,
        "situation_type": str,
        "description": str,
        "urgency_triggers": List[str],
        "type": "protocol"
    }
}
```

### Search Strategies

**Similar Case Search:**
- Query: Embed current case description
- Method: Cosine similarity search
- Filters: Optional (emergency_type, location)
- Top-K: 5 similar cases
- Use: Context for agents, pattern detection

**Protocol Retrieval:**
- Query: Embed situation description
- Method: Cosine similarity search
- Filters: situation_type
- Top-K: 3 relevant protocols
- Use: Guide resource allocation and response

**Evidence Search:**
- Query: Embed search description or use evidence embedding
- Method: Cosine similarity or filtered scroll
- Filters: case_id, evidence_type
- Use: Investigation, evidence review

## Security Considerations

1. **Role-Based Access:**
   - Different summaries for different roles
   - Sensitive information filtering
   - Public-safe information for PR role

2. **Data Privacy:**
   - Case IDs anonymized in UI
   - Location generalization for public
   - Evidence access controls

3. **Audit Trail:**
   - All actions logged with timestamps
   - Agent attribution
   - State history

## Scalability

**Horizontal Scaling:**
- Qdrant can be clustered
- Stateless agents can be replicated
- LangGraph supports distributed execution

**Storage Management:**
- Per-case storage limits
- Automatic cleanup policies
- Archival for resolved cases

**Performance:**
- Parallel investigator execution
- Cached embeddings
- Batched Qdrant operations

## Future Enhancements

1. **Voice Integration:**
   - Whisper API for speech-to-text
   - Real-time audio streaming
   - Audio transcription with timestamps for evidence

2. **Full Multimodal Support:**
   - Enhanced image analysis capabilities
   - Video frame extraction and analysis
   - Cross-modal retrieval improvements

3. **Advanced Analytics:**
   - ML models for resource prediction
   - Predictive policing patterns
   - Anomaly detection models

4. **Integration:**
   - CAD (Computer-Aided Dispatch) systems
   - GIS mapping systems
   - Hospital/Fire department APIs
   - Officer mobile apps

5. **Enhanced Investigation:**
   - Automated evidence analysis (OCR, image recognition)
   - Timeline reconstruction
   - Social network analysis

## Technology Stack

- **Vector Database:** Qdrant 1.9.0
- **Orchestration:** LangGraph 0.3.27
- **LLMs:** OpenAI (gpt-4o-mini for both fast and thinking models)
- **Embeddings:** Jina Embeddings v4 API (task-based multimodal embeddings)
- **UI:** Streamlit 1.31.0
- **Language:** Python 3.9+

## Development Guidelines

1. **Agent Development:**
   - Inherit from BaseAgent
   - Implement process() method
   - Log all actions
   - Store relevant data in Qdrant

2. **State Updates:**
   - Always update state in-place
   - Use type hints
   - Document state fields

3. **Qdrant Operations:**
   - Use KnowledgeBase wrapper
   - Embed all data with Jina v4 embedder (1024-dimensional)
   - Use retrieval.passage task for storing, retrieval.query for searching
   - Include rich metadata in payloads

4. **UI Components:**
   - Keep tabs focused
   - Use role-based filtering
   - Show real-time updates

## Testing Strategy

1. **Unit Tests:**
   - Individual agent logic
   - Qdrant operations
   - Embedding generation

2. **Integration Tests:**
   - Complete workflow execution
   - Multi-agent coordination
   - State consistency

3. **End-to-End Tests:**
   - Simulated emergency scenarios
   - UI interaction testing
   - Performance benchmarks

## Deployment

**Development:**
```bash
./setup.sh
./run.sh
```

**Production:**
- Deploy Qdrant cluster
- Container orchestration (Kubernetes)
- Load balancer for UI
- Environment-based configuration
- Monitoring and logging

---

**Version:** 0.1.0  
**Last Updated:** 2026-01-15

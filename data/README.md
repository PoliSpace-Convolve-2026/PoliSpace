# Data Seeding Scripts

This directory contains scripts for seeding initial data into PoliSpace's Qdrant and Neo4j databases.

## Scripts

### seed_locations_from_embeddings.py (RECOMMENDED)

**Purpose**: Seeds location data using pre-computed embeddings from JSON files.

**Features**:
- ✓ Uses pre-computed embeddings (no API calls)
- ✓ Significantly faster execution (~30-60 seconds)
- ✓ No rate limiting concerns
- ✓ Zero API costs
- ✓ Consistent results across runs

**Usage**:
```bash
python data/seed_locations_from_embeddings.py
```

**Data Sources**:
- `osm_embeddings_complete.json` - 610 locations with 1024-dimensional embeddings
- `neo4j_graph_fixed.json` - 616 nodes and 3075 relationships

**Requirements**:
- Qdrant database running (local or cloud)
- Neo4j database running (optional, but recommended)
- See `docs/LOCATION_EMBEDDINGS_WORKFLOW.md` for detailed setup

---

### seed_cases_efficient.py

**Purpose**: Seeds sample emergency cases for testing and demonstration.

**Features**:
- Seeds diverse emergency cases (medical, fire, crime, etc.)
- Includes realistic call transcripts and evidence
- Uses Manhattan locality coordinates for realistic locations
- Rate-limited to avoid API throttling

**Usage**:
```bash
python data/seed_cases_efficient.py
```

---

### seed_protocols.py

**Purpose**: Seeds police protocols and procedures into the knowledge base.

**Usage**:
```bash
python data/seed_protocols.py
```

**Note**: This script is run automatically by `setup.sh`.

---

### seed_resources.py

**Purpose**: Seeds emergency resources (ambulances, fire trucks, police units, etc.) into the system.

**Usage**:
```bash
python data/seed_resources.py
```

## Quick Start

1. **Set up environment**:
   ```bash
   cp .env.example .env
   # Edit .env with your Qdrant and Neo4j credentials
   ```

2. **Start services**:
   ```bash
   # Local development
   docker run -p 6333:6333 qdrant/qdrant
   docker run -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j:latest
   ```

3. **Seed data**:
   ```bash
   # Seed locations (recommended)
   python data/seed_locations_from_embeddings.py
   
   # Seed protocols (or run setup.sh)
   python data/seed_protocols.py
   
   # Seed sample cases (optional)
   python data/seed_cases_efficient.py
   ```

## Documentation

For detailed information about the location embedding workflow, see:
- [Location Embeddings Workflow Guide](../docs/LOCATION_EMBEDDINGS_WORKFLOW.md)
- [Main README](../README.md)
- [Neo4j Integration Guide](../NEO4J_GUIDE.md)

## Troubleshooting

### "Collection already exists"
- The script will reuse existing collections
- To reset, delete the collection in Qdrant UI

### "Neo4j connection timeout"
- Verify Neo4j is running: `docker ps | grep neo4j`
- Check credentials in `.env` file

### "No module named 'qdrant_client'"
- Install dependencies: `pip install -r requirements.txt`

### "Memory error"
- The script uses batch processing (100 items at a time)
- Consider reducing batch size if needed



## Contributing

When adding new location data:
1. Update `osm_embeddings_complete.json` with new embeddings
2. Update `neo4j_graph_fixed.json` with new nodes/relationships
3. Run `seed_locations_from_embeddings.py` to update databases

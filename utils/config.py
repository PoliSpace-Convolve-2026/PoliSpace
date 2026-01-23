"""Configuration management for PoliSpace."""
import os
from typing import Optional
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Application configuration."""
    
    # LLM Provider Configuration
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openai").lower()
    
    # OpenAI Configuration
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    
    # Google Gemini Configuration
    GOOGLE_API_KEY: str = os.getenv("GOOGLE_API_KEY", "")
    
    # Jina Configuration
    JINA_API_KEY: str = os.getenv("JINA_API_KEY", "")
    JINA_MODEL: str = "jina-embeddings-v4"
    EMBEDDING_DIMENSIONS: int = 1024  # Jina v4 with matryoshka
    
    # Qdrant Configuration
    QDRANT_HOST: str = os.getenv("QDRANT_HOST", "localhost")
    QDRANT_PORT: int = int(os.getenv("QDRANT_PORT", "6333"))
    QDRANT_API_KEY: Optional[str] = os.getenv("QDRANT_API_KEY")
    QDRANT_URL: Optional[str] = os.getenv("QDRANT_URL")
    
    # Neo4j Configuration
    NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "")
    
    # MinIO Configuration
    MINIO_ENDPOINT: str = os.getenv("MINIO_ENDPOINT", "localhost:9000")
    MINIO_ACCESS_KEY: str = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
    MINIO_SECRET_KEY: str = os.getenv("MINIO_SECRET_KEY", "minioadmin")
    MINIO_SECURE: bool = os.getenv("MINIO_SECURE", "false").lower() == "true"
    MINIO_EVIDENCE_BUCKET: str = os.getenv("MINIO_EVIDENCE_BUCKET", "cosmic-evidence")
    MINIO_CASES_BUCKET: str = os.getenv("MINIO_CASES_BUCKET", "cosmic-cases")
    MINIO_TEMP_BUCKET: str = os.getenv("MINIO_TEMP_BUCKET", "cosmic-temp")
    
    # Model Configuration
    FAST_MODEL: str = os.getenv("FAST_MODEL", "gpt-4o-mini")
    THOUGHTFUL_MODEL: str = os.getenv("THOUGHTFUL_MODEL", "gpt-4o")
    
    # Sinkhorn Algorithm Configuration
    SINKHORN_EPSILON: float = 0.05  # Entropy regularization parameter
    SINKHORN_MAX_ITER: int = 100  # Maximum iterations for Sinkhorn algorithm

    
    # System Configuration
    MAX_STORAGE_PER_CASE_MB: int = int(os.getenv("MAX_STORAGE_PER_CASE_MB", "1000"))
    EMBEDDING_INTERVAL_SECONDS: int = int(os.getenv("EMBEDDING_INTERVAL_SECONDS", "5"))
    
    # Collection Names
    CASES_COLLECTION: str = "cases"
    EVIDENCE_COLLECTION: str = "evidence"
    PROTOCOLS_COLLECTION: str = "protocols"
    RESOURCES_COLLECTION: str = "resources"
    INVESTIGATIONS_COLLECTION: str = "investigations"
    LOCATIONS_COLLECTION: str = "locations"


config = Config()

"""
Diagnostic script to check if resources are available in Neo4j.
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from kb.neo4j_store import Neo4jStore
from kb.knowledge_base import KnowledgeBase
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def diagnose_resources():
    """Check if resources are available in Neo4j."""
    logger.info("=" * 60)
    logger.info("Resource Availability Diagnostic")
    logger.info("=" * 60)
    
    try:
        neo4j_store = Neo4jStore()
        
        if not neo4j_store.driver:
            logger.error("❌ Neo4j is not available. Cannot diagnose resources.")
            logger.error("   Please ensure Neo4j is running on bolt://localhost:7687")
            return False
        
        logger.info("✅ Neo4j connection established")
        
        # Check all resource types
        resource_types = ["police", "ambulance", "fire_truck", "swat", "bomb_squad", "k9_unit", "helicopter"]
        
        total_available = 0
        for resource_type in resource_types:
            available = neo4j_store.get_available_resources(resource_type=resource_type)
            count = len(available)
            total_available += count
            
            if count > 0:
                logger.info(f"✅ {resource_type.upper()}: {count} available")
                for r in available[:3]:  # Show first 3
                    logger.info(f"   - {r['unit_id']} (ID: {r['resource_id'][:8]}...)")
            else:
                logger.warning(f"⚠️  {resource_type.upper()}: NO resources available")
        
        logger.info("=" * 60)
        if total_available == 0:
            logger.error("❌ NO RESOURCES FOUND IN NEO4J!")
            logger.error("   Please run: python data/seed_resources.py")
            return False
        else:
            logger.info(f"✅ Total available resources: {total_available}")
            return True
    
    except Exception as e:
        logger.error(f"❌ Error diagnosing resources: {e}", exc_info=True)
        return False


if __name__ == "__main__":
    success = diagnose_resources()
    sys.exit(0 if success else 1)

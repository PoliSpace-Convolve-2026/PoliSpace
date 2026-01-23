"""Investigator Module - Multiple specialized investigators."""
import logging
from typing import Dict, Any, List
from datetime import datetime

from langchain.schema import HumanMessage, SystemMessage

from agents.base_agent import BaseAgent
from agents.knowledge_graph_agent import KnowledgeGraphAgent
from utils.state import EmergencyState
from utils.config import config
from utils.llm_factory import get_thoughtful_llm
from kb.knowledge_base import KnowledgeBase

logger = logging.getLogger(__name__)


class InvestigatorModule(BaseAgent):
    """
    Module containing multiple specialized investigators:
    - Detail Investigator: Focuses on minute details
    - Evidence Investigator: Analyzes physical evidence
    - Witness Investigator: Handles witness interviews
    - Pattern Investigator: Identifies patterns and connections
    """
    
    def __init__(self, kb: KnowledgeBase):
        super().__init__("InvestigatorModule", kb)
        
        self.llm = get_thoughtful_llm(temperature=0.3)
        
        # Initialize knowledge graph agent for entity extraction
        self.graph_agent = KnowledgeGraphAgent(kb.neo4j_store)
        
        self.investigators = {
            "detail": DetailInvestigator(kb, self.llm),
            "evidence": EvidenceInvestigator(kb, self.llm),
            "witness": WitnessInvestigator(kb, self.llm),
            "pattern": PatternInvestigator(kb, self.llm),
        }
    
    def get_neo4j_context(self, case_id: str, max_entities: int = 10, max_relationships: int = 10) -> str:
        """
        Get relevant Neo4j knowledge graph context for the case.
        Minimizes token usage by limiting entities and relationships.
        
        Args:
            case_id: Case ID
            max_entities: Maximum entities to include
            max_relationships: Maximum relationships to include
        
        Returns:
            Formatted context string
        """
        try:
            graph_data = self.kb.get_case_knowledge_graph(case_id)
            nodes = graph_data.get("nodes", [])
            edges = graph_data.get("edges", [])
            
            if not nodes and not edges:
                return ""
            
            # Get entity nodes
            entity_nodes = [n for n in nodes if n.get("type") == "entity"][:max_entities]
            
            context = "\n\nKnowledge Graph Context:\n"
            
            if entity_nodes:
                context += "Entities:\n"
                for node in entity_nodes:
                    context += f"  - {node.get('label', 'Unknown')}\n"
            
            if edges:
                context += "Relationships:\n"
                for edge in edges[:max_relationships]:
                    from_node = next((n for n in nodes if n.get("id") == edge.get("from")), None)
                    to_node = next((n for n in nodes if n.get("id") == edge.get("to")), None)
                    if from_node and to_node:
                        from_label = from_node.get("label", "?")
                        to_label = to_node.get("label", "?")
                        rel_type = edge.get("type", "RELATED")
                        context += f"  - {from_label} --[{rel_type}]--> {to_label}\n"
            
            return context
        except Exception as e:
            logger.error(f"Error getting Neo4j context: {e}")
            return ""
    
    def process(self, state: EmergencyState) -> EmergencyState:
        """Coordinate all investigators."""
        state["current_agent"] = self.name
        
        # Run all investigators
        for inv_name, investigator in self.investigators.items():
            logger.info(f"Running {inv_name} investigator")
            investigator.investigate(state)
        
        # Write investigation updates to local file for frontend consumption
        try:
            from utils.case_state_logger import write_case_state_update
            case_id = state.get("case_id")
            investigation_updates = state.get("investigation_updates", [])
            
            if investigation_updates:
                write_case_state_update(
                    case_id=case_id,
                    update_type="investigation_updates",
                    data={"investigation_updates": investigation_updates}
                )
                logger.info(f"Written {len(investigation_updates)} investigation updates to local file for case {case_id}")
        except Exception as e:
            logger.error(f"Error writing investigation updates to local file: {e}")
        
        self.log_action(state, "investigation_conducted", {
            "investigators": list(self.investigators.keys()),
            "updates": len(state.get("investigation_updates", []))
        })
        
        return state
    
    def add_evidence(self, state: EmergencyState, evidence: Dict[str, Any]):
        """Add evidence to the case."""
        if "evidence_collected" not in state:
            state["evidence_collected"] = []
        
        evidence["timestamp"] = datetime.now().isoformat()
        
        # Store in KB using retrieval.passage task and get evidence_id
        try:
            evidence_text = f"{evidence.get('type', 'evidence')}: {evidence.get('description', '')}"
            embedding = self.embedder.embed_passage(evidence_text)
            
            # Enrich metadata
            evidence["modality"] = evidence.get("modality", "text")
            
            # Read file data if file_path exists for MinIO storage
            file_data = None
            if evidence.get("file_path"):
                try:
                    with open(evidence["file_path"], "rb") as f:
                        file_data = f.read()
                    logger.info(f"Read file data for MinIO storage: {len(file_data)} bytes")
                except Exception as file_err:
                    logger.error(f"Error reading file for MinIO: {file_err}")
            
            evidence_id = self.kb.store_evidence(
                case_id=state["case_id"],
                embedding=embedding,
                evidence_type=evidence.get("type", "unknown"),
                metadata=evidence,
                file_data=file_data
            )
            
            # Add evidence_id to evidence dict
            evidence["evidence_id"] = evidence_id
            logger.info(f"✓ Stored evidence with ID: {evidence_id}")
            
            # Extract knowledge graph from evidence
            try:
                self.graph_agent.process_evidence(
                    case_id=state["case_id"],
                    evidence_id=evidence_id,
                    evidence_type=evidence.get("type", "unknown"),
                    evidence_content=evidence.get("description", ""),
                    metadata=evidence
                )
                logger.info(f"✓ Extracted knowledge graph for evidence {evidence_id}")
            except Exception as e:
                logger.error(f"Error extracting knowledge graph: {e}")
                
        except Exception as e:
            logger.error(f"Error storing evidence: {e}")
            # Generate a fallback evidence_id even if storage fails
            evidence["evidence_id"] = str(uuid.uuid4())
        
        # Add to state after ensuring evidence_id is set
        state["evidence_collected"].append(evidence)


class DetailInvestigator:
    """Investigator focusing on minute details."""
    
    def __init__(self, kb: KnowledgeBase, llm):
        self.kb = kb
        self.llm = llm
        self.embedder = get_embedder()
    
    def investigate(self, state: EmergencyState):
        """Analyze minute details of the case."""
        # Analyze call transcript for details
        transcript = state.get("call_transcript", "")
        if not transcript:
            return
        
        prompt = f"""Analyze this emergency call transcript for minute details that might be important:

{transcript}

Focus on:
- Specific times mentioned
- Names of people or places
- Vehicle descriptions
- Clothing descriptions
- Weapon descriptions
- Background noises or sounds
- Emotional state of caller
- Unusual details

List all potentially important details:"""
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="You are a detail-oriented investigator."),
                HumanMessage(content=prompt)
            ])
            
            update = {
                "investigator": "detail",
                "timestamp": datetime.now().isoformat(),
                "findings": response.content,
                "type": "detail_analysis"
            }
            
            if "investigation_updates" not in state:
                state["investigation_updates"] = []
            state["investigation_updates"].append(update)
            
            # Store in KB using retrieval.passage task
            embedding = self.embedder.embed_passage(response.content)
            self.kb.store_investigation_update(
                case_id=state["case_id"],
                investigator_id="detail",
                embedding=embedding,
                metadata=update
            )
            
        except Exception as e:
            logger.error(f"Detail investigator error: {e}")


class EvidenceInvestigator:
    """Investigator analyzing physical evidence."""
    
    def __init__(self, kb: KnowledgeBase, llm):
        self.kb = kb
        self.llm = llm
        self.embedder = get_embedder()
    
    def investigate(self, state: EmergencyState):
        """Analyze evidence collected."""
        evidence = state.get("evidence_collected", [])
        if not evidence:
            return
        
        evidence_summary = "\n".join([
            f"- {e.get('type', 'unknown')}: {e.get('description', 'no description')}"
            for e in evidence
        ])
        
        prompt = f"""Analyze this evidence for an investigation:

{evidence_summary}

Provide:
1. Key findings from each piece of evidence
2. Connections between evidence items
3. What additional evidence should be collected
4. Forensic analysis recommendations"""
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="You are a forensic evidence analyst."),
                HumanMessage(content=prompt)
            ])
            
            update = {
                "investigator": "evidence",
                "timestamp": datetime.now().isoformat(),
                "findings": response.content,
                "type": "evidence_analysis"
            }
            
            if "investigation_updates" not in state:
                state["investigation_updates"] = []
            state["investigation_updates"].append(update)
            
            embedding = self.embedder.embed_passage(response.content)
            self.kb.store_investigation_update(
                case_id=state["case_id"],
                investigator_id="evidence",
                embedding=embedding,
                metadata=update
            )
            
        except Exception as e:
            logger.error(f"Evidence investigator error: {e}")


class WitnessInvestigator:
    """Investigator handling witness information."""
    
    def __init__(self, kb: KnowledgeBase, llm):
        self.kb = kb
        self.llm = llm
        self.embedder = get_embedder()
    
    def investigate(self, state: EmergencyState):
        """Analyze witness information."""
        transcript = state.get("call_transcript", "")
        if not transcript:
            return
        
        prompt = f"""Analyze this initial call for witness information:

{transcript}

Identify:
1. Is the caller a witness or victim?
2. What did they directly observe?
3. What information is secondhand?
4. Are there other potential witnesses mentioned?
5. What follow-up questions should be asked?"""
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="You are a witness interview specialist."),
                HumanMessage(content=prompt)
            ])
            
            update = {
                "investigator": "witness",
                "timestamp": datetime.now().isoformat(),
                "findings": response.content,
                "type": "witness_analysis"
            }
            
            if "investigation_updates" not in state:
                state["investigation_updates"] = []
            state["investigation_updates"].append(update)
            
            embedding = self.embedder.embed_passage(response.content)
            self.kb.store_investigation_update(
                case_id=state["case_id"],
                investigator_id="witness",
                embedding=embedding,
                metadata=update
            )
            
        except Exception as e:
            logger.error(f"Witness investigator error: {e}")


class PatternInvestigator:
    """Investigator identifying patterns and connections."""
    
    def __init__(self, kb: KnowledgeBase, llm):
        self.kb = kb
        self.llm = llm
        self.embedder = get_embedder()
    
    def investigate(self, state: EmergencyState):
        """Look for patterns and connections to other cases."""
        similar_cases = state.get("similar_cases", [])
        if not similar_cases:
            return
        
        # Get existing investigation updates to avoid redundancy
        existing_updates = state.get("investigation_updates", [])
        existing_pattern_findings = [
            u.get("findings", "") for u in existing_updates 
            if u.get("investigator") == "pattern"
        ]
        
        similar_info = "\n".join([
            f"Case {i+1} (similarity: {case.get('score', 0):.2f}): {case.get('metadata', {}).get('emergency_type', 'unknown')}"
            for i, case in enumerate(similar_cases[:3])
        ])
        
        # Get Neo4j context for current case
        neo4j_context = ""
        try:
            graph_data = self.kb.get_case_knowledge_graph(state["case_id"])
            nodes = graph_data.get("nodes", [])
            edges = graph_data.get("edges", [])
            
            if nodes or edges:
                entity_nodes = [n for n in nodes if n.get("type") == "entity"][:5]
                if entity_nodes:
                    neo4j_context += "\n\nKnown Entities in Current Case:\n"
                    neo4j_context += "\n".join([f"  - {n.get('label', '?')}" for n in entity_nodes])
                
                if edges:
                    neo4j_context += "\n\nKnown Relationships:\n"
                    for edge in edges[:5]:
                        from_node = next((n for n in nodes if n.get("id") == edge.get("from")), None)
                        to_node = next((n for n in nodes if n.get("id") == edge.get("to")), None)
                        if from_node and to_node:
                            from_label = from_node.get("label", "?")
                            to_label = to_node.get("label", "?")
                            rel_type = edge.get("type", "RELATED")
                            neo4j_context += f"  - {from_label} --[{rel_type}]--> {to_label}\n"
        except Exception as e:
            logger.debug(f"Could not load Neo4j context: {e}")
        
        prompt = f"""Analyze patterns and connections with similar cases:

Current Case:
- Type: {state.get('emergency_type', 'unknown')}
- Location: {state.get('location', 'unknown')}
{neo4j_context}

Similar Cases:
{similar_info}

IMPORTANT: Avoid repeating information that has already been noted in previous investigations.
Previous pattern findings:
{chr(10).join([f'- {f[:100]}...' for f in existing_pattern_findings[:2]]) if existing_pattern_findings else 'None'}

Identify NEW insights only:
1. Common patterns or modus operandi
2. Geographic patterns
3. Temporal patterns
4. Potential connections between cases (especially looking at the knowledge graph)
5. Recommendations for investigation direction

Focus on insights not yet mentioned in previous findings."""
        
        try:
            response = self.llm.invoke([
                SystemMessage(content="You are a pattern analysis specialist."),
                HumanMessage(content=prompt)
            ])
            
            update = {
                "investigator": "pattern",
                "timestamp": datetime.now().isoformat(),
                "findings": response.content,
                "type": "pattern_analysis"
            }
            
            if "investigation_updates" not in state:
                state["investigation_updates"] = []
            state["investigation_updates"].append(update)
            
            embedding = self.embedder.embed_passage(response.content)
            self.kb.store_investigation_update(
                case_id=state["case_id"],
                investigator_id="pattern",
                embedding=embedding,
                metadata=update
            )
            
        except Exception as e:
            logger.error(f"Pattern investigator error: {e}")


# Import at module level
from kb.embeddings import get_embedder

"""Metadata Extraction Agent using LLM for PoliSpace."""
import logging
from typing import Dict, Any, Optional
from langchain.schema import HumanMessage, SystemMessage
from utils.config import config
from utils.llm_factory import get_fast_llm
import json

logger = logging.getLogger(__name__)


class MetadataExtractionAgent:
    """
    LLM-based metadata extraction agent.
    Extracts location, criticality, persons involved, and other metadata from text.
    """
    
    def __init__(self):
        """Initialize the metadata extraction agent with a small LLM."""
        self.llm = get_fast_llm(temperature=0.0)
    
    def extract_metadata(self, text: str, context: Optional[str] = None) -> Dict[str, Any]:
        """
        Extract metadata from text using LLM.
        
        Args:
            text: Text to extract metadata from
            context: Optional context for better extraction
        
        Returns:
            Dictionary with extracted metadata:
            - location: str or None
            - criticality: str (critical/high/medium/low) or None
            - emergency_type: str or None
            - persons_involved: list of str or []
            - objects_mentioned: list of str or []
            - actions_mentioned: list of str or []
            - time_references: list of str or []
        """
        system_prompt = """You are a metadata extraction expert for emergency services.
Extract the following information from the provided text. Be precise and only extract what is clearly present.

Return a JSON object with these fields (use null for missing data):
- location: Specific location mentioned (address, landmark, building, etc.) or null
- criticality: Urgency level - "critical" (life-threatening), "high" (urgent), "medium" (moderate), "low" (non-urgent), or null
- emergency_type: Type - "medical", "fire", "crime", "accident", "terrorism", "other", or null
- persons_involved: List of person names or descriptions (e.g., ["John Smith", "elderly woman"]) or []
- objects_mentioned: List of significant objects (e.g., ["gun", "red car", "knife"]) or []
- actions_mentioned: List of key actions (e.g., ["shooting", "collapsed", "stealing"]) or []
- time_references: List of time mentions (e.g., ["30 minutes ago", "around 3pm"]) or []

Guidelines:
1. Only include information explicitly stated or strongly implied
2. Use null for fields where no information is found
3. Be conservative - when in doubt, use null
4. For criticality, consider life-threatening situations as critical
5. Extract actual names when mentioned, use descriptions otherwise
6. Focus on actionable information for emergency response"""

        user_prompt = f"""Text to analyze:
{text}"""

        if context:
            user_prompt += f"\n\nAdditional context:\n{context}"
        
        user_prompt += "\n\nExtract metadata as JSON:"

        try:
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt)
            ]
            
            response = self.llm.invoke(messages)
            response_text = response.content.strip()
            
            # Parse JSON response
            # Handle markdown code blocks if present
            if "```json" in response_text:
                response_text = response_text.split("```json")[1].split("```")[0].strip()
            elif "```" in response_text:
                response_text = response_text.split("```")[1].split("```")[0].strip()
            
            metadata = json.loads(response_text)
            
            # Ensure all expected fields exist
            default_metadata = {
                "location": None,
                "criticality": None,
                "emergency_type": None,
                "persons_involved": [],
                "objects_mentioned": [],
                "actions_mentioned": [],
                "time_references": []
            }
            default_metadata.update(metadata)
            
            logger.info(f"✓ Metadata extracted: location={default_metadata.get('location')}, "
                       f"criticality={default_metadata.get('criticality')}, "
                       f"type={default_metadata.get('emergency_type')}")
            
            return default_metadata
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse LLM response as JSON: {e}")
            logger.debug(f"Response text: {response_text}")
            return self._get_default_metadata()
        except Exception as e:
            logger.error(f"Error extracting metadata with LLM: {e}")
            return self._get_default_metadata()
    
    def _get_default_metadata(self) -> Dict[str, Any]:
        """Return default empty metadata."""
        return {
            "location": None,
            "criticality": None,
            "emergency_type": None,
            "persons_involved": [],
            "objects_mentioned": [],
            "actions_mentioned": [],
            "time_references": []
        }
    
    def has_sufficient_info(self, metadata: Dict[str, Any]) -> bool:
        """
        Check if we have sufficient information to proceed with case creation.
        
        Args:
            metadata: Extracted metadata dictionary
        
        Returns:
            True if we have enough information, False otherwise
        """
        # We need at least location and emergency type to proceed
        has_location = metadata.get("location") is not None
        has_type = metadata.get("emergency_type") is not None
        
        return has_location and has_type
    
    def merge_metadata(self, existing: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge new metadata with existing metadata, preferring non-null values.
        
        Args:
            existing: Existing metadata dictionary
            new: New metadata to merge
        
        Returns:
            Merged metadata dictionary
        """
        merged = existing.copy()
        
        for key, value in new.items():
            if key in ["persons_involved", "objects_mentioned", "actions_mentioned", "time_references"]:
                # For lists, extend with unique values
                if isinstance(value, list):
                    existing_list = merged.get(key, [])
                    for item in value:
                        if item not in existing_list:
                            existing_list.append(item)
                    merged[key] = existing_list
            else:
                # For scalar values, prefer non-null new values
                if value is not None:
                    merged[key] = value
        
        return merged

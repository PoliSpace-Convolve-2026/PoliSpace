"""Embedding generation using Jina Embeddings v4 API for unified multimodal embeddings."""
import logging
from typing import Union, List, Optional, Dict, Any
import numpy as np
import requests

from utils.config import config

logger = logging.getLogger(__name__)


class JinaEmbedder:
    """
    Embedder using Jina Embeddings v4 API to generate embeddings
    for text and image data in a shared latent space.
    
    Features:
    - Multimodal support (text and images)
    - Task-specific embeddings (retrieval.passage for storage, retrieval.query for search)
    - Automatic truncation for context length
    - 1024-dimensional embeddings with matryoshka
    - 32768 token context length
    """
    
    def __init__(self):
        """Initialize Jina Embeddings API configuration."""
        self.api_key = config.JINA_API_KEY
        self.model = config.JINA_MODEL
        self.dimensions = config.EMBEDDING_DIMENSIONS
        self.api_url = "https://api.jina.ai/v1/embeddings"
        
        if not self.api_key:
            logger.warning("JINA_API_KEY not set. Embeddings will not work.")
    
    def _call_jina_api(
        self, 
        inputs: List[Dict[str, Any]], 
        task: str = "retrieval.passage",
        truncate_input: bool = True
    ) -> List[np.ndarray]:
        """
        Call Jina API to generate embeddings.
        
        Args:
            inputs: List of input dictionaries ({"text": "..."} or {"image": "url"})
            task: Task type - "retrieval.passage" for storage, "retrieval.query" for search
            truncate_input: Whether to truncate input if it exceeds max length
            
        Returns:
            List of embedding vectors
            
        Raises:
            ValueError: If task is not a valid task type
        """
        # Validate task parameter
        valid_tasks = ["retrieval.passage", "retrieval.query", "text-matching", "classification", "separation"]
        if task not in valid_tasks:
            raise ValueError(f"Invalid task '{task}'. Must be one of: {', '.join(valid_tasks)}")
        
        if not self.api_key:
            logger.error("JINA_API_KEY not configured")
            return [np.zeros(self.dimensions) for _ in inputs]
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        
        data = {
            "input": inputs,
            "model": self.model,
            "dimensions": self.dimensions,
            "task": task,
        }
        
        # Add truncate_input to efficiently handle long inputs
        if truncate_input:
            data["truncate_input"] = True
        
        try:
            response = requests.post(self.api_url, headers=headers, json=data, timeout=30)
            response.raise_for_status()
            response_data = response.json()
            
            embeddings = []
            for item in response_data["data"]:
                embeddings.append(np.array(item["embedding"]))
            
            return embeddings
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to call Jina API: {e}")
            return [np.zeros(self.dimensions) for _ in inputs]
        except Exception as e:
            logger.error(f"Error processing Jina API response: {e}")
            return [np.zeros(self.dimensions) for _ in inputs]
    
    def embed_text(
        self, 
        text: str, 
        task: str = "retrieval.passage",
        truncate_input: bool = True
    ) -> np.ndarray:
        """
        Generate embedding for text.
        
        Args:
            text: Input text
            task: "retrieval.passage" for evidence storage, "retrieval.query" for searching
            truncate_input: Whether to truncate if exceeds max length
            
        Returns:
            Embedding vector (1024-dimensional)
            
        Raises:
            ValueError: If task is invalid
        """
        try:
            if not text or not text.strip():
                logger.warning("Empty text provided for embedding")
                return np.zeros(self.dimensions)
            
            inputs = [{"text": text}]
            embeddings = self._call_jina_api(inputs, task=task, truncate_input=truncate_input)
            
            if embeddings and len(embeddings) > 0:
                return embeddings[0]
            
            logger.warning("Failed to generate embedding, returning zero vector")
            return np.zeros(self.dimensions)
            
        except ValueError:
            # Re-raise ValueError for invalid task
            raise
        except Exception as e:
            logger.error(f"Failed to embed text: {e}")
            return np.zeros(self.dimensions)
    
    def embed_image(
        self, 
        image_path_or_url: str,
        task: str = "retrieval.passage",
        truncate_input: bool = True
    ) -> np.ndarray:
        """
        Generate embedding for image.
        
        Args:
            image_path_or_url: URL or path to image file
            task: "retrieval.passage" for evidence storage, "retrieval.query" for searching
            truncate_input: Whether to truncate if needed
            
        Returns:
            Embedding vector (1024-dimensional)
            
        Raises:
            ValueError: If a local path is provided instead of URL
        """
        try:
            if not image_path_or_url:
                logger.warning("Empty image path/URL provided")
                return np.zeros(self.dimensions)
            
            # For Jina API, we need URLs. If it's a local path, raise an error
            if not image_path_or_url.startswith(('http://', 'https://')):
                error_msg = (
                    f"Local image path provided: {image_path_or_url}. "
                    "Jina API requires public URLs. Please upload the image to a URL service first, "
                    "or use text descriptions as an alternative."
                )
                logger.error(error_msg)
                raise ValueError(error_msg)
            
            inputs = [{"image": image_path_or_url}]
            embeddings = self._call_jina_api(inputs, task=task, truncate_input=truncate_input)
            
            if embeddings and len(embeddings) > 0:
                return embeddings[0]
            
            logger.warning("Failed to generate image embedding")
            return np.zeros(self.dimensions)
        
        except ValueError:
            # Re-raise ValueError for invalid inputs
            raise
        except Exception as e:
            logger.error(f"Failed to embed image: {e}")
            return np.zeros(self.dimensions)
    
    def embed_multimodal(
        self,
        text: Optional[str] = None,
        image_url: Optional[str] = None,
        task: str = "retrieval.passage",
        truncate_input: bool = True
    ) -> np.ndarray:
        """
        Generate embedding from text and/or image.
        
        Note: Jina v4 processes each modality separately and returns separate embeddings.
        For combined representation, we average them.
        
        Args:
            text: Optional text input
            image_url: Optional image URL
            task: "retrieval.passage" for storage, "retrieval.query" for search
            truncate_input: Whether to truncate input
            
        Returns:
            Combined embedding vector (1024-dimensional)
        """
        inputs = []
        
        if text and text.strip():
            inputs.append({"text": text})
        if image_url and image_url.startswith(('http://', 'https://')):
            inputs.append({"image": image_url})
        
        if not inputs:
            logger.warning("No valid input provided for multimodal embedding")
            return np.zeros(self.dimensions)
        
        try:
            embeddings = self._call_jina_api(inputs, task=task, truncate_input=truncate_input)
            
            if not embeddings:
                return np.zeros(self.dimensions)
            
            # Average the embeddings for combined representation
            combined = np.mean(embeddings, axis=0)
            
            # Normalize
            norm = np.linalg.norm(combined)
            if norm > 0:
                combined = combined / norm
            
            return combined
        
        except ValueError:
            # Re-raise ValueError for invalid inputs
            raise
        except Exception as e:
            logger.error(f"Failed to create multimodal embedding: {e}")
            return np.zeros(self.dimensions)
    
    def batch_embed_text(
        self, 
        texts: List[str],
        task: str = "retrieval.passage",
        truncate_input: bool = True
    ) -> np.ndarray:
        """
        Generate embeddings for multiple texts.
        
        Args:
            texts: List of text strings
            task: "retrieval.passage" for storage, "retrieval.query" for search
            truncate_input: Whether to truncate inputs
            
        Returns:
            Array of embedding vectors
        """
        try:
            if not texts:
                return np.zeros((0, self.dimensions))
            
            # Filter out empty texts
            valid_texts = [t for t in texts if t and t.strip()]
            if not valid_texts:
                logger.warning("No valid texts provided for batch embedding")
                return np.zeros((len(texts), self.dimensions))
            
            inputs = [{"text": text} for text in valid_texts]
            embeddings = self._call_jina_api(inputs, task=task, truncate_input=truncate_input)
            
            if embeddings:
                return np.array(embeddings)
            
            return np.zeros((len(texts), self.dimensions))
        
        except ValueError:
            # Re-raise ValueError for invalid task
            raise
        except Exception as e:
            logger.error(f"Failed to batch embed texts: {e}")
            return np.zeros((len(texts), self.dimensions))
    
    def embed_query(self, text: str, truncate_input: bool = True) -> np.ndarray:
        """
        Convenience method for embedding queries (searches).
        Uses retrieval.query task.
        
        Args:
            text: Query text
            truncate_input: Whether to truncate input
            
        Returns:
            Query embedding vector
        """
        return self.embed_text(text, task="retrieval.query", truncate_input=truncate_input)
    
    def embed_passage(self, text: str, truncate_input: bool = True) -> np.ndarray:
        """
        Convenience method for embedding passages (evidence/documents).
        Uses retrieval.passage task.
        
        Args:
            text: Passage text
            truncate_input: Whether to truncate input
            
        Returns:
            Passage embedding vector
        """
        return self.embed_text(text, task="retrieval.passage", truncate_input=truncate_input)


# Global embedder instance
_embedder = None


def get_embedder() -> JinaEmbedder:
    """Get or create global embedder instance."""
    global _embedder
    if _embedder is None:
        _embedder = JinaEmbedder()
    return _embedder

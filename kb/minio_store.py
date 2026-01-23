"""MinIO Object Storage for PoliSpace Evidence and Data Files.

This module implements a MinIO storage layer that acts as the primary storage
for evidence files, case data, and other large objects. The flow is:

Data → MinIO → References stored in Neo4j and Qdrant

This ensures:
- Minimal redundancy (files stored once in MinIO)
- Efficient storage (no base64 encoding overhead)
- Better performance (dedicated object storage)
"""
import logging
import hashlib
import io
from typing import Dict, Any, Optional, Tuple
from datetime import datetime

from minio import Minio
from minio.error import S3Error

from utils.config import config

logger = logging.getLogger(__name__)


class MinIOStore:
    """
    MinIO Object Storage for evidence files and case data.
    
    Buckets:
    - evidence: Stores evidence files (images, audio, video, documents)
    - cases: Stores case-related data
    - temp: Temporary storage for processing
    """
    
    def __init__(self):
        """Initialize MinIO client."""
        self.client = None
        self.buckets = {
            "evidence": config.MINIO_EVIDENCE_BUCKET,
            "cases": config.MINIO_CASES_BUCKET,
            "temp": config.MINIO_TEMP_BUCKET,
        }
        self._initialize_client()
        self._ensure_buckets()
    
    def _initialize_client(self):
        """Initialize MinIO client with configuration."""
        try:
            self.client = Minio(
                config.MINIO_ENDPOINT,
                access_key=config.MINIO_ACCESS_KEY,
                secret_key=config.MINIO_SECRET_KEY,
                secure=config.MINIO_SECURE
            )
            logger.info("MinIO client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize MinIO client: {e}")
            logger.warning("MinIO features will be unavailable")
    
    def _ensure_buckets(self):
        """Ensure all required buckets exist."""
        if not self.client:
            return
        
        for bucket_name, bucket_id in self.buckets.items():
            try:
                if not self.client.bucket_exists(bucket_id):
                    self.client.make_bucket(bucket_id)
                    logger.info(f"Created MinIO bucket: {bucket_id}")
                else:
                    logger.debug(f"MinIO bucket exists: {bucket_id}")
            except S3Error as e:
                logger.error(f"Error creating bucket {bucket_id}: {e}")
    
    def store_evidence_file(
        self,
        evidence_id: str,
        file_data: bytes,
        content_type: str,
        metadata: Dict[str, Any]
    ) -> Optional[str]:
        """
        Store evidence file in MinIO.
        
        Args:
            evidence_id: Unique evidence identifier (UUID)
            file_data: Binary file data
            content_type: MIME type of the file
            metadata: Additional metadata (description, source, etc.)
        
        Returns:
            MinIO object path (bucket/object_name) or None if failed
        """
        if not self.client:
            logger.error("MinIO client not available")
            return None
        
        try:
            # Create object name: evidence/{evidence_id}
            object_name = f"evidence/{evidence_id}"
            
            # Prepare metadata for MinIO
            minio_metadata = {
                "evidence-id": evidence_id,
                "content-hash": hashlib.sha256(file_data).hexdigest(),
                "uploaded-at": datetime.now().isoformat(),
                "description": metadata.get("description", "")[:200],  # Truncate for header
                "source": metadata.get("source", "unknown"),
            }
            
            # Store file in MinIO
            file_stream = io.BytesIO(file_data)
            self.client.put_object(
                bucket_name=self.buckets["evidence"],
                object_name=object_name,
                data=file_stream,
                length=len(file_data),
                content_type=content_type,
                metadata=minio_metadata
            )
            
            # Return MinIO path
            minio_path = f"{self.buckets['evidence']}/{object_name}"
            logger.info(f"Stored evidence file in MinIO: {minio_path}")
            return minio_path
            
        except S3Error as e:
            logger.error(f"MinIO S3 error storing evidence: {e}")
            return None
        except Exception as e:
            logger.error(f"Error storing evidence in MinIO: {e}")
            return None
    
    def get_evidence_file(
        self,
        evidence_id: str
    ) -> Optional[Tuple[bytes, Dict[str, Any]]]:
        """
        Retrieve evidence file from MinIO.
        
        Args:
            evidence_id: Evidence identifier
        
        Returns:
            Tuple of (file_data, metadata) or None if not found
        """
        if not self.client:
            logger.error("MinIO client not available")
            return None
        
        try:
            # Object name: evidence/{evidence_id}
            object_name = f"evidence/{evidence_id}"
            
            # Get object from MinIO
            response = self.client.get_object(
                bucket_name=self.buckets["evidence"],
                object_name=object_name
            )
            
            # Read file data
            file_data = response.read()
            
            # Get metadata
            stat = self.client.stat_object(
                bucket_name=self.buckets["evidence"],
                object_name=object_name
            )
            
            metadata = {
                "content_type": stat.content_type,
                "size": stat.size,
                "last_modified": stat.last_modified.isoformat() if stat.last_modified else None,
                "metadata": stat.metadata if stat.metadata else {}
            }
            
            logger.info(f"Retrieved evidence file from MinIO: {evidence_id}")
            return file_data, metadata
            
        except S3Error as e:
            if e.code == "NoSuchKey":
                logger.warning(f"Evidence file not found in MinIO: {evidence_id}")
            else:
                logger.error(f"MinIO S3 error retrieving evidence: {e}")
            return None
        except Exception as e:
            logger.error(f"Error retrieving evidence from MinIO: {e}")
            return None
    
    def delete_evidence_file(self, evidence_id: str) -> bool:
        """
        Delete evidence file from MinIO.
        
        Args:
            evidence_id: Evidence identifier
        
        Returns:
            True if successful, False otherwise
        """
        if not self.client:
            logger.error("MinIO client not available")
            return False
        
        try:
            object_name = f"evidence/{evidence_id}"
            
            self.client.remove_object(
                bucket_name=self.buckets["evidence"],
                object_name=object_name
            )
            
            logger.info(f"Deleted evidence file from MinIO: {evidence_id}")
            return True
            
        except S3Error as e:
            logger.error(f"MinIO S3 error deleting evidence: {e}")
            return False
        except Exception as e:
            logger.error(f"Error deleting evidence from MinIO: {e}")
            return False
    
    def check_evidence_exists(self, evidence_id: str) -> bool:
        """
        Check if evidence file exists in MinIO.
        
        Args:
            evidence_id: Evidence identifier
        
        Returns:
            True if exists, False otherwise
        """
        if not self.client:
            return False
        
        try:
            object_name = f"evidence/{evidence_id}"
            
            self.client.stat_object(
                bucket_name=self.buckets["evidence"],
                object_name=object_name
            )
            
            return True
            
        except S3Error as e:
            if e.code == "NoSuchKey":
                return False
            logger.error(f"MinIO S3 error checking evidence: {e}")
            return False
        except Exception as e:
            logger.error(f"Error checking evidence in MinIO: {e}")
            return False
    
    def get_evidence_url(self, evidence_id: str, expires_in_seconds: int = 3600) -> Optional[str]:
        """
        Get a presigned URL for direct evidence file access.
        
        Args:
            evidence_id: Evidence identifier
            expires_in_seconds: URL expiration time (default 1 hour)
        
        Returns:
            Presigned URL or None if failed
        """
        if not self.client:
            logger.error("MinIO client not available")
            return None
        
        try:
            object_name = f"evidence/{evidence_id}"
            
            url = self.client.presigned_get_object(
                bucket_name=self.buckets["evidence"],
                object_name=object_name,
                expires=expires_in_seconds
            )
            
            logger.info(f"Generated presigned URL for evidence: {evidence_id}")
            return url
            
        except S3Error as e:
            logger.error(f"MinIO S3 error generating URL: {e}")
            return None
        except Exception as e:
            logger.error(f"Error generating presigned URL: {e}")
            return None

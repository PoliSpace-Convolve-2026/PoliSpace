"""Sinkhorn algorithm for optimal transport-based case similarity.

This module implements entropy-regularized optimal transport (Sinkhorn distance)
for comparing cases with multiple evidence embeddings.
"""
import logging
import numpy as np
from typing import List, Tuple
from scipy.special import softmax

logger = logging.getLogger(__name__)


def compute_cost_matrix(
    embeddings_a: np.ndarray,
    embeddings_b: np.ndarray
) -> np.ndarray:
    """
    Compute pairwise cost matrix between two sets of embeddings.
    Cost is defined as 1 - cosine_similarity.
    
    Args:
        embeddings_a: Array of shape (n, d) - first set of embeddings
        embeddings_b: Array of shape (m, d) - second set of embeddings
    
    Returns:
        Cost matrix of shape (n, m)
    """
    # Normalize embeddings for cosine similarity
    a_norm = embeddings_a / (np.linalg.norm(embeddings_a, axis=1, keepdims=True) + 1e-10)
    b_norm = embeddings_b / (np.linalg.norm(embeddings_b, axis=1, keepdims=True) + 1e-10)
    
    # Compute cosine similarity matrix
    similarity = np.dot(a_norm, b_norm.T)
    
    # Convert to cost: cost = 1 - similarity
    # Values range from 0 (identical) to 2 (opposite directions)
    cost = 1.0 - similarity
    
    return cost


def sinkhorn_distance(
    embeddings_a: np.ndarray,
    embeddings_b: np.ndarray,
    epsilon: float = 0.05,
    max_iter: int = 100,
    tol: float = 1e-6
) -> float:
    """
    Compute Sinkhorn distance between two sets of embeddings.
    
    Uses entropy-regularized optimal transport to find soft matching between
    two sets of vectors. This provides a more nuanced similarity measure when
    cases have multiple evidence embeddings.
    
    Algorithm:
    1. Compute cost matrix C_ij = 1 - cos(a_i, b_j)
    2. Initialize uniform weights p_i = 1/n, q_j = 1/m
    3. Compute kernel K_ij = exp(-C_ij / epsilon)
    4. Iteratively rescale rows and columns to match marginals
    5. Return weighted sum of costs: sum(T_ij * C_ij)
    
    Args:
        embeddings_a: Array of shape (n, d) - first case embeddings
        embeddings_b: Array of shape (m, d) - second case embeddings
        epsilon: Entropy regularization parameter (smaller = more discrete, larger = softer)
                Default 0.05 as recommended
        max_iter: Maximum number of Sinkhorn iterations
        tol: Convergence tolerance
    
    Returns:
        Sinkhorn distance (float) - lower is more similar
    """
    n, m = embeddings_a.shape[0], embeddings_b.shape[0]
    
    # Edge case: if either set is empty, return maximum distance
    if n == 0 or m == 0:
        return 2.0  # Maximum possible distance (1 - (-1))
    
    # Compute cost matrix
    C = compute_cost_matrix(embeddings_a, embeddings_b)
    
    # Initialize uniform weights
    p = np.ones(n) / n
    q = np.ones(m) / m
    
    # Compute kernel: K_ij = exp(-C_ij / epsilon)
    K = np.exp(-C / epsilon)
    
    # Initialize scaling vectors
    u = np.ones(n)
    v = np.ones(m)
    
    # Sinkhorn iterations
    for iteration in range(max_iter):
        u_prev = u.copy()
        
        # Update u: u = p / (K @ v)
        u = p / (K @ v + 1e-10)
        
        # Update v: v = q / (K.T @ u)
        v = q / (K.T @ u + 1e-10)
        
        # Check convergence
        if np.max(np.abs(u - u_prev)) < tol:
            logger.debug(f"Sinkhorn converged in {iteration + 1} iterations")
            break
    
    # Compute transport plan: T = diag(u) @ K @ diag(v)
    T = u[:, np.newaxis] * K * v[np.newaxis, :]
    
    # Sinkhorn distance: sum of weighted costs
    distance = np.sum(T * C)
    
    return distance


def sinkhorn_similarity(
    embeddings_a: np.ndarray,
    embeddings_b: np.ndarray,
    epsilon: float = 0.05,
    max_iter: int = 100
) -> float:
    """
    Compute Sinkhorn-based similarity score (1 - normalized_distance).
    
    Converts Sinkhorn distance to a similarity score in [0, 1] range,
    where 1 means identical and 0 means maximally different.
    
    Args:
        embeddings_a: Array of shape (n, d) - first case embeddings
        embeddings_b: Array of shape (m, d) - second case embeddings
        epsilon: Entropy regularization parameter
        max_iter: Maximum iterations
    
    Returns:
        Similarity score in [0, 1] range
    """
    distance = sinkhorn_distance(embeddings_a, embeddings_b, epsilon, max_iter)
    
    # Normalize distance to [0, 1] range
    # Maximum possible distance is 2.0 (when embeddings point in opposite directions)
    normalized_distance = min(distance / 2.0, 1.0)
    
    # Convert to similarity
    similarity = 1.0 - normalized_distance
    
    return similarity


def batch_sinkhorn_similarity(
    query_embeddings: np.ndarray,
    candidate_embeddings_list: List[np.ndarray],
    epsilon: float = 0.05,
    max_iter: int = 100
) -> List[float]:
    """
    Compute Sinkhorn similarity between query and multiple candidate cases.
    
    Args:
        query_embeddings: Array of shape (n, d) - query case embeddings
        candidate_embeddings_list: List of arrays, each of shape (m_i, d)
        epsilon: Entropy regularization parameter
        max_iter: Maximum iterations
    
    Returns:
        List of similarity scores
    """
    similarities = []
    
    for candidate_embeddings in candidate_embeddings_list:
        try:
            sim = sinkhorn_similarity(
                query_embeddings,
                candidate_embeddings,
                epsilon=epsilon,
                max_iter=max_iter
            )
            similarities.append(sim)
        except Exception as e:
            logger.error(f"Error computing Sinkhorn similarity: {e}")
            similarities.append(0.0)  # Default to no similarity on error
    
    return similarities

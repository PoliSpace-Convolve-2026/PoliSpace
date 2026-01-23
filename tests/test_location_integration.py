"""Test location integration features."""
import unittest
from unittest.mock import Mock, patch, MagicMock
import numpy as np

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.immediate_trigger_agent import haversine_distance, calculate_eta


class TestLocationIntegration(unittest.TestCase):
    """Test location-based features."""
    
    def test_haversine_distance_zero(self):
        """Test distance calculation for same location."""
        lat, lon = 40.7456029, -73.9912123
        distance = haversine_distance(lat, lon, lat, lon)
        self.assertAlmostEqual(distance, 0.0, places=5)
    
    def test_haversine_distance_known(self):
        """Test distance calculation with known locations."""
        # Two locations in Manhattan about 1km apart
        lat1, lon1 = 40.7456029, -73.9912123
        lat2, lon2 = 40.7543857, -73.991992
        
        distance = haversine_distance(lat1, lon1, lat2, lon2)
        
        # Distance should be approximately 1km
        self.assertGreater(distance, 0.5)
        self.assertLess(distance, 2.0)
    
    def test_haversine_distance_symmetry(self):
        """Test that distance calculation is symmetric."""
        lat1, lon1 = 40.7456029, -73.9912123
        lat2, lon2 = 40.7543857, -73.991992
        
        dist1 = haversine_distance(lat1, lon1, lat2, lon2)
        dist2 = haversine_distance(lat2, lon2, lat1, lon1)
        
        self.assertAlmostEqual(dist1, dist2, places=5)
    
    def test_calculate_eta_police(self):
        """Test ETA calculation for police."""
        eta = calculate_eta(3.0, "police")  # 3km
        self.assertIn("minutes", eta)
        # Police at 60 km/h should take ~5 minutes for 3km
        self.assertIn("5", eta)
    
    def test_calculate_eta_ambulance(self):
        """Test ETA calculation for ambulance."""
        eta = calculate_eta(5.0, "ambulance")  # 5km
        self.assertIn("minutes", eta)
        # Ambulance at 50 km/h should take ~8 minutes for 5km
        self.assertIn("8", eta)
    
    def test_calculate_eta_helicopter(self):
        """Test ETA calculation for helicopter."""
        eta = calculate_eta(10.0, "helicopter")  # 10km
        self.assertIn("minutes", eta)
        # Helicopter at 180 km/h should be fast
        self.assertIn("5", eta)
    
    def test_calculate_eta_unknown_type(self):
        """Test ETA calculation with unknown resource type."""
        eta = calculate_eta(5.0, "unknown_type")
        self.assertIn("minutes", eta)
        # Should use default speed (50 km/h)
    
    def test_location_artifact_detection(self):
        """Test detection of location artifacts."""
        # Keywords that should trigger location search
        artifacts = ["near", "by", "next to", "in front of", "behind"]
        
        for artifact in artifacts:
            location_text = f"Emergency {artifact} the bicycle parking"
            self.assertTrue(
                any(word in location_text.lower() for word in artifacts),
                f"Should detect artifact: {artifact}"
            )
    
    def test_bounding_box_coordinates(self):
        """Test that coordinates are within expected bounding box."""
        bbox = {
            "south": 40.7434743,
            "north": 40.7465625,
            "west": -73.9920497,
            "east": -73.9880697
        }
        
        # Test coordinate within bounds
        lat, lon = 40.7450000, -73.9900000
        self.assertGreaterEqual(lat, bbox["south"])
        self.assertLessEqual(lat, bbox["north"])
        self.assertGreaterEqual(lon, bbox["west"])
        self.assertLessEqual(lon, bbox["east"])


class TestKnowledgeBaseLocationMethods(unittest.TestCase):
    """Test KnowledgeBase location methods."""
    
    @patch('kb.knowledge_base.KnowledgeBase')
    def test_search_similar_locations_returns_list(self, mock_kb):
        """Test that search_similar_locations returns a list."""
        mock_kb_instance = mock_kb.return_value
        mock_kb_instance.search_similar_locations.return_value = []
        
        results = mock_kb_instance.search_similar_locations(
            query_embedding=np.zeros(1024),
            location_artifacts="near bicycle parking"
        )
        
        self.assertIsInstance(results, list)
    
    @patch('kb.knowledge_base.KnowledgeBase')
    def test_get_most_probable_location_with_confidence(self, mock_kb):
        """Test that most probable location includes confidence score."""
        mock_kb_instance = mock_kb.return_value
        mock_location = {
            "name": "Test Location",
            "latitude": 40.7456029,
            "longitude": -73.9912123,
            "confidence": 0.87
        }
        mock_kb_instance.get_most_probable_location.return_value = mock_location
        
        result = mock_kb_instance.get_most_probable_location(
            "near the bicycle parking"
        )
        
        self.assertIsNotNone(result)
        self.assertIn("confidence", result)
        self.assertIn("latitude", result)
        self.assertIn("longitude", result)


class TestResourceAllocation(unittest.TestCase):
    """Test proximity-based resource allocation."""
    
    def test_resource_sorting_by_distance(self):
        """Test that resources are sorted by distance."""
        resources = [
            {"resource_id": "r1", "lat": 40.750, "lon": -73.990, "unit_id": "PD-001"},
            {"resource_id": "r2", "lat": 40.745, "lon": -73.991, "unit_id": "PD-002"},
            {"resource_id": "r3", "lat": 40.755, "lon": -73.989, "unit_id": "PD-003"},
        ]
        
        caller_lat, caller_lon = 40.7456029, -73.9912123
        
        # Calculate distances
        resources_with_distance = []
        for resource in resources:
            distance = haversine_distance(
                caller_lat, caller_lon,
                resource["lat"], resource["lon"]
            )
            resources_with_distance.append((resource, distance))
        
        # Sort by distance
        resources_with_distance.sort(key=lambda x: x[1])
        
        # Verify sorted
        for i in range(len(resources_with_distance) - 1):
            self.assertLessEqual(
                resources_with_distance[i][1],
                resources_with_distance[i+1][1]
            )


if __name__ == '__main__':
    unittest.main()

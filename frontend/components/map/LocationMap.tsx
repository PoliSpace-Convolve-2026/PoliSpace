/**
 * Interactive Location Map Component
 * 
 * Displays Manhattan bounding box with seeded locations, resources,
 * and similar location search results with confidence values.
 */

"use client";

import { useEffect, useState, useCallback } from "react";
import dynamic from "next/dynamic";
import {
  LocationResponse,
  MapResourceResponse,
  SimilarLocationResponse,
  MapDataResponse,
} from "@/lib/types";
import {
  getMapData,
  searchSimilarLocations,
} from "@/services/api";
import { Button } from "@/components/ui/Button";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { ErrorMessage } from "@/components/ui/ErrorMessage";

// Dynamically import Map components to avoid SSR issues
const MapContainer = dynamic(
  () => import("react-leaflet").then((mod) => mod.MapContainer),
  { ssr: false }
);
const TileLayer = dynamic(
  () => import("react-leaflet").then((mod) => mod.TileLayer),
  { ssr: false }
);
const Marker = dynamic(
  () => import("react-leaflet").then((mod) => mod.Marker),
  { ssr: false }
);
const Popup = dynamic(
  () => import("react-leaflet").then((mod) => mod.Popup),
  { ssr: false }
);
const Rectangle = dynamic(
  () => import("react-leaflet").then((mod) => mod.Rectangle),
  { ssr: false }
);

// Resource type colors
const RESOURCE_COLORS: Record<string, string> = {
  police: "#3B82F6",      // blue
  ambulance: "#EF4444",   // red
  fire_truck: "#F97316",  // orange
  swat: "#6366F1",        // indigo
  bomb_squad: "#8B5CF6",  // purple
  k9_unit: "#10B981",     // emerald
  helicopter: "#06B6D4",  // cyan
};

// Category colors for locations
const CATEGORY_COLORS: Record<string, string> = {
  pois: "#22C55E",        // green
  buildings: "#A855F7",   // purple
  streets: "#6B7280",     // gray
  localities: "#F59E0B",  // amber
  cycle_paths: "#14B8A6", // teal
  intersections: "#EC4899", // pink
};

interface LocationMapProps {
  showResources?: boolean;
  showLocations?: boolean;
  locationLimit?: number;
}

export function LocationMap({
  showResources = true,
  showLocations = true,
  locationLimit = 100,
}: LocationMapProps) {
  const [mapData, setMapData] = useState<MapDataResponse | null>(null);
  const [similarLocations, setSimilarLocations] = useState<SimilarLocationResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [isClient, setIsClient] = useState(false);

  // Ensure we're on the client
  useEffect(() => {
    setIsClient(true);
  }, []);

  // Load map data
  const loadMapData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await getMapData(locationLimit);
      setMapData(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load map data");
    } finally {
      setLoading(false);
    }
  }, [locationLimit]);

  useEffect(() => {
    if (isClient) {
      loadMapData();
    }
  }, [loadMapData, isClient]);

  // Search for similar locations
  const handleSearch = async () => {
    if (!searchQuery.trim()) return;

    try {
      setSearching(true);
      const result = await searchSimilarLocations(searchQuery, 10);
      setSimilarLocations(result.locations);
    } catch (err) {
      console.error("Search error:", err);
    } finally {
      setSearching(false);
    }
  };

  // Clear search results
  const clearSearch = () => {
    setSimilarLocations([]);
    setSearchQuery("");
  };

  if (!isClient) {
    return (
      <div className="flex justify-center items-center h-96">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex justify-center items-center h-96">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (error) {
    return <ErrorMessage message={error} onRetry={loadMapData} />;
  }

  if (!mapData) {
    return <ErrorMessage message="No map data available" />;
  }

  const { bounding_box, locations, resources } = mapData;
  
  // Calculate map center
  const centerLat = (bounding_box.south + bounding_box.north) / 2;
  const centerLng = (bounding_box.west + bounding_box.east) / 2;

  // Bounding box bounds for rectangle
  const bounds: [[number, number], [number, number]] = [
    [bounding_box.south, bounding_box.west],
    [bounding_box.north, bounding_box.east],
  ];

  return (
    <div className="space-y-4">
      {/* Search Bar */}
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4">
        <h3 className="text-lg font-semibold mb-3 text-gray-900 dark:text-white">
          Search Similar Locations
        </h3>
        <div className="flex gap-2">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSearch()}
            placeholder="Describe location (e.g., near coffee shop, bicycle parking)"
            className="flex-1 px-4 py-2 border rounded-lg dark:bg-gray-700 dark:border-gray-600 dark:text-white"
          />
          <Button onClick={handleSearch} disabled={searching || !searchQuery.trim()}>
            {searching ? "Searching..." : "Search"}
          </Button>
          {similarLocations.length > 0 && (
            <Button onClick={clearSearch} variant="secondary">
              Clear
            </Button>
          )}
        </div>
        
        {/* Similar Locations Results */}
        {similarLocations.length > 0 && (
          <div className="mt-4">
            <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
              Found {similarLocations.length} similar locations:
            </h4>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
              {similarLocations.map((loc, idx) => (
                <div
                  key={loc.location_id}
                  className="bg-gray-50 dark:bg-gray-700 rounded p-2 text-sm"
                >
                  <div className="flex items-center gap-2">
                    <span className="w-6 h-6 rounded-full bg-yellow-500 text-white flex items-center justify-center text-xs font-bold">
                      {idx + 1}
                    </span>
                    <span className="font-medium text-gray-900 dark:text-white truncate">
                      {loc.name}
                    </span>
                  </div>
                  <div className="text-gray-600 dark:text-gray-400 text-xs mt-1">
                    Confidence: {(loc.confidence * 100).toFixed(1)}%
                  </div>
                  {loc.category && (
                    <div className="text-gray-500 dark:text-gray-500 text-xs">
                      Category: {loc.category}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Map Legend */}
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4">
        <h3 className="text-sm font-semibold mb-2 text-gray-900 dark:text-white">
          Legend
        </h3>
        <div className="flex flex-wrap gap-4 text-xs">
          {showResources && (
            <div className="flex flex-wrap gap-2">
              <span className="text-gray-600 dark:text-gray-400">Resources:</span>
              {Object.entries(RESOURCE_COLORS).map(([type, color]) => (
                <div key={type} className="flex items-center gap-1">
                  <span
                    className="w-3 h-3 rounded-full"
                    style={{ backgroundColor: color }}
                  />
                  <span className="text-gray-700 dark:text-gray-300">
                    {type.replace("_", " ")}
                  </span>
                </div>
              ))}
            </div>
          )}
          {showLocations && (
            <div className="flex flex-wrap gap-2">
              <span className="text-gray-600 dark:text-gray-400">Locations:</span>
              {Object.entries(CATEGORY_COLORS).map(([category, color]) => (
                <div key={category} className="flex items-center gap-1">
                  <span
                    className="w-3 h-3 rounded-full"
                    style={{ backgroundColor: color }}
                  />
                  <span className="text-gray-700 dark:text-gray-300">
                    {category}
                  </span>
                </div>
              ))}
            </div>
          )}
          {similarLocations.length > 0 && (
            <div className="flex items-center gap-1">
              <span className="w-3 h-3 rounded-full bg-yellow-500" />
              <span className="text-gray-700 dark:text-gray-300">
                Search Results
              </span>
            </div>
          )}
        </div>
      </div>

      {/* Map Container */}
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow overflow-hidden">
        <div className="h-[600px] w-full">
          <MapComponent
            center={[centerLat, centerLng]}
            bounds={bounds}
            locations={showLocations ? locations : []}
            resources={showResources ? resources : []}
            similarLocations={similarLocations}
          />
        </div>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4 text-center">
          <div className="text-2xl font-bold text-gray-900 dark:text-white">
            {locations.length}
          </div>
          <div className="text-sm text-gray-600 dark:text-gray-400">
            Locations
          </div>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4 text-center">
          <div className="text-2xl font-bold text-gray-900 dark:text-white">
            {resources.length}
          </div>
          <div className="text-sm text-gray-600 dark:text-gray-400">
            Resources
          </div>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4 text-center">
          <div className="text-2xl font-bold text-gray-900 dark:text-white">
            {similarLocations.length}
          </div>
          <div className="text-sm text-gray-600 dark:text-gray-400">
            Search Results
          </div>
        </div>
        <div className="bg-white dark:bg-gray-800 rounded-lg shadow p-4 text-center">
          <div className="text-xs font-mono text-gray-900 dark:text-white">
            {bounding_box.south.toFixed(4)}, {bounding_box.west.toFixed(4)}
            <br />
            {bounding_box.north.toFixed(4)}, {bounding_box.east.toFixed(4)}
          </div>
          <div className="text-sm text-gray-600 dark:text-gray-400">
            Bounding Box
          </div>
        </div>
      </div>
    </div>
  );
}

// Separate component for the actual map to handle Leaflet
interface MapComponentProps {
  center: [number, number];
  bounds: [[number, number], [number, number]];
  locations: LocationResponse[];
  resources: MapResourceResponse[];
  similarLocations: SimilarLocationResponse[];
}

function MapComponent({
  center,
  bounds,
  locations,
  resources,
  similarLocations,
}: MapComponentProps) {
  const [L, setL] = useState<typeof import("leaflet") | null>(null);

  useEffect(() => {
    // Import Leaflet only on client side
    import("leaflet").then((leaflet) => {
      setL(leaflet.default);
    });
  }, []);

  if (!L) {
    return (
      <div className="flex justify-center items-center h-full">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  // Create custom icons
  const createIcon = (color: string, size: number = 10) => {
    return L.divIcon({
      className: "custom-marker",
      html: `<div style="background-color: ${color}; width: ${size}px; height: ${size}px; border-radius: 50%; border: 2px solid white; box-shadow: 0 2px 4px rgba(0,0,0,0.3);"></div>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    });
  };

  const createNumberedIcon = (number: number, color: string) => {
    return L.divIcon({
      className: "numbered-marker",
      html: `<div style="background-color: ${color}; width: 24px; height: 24px; border-radius: 50%; border: 2px solid white; box-shadow: 0 2px 4px rgba(0,0,0,0.3); display: flex; align-items: center; justify-content: center; color: white; font-weight: bold; font-size: 12px;">${number}</div>`,
      iconSize: [24, 24],
      iconAnchor: [12, 12],
    });
  };

  return (
    <>
      <MapContainer
        center={center}
        zoom={16}
        style={{ height: "100%", width: "100%" }}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        {/* Bounding Box Rectangle */}
        <Rectangle
          bounds={bounds}
          pathOptions={{
            color: "#3B82F6",
            weight: 2,
            fillOpacity: 0.1,
            dashArray: "5, 5",
          }}
        />

        {/* Location Markers */}
        {locations.map((loc) => {
          if (!loc.latitude || !loc.longitude) return null;
          const color = CATEGORY_COLORS[loc.category || "pois"] || "#22C55E";
          return (
            <Marker
              key={loc.location_id}
              position={[loc.latitude, loc.longitude]}
              icon={createIcon(color, 8)}
            >
              <Popup>
                <div className="text-sm">
                  <div className="font-bold">{loc.name}</div>
                  {loc.category && (
                    <div className="text-gray-600">Category: {loc.category}</div>
                  )}
                  {loc.amenity && (
                    <div className="text-gray-600">Amenity: {loc.amenity}</div>
                  )}
                  {loc.description && (
                    <div className="text-gray-500 text-xs mt-1">
                      {loc.description.slice(0, 100)}...
                    </div>
                  )}
                </div>
              </Popup>
            </Marker>
          );
        })}

        {/* Resource Markers */}
        {resources.map((res) => {
          const color = RESOURCE_COLORS[res.resource_type] || "#6B7280";
          return (
            <Marker
              key={res.resource_id}
              position={[res.latitude, res.longitude]}
              icon={createIcon(color, 14)}
            >
              <Popup>
                <div className="text-sm">
                  <div className="font-bold">{res.unit_id}</div>
                  <div className="text-gray-600">
                    Type: {res.resource_type.replace("_", " ")}
                  </div>
                  <div className="text-gray-600">Status: {res.status}</div>
                  <div className="text-gray-600">Location: {res.location}</div>
                  <div className="text-gray-600">Capacity: {res.capacity}</div>
                </div>
              </Popup>
            </Marker>
          );
        })}

        {/* Similar Location Search Results */}
        {similarLocations.map((loc, idx) => {
          if (!loc.latitude || !loc.longitude) return null;
          return (
            <Marker
              key={`similar-${loc.location_id}`}
              position={[loc.latitude, loc.longitude]}
              icon={createNumberedIcon(idx + 1, "#EAB308")}
            >
              <Popup>
                <div className="text-sm">
                  <div className="font-bold">{loc.name}</div>
                  <div className="text-yellow-600 font-medium">
                    Confidence: {(loc.confidence * 100).toFixed(1)}%
                  </div>
                  {loc.category && (
                    <div className="text-gray-600">Category: {loc.category}</div>
                  )}
                  {loc.description && (
                    <div className="text-gray-500 text-xs mt-1">
                      {loc.description.slice(0, 100)}...
                    </div>
                  )}
                </div>
              </Popup>
            </Marker>
          );
        })}
      </MapContainer>
    </>
  );
}

export default LocationMap;

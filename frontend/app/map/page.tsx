/**
 * Location Map Page
 * 
 * Interactive map showing Manhattan bounding box with seeded locations,
 * resources, and vector similarity search capabilities.
 */

"use client";

import Link from "next/link";
import { LocationMap } from "@/components/map/LocationMap";
import { Button } from "@/components/ui/Button";

export default function MapPage() {
  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900 dark:text-white">
              Location Map
            </h1>
            <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
              Interactive map of Manhattan showing seeded locations, emergency resources,
              and vector similarity search for caller location identification.
            </p>
          </div>
          <div className="flex space-x-3">
            <Link href="/">
              <Button variant="secondary">← Back to Dashboard</Button>
            </Link>
          </div>
        </div>
      </div>

      <LocationMap
        showLocations={true}
        showResources={true}
        locationLimit={200}
      />
    </div>
  );
}

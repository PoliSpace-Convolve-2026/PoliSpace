/**
 * Resource display component
 */

"use client";

import { ResourceResponse } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { getResourceTypeIcon, formatTimestamp } from "@/lib/utils";

interface ResourceDisplayProps {
  resources: ResourceResponse[];
}

export function ResourceDisplay({ resources }: ResourceDisplayProps) {
  if (resources.length === 0) {
    return (
      <div className="text-center py-8 text-gray-500 dark:text-gray-400">
        No resources allocated yet
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {resources.map((resource, index) => (
        <Card key={index}>
          <CardContent className="p-4">
            <div className="flex items-start justify-between">
              <div className="flex items-start space-x-3 flex-1">
                <span className="text-3xl" role="img" aria-label={resource.type}>
                  {getResourceTypeIcon(resource.type)}
                </span>
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-1">
                    <h4 className="font-semibold">{resource.unit_id}</h4>
                    <Badge variant="info">{resource.type.replace("_", " ")}</Badge>
                  </div>
                  <div className="text-sm text-gray-600 dark:text-gray-400 space-y-1">
                    <p>
                      <span className="font-medium">Status:</span> {resource.status}
                    </p>
                    <p>
                      <span className="font-medium">ETA:</span> {resource.eta}
                    </p>
                    <p>
                      <span className="font-medium">Destination:</span>{" "}
                      {resource.destination}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      Allocated: {formatTimestamp(resource.allocated_at)}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

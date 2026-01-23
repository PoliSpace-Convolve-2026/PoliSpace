/**
 * Evidence list component
 */

"use client";

import { EvidenceResponse } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { formatTimestamp } from "@/lib/utils";

interface EvidenceListProps {
  evidence: EvidenceResponse[];
  onDownload?: (evidenceId: string) => void;
}

export function EvidenceList({ evidence, onDownload }: EvidenceListProps) {
  if (evidence.length === 0) {
    return (
      <div className="text-center py-8 text-gray-500 dark:text-gray-400">
        No evidence collected yet
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {evidence.map((item, index) => (
        <Card key={item.evidence_id || index}>
          <CardContent className="p-4">
            <div className="flex items-start justify-between">
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-2">
                  <Badge variant="info">{item.type}</Badge>
                  {item.from_neo4j && (
                    <Badge variant="default" className="text-xs">
                      Neo4j
                    </Badge>
                  )}
                </div>
                <p className="text-sm text-gray-700 dark:text-gray-300 mb-2">
                  {item.description}
                </p>
                {item.file_name && (
                  <div className="flex items-center text-xs text-gray-500 dark:text-gray-400">
                    <svg
                      className="w-4 h-4 mr-1"
                      fill="none"
                      stroke="currentColor"
                      viewBox="0 0 24 24"
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13"
                      />
                    </svg>
                    <span>{item.file_name}</span>
                  </div>
                )}
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                  {formatTimestamp(item.timestamp)}
                </p>
              </div>
              {item.evidence_id && item.file_name && onDownload && (
                <button
                  onClick={() => onDownload(item.evidence_id!)}
                  className="ml-2 text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
                  title="Download"
                >
                  <svg
                    className="w-5 h-5"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth={2}
                      d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"
                    />
                  </svg>
                </button>
              )}
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

/**
 * Case list component
 */

"use client";

import Link from "next/link";
import { CaseInfoResponse } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import {
  formatTimestamp,
  formatRelativeTime,
  getEmergencyTypeColor,
  getUrgencyLevelColor,
} from "@/lib/utils";

interface CaseListProps {
  cases: CaseInfoResponse[];
}

export function CaseList({ cases }: CaseListProps) {
  if (cases.length === 0) {
    return (
      <div className="text-center py-12 text-gray-500 dark:text-gray-400">
        <p className="text-lg">No cases found</p>
        <p className="text-sm mt-2">Create a new case to get started</p>
      </div>
    );
  }

  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      {cases.map((caseItem) => (
        <Link key={caseItem.case_id} href={`/cases/${caseItem.case_id}`}>
          <Card className="hover:shadow-md transition-shadow cursor-pointer h-full">
            <CardContent className="p-4">
              <div className="space-y-3">
                <div className="flex items-start justify-between">
                  <h3 className="font-semibold text-lg truncate flex-1">
                    {caseItem.case_id.slice(0, 8)}...
                  </h3>
                  <span className="text-xs text-gray-500 dark:text-gray-400 ml-2">
                    {formatRelativeTime(caseItem.created_at)}
                  </span>
                </div>

                <div className="flex flex-wrap gap-2">
                  {caseItem.emergency_type && (
                    <Badge className={getEmergencyTypeColor(caseItem.emergency_type)}>
                      {caseItem.emergency_type}
                    </Badge>
                  )}
                  {caseItem.urgency_level && (
                    <Badge className={getUrgencyLevelColor(caseItem.urgency_level)}>
                      {caseItem.urgency_level}
                    </Badge>
                  )}
                </div>

                {caseItem.location && (
                  <div className="flex items-center text-sm text-gray-600 dark:text-gray-400">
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
                        d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z"
                      />
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth={2}
                        d="M15 11a3 3 0 11-6 0 3 3 0 016 0z"
                      />
                    </svg>
                    <span className="truncate">{caseItem.location}</span>
                  </div>
                )}

                <div className="text-xs text-gray-500 dark:text-gray-400 pt-2 border-t border-gray-200 dark:border-gray-700">
                  Created: {formatTimestamp(caseItem.created_at)}
                </div>
              </div>
            </CardContent>
          </Card>
        </Link>
      ))}
    </div>
  );
}

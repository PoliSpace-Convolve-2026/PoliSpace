/**
 * Hook for managing single case state
 */

import { useState, useEffect, useCallback, useRef } from "react";
import { EmergencyStateResponse } from "@/lib/types";
import { getCaseState, getWorkflowLogs, WorkflowLogsResponse } from "@/services/api";
import { useWebSocket } from "./useWebSocket";

export function useCase(caseId: string) {
  const [caseState, setCaseState] = useState<EmergencyStateResponse | null>(
    null
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const hasLoadedRef = useRef(false);
  const pollIntervalRef = useRef<NodeJS.Timeout | null>(null);

  const { subscribe } = useWebSocket(caseId);

  const fetchCase = useCallback(async (options?: { showLoading?: boolean }) => {
    if (!caseId) return;

    const showLoading = options?.showLoading ?? !hasLoadedRef.current;
    if (showLoading) {
      setLoading(true);
    }
    setError(null);
    try {
      const state = await getCaseState(caseId);
      setCaseState(state);
      hasLoadedRef.current = true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch case");
    } finally {
      if (showLoading) {
        setLoading(false);
      }
    }
  }, [caseId]);

  // Fetch workflow logs and merge with case state
  const fetchWorkflowLogs = useCallback(async (): Promise<boolean> => {
    if (!caseId) return false;

    try {
      const logs = await getWorkflowLogs(caseId);
      
      if (logs.has_updates) {
        setCaseState((prev) => {
          if (!prev) return prev;
          
          // Merge workflow logs with existing state
          const mergedResources = [...(prev.resources_allocated || [])];
          // Filter out undefined resource_ids before creating the set
          const existingResourceIds = new Set(
            mergedResources
              .map(r => r.resource_id)
              .filter((id): id is string => id !== undefined)
          );
          
          for (const resource of logs.resources_allocated || []) {
            // Only use resource_id for deduplication if it exists
            if (resource.resource_id && !existingResourceIds.has(resource.resource_id)) {
              mergedResources.push(resource);
            } else if (!resource.resource_id) {
              // If no resource_id, use unit_id for deduplication
              const existingUnitIds = new Set(mergedResources.map(r => r.unit_id));
              if (!existingUnitIds.has(resource.unit_id)) {
                mergedResources.push(resource);
              }
            }
          }
          
          const mergedAuthorities = Array.from(new Set([
            ...(prev.authorities_alerted || []),
            ...(logs.authorities_alerted || [])
          ]));
          
          const mergedInvestigations = [...(prev.investigation_updates || [])];
          // Filter out undefined timestamps before creating the set
          const existingTimestamps = new Set(
            mergedInvestigations
              .map(u => u.timestamp)
              .filter((ts): ts is string => ts !== undefined)
          );
          
          for (const update of logs.investigation_updates || []) {
            // Only use timestamp for deduplication if it exists
            if (update.timestamp && !existingTimestamps.has(update.timestamp)) {
              mergedInvestigations.push(update);
            } else if (!update.timestamp) {
              // If no timestamp, use investigator name for deduplication
              const existingInvestigators = new Set(mergedInvestigations.map(u => u.investigator));
              if (!existingInvestigators.has(update.investigator)) {
                mergedInvestigations.push(update);
              }
            }
          }
          
          const mergedSummaries = {
            ...(prev.summaries || {}),
            ...(logs.summaries || {})
          };
          
          return {
            ...prev,
            resources_allocated: mergedResources,
            authorities_alerted: mergedAuthorities,
            investigation_updates: mergedInvestigations,
            summaries: mergedSummaries
          };
        });
        
        // Return workflow_complete status for polling optimization
        return logs.workflow_complete;
      }
      return false;
    } catch (err) {
      // Silently fail workflow log fetching - main state fetch will still work
      console.debug("Error fetching workflow logs:", err);
      return false;
    }
  }, [caseId]);

  useEffect(() => {
    hasLoadedRef.current = false;
    fetchCase({ showLoading: true });
  }, [fetchCase, caseId]);

  // Subscribe to real-time updates
  useEffect(() => {
    const unsubscribe = subscribe("*", () => {
      // Refresh case state on any update without resetting loading state
      fetchCase({ showLoading: false });
      // Also fetch workflow logs from file-based storage
      fetchWorkflowLogs();
    });

    return () => {
      unsubscribe();
    };
  }, [subscribe, fetchCase, fetchWorkflowLogs]);

  // Poll for workflow logs to capture background process updates
  // Polls every 3 seconds initially, stops when workflow is complete
  useEffect(() => {
    let isWorkflowComplete = false;
    
    const pollLogs = async () => {
      if (isWorkflowComplete) return;
      
      const complete = await fetchWorkflowLogs();
      if (complete) {
        isWorkflowComplete = true;
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }
        console.log('[useCase] Workflow complete, stopping log polling');
      }
    };
    
    // Start polling for workflow logs (3 second interval)
    pollIntervalRef.current = setInterval(pollLogs, 3000);
    
    // Also poll immediately
    pollLogs();

    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
    };
  }, [fetchWorkflowLogs]);

  return {
    caseState,
    loading,
    error,
    refresh: () => {
      fetchCase({ showLoading: true });
      fetchWorkflowLogs();
    },
  };
}

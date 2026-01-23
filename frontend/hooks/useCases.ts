/**
 * Hook for managing cases list
 */

import { useState, useEffect, useCallback } from "react";
import { CaseInfoResponse } from "@/lib/types";
import { listCases, createNewCase } from "@/services/api";

export function useCases() {
  const [cases, setCases] = useState<CaseInfoResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCases = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listCases();
      setCases(response.cases);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch cases");
    } finally {
      setLoading(false);
    }
  }, []);

  const createCase = useCallback(async () => {
    try {
      const newCase = await createNewCase();
      await fetchCases();
      return newCase.case_id;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create case");
      throw err;
    }
  }, [fetchCases]);

  useEffect(() => {
    fetchCases();
  }, [fetchCases]);

  return {
    cases,
    loading,
    error,
    refresh: fetchCases,
    createCase,
  };
}

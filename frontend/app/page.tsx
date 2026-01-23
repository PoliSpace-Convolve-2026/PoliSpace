/**
 * Dashboard page - List all cases
 */

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCases } from "@/hooks/useCases";
import { CaseList } from "@/components/cases/CaseList";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { ErrorMessage } from "@/components/ui/ErrorMessage";
import { Button } from "@/components/ui/Button";

export default function DashboardPage() {
  const router = useRouter();
  const { cases, loading, error, refresh, createCase } = useCases();

  const handleCreateCase = async () => {
    try {
      const caseId = await createCase();
      router.push(`/cases/${caseId}`);
    } catch (err) {
      // Error is handled by the hook
      console.error("Failed to create case:", err);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
      <div className="mb-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-100">
              Emergency Cases
            </h1>
            <p className="mt-2 text-sm text-gray-400">
              Manage and monitor all emergency response cases
            </p>
          </div>
          <div className="flex space-x-3">
            <Link href="/map">
              <Button variant="secondary">
                 Location Map
              </Button>
            </Link>
            <Button onClick={refresh} variant="secondary">
              Refresh
            </Button>
            <Button onClick={handleCreateCase}>
              + New Case
            </Button>
          </div>
        </div>
      </div>

      {loading && (
        <div className="flex justify-center items-center py-12">
          <LoadingSpinner size="lg" />
        </div>
      )}

      {error && (
        <ErrorMessage message={error} onRetry={refresh} />
      )}

      {!loading && !error && (
        <>
          <div className="mb-4 text-sm text-gray-400">
            Total cases: {cases.length}
          </div>
          <CaseList cases={cases} />
        </>
      )}
    </div>
  );
}

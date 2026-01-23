/**
 * Evidence upload form component
 */

"use client";

import { useState, FormEvent } from "react";
import { EvidenceType } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";

interface EvidenceUploadFormProps {
  onSubmit: (type: EvidenceType, description: string, file?: File) => Promise<void>;
}

export function EvidenceUploadForm({ onSubmit }: EvidenceUploadFormProps) {
  const [type, setType] = useState<EvidenceType>(EvidenceType.TEXT);
  const [description, setDescription] = useState("");
  const [file, setFile] = useState<File | undefined>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!description.trim()) {
      setError("Description is required");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      await onSubmit(type, description, file);
      // Reset form
      setDescription("");
      setFile(undefined);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit evidence");
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div>
        <label className="block text-sm font-medium text-gray-300 mb-1">
          Evidence Type
        </label>
        <select
          value={type}
          onChange={(e) => setType(e.target.value as EvidenceType)}
          className="w-full rounded-md border border-red-900/30 bg-gray-900/90 text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-600"
        >
          {Object.values(EvidenceType).map((t) => (
            <option key={t} value={t}>
              {t.replace("_", " ").toUpperCase()}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-300 mb-1">
          Description *
        </label>
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Describe the evidence..."
          rows={3}
          className="w-full rounded-md border border-red-900/30 bg-gray-900/90 text-gray-100 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-600"
        />
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-300 mb-1">
          File (optional)
        </label>
        <input
          type="file"
          onChange={(e) => setFile(e.target.files?.[0])}
          className="w-full text-sm text-gray-400 file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-semibold file:bg-red-900/20 file:text-red-400 hover:file:bg-red-900/30"
        />
        {file && (
          <p className="mt-1 text-xs text-gray-400">
            Selected: {file.name}
          </p>
        )}
      </div>

      {error && (
        <div className="text-sm text-red-400">{error}</div>
      )}

      <Button type="submit" disabled={loading} className="w-full">
        {loading ? <LoadingSpinner size="sm" /> : "Submit Evidence"}
      </Button>
    </form>
  );
}

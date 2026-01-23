/**
 * Voice Agent Interface component
 * 
 * Main component for the voice-based emergency call interface.
 * Implements the 4-layer architecture:
 * - Layer 1: Voice Interface (Gemini 2.5 Flash Native Audio)
 * - Layer 2: Shadow Transcript (transcript buffer)
 * - Layer 3: Trigger (dispatch function calling)
 * - Layer 4: Brain (backend integration)
 */

"use client";

import React, { useState, useCallback, useEffect, useRef } from 'react';
import { useLiveVoiceAgent } from '@/hooks/useLiveVoiceAgent';
import { useWebSocket } from '@/hooks/useWebSocket';
import type { VoiceTranscriptEntry, VoiceDispatchPayload, WSAgentProgressMessage } from '@/lib/types';
import { VoiceControlBar } from './VoiceControlBar';
import { VoiceTranscriptDisplay } from './VoiceTranscriptDisplay';
import { VoiceStatusIndicator } from './VoiceStatusIndicator';
import { VoiceWelcomeScreen } from './VoiceWelcomeScreen';

interface VoiceAgentInterfaceProps {
  caseId: string;
  onDispatch?: (payload: VoiceDispatchPayload) => void;
}

export function VoiceAgentInterface({ caseId, onDispatch }: VoiceAgentInterfaceProps) {
  const [transcripts, setTranscripts] = useState<VoiceTranscriptEntry[]>([]);
  const [dispatchPayload, setDispatchPayload] = useState<VoiceDispatchPayload | null>(null);
  const [agentProgress, setAgentProgress] = useState<{
    isProcessing: boolean;
    stage: string;
    message: string;
  }>({ isProcessing: false, stage: '', message: '' });
  const [locationInfo, setLocationInfo] = useState<{
    location: string;
    confidence: number;
    latitude?: number;
    longitude?: number;
  } | null>(null);
  const [metadataStatus, setMetadataStatus] = useState<{
    sufficient: boolean;
    reasons: string[];
  } | null>(null);
  const [summaries, setSummaries] = useState<Record<string, string>>({});
  const [investigationUpdates, setInvestigationUpdates] = useState<Array<{
    investigator: string;
    findings: string;
    confidence?: number;
    timestamp: string;
  }>>([]);
  
  const { subscribe } = useWebSocket(caseId);
  const timeoutRef = useRef<NodeJS.Timeout | null>(null);
  
  // Subscribe to agent progress updates
  useEffect(() => {
    const unsubscribe = subscribe("agent_progress", (msg) => {
      const progressMsg = msg as WSAgentProgressMessage;
      
      if (progressMsg.status === "started" || progressMsg.status === "in_progress") {
        // Clear any existing timeout
        if (timeoutRef.current) {
          clearTimeout(timeoutRef.current);
          timeoutRef.current = null;
        }
        setAgentProgress({
          isProcessing: true,
          stage: progressMsg.stage,
          message: progressMsg.message || ''
        });
      } else if (progressMsg.status === "completed" || progressMsg.status === "error") {
        setAgentProgress({
          isProcessing: false,
          stage: progressMsg.stage,
          message: progressMsg.message || ''
        });
        // Clear the message after a delay
        timeoutRef.current = setTimeout(() => {
          setAgentProgress(prev => ({ ...prev, message: '' }));
        }, 3000);
      }
    });

    return () => {
      unsubscribe();
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
      }
    };
  }, [subscribe]);
  
  // Subscribe to metadata status updates
  useEffect(() => {
    const unsubscribe = subscribe("metadata_status", (msg) => {
      const metadataMsg = msg as unknown as {
        type: string;
        sufficient: boolean;
        reasons: string[];
      };
      setMetadataStatus({
        sufficient: metadataMsg.sufficient,
        reasons: metadataMsg.reasons || []
      });
    });
    return unsubscribe;
  }, [subscribe]);
  
  // Subscribe to location updates
  useEffect(() => {
    const unsubscribe = subscribe("location_update", (msg) => {
      const locationMsg = msg as unknown as {
        type: string;
        location: string;
        confidence: number;
        latitude?: number;
        longitude?: number;
      };
      setLocationInfo({
        location: locationMsg.location,
        confidence: locationMsg.confidence,
        latitude: locationMsg.latitude,
        longitude: locationMsg.longitude
      });
    });
    return unsubscribe;
  }, [subscribe]);
  
  // Subscribe to summary updates
  useEffect(() => {
    const unsubscribe = subscribe("summary_update", (msg) => {
      const summaryMsg = msg as unknown as {
        type: string;
        role: string;
        summary: string;
      };
      setSummaries(prev => ({
        ...prev,
        [summaryMsg.role]: summaryMsg.summary
      }));
    });
    return unsubscribe;
  }, [subscribe]);
  
  // Subscribe to investigation updates
  useEffect(() => {
    const unsubscribe = subscribe("investigation_update", (msg) => {
      const investigationMsg = msg as unknown as {
        type: string;
        investigator: string;
        findings: string;
        confidence?: number;
        timestamp: string;
      };
      setInvestigationUpdates(prev => [...prev, {
        investigator: investigationMsg.investigator,
        findings: investigationMsg.findings,
        confidence: investigationMsg.confidence,
        timestamp: investigationMsg.timestamp
      }]);
    });
    return unsubscribe;
  }, [subscribe]);
  
  const onTranscriptUpdate = useCallback((newEntry: VoiceTranscriptEntry) => {
    setTranscripts(prev => {
      // If the last entry was from the same speaker and is not complete, update it
      const lastEntry = prev[prev.length - 1];
      if (lastEntry && lastEntry.speaker === newEntry.speaker && !lastEntry.isComplete) {
        const updatedLastEntry = { ...lastEntry, text: newEntry.text };
        return [...prev.slice(0, -1), updatedLastEntry];
      }
      // Otherwise, add a new entry
      return [...prev, newEntry];
    });
  }, []);

  const onTurnComplete = useCallback(() => {
    setTranscripts(prev => prev.map(entry => ({ ...entry, isComplete: true })));
  }, []);

  const onDispatchTriggered = useCallback((payload: VoiceDispatchPayload) => {
    setDispatchPayload(payload);
    onDispatch?.(payload);
  }, [onDispatch]);

  const {
    isSessionActive,
    isConnecting,
    isMuted,
    dispatchTriggered,
    startSession,
    endSession,
    toggleMute,
    error,
  } = useLiveVoiceAgent({ 
    caseId, 
    onTranscriptUpdate, 
    onTurnComplete,
    onDispatchTriggered
  });

  const handleStart = async () => {
    setTranscripts([]);
    setDispatchPayload(null);
    await startSession();
  };

  const handleStop = () => {
    endSession();
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="border-b border-gray-200 dark:border-gray-800 p-4 flex items-center justify-between bg-gray-50 dark:bg-gray-900">
        <div>
          <h3 className="font-semibold text-gray-900 dark:text-white">Voice Emergency Call</h3>
          <p className="text-sm text-gray-500 dark:text-gray-400">
            Real-time voice communication with AI dispatcher
          </p>
        </div>
        <VoiceStatusIndicator 
          isConnecting={isConnecting} 
          isSessionActive={isSessionActive}
          dispatchTriggered={dispatchTriggered}
        />
      </div>

      {/* Error Display */}
      {error && (
        <div className="bg-red-50 dark:bg-red-900/30 border-l-4 border-red-500 text-red-700 dark:text-red-300 px-4 py-3" role="alert">
          <strong className="font-bold">Error: </strong>
          <span className="block sm:inline">{error}</span>
        </div>
      )}

      {/* Agent Progress Indicator */}
      {agentProgress.isProcessing && (
        <div className="bg-gradient-to-r from-red-900/40 to-black border-l-4 border-red-500 px-4 py-3 animate-pulse-slow">
          <div className="flex items-center space-x-3">
            <div className="relative">
              <div className="w-8 h-8 border-4 border-red-500 border-t-transparent rounded-full animate-spin"></div>
              <div className="absolute inset-0 flex items-center justify-center">
                <div className="w-2 h-2 bg-red-500 rounded-full animate-ping"></div>
              </div>
            </div>
            <div className="flex-1">
              <div className="flex items-center space-x-2">
                <span className="font-bold text-red-400 uppercase text-sm tracking-wide">
                  Processing Emergency Call
                </span>
                <div className="flex space-x-1">
                  <span className="w-1.5 h-1.5 bg-red-500 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></span>
                  <span className="w-1.5 h-1.5 bg-red-500 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></span>
                  <span className="w-1.5 h-1.5 bg-red-500 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></span>
                </div>
              </div>
              <p className="text-sm text-gray-300 mt-1">
                {agentProgress.message}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Dispatch Notification */}
      {dispatchTriggered && dispatchPayload && (
        <div className="bg-green-50 dark:bg-green-900/30 border-l-4 border-green-500 text-green-700 dark:text-green-300 px-4 py-3">
          <div className="flex items-center">
            <svg className="w-5 h-5 mr-2" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
            </svg>
            <div>
              <strong className="font-bold">Dispatch Triggered!</strong>
              <p className="text-sm">
                Emergency: {dispatchPayload.emergency_type || 'Unknown'} | 
                Location: {dispatchPayload.location || 'Not specified'}
              </p>
            </div>
          </div>
        </div>
      )}
      
      {/* Metadata Status */}
      {metadataStatus && !metadataStatus.sufficient && (
        <div className="bg-yellow-50 dark:bg-yellow-900/30 border-l-4 border-yellow-500 text-yellow-700 dark:text-yellow-300 px-4 py-3">
          <strong className="font-bold">Metadata Insufficient: </strong>
          <span className="text-sm">{metadataStatus.reasons.join(', ')}</span>
        </div>
      )}
      
      {/* Location Info */}
      {locationInfo && (
        <div className="bg-blue-50 dark:bg-blue-900/30 border-l-4 border-blue-500 text-blue-700 dark:text-blue-300 px-4 py-3">
          <div className="flex items-center justify-between">
            <div>
              <strong className="font-bold">Location Detected: </strong>
              <span className="text-sm">{locationInfo.location}</span>
            </div>
            <div className="text-sm">
              <span className="font-semibold">Confidence: </span>
              <span className={locationInfo.confidence >= 0.8 ? 'text-green-600 dark:text-green-400' : 'text-yellow-600 dark:text-yellow-400'}>
                {(locationInfo.confidence * 100).toFixed(0)}%
              </span>
            </div>
          </div>
          {locationInfo.latitude && locationInfo.longitude && (
            <p className="text-xs mt-1">
              Coordinates: {locationInfo.latitude.toFixed(6)}, {locationInfo.longitude.toFixed(6)}
            </p>
          )}
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 overflow-y-auto p-4">
        {transcripts.length > 0 ? (
          <VoiceTranscriptDisplay transcripts={transcripts} />
        ) : (
          <VoiceWelcomeScreen isConnecting={isConnecting} />
        )}
      </div>
      
      {/* Control Bar */}
      <VoiceControlBar
        isSessionActive={isSessionActive}
        isConnecting={isConnecting}
        isMuted={isMuted}
        onStart={handleStart}
        onStop={handleStop}
        onToggleMute={toggleMute}
      />
    </div>
  );
}

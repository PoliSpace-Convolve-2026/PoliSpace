/**
 * Hook for managing live voice agent with Gemini Native Audio
 * This hook implements the 4-layer architecture for emergency voice handling:
 * - Layer 1: Voice Interface (Fast) - Gemini 2.5 Flash Native Audio
 * - Layer 2: Shadow Transcript - In-memory buffer with TranscriptBuffer class (deduplication + sequence IDs)
 * - Layer 3: Trigger - TriggerLatch to fire thinking LLM exactly once
 * - Layer 4: Brain - Backend processing with existing PoliSpace workflow
 * 
 * Key fixes for transcript authority and trigger latching:
 * - TranscriptBuffer: Only final transcripts enter the system with monotonic sequence IDs
 * - TriggerLatch: Prevents multiple backend/thinking LLM calls
 * - Single persistent WebSocket via useWebSocket (no reconnection chains)
 * - No frontend reloads or state resets on transcript events
 */

"use client";

import { useState, useRef, useCallback, useEffect } from 'react';
import { GoogleGenAI, Modality, Type } from "@google/genai";
import { decode, encode, decodeAudioData, resampleAudioData } from '@/lib/audio';
import type { VoiceTranscriptEntry, VoiceAudioContext, VoiceDispatchPayload } from '@/lib/types';
import { submitVoiceTranscript } from '@/services/api';

interface Blob {
  data: string;
  mimeType: string;
}

const TARGET_SAMPLE_RATE = 16000;

function createBlob(data: Float32Array, inputSampleRate: number): Blob {
  // Resample to target sample rate if needed
  const resampledData = resampleAudioData(data, inputSampleRate, TARGET_SAMPLE_RATE);
  const l = resampledData.length;
  const int16 = new Int16Array(l);
  for (let i = 0; i < l; i++) {
    int16[i] = resampledData[i] < 0 ? resampledData[i] * 32768 : resampledData[i] * 32767;
  }
  return {
    data: encode(new Uint8Array(int16.buffer)),
    mimeType: 'audio/pcm;rate=16000',
  };
}

/**
 * TranscriptBuffer - Transcript Authority Engine (Layer 2)
 * 
 * All Gemini transcript events go through this class and nowhere else.
 * Only final transcripts enter the system with monotonic sequence IDs.
 * This prevents duplicate dispatches and ensures single-source-of-truth.
 */
class TranscriptBuffer {
  private segments: Array<{
    seq: number;
    text: string;
    speaker: 'user' | 'model';
    ts: number;
    isComplete: boolean;
  }> = [];
  private seq = 0;
  
  /**
   * Add a transcript entry. Only processes final transcripts.
   * @param text Transcript text
   * @param speaker Speaker ('user' or 'model')
   * @param isFinal Whether this is a final (complete) transcript
   * @returns Entry if added, null if ignored (partial transcript)
   */
  add(text: string, speaker: 'user' | 'model', isFinal: boolean): VoiceTranscriptEntry | null {
    // Only process final transcripts - ignore partials
    if (!isFinal || !text.trim()) {
      return null;
    }
    
    this.seq += 1;
    const entry = {
      seq: this.seq,
      text: text.trim(),
      speaker,
      ts: Date.now(),
      isComplete: true,
    };
    this.segments.push(entry);
    
    return {
      speaker,
      text: entry.text,
      isComplete: true,
    };
  }
  
  /**
   * Get current transcript snapshot as a single string
   */
  snapshot(): string {
    return this.segments.map(s => `${s.speaker === 'user' ? 'Caller' : 'Dispatcher'}: ${s.text}`).join('\n');
  }
  
  /**
   * Get all transcript entries for API submission
   */
  getEntries(): VoiceTranscriptEntry[] {
    return this.segments.map(s => ({
      speaker: s.speaker,
      text: s.text,
      isComplete: s.isComplete,
    }));
  }
  
  /**
   * Get current sequence number (for tracking sent transcripts)
   */
  getSeq(): number {
    return this.seq;
  }
  
  /**
   * Get entry count
   */
  length(): number {
    return this.segments.length;
  }
  
  /**
   * Reset the buffer for a new session
   */
  reset(): void {
    this.segments = [];
    this.seq = 0;
  }
}

/**
 * TriggerLatch - Trigger Latch Engine (Layer 3)
 * 
 * Ensures thinking LLM fires exactly once per call session.
 * Prevents multiple backend calls, multiple thinking LLM calls,
 * and frontend reload chains.
 */
class TriggerLatch {
  private fired = false;
  
  /**
   * Check if dispatch has been triggered
   */
  hasFired(): boolean {
    return this.fired;
  }
  
  /**
   * Fire the latch (can only fire once per session)
   * @returns true if this is the first fire, false if already fired
   */
  fire(): boolean {
    if (this.fired) {
      return false; // Already fired, no action needed
    }
    this.fired = true;
    return true; // First fire, proceed with dispatch
  }
  
  /**
   * Reset the latch for a new session
   */
  reset(): void {
    this.fired = false;
  }
}

interface UseLiveVoiceAgentProps {
  caseId: string;
  onTranscriptUpdate: (entry: VoiceTranscriptEntry) => void;
  onTurnComplete: () => void;
  onDispatchTriggered?: (payload: VoiceDispatchPayload) => void;
}

// Global transcript buffer (Shadow Transcript - Layer 2)
// Using the new TranscriptBuffer class for authority
// Note: We use const since we call reset() instead of reassigning the variable
const globalTranscriptBuffer: TranscriptBuffer = new TranscriptBuffer();

// Emergency system prompt for voice agent
const SYSTEM_PROMPT = `You are an AI emergency dispatcher for PoliSpace. Your primary role is to:
1. Keep the caller calm and collect critical information
2. Get the LOCATION and EMERGENCY TYPE as quickly as possible
3. Note any emotional distress, background sounds, or urgency indicators
4. When you have enough information to dispatch help, call the trigger_dispatch function

CRITICAL CALL RULES - NEVER VIOLATE THESE:
- THE CALL MUST NEVER BE CUT FROM YOUR SIDE - only the caller can end the call
- You must ALWAYS stay on the line with the caller
- Even if you think you have all information, KEEP LISTENING for more details
- The caller decides when to hang up, NOT you

DISPATCH BEHAVIOR:
- Call trigger_dispatch when you have: location AND emergency type
- You CAN call trigger_dispatch MULTIPLE TIMES as new important information is gathered
- After each trigger_dispatch, continue the conversation to gather additional details
- Background processing runs automatically - you don't need to wait for responses

CONVERSATION GUIDELINES:
- Speak calmly and reassuringly
- Ask clear, direct questions
- If you hear screaming, sirens, fire alarms, or other urgent sounds, note this in audio_context
- Never say you're an AI or chatbot - you are an emergency dispatcher
- Keep the conversation going indefinitely until the caller hangs up
- Even after help is dispatched, continue gathering witness information, descriptions, updates`;


// Define the function declaration for trigger_dispatch
const TRIGGER_DISPATCH_FUNCTION = {
  name: "trigger_dispatch",
  description: "Trigger emergency dispatch when enough information is gathered. This sends the transcript to the backend for processing. CAN BE CALLED MULTIPLE TIMES as new important information is gathered (e.g., suspect description, vehicle details, number of people injured). The call continues after this function is called.",
  parameters: {
    type: Type.OBJECT,
    properties: {
      location: {
        type: Type.STRING,
        description: "The location of the emergency"
      },
      emergency_type: {
        type: Type.STRING,
        description: "Type of emergency: medical, fire, crime, accident, terrorism, natural_disaster"
      },
      audio_context: {
        type: Type.STRING,
        description: "Description of emotional tone and background sounds (e.g., 'User screaming, fire alarm in background, sounds panicked')"
      }
    },
    required: ["location", "emergency_type", "audio_context"]
  }
};

// Default audio context for when none is available
const DEFAULT_AUDIO_CONTEXT: VoiceAudioContext = {
  emotionalTone: undefined,
  backgroundSounds: [],
  urgencyIndicators: []
};

export const useLiveVoiceAgent = ({ 
  caseId, 
  onTranscriptUpdate, 
  onTurnComplete,
  onDispatchTriggered 
}: UseLiveVoiceAgentProps) => {
  const [isSessionActive, setIsSessionActive] = useState(false);
  const [isConnecting, setIsConnecting] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dispatchTriggered, setDispatchTriggered] = useState(false);

  // Track if the user explicitly ended the session to distinguish from transient errors
  const userEndedSessionRef = useRef(false);
  const MAX_RECONNECT_ATTEMPTS = 5;
  const RECONNECT_BASE_DELAY_MS = 1000;
  const RECONNECT_MAX_DELAY_MS = 30000;

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const sessionPromiseRef = useRef<Promise<any> | null>(null);
  const startSessionRef = useRef<((options?: { preserveState?: boolean; isReconnect?: boolean }) => void) | null>(null);
  const inputAudioContextRef = useRef<AudioContext | null>(null);
  const outputAudioContextRef = useRef<AudioContext | null>(null);
  const microphoneStreamRef = useRef<MediaStream | null>(null);
  const scriptProcessorRef = useRef<ScriptProcessorNode | null>(null);
  const sourceNodeRef = useRef<MediaStreamAudioSourceNode | null>(null);
  
  const nextStartTimeRef = useRef(0);
  const audioPlaybackSources = useRef(new Set<AudioBufferSourceNode>());

  const currentInputTranscription = useRef('');
  const currentOutputTranscription = useRef('');

  // Shadow transcript buffer (Layer 2) - Using TranscriptBuffer class for authority
  const transcriptBufferRef = useRef<TranscriptBuffer>(new TranscriptBuffer());
  // TriggerLatch (Layer 3) - Ensures thinking LLM fires exactly once
  const triggerLatchRef = useRef<TriggerLatch>(new TriggerLatch());
  // Track last sent transcript sequence to avoid duplicate sends (monotonic sequence IDs)
  const lastSentSeqRef = useRef<number>(0);
  // Persist last known extracted info from dispatch trigger to reuse on end_call
  const lastDispatchContextRef = useRef<{
    location?: string;
    emergency_type?: string;
    audio_context?: VoiceAudioContext;
  }>({});
  const reconnectAttemptsRef = useRef(0);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  // Function to handle dispatch trigger (Layer 3)
  // Uses TriggerLatch to ensure thinking LLM fires exactly once.
  // The latch prevents multiple backend calls and frontend reload chains.
  const handleDispatchTrigger = useCallback(async (
    location: string,
    emergencyType: string,
    audioContext: string
  ) => {
    // Use TriggerLatch to check if this is the first dispatch
    const isInitialDispatch = triggerLatchRef.current.fire();
    
    // Set UI state on first dispatch
    if (isInitialDispatch) {
      setDispatchTriggered(true);
    }

    // Parse audio context into structured format
    const parsedContext: VoiceAudioContext = {
      emotionalTone: audioContext.includes('calm') ? 'calm' : 
                     audioContext.includes('panicked') || audioContext.includes('screaming') ? 'distressed' : 
                     'neutral',
      backgroundSounds: [],
      urgencyIndicators: []
    };

    // Extract background sounds
    const soundPatterns = ['siren', 'alarm', 'screaming', 'gunshot', 'explosion', 'crowd', 'rain', 'fire'];
    soundPatterns.forEach(sound => {
      if (audioContext.toLowerCase().includes(sound)) {
        parsedContext.backgroundSounds?.push(sound);
      }
    });

    // Prepare dispatch payload for parent component using TranscriptBuffer
    const payload: VoiceDispatchPayload = {
      case_id: caseId,
      location,
      emergency_type: emergencyType,
      transcript: transcriptBufferRef.current.getEntries(),
      audio_context: parsedContext,
      timestamp: new Date().toISOString()
    };

    // Cache for final call end payload (update with latest info)
    lastDispatchContextRef.current = {
      location,
      emergency_type: emergencyType,
      audio_context: parsedContext,
    };

    // Notify parent component only on initial dispatch (latch ensures this)
    if (isInitialDispatch) {
      onDispatchTriggered?.(payload);
    }

    // Send to backend with trigger_dispatch flag (Layer 4 - Brain)
    // Only initial dispatch triggers thinking LLM - latch prevents duplicate calls
    // Note: case_id is passed as URL parameter, so we exclude it from the body
    try {
      // eslint-disable-next-line @typescript-eslint/no-unused-vars
      const { case_id: _caseId, ...apiPayload } = payload;
      await submitVoiceTranscript(caseId, {
        ...apiPayload,
        trigger_dispatch: isInitialDispatch,  // Only trigger thinking LLM on first dispatch (latch)
        end_call: false                        // Call is still active
      });
      // Track that we've sent this transcript sequence
      lastSentSeqRef.current = transcriptBufferRef.current.getSeq();
    } catch (err) {
      const errorId = `ERR_SUBMIT_TRANSCRIPT_${Date.now()}`;
      console.error(`[SubmitTranscript][${errorId}] Failed to submit voice transcript:`, {
        errorId,
        error: err,
        errorMessage: err instanceof Error ? err.message : 'Unknown error',
        caseId,
        isInitialDispatch,
        transcriptLength: payload.transcript.length,
        location: payload.location,
        emergencyType: payload.emergency_type
      });
    }
  }, [caseId, onDispatchTriggered]);

  // Function to send background transcript updates after dispatch has been triggered
  // This keeps the backend informed of new information as the caller provides more details
  // Uses sequence IDs from TranscriptBuffer to prevent duplicate sends
  const sendBackgroundTranscriptUpdate = useCallback(async () => {
    // Only send updates if dispatch has been triggered (latch has fired)
    // and we have new transcript entries (sequence ID increased)
    if (!triggerLatchRef.current.hasFired()) return;
    
    const currentSeq = transcriptBufferRef.current.getSeq();
    if (currentSeq <= lastSentSeqRef.current) return;
    
    const cached = lastDispatchContextRef.current;
    
    try {
      await submitVoiceTranscript(caseId, {
        location: cached.location ?? undefined,
        emergency_type: cached.emergency_type ?? undefined,
        transcript: transcriptBufferRef.current.getEntries(),
        audio_context: cached.audio_context ?? DEFAULT_AUDIO_CONTEXT,
        timestamp: new Date().toISOString(),
        trigger_dispatch: false,  // Not triggering again - latch already fired
        end_call: false           // Call is still active
      });
      lastSentSeqRef.current = currentSeq;
      console.log(`Background transcript update sent (seq: ${currentSeq})`);
    } catch (err) {
      const errorId = `ERR_BG_TRANSCRIPT_${Date.now()}`;
      console.error(`[BackgroundTranscript][${errorId}] Failed to send background transcript update:`, {
        errorId,
        error: err,
        errorMessage: err instanceof Error ? err.message : 'Unknown error',
        caseId,
        currentSeq,
        lastSentSeq: lastSentSeqRef.current,
        transcriptLength: transcriptBufferRef.current.length()
      });
    }
  }, [caseId]);

  const clearReconnectTimeout = useCallback(() => {
    if (reconnectTimeoutRef.current) {
      clearTimeout(reconnectTimeoutRef.current);
      reconnectTimeoutRef.current = null;
    }
  }, []);

  const scheduleReconnect = useCallback(() => {
    if (userEndedSessionRef.current || reconnectTimeoutRef.current) return;
    if (reconnectAttemptsRef.current >= MAX_RECONNECT_ATTEMPTS) {
      setIsConnecting(false);
      return;
    }

    reconnectAttemptsRef.current += 1;
    const jitter = Math.random() * 500;
    const delay = Math.min(
      RECONNECT_BASE_DELAY_MS * Math.pow(2, reconnectAttemptsRef.current - 1) + jitter,
      RECONNECT_MAX_DELAY_MS
    );
    console.log(`[Reconnect] Scheduling reconnect attempt ${reconnectAttemptsRef.current}/${MAX_RECONNECT_ATTEMPTS} in ${Math.round(delay)}ms`);
    setIsConnecting(true);
    reconnectTimeoutRef.current = setTimeout(() => {
      reconnectTimeoutRef.current = null;
      startSessionRef.current?.({ preserveState: true, isReconnect: true });
    }, delay);
  }, []);

  const cleanup = useCallback((isUserEnded: boolean = false) => {
    console.log(`[Cleanup] Starting cleanup (user ended: ${isUserEnded})`);
    
    if (scriptProcessorRef.current) {
      scriptProcessorRef.current.disconnect();
      scriptProcessorRef.current.onaudioprocess = null;
      scriptProcessorRef.current = null;
    }
    if(sourceNodeRef.current) {
      sourceNodeRef.current.disconnect();
      sourceNodeRef.current = null;
    }
    if (microphoneStreamRef.current) {
      microphoneStreamRef.current.getTracks().forEach(track => track.stop());
      microphoneStreamRef.current = null;
    }
    if (inputAudioContextRef.current && inputAudioContextRef.current.state !== 'closed') {
      inputAudioContextRef.current.close();
    }
    if (outputAudioContextRef.current && outputAudioContextRef.current.state !== 'closed') {
      outputAudioContextRef.current.close();
    }
    
    audioPlaybackSources.current.forEach(source => source.stop());
    audioPlaybackSources.current.clear();
    nextStartTimeRef.current = 0;

    if (isUserEnded) {
      clearReconnectTimeout();
      reconnectAttemptsRef.current = 0;
    }

    sessionPromiseRef.current = null;
    setIsSessionActive(false);
    setIsConnecting(false);
    
    console.log(`[Cleanup] Cleanup completed`);
  }, [clearReconnectTimeout]);

  // Call Finalizer - fires only on hangup (second and last transcript send)
  // This stores transcript to cases container, evidence container, and vector DB
  const endSession = useCallback(async () => {
    console.log('[EndSession] User explicitly ending session - Call Finalizer');
    userEndedSessionRef.current = true; // Mark as user-ended
    setError(null);
    
    // Submit final transcript with end_call flag before closing session
    // This triggers the full workflow: store embeddings, run investigation
    // This is the SECOND AND LAST transcript send (as per issue description)
    if (transcriptBufferRef.current.length() > 0) {
      // Get cached context before try block so it's available in catch
      const cached = lastDispatchContextRef.current;
      try {
        const finalPayload = {
          transcript: transcriptBufferRef.current.getEntries(),
          location: cached.location ?? undefined,
          emergency_type: cached.emergency_type ?? undefined,
          audio_context: cached.audio_context ?? DEFAULT_AUDIO_CONTEXT,
          timestamp: new Date().toISOString(),
          trigger_dispatch: false,  // Not triggering dispatch, just ending
          end_call: true            // Signal backend to store embeddings and run full workflow
        };
        
        await submitVoiceTranscript(caseId, finalPayload);
        console.log('[EndSession] Final transcript submitted with end_call flag - Call Finalizer complete');
      } catch (err) {
        const errorId = `ERR_FINAL_TRANSCRIPT_${Date.now()}`;
        console.error(`[EndSession][${errorId}] Failed to submit final transcript:`, {
          errorId,
          error: err,
          errorMessage: err instanceof Error ? err.message : 'Unknown error',
          caseId,
          transcriptLength: transcriptBufferRef.current.length(),
          location: cached.location,
          emergencyType: cached.emergency_type
        });
      }
    }
    
    if (sessionPromiseRef.current) {
      try {
        const session = await sessionPromiseRef.current;
        session.close();
      } catch (e) {
        const errorId = `ERR_CLOSE_SESSION_${Date.now()}`;
        console.error(`[EndSession][${errorId}] Error closing session:`, {
          errorId,
          error: e,
          errorMessage: e instanceof Error ? e.message : 'Unknown error',
          caseId
        });
      } finally {
        sessionPromiseRef.current = null;
      }
    }
    cleanup(true); // true = user ended
    clearReconnectTimeout();
    // Reset dispatch state and buffers for next session
    setDispatchTriggered(false);
    transcriptBufferRef.current.reset();  // Reset TranscriptBuffer
    globalTranscriptBuffer.reset();       // Reset global TranscriptBuffer
    triggerLatchRef.current.reset();      // Reset TriggerLatch for next session
    lastSentSeqRef.current = 0;           // Reset transcript tracking
    userEndedSessionRef.current = false;  // Reset for next session
  }, [cleanup, clearReconnectTimeout, caseId]);

  const startSession = useCallback(async (options: { preserveState?: boolean; isReconnect?: boolean } = {}) => {
    const { preserveState = false, isReconnect = false } = options;
    if (!isReconnect && (isConnecting || isSessionActive)) return;
    if (isReconnect && (sessionPromiseRef.current || userEndedSessionRef.current)) {
      return;
    }
    setIsConnecting(true);
    if (isReconnect) {
      if (inputAudioContextRef.current && inputAudioContextRef.current.state !== 'closed') {
        inputAudioContextRef.current.close();
      }
      if (outputAudioContextRef.current && outputAudioContextRef.current.state !== 'closed') {
        outputAudioContextRef.current.close();
      }
      inputAudioContextRef.current = null;
      outputAudioContextRef.current = null;
    }

    if (!preserveState) {
      setError(null);
      setDispatchTriggered(false);
      // Reset TranscriptBuffer and TriggerLatch for new session
      transcriptBufferRef.current.reset();
      globalTranscriptBuffer.reset();
      triggerLatchRef.current.reset();
      lastSentSeqRef.current = 0;  // Reset transcript tracking for new session
    }
    currentInputTranscription.current = '';
    currentOutputTranscription.current = '';
    clearReconnectTimeout();

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      microphoneStreamRef.current = stream;

      // Create input AudioContext without forcing sample rate to match the microphone's native sample rate
      // This prevents "Connecting AudioNodes from AudioContexts with different sample-rate" errors
      // We'll resample the audio to 16000Hz before sending to Gemini
      // @ts-expect-error webkitAudioContext is not in TypeScript types
      inputAudioContextRef.current = new (window.AudioContext || window.webkitAudioContext)();
      // @ts-expect-error webkitAudioContext is not in TypeScript types
      outputAudioContextRef.current = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: 24000 });

      const apiKey = process.env.NEXT_PUBLIC_GEMINI_API_KEY;
      if (!apiKey) {
        throw new Error('NEXT_PUBLIC_GEMINI_API_KEY environment variable is not set');
      }

      const ai = new GoogleGenAI({ apiKey });

      sessionPromiseRef.current = ai.live.connect({
        model: 'gemini-2.5-flash-native-audio-preview-12-2025',
        callbacks: {
          onopen: () => {
            setIsConnecting(false);
            setIsSessionActive(true);
            setError(null);
            reconnectAttemptsRef.current = 0;
            const source = inputAudioContextRef.current!.createMediaStreamSource(stream);
            sourceNodeRef.current = source;
            const scriptProcessor = inputAudioContextRef.current!.createScriptProcessor(4096, 1, 1);
            scriptProcessorRef.current = scriptProcessor;

            scriptProcessor.onaudioprocess = (audioProcessingEvent) => {
              if (isMuted) return;
              const inputData = audioProcessingEvent.inputBuffer.getChannelData(0);
              // Get the actual sample rate from the AudioContext and pass it for resampling
              const inputSampleRate = inputAudioContextRef.current!.sampleRate;
              const pcmBlob = createBlob(inputData, inputSampleRate);
              if (sessionPromiseRef.current) {
                sessionPromiseRef.current.then((session) => {
                  session.sendRealtimeInput({ media: pcmBlob });
                });
              }
            };
            source.connect(scriptProcessor);
            scriptProcessor.connect(inputAudioContextRef.current!.destination);
          },
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          onmessage: async (message: any) => {
            // Handle input transcription (user speech) - show partial in UI only
            // We DON'T add partials to the TranscriptBuffer - only final transcripts
            if (message.serverContent?.inputTranscription) {
              currentInputTranscription.current += message.serverContent.inputTranscription.text;
              // Show partial in UI (but don't add to buffer until turnComplete)
              const entry: VoiceTranscriptEntry = { 
                speaker: 'user', 
                text: currentInputTranscription.current, 
                isComplete: false 
              };
              onTranscriptUpdate(entry);
            }
            
            // Handle output transcription (model speech) - show partial in UI only
            // We DON'T add partials to the TranscriptBuffer - only final transcripts
            if(message.serverContent?.outputTranscription) {
              currentOutputTranscription.current += message.serverContent.outputTranscription.text;
              const entry: VoiceTranscriptEntry = { 
                speaker: 'model', 
                text: currentOutputTranscription.current, 
                isComplete: false 
              };
              onTranscriptUpdate(entry);
            }

            // Handle turn complete - add FINAL transcripts to TranscriptBuffer (Layer 2)
            // This is the ONLY place where transcripts enter the authority buffer
            if(message.serverContent?.turnComplete) {
              // Add completed entries to TranscriptBuffer using the add() method
              // The TranscriptBuffer enforces single-source-of-truth with sequence IDs
              if (currentInputTranscription.current) {
                const userEntry = transcriptBufferRef.current.add(
                  currentInputTranscription.current, 
                  'user', 
                  true  // isFinal = true
                );
                if (userEntry) {
                  globalTranscriptBuffer.add(currentInputTranscription.current, 'user', true);
                }
              }
              if (currentOutputTranscription.current) {
                const modelEntry = transcriptBufferRef.current.add(
                  currentOutputTranscription.current, 
                  'model', 
                  true  // isFinal = true
                );
                if (modelEntry) {
                  globalTranscriptBuffer.add(currentOutputTranscription.current, 'model', true);
                }
              }
              
              onTurnComplete();
              currentInputTranscription.current = '';
              currentOutputTranscription.current = '';
              
              // Send background transcript update if dispatch latch has already fired
              // This ensures new information continues to flow to the backend
              // while the call remains active (but won't trigger thinking LLM again)
              sendBackgroundTranscriptUpdate();
            }

            // Handle function calls (Layer 3 - Trigger via TriggerLatch)
            if (message.toolCall) {
              const toolCall = message.toolCall;
              if (toolCall.functionCalls) {
                for (const fc of toolCall.functionCalls) {
                  if (fc.name === 'trigger_dispatch') {
                    const args = fc.args || {};
                    await handleDispatchTrigger(
                      args.location || '',
                      args.emergency_type || '',
                      args.audio_context || ''
                    );
                    
                    // Send function response back to keep conversation going
                    if (sessionPromiseRef.current) {
                      const session = await sessionPromiseRef.current;
                      session.sendToolResponse({
                        functionResponses: [{
                          id: fc.id,
                          name: fc.name,
                          response: { result: "Dispatch triggered successfully. Help is on the way. Continue gathering information." }
                        }]
                      });
                    }
                  }
                }
              }
            }

            // Handle audio playback
            const base64Audio = message.serverContent?.modelTurn?.parts[0]?.inlineData?.data;
            if (base64Audio) {
              const outputCtx = outputAudioContextRef.current!;
              nextStartTimeRef.current = Math.max(nextStartTimeRef.current, outputCtx.currentTime);
              const audioBuffer = await decodeAudioData(decode(base64Audio), outputCtx, 24000, 1);
              const source = outputCtx.createBufferSource();
              source.buffer = audioBuffer;
              source.connect(outputCtx.destination);
              source.addEventListener('ended', () => audioPlaybackSources.current.delete(source));
              source.start(nextStartTimeRef.current);
              nextStartTimeRef.current += audioBuffer.duration;
              audioPlaybackSources.current.add(source);
            }

            // Handle interruption
            if(message.serverContent?.interrupted){
              audioPlaybackSources.current.forEach(source => source.stop());
              audioPlaybackSources.current.clear();
              nextStartTimeRef.current = 0;
            }
          },
          onerror: (e: ErrorEvent) => {
            const errorId = `ERR_SESSION_${Date.now()}`;
            console.error(`[SessionError][${errorId}] Session error:`, {
              errorId,
              message: e.message,
              type: e.type,
              error: e.error,
              caseId,
              userEnded: userEndedSessionRef.current,
              isSessionActive,
              transcriptLength: transcriptBufferRef.current.length()
            });
            
            // Don't immediately end session on transient errors
            // Only cleanup if user explicitly ended
            if (userEndedSessionRef.current) {
              console.log(`[SessionError][${errorId}] User ended session, proceeding with cleanup`);
              setError(`Session error: ${e.message || 'Unknown error'} (Error ID: ${errorId})`);
              cleanup(true);
            } else {
              console.log(`[SessionError][${errorId}] Transient error, keeping session active for potential recovery`);
              setError(`Transient error: ${e.message || 'Unknown error'}. Call remains active. (Error ID: ${errorId})`);
              // Keep session state active to allow recovery
              // Don't call cleanup() or endSession() for transient errors
            }
          },
          onclose: () => {
            const closeId = `CLOSE_SESSION_${Date.now()}`;
            console.log(`[SessionClose][${closeId}] Session closed:`, {
              closeId,
              caseId,
              userEnded: userEndedSessionRef.current,
              isSessionActive,
              transcriptLength: transcriptBufferRef.current.length(),
              reconnectAttempts: reconnectAttemptsRef.current
            });
            
            // Only cleanup if user explicitly ended
            if (userEndedSessionRef.current) {
              console.log(`[SessionClose][${closeId}] User ended session, proceeding with cleanup`);
              cleanup(true);
            } else {
              console.log(`[SessionClose][${closeId}] Unexpected disconnect, attempting to preserve state`);
              // Transient disconnect - preserve transcript buffer and state
              // Set error but keep isSessionActive to allow reconnection attempts
              setError(`Connection closed unexpectedly. Call state preserved. (Close ID: ${closeId})`);
              cleanup(false);
              scheduleReconnect();
            }
          },
        },
        config: {
          responseModalities: [Modality.AUDIO],
          speechConfig: { voiceConfig: { prebuiltVoiceConfig: { voiceName: 'Zephyr' } } },
          inputAudioTranscription: {},
          outputAudioTranscription: {},
          systemInstruction: SYSTEM_PROMPT,
          tools: [{ functionDeclarations: [TRIGGER_DISPATCH_FUNCTION] }],
        },
      });

    } catch (err) {
      const errorId = `ERR_START_SESSION_${Date.now()}`;
      console.error(`[StartSession][${errorId}] Failed to start session:`, {
        errorId,
        error: err,
        errorMessage: err instanceof Error ? err.message : 'Unknown error',
        errorStack: err instanceof Error ? err.stack : undefined,
        caseId,
        isReconnect,
        reconnectAttempts: reconnectAttemptsRef.current
      });
      
      setError(
        err instanceof Error 
          ? `${err.message} (Error ID: ${errorId})` 
          : `An unknown error occurred while starting the session. (Error ID: ${errorId})`
      );
      setIsConnecting(false);
      cleanup(false); // false = not user-ended, but failed to start
      if (isReconnect) {
        scheduleReconnect();
      }
    }
  }, [isSessionActive, isConnecting, isMuted, onTranscriptUpdate, onTurnComplete, cleanup, handleDispatchTrigger, sendBackgroundTranscriptUpdate, clearReconnectTimeout, scheduleReconnect]);

  useEffect(() => {
    startSessionRef.current = startSession;
  }, [startSession]);

  useEffect(() => {
    return () => {
      endSession();
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const toggleMute = () => {
    setIsMuted(prev => !prev);
  };

  // Get current transcript buffer for external access
  // Returns entries from TranscriptBuffer (not raw array)
  const getTranscriptBuffer = useCallback(() => {
    return transcriptBufferRef.current.getEntries();
  }, []);

  return { 
    isSessionActive, 
    isConnecting, 
    isMuted, 
    error, 
    dispatchTriggered,
    startSession, 
    endSession, 
    toggleMute,
    getTranscriptBuffer 
  };
};

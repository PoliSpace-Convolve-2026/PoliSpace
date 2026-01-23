/**
 * Hook for managing chat functionality
 */

import { useState, useCallback, useEffect, useRef } from "react";
import {
  MessageResponse,
  CallStatus,
} from "@/lib/types";
import {
  startCall,
  sendMessage as apiSendMessage,
  endCall,
  getCaseState,
} from "@/services/api";
import { useWebSocket } from "./useWebSocket";

export function useChat(caseId: string) {
  const [messages, setMessages] = useState<MessageResponse[]>([]);
  const [callStatus, setCallStatus] = useState<CallStatus>(CallStatus.IDLE);
  const [isThinking, setIsThinking] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const { subscribe } = useWebSocket(caseId);

  // Fetch initial state
  useEffect(() => {
    const fetchState = async () => {
      try {
        const state = await getCaseState(caseId);
        setMessages(state.messages);
        setCallStatus(state.call_status);
        setLoading(false);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load chat");
        setLoading(false);
      }
    };

    if (caseId) {
      fetchState();
    }
  }, [caseId]);

  // Subscribe to WebSocket updates
  useEffect(() => {
    const unsubscribeMessage = subscribe("message_update", (msg) => {
      if ("message" in msg && msg.message) {
        setMessages((prev) => [...prev, msg.message as MessageResponse]);
      }
    });

    const unsubscribeThinking = subscribe("llm_thinking", (msg) => {
      if ("status" in msg && typeof msg.status === "boolean") {
        setIsThinking(msg.status);
      }
    });

    const unsubscribeCallStart = subscribe("call_started", () => {
      setCallStatus(CallStatus.ACTIVE);
    });

    const unsubscribeCallEnd = subscribe("call_ended", () => {
      setCallStatus(CallStatus.ENDED);
    });

    return () => {
      unsubscribeMessage();
      unsubscribeThinking();
      unsubscribeCallStart();
      unsubscribeCallEnd();
    };
  }, [subscribe]);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const startCallHandler = useCallback(async () => {
    setError(null);
    try {
      const state = await startCall(caseId);
      setMessages(state.messages);
      setCallStatus(state.call_status);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start call");
    }
  }, [caseId]);

  const sendMessage = useCallback(
    async (message: string) => {
      if (!message.trim()) return;

      setError(null);
      try {
        // Auto-start the call (Streamlit parity) if the user types before pressing Start
        if (callStatus === CallStatus.IDLE) {
          const started = await startCall(caseId);
          setMessages(started.messages);
          setCallStatus(started.call_status);
        }

        // Optimistically add user message
        const userMessage: MessageResponse = {
          role: "user",
          content: message,
        };
        setMessages((prev) => [...prev, userMessage]);
        setIsThinking(true);

        const state = await apiSendMessage(caseId, message);
        // Replace with actual messages from server
        setMessages(state.messages);
        setCallStatus(state.call_status);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to send message");
        // Remove optimistic message on error
        setMessages((prev) => prev.slice(0, -1));
      } finally {
        setIsThinking(false);
      }
    },
    [caseId, callStatus]
  );

  const endCallHandler = useCallback(async () => {
    setError(null);
    try {
      const state = await endCall(caseId);
      setCallStatus(state.call_status);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to end call");
    }
  }, [caseId]);

  return {
    messages,
    callStatus,
    isThinking,
    loading,
    error,
    startCall: startCallHandler,
    sendMessage,
    endCall: endCallHandler,
    messagesEndRef,
  };
}

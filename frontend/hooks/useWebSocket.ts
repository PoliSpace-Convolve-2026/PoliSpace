/**
 * Hook for managing WebSocket connections
 */

import { useEffect, useRef, useCallback, useState } from "react";
import { WebSocketClient, createWebSocketClient } from "@/services/websocket";
import { WSMessage, WSMessageType } from "@/lib/types";

export function useWebSocket(caseId: string) {
  const clientRef = useRef<WebSocketClient | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!caseId) return;

    const client = createWebSocketClient(caseId);
    clientRef.current = client;

    client
      .connect()
      .then(() => {
        setIsConnected(true);
        setError(null);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Connection failed");
        setIsConnected(false);
      });

    return () => {
      client.disconnect();
      clientRef.current = null;
    };
  }, [caseId]);

  const subscribe = useCallback(
    (type: WSMessageType | "*", handler: (message: WSMessage) => void) => {
      if (!clientRef.current) return () => {};
      return clientRef.current.on(type, handler);
    },
    []
  );

  const send = useCallback((data: string) => {
    if (clientRef.current) {
      clientRef.current.send(data);
    }
  }, []);

  return {
    isConnected,
    error,
    subscribe,
    send,
  };
}

/**
 * WebSocket client for real-time updates
 * 
 * Key features for preventing frontend reloads:
 * - Single persistent WebSocket connection for the entire call
 * - Exponential backoff with jitter for reconnection
 * - Reconnection debouncing to prevent rapid reconnection chains
 * - No state resets on reconnection (handlers preserved)
 */

import { WSMessage, WSMessageType } from "@/lib/types";

type WSEventHandler = (message: WSMessage) => void;

export class WebSocketClient {
  private ws: WebSocket | null = null;
  private caseId: string;
  private url: string;
  private handlers: Map<WSMessageType | "*", Set<WSEventHandler>> = new Map();
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private reconnectDelay = 1000;
  private isConnecting = false;
  private shouldReconnect = true;
  private reconnectTimeoutId: ReturnType<typeof setTimeout> | null = null;
  // Track if we're in the middle of a reconnect cycle to prevent chains
  private isReconnecting = false;

  constructor(caseId: string) {
    this.caseId = caseId;
    const wsUrl =
      process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";
    this.url = `${wsUrl}/api/ws/cases/${caseId}`;
  }

  connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      if (this.ws?.readyState === WebSocket.OPEN) {
        resolve();
        return;
      }

      if (this.isConnecting) {
        // Connection already in progress - reject to prevent parallel connection attempts
        // The current connection will complete and handlers will be preserved
        console.log(`[WebSocket] Connection already in progress for case ${this.caseId}`);
        reject(new Error("Connection already in progress"));
        return;
      }

      this.isConnecting = true;

      try {
        this.ws = new WebSocket(this.url);

        this.ws.onopen = () => {
          console.log(`[WebSocket] Connected for case ${this.caseId}`);
          this.reconnectAttempts = 0;
          this.isConnecting = false;
          this.isReconnecting = false;
          resolve();
        };

        this.ws.onmessage = (event) => {
          try {
            const message: WSMessage = JSON.parse(event.data);
            this.handleMessage(message);
          } catch (error) {
            console.error("[WebSocket] Failed to parse message:", error);
          }
        };

        this.ws.onerror = (error) => {
          console.error("[WebSocket] Error:", error);
          this.isConnecting = false;
          // Don't reject on error if we're reconnecting - let onclose handle it
          if (!this.isReconnecting) {
            reject(error);
          }
        };

        this.ws.onclose = (event) => {
          console.log(`[WebSocket] Closed for case ${this.caseId} (code: ${event.code}, reason: ${event.reason || 'none'})`);
          this.isConnecting = false;
          this.ws = null;

          // Debounce reconnection - cancel any pending reconnect
          if (this.reconnectTimeoutId) {
            clearTimeout(this.reconnectTimeoutId);
            this.reconnectTimeoutId = null;
          }

          if (this.shouldReconnect && this.reconnectAttempts < this.maxReconnectAttempts) {
            this.isReconnecting = true;
            this.reconnectAttempts++;
            
            // Exponential backoff with jitter to prevent reconnection storms
            const baseDelay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts - 1);
            const jitter = Math.random() * 1000; // Add 0-1000ms random jitter
            const delay = Math.min(baseDelay + jitter, 30000); // Cap at 30 seconds
            
            console.log(`[WebSocket] Reconnecting in ${Math.round(delay)}ms (attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts})...`);
            
            this.reconnectTimeoutId = setTimeout(() => {
              this.reconnectTimeoutId = null;
              this.connect().catch((err) => {
                console.error("[WebSocket] Reconnection failed:", err);
              });
            }, delay);
          } else if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.error(`[WebSocket] Max reconnection attempts reached for case ${this.caseId}`);
            this.isReconnecting = false;
          }
        };
      } catch (error) {
        this.isConnecting = false;
        reject(error);
      }
    });
  }

  private handleMessage(message: WSMessage) {
    // Call type-specific handlers
    const typeHandlers = this.handlers.get(message.type);
    if (typeHandlers) {
      typeHandlers.forEach((handler) => handler(message));
    }

    // Call wildcard handlers
    const wildcardHandlers = this.handlers.get("*");
    if (wildcardHandlers) {
      wildcardHandlers.forEach((handler) => handler(message));
    }
  }

  on(type: WSMessageType | "*", handler: WSEventHandler): () => void {
    if (!this.handlers.has(type)) {
      this.handlers.set(type, new Set());
    }
    this.handlers.get(type)!.add(handler);

    // Return unsubscribe function
    return () => {
      const handlers = this.handlers.get(type);
      if (handlers) {
        handlers.delete(handler);
      }
    };
  }

  off(type: WSMessageType | "*", handler: WSEventHandler) {
    const handlers = this.handlers.get(type);
    if (handlers) {
      handlers.delete(handler);
    }
  }

  send(data: string) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(data);
    } else {
      console.warn("[WebSocket] Not connected, cannot send data");
    }
  }

  disconnect() {
    this.shouldReconnect = false;
    this.isReconnecting = false;
    
    // Cancel any pending reconnection
    if (this.reconnectTimeoutId) {
      clearTimeout(this.reconnectTimeoutId);
      this.reconnectTimeoutId = null;
    }
    
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.handlers.clear();
  }

  get isConnected(): boolean {
    return this.ws?.readyState === WebSocket.OPEN;
  }
  
  /**
   * Get current connection state for debugging
   */
  get connectionState(): string {
    if (!this.ws) return 'DISCONNECTED';
    switch (this.ws.readyState) {
      case WebSocket.CONNECTING: return 'CONNECTING';
      case WebSocket.OPEN: return 'OPEN';
      case WebSocket.CLOSING: return 'CLOSING';
      case WebSocket.CLOSED: return 'CLOSED';
      default: return 'UNKNOWN';
    }
  }
}

export function createWebSocketClient(caseId: string): WebSocketClient {
  return new WebSocketClient(caseId);
}

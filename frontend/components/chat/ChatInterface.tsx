/**
 * Chat interface component
 */

"use client";

import { useState, FormEvent } from "react";
import { MessageResponse, CallStatus } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { cn } from "@/lib/utils";

interface ChatInterfaceProps {
  messages: MessageResponse[];
  callStatus: CallStatus;
  isThinking: boolean;
  onStartCall: () => void;
  onSendMessage: (message: string) => void;
  onEndCall: () => void;
  messagesEndRef: React.RefObject<HTMLDivElement | null>;
}

export function ChatInterface({
  messages,
  callStatus,
  isThinking,
  onStartCall,
  onSendMessage,
  onEndCall,
  messagesEndRef,
}: ChatInterfaceProps) {
  const [input, setInput] = useState("");

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (input.trim() && callStatus !== CallStatus.ENDED) {
      onSendMessage(input);
      setInput("");
    }
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="border-b border-red-900/30 p-4 flex items-center justify-between bg-gray-900/50 backdrop-blur-sm">
        <div>
          <h3 className="font-semibold">Emergency Call</h3>
          <p className="text-sm text-gray-400">
            Status: <span className="capitalize">{callStatus}</span>
          </p>
        </div>
        <div className="space-x-2">
          {callStatus === CallStatus.IDLE && (
            <Button onClick={onStartCall} size="sm">
              Start Call
            </Button>
          )}
          {callStatus === CallStatus.ACTIVE && (
            <Button onClick={onEndCall} variant="danger" size="sm">
              End Call
            </Button>
          )}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-500 dark:text-gray-400 py-8">
            {callStatus === CallStatus.IDLE
              ? "Start a call to begin the conversation"
              : "No messages yet"}
          </div>
        )}

        {messages.map((message, index) => (
          <div
            key={index}
            className={cn(
              "flex",
              message.role === "user" ? "justify-end" : "justify-start"
            )}
          >
            <div
              className={cn(
                "max-w-[70%] rounded-lg px-4 py-2",
                message.role === "user"
                  ? "bg-blue-600 text-white"
                  : "bg-gray-200 dark:bg-gray-800 text-gray-900 dark:text-gray-100"
              )}
            >
              <p className="text-sm whitespace-pre-wrap">{message.content}</p>
            </div>
          </div>
        ))}

        {isThinking && (
          <div className="flex justify-start">
            <div className="bg-gray-200 dark:bg-gray-800 rounded-lg px-4 py-2">
              <LoadingSpinner size="sm" />
              <span className="ml-2 text-sm text-gray-600 dark:text-gray-400">
                AI is thinking...
              </span>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="border-t border-red-900/30 p-4 bg-gray-900/50 backdrop-blur-sm">
        <form onSubmit={handleSubmit} className="flex space-x-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              callStatus === CallStatus.ENDED
                ? "Call ended. Start a new case to continue."
                : "Describe your emergency..."
            }
            disabled={callStatus === CallStatus.ENDED || isThinking}
            className="flex-1 rounded-md border border-red-900/30 bg-gray-900/90 text-gray-100 px-4 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-red-600 disabled:opacity-50 placeholder-gray-500"
          />
          <Button
            type="submit"
            disabled={
              !input.trim() || callStatus === CallStatus.ENDED || isThinking
            }
          >
            Send
          </Button>
        </form>
      </div>
    </div>
  );
}

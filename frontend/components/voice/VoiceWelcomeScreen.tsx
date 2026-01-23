/**
 * Voice Welcome Screen component
 */

"use client";

import React from 'react';

interface VoiceWelcomeScreenProps {
  isConnecting: boolean;
}

export function VoiceWelcomeScreen({ isConnecting }: VoiceWelcomeScreenProps) {
  return (
    <div className="flex flex-col items-center justify-center h-full text-center text-gray-500 dark:text-gray-400">
      <div className="max-w-2xl">
        <div className="mb-6">
          <div className="inline-block p-4 bg-blue-50 dark:bg-blue-900/20 rounded-full border border-blue-100 dark:border-blue-800">
            <svg xmlns="http://www.w3.org/2000/svg" className="h-12 w-12 text-blue-600 dark:text-blue-400" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
            </svg>
          </div>
        </div>
        <h2 className="text-2xl font-bold text-gray-900 dark:text-white mb-3">Voice Emergency Agent</h2>
        <p className="text-base mb-6 text-gray-600 dark:text-gray-400">
          Start a real-time voice conversation with our AI emergency dispatcher. 
          Press the microphone button below to begin speaking.
        </p>
        <div className="bg-gray-50 dark:bg-gray-800/50 border border-gray-200 dark:border-gray-700 rounded-lg p-4 text-sm text-left">
          <h3 className="font-semibold text-gray-700 dark:text-gray-300 mb-2">How it works:</h3>
          <ul className="list-disc list-inside space-y-1 text-gray-600 dark:text-gray-400">
            <li>Press the microphone button to start the call</li>
            <li>Speak clearly about your emergency</li>
            <li>The AI will respond and ask follow-up questions</li>
            <li>Dispatch will be triggered automatically when ready</li>
            <li>Press the stop button to end the conversation</li>
          </ul>
        </div>
        <div className="mt-6 p-3 bg-green-50 dark:bg-green-900/20 border border-green-200 dark:border-green-800 rounded-lg">
          <p className="text-sm text-green-700 dark:text-green-400">
            <strong>Note:</strong> This voice agent uses the same emergency response system as text chat. 
            Your conversation will be analyzed and dispatch will be triggered when appropriate.
          </p>
        </div>
        {isConnecting && (
          <p className="mt-6 text-yellow-600 dark:text-yellow-400 animate-pulse">
            Connecting to voice service and accessing microphone...
          </p>
        )}
      </div>
    </div>
  );
}

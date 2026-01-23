/**
 * Voice Control Bar component
 */

"use client";

import React from 'react';

interface VoiceControlBarProps {
  isSessionActive: boolean;
  isConnecting: boolean;
  isMuted: boolean;
  onStart: () => void;
  onStop: () => void;
  onToggleMute: () => void;
}

export function VoiceControlBar({
  isSessionActive,
  isConnecting,
  isMuted,
  onStart,
  onStop,
  onToggleMute,
}: VoiceControlBarProps) {
  // Render connecting state button
  const renderConnectingButton = () => (
    <button
      disabled
      className="w-16 h-16 rounded-full bg-yellow-500 text-white flex items-center justify-center shadow-lg transition-all duration-300 ease-in-out"
    >
      <svg className="animate-spin h-6 w-6 text-white" xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24">
        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4"></circle>
        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path>
      </svg>
    </button>
  );

  // Render stop button
  const renderStopButton = () => (
    <button
      onClick={onStop}
      className="w-16 h-16 rounded-full bg-red-600 text-white flex items-center justify-center shadow-lg transition-all duration-300 ease-in-out transform hover:scale-105 hover:bg-red-700 animate-pulse"
      aria-label="Stop Conversation"
    >
      <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" viewBox="0 0 20 20" fill="currentColor">
        <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zM8 7a1 1 0 00-1 1v4a1 1 0 102 0V8a1 1 0 00-1-1zm4 0a1 1 0 00-1 1v4a1 1 0 102 0V8a1 1 0 00-1-1z" clipRule="evenodd" />
      </svg>
    </button>
  );

  // Render start button
  const renderStartButton = () => (
    <button
      onClick={onStart}
      className="w-16 h-16 rounded-full bg-blue-600 text-white flex items-center justify-center shadow-lg transition-all duration-300 ease-in-out transform hover:scale-105 hover:bg-blue-700"
      aria-label="Start Voice Call"
    >
      <svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
      </svg>
    </button>
  );

  // Render mute button
  const renderMuteButton = () => (
    <button
      onClick={onToggleMute}
      disabled={!isSessionActive}
      className={`w-12 h-12 rounded-full flex items-center justify-center shadow-md transition-all duration-200 ease-in-out ${
        isSessionActive ? 'bg-gray-200 dark:bg-gray-700 text-gray-700 dark:text-white hover:bg-gray-300 dark:hover:bg-gray-600' : 'bg-gray-100 dark:bg-gray-800 text-gray-400 cursor-not-allowed'
      } ${isMuted ? 'bg-red-100 dark:bg-red-900/30 text-red-600' : ''}`}
      aria-label={isMuted ? 'Unmute Microphone' : 'Mute Microphone'}
    >
      {isMuted ? (
        <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5.586 15H4a1 1 0 01-1-1v-4a1 1 0 011-1h1.586l4.707-4.707C10.923 3.663 12 4.109 12 5v14c0 .891-1.077 1.337-1.707.707L5.586 15z" clipRule="evenodd" />
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 14l2-2m0 0l2-2m-2 2l-2-2m2 2l2 2" />
        </svg>
      ) : (
        <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" />
        </svg>
      )}
    </button>
  );

  // Determine which main button to show
  const mainButton = isConnecting 
    ? renderConnectingButton() 
    : isSessionActive 
      ? renderStopButton() 
      : renderStartButton();

  return (
    <div className="bg-gray-50 dark:bg-gray-900 p-4 border-t border-gray-200 dark:border-gray-800">
      <div className="max-w-4xl mx-auto flex justify-center items-center space-x-6">
        <div className="w-12 h-12"></div> {/* Spacer */}
        {mainButton}
        {renderMuteButton()}
      </div>
    </div>
  );
}

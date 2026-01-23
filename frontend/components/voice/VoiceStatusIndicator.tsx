/**
 * Voice Status Indicator component
 */

"use client";

import React from 'react';

interface VoiceStatusIndicatorProps {
  isConnecting: boolean;
  isSessionActive: boolean;
  dispatchTriggered: boolean;
}

export function VoiceStatusIndicator({ 
  isConnecting, 
  isSessionActive, 
  dispatchTriggered 
}: VoiceStatusIndicatorProps) {
  let statusText = 'Disconnected';
  let bgColor = 'bg-gray-500';
  let pulse = false;

  if (isConnecting) {
    statusText = 'Connecting';
    bgColor = 'bg-yellow-500';
    pulse = true;
  } else if (isSessionActive) {
    if (dispatchTriggered) {
      statusText = 'Dispatch Triggered';
      bgColor = 'bg-green-500';
      pulse = true;
    } else {
      statusText = 'Connected - Listening';
      bgColor = 'bg-blue-500';
      pulse = true;
    }
  }

  return (
    <div className="flex items-center space-x-2">
      <div className={`relative w-3 h-3 rounded-full ${bgColor}`}>
        {pulse && <div className={`absolute top-0 left-0 w-3 h-3 rounded-full ${bgColor} animate-ping`}></div>}
      </div>
      <span className="text-sm text-gray-600 dark:text-gray-400 font-medium">{statusText}</span>
    </div>
  );
}

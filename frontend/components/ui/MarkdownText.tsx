/**
 * Simple Markdown renderer component
 * Handles basic markdown formatting for investigation updates
 */

import React from 'react';

interface MarkdownTextProps {
  text: string;
  className?: string;
}

export function MarkdownText({ text, className = '' }: MarkdownTextProps) {
  // Convert markdown to HTML
  const formatMarkdown = (content: string): string => {
    let formatted = content;

    // Headers (### Header, ## Header, # Header)
    formatted = formatted.replace(/^### (.+)$/gm, '<h3 class="text-md font-bold mt-3 mb-2">$1</h3>');
    formatted = formatted.replace(/^## (.+)$/gm, '<h2 class="text-lg font-bold mt-4 mb-2">$1</h2>');
    formatted = formatted.replace(/^# (.+)$/gm, '<h1 class="text-xl font-bold mt-4 mb-3">$1</h1>');

    // Bold text (**text** or __text__)
    formatted = formatted.replace(/\*\*(.+?)\*\*/g, '<strong class="font-bold">$1</strong>');
    formatted = formatted.replace(/__(.+?)__/g, '<strong class="font-bold">$1</strong>');

    // Italic text (*text* or _text_)
    formatted = formatted.replace(/\*(.+?)\*/g, '<em class="italic">$1</em>');
    formatted = formatted.replace(/_(.+?)_/g, '<em class="italic">$1</em>');

    // Unordered lists (lines starting with -, *, or +)
    formatted = formatted.replace(/^[\-\*\+] (.+)$/gm, '<li class="ml-4">$1</li>');
    // Wrap consecutive list items with ul tag - using [\s\S] instead of . with /s flag
    formatted = formatted.replace(/(<li[\s\S]*?<\/li>)/g, '<ul class="list-disc list-inside my-2">$1</ul>');

    // Ordered lists (lines starting with numbers)
    formatted = formatted.replace(/^\d+\. (.+)$/gm, '<li class="ml-4">$1</li>');
    
    // Line breaks
    formatted = formatted.replace(/\n\n/g, '<br/><br/>');
    formatted = formatted.replace(/\n/g, '<br/>');

    return formatted;
  };

  return (
    <div
      className={`prose prose-sm dark:prose-invert max-w-none ${className}`}
      dangerouslySetInnerHTML={{ __html: formatMarkdown(text) }}
    />
  );
}

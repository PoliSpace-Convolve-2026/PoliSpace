/**
 * Knowledge graph visualization component
 */

"use client";

import { useEffect, useRef, useState } from "react";
import { KnowledgeGraphResponse } from "@/lib/types";

interface KnowledgeGraphProps {
  graph: KnowledgeGraphResponse;
}

export function KnowledgeGraph({ graph }: KnowledgeGraphProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    if (!canvasRef.current) return;

    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Set canvas size
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width;
    canvas.height = rect.height;

    // Clear canvas
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (graph.nodes.length === 0) {
      ctx.fillStyle = "#9ca3af";
      ctx.font = "14px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("No graph data available", canvas.width / 2, canvas.height / 2);
      return;
    }

    // Simple force-directed layout simulation
    const nodePositions = new Map<string, { x: number; y: number }>();
    const centerX = canvas.width / 2;
    const centerY = canvas.height / 2;
    const radius = Math.min(canvas.width, canvas.height) / 3;

    // Position nodes in a circle
    graph.nodes.forEach((node, index) => {
      const angle = (index / graph.nodes.length) * 2 * Math.PI;
      nodePositions.set(node.id, {
        x: centerX + radius * Math.cos(angle),
        y: centerY + radius * Math.sin(angle),
      });
    });

    // Draw edges
    ctx.strokeStyle = "#d1d5db";
    ctx.lineWidth = 1;
    graph.edges.forEach((edge) => {
      const from = nodePositions.get(edge.from);
      const to = nodePositions.get(edge.to);
      if (from && to) {
        ctx.beginPath();
        ctx.moveTo(from.x, from.y);
        ctx.lineTo(to.x, to.y);
        ctx.stroke();
      }
    });

    // Draw nodes
    graph.nodes.forEach((node) => {
      const pos = nodePositions.get(node.id);
      if (!pos) return;

      // Node color based on type
      let color = "#3b82f6"; // blue
      if (node.type === "case") color = "#ef4444"; // red
      else if (node.type === "evidence") color = "#10b981"; // green

      // Draw node circle
      ctx.beginPath();
      ctx.arc(pos.x, pos.y, 8, 0, 2 * Math.PI);
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2;
      ctx.stroke();

      // Draw label
      ctx.fillStyle = "#1f2937";
      ctx.font = "12px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(node.label.substring(0, 15), pos.x, pos.y - 15);
    });
  }, [graph]);

  return (
    <div className="w-full h-full min-h-[400px] relative">
      <canvas
        ref={canvasRef}
        className="w-full h-full border border-gray-200 dark:border-gray-800 rounded-lg bg-white dark:bg-gray-900"
      />
      <div className="absolute top-2 right-2 bg-white dark:bg-gray-800 rounded-lg shadow-sm p-2 text-xs space-y-1">
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-red-500"></div>
          <span>Case</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-green-500"></div>
          <span>Evidence</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-blue-500"></div>
          <span>Entity</span>
        </div>
      </div>
    </div>
  );
}

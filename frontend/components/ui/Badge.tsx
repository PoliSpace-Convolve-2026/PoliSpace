/**
 * Badge component
 */

import { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: "default" | "success" | "warning" | "danger" | "info";
}

export function Badge({ className, variant = "default", ...props }: BadgeProps) {
  const variants = {
    default: "bg-gray-800/80 text-gray-200 border border-gray-700/50",
    success: "bg-emerald-900/50 text-emerald-300 border border-emerald-700/50",
    warning: "bg-amber-900/50 text-amber-300 border border-amber-700/50",
    danger: "bg-red-900/50 text-red-300 border border-red-700/50",
    info: "bg-blue-900/50 text-blue-300 border border-blue-700/50",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold backdrop-blur-sm",
        variants[variant],
        className
      )}
      {...props}
    />
  );
}

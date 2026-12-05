"use client";

import * as React from "react";

/**
 * Lightweight, dependency-free ambient isometric grid and emerald/teal glow
 * backdrop for public landing sections.
 */
export function SafeCubesBackground() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 overflow-hidden select-none"
    >
      <div
        className="absolute inset-0 opacity-70 dark:opacity-90"
        style={{
          background:
            "radial-gradient(ellipse 70% 50% at 50% 10%, rgba(20, 184, 166, 0.14), transparent 70%), radial-gradient(ellipse 45% 35% at 85% 30%, rgba(16, 185, 129, 0.09), transparent 70%)",
        }}
      />
      <svg
        className="absolute inset-0 h-full w-full opacity-[0.07] dark:opacity-[0.09] text-primary"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <pattern
            id="finsight-iso-grid"
            width="64"
            height="56"
            patternUnits="userSpaceOnUse"
          >
            <path
              d="M32 0 L64 14 L64 42 L32 56 L0 42 L0 14 Z M32 0 L32 28 M32 28 L64 14 M32 28 L0 14 M32 28 L32 56"
              fill="none"
              stroke="currentColor"
              strokeWidth="0.9"
            />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill="url(#finsight-iso-grid)" />
      </svg>
      <div className="absolute inset-x-0 bottom-0 h-32 bg-gradient-to-t from-background to-transparent" />
    </div>
  );
}

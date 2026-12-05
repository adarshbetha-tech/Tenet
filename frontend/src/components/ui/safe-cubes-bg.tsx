"use client";

import * as React from "react";

/**
 * Lightweight, GPU-accelerated animated isometric grid and ambient glow
 * backdrop for landing and authentication pages.
 */
export function SafeCubesBackground({ fixed = false }: { fixed?: boolean }) {
  return (
    <div
      aria-hidden
      className={`pointer-events-none ${fixed ? "fixed" : "absolute"} inset-0 overflow-hidden select-none z-0`}
    >
      <div
        className="absolute -inset-10 animate-glow-drift"
        style={{
          background:
            "radial-gradient(ellipse 65% 48% at 50% 12%, rgba(20, 184, 166, 0.16), transparent 70%), radial-gradient(ellipse 42% 35% at 85% 32%, rgba(16, 185, 129, 0.11), transparent 70%), radial-gradient(ellipse 40% 35% at 15% 75%, rgba(56, 189, 248, 0.08), transparent 70%)",
        }}
      />
      <svg
        className="absolute -top-14 -left-16 h-[calc(100%+112px)] w-[calc(100%+128px)] opacity-[0.08] dark:opacity-[0.11] text-primary animate-grid-pan"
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
      <div className="absolute inset-x-0 bottom-0 h-36 bg-gradient-to-t from-background to-transparent" />
    </div>
  );
}

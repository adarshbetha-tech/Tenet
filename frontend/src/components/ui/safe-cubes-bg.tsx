"use client";

import * as React from "react";
import { BackgroundCubesGrid } from "@/components/ui/background-cubes-grid";

export function SafeCubesBackground() {
  const [webglReady, setWebglReady] = React.useState(false);

  React.useEffect(() => {
    try {
      const testCanvas = document.createElement("canvas");
      const ctx = testCanvas.getContext("webgl2") || testCanvas.getContext("webgl");
      if (ctx) {
        setWebglReady(true);
      }
    } catch {
      setWebglReady(false);
    }
  }, []);

  if (!webglReady) {
    return (
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_50%_15%,rgba(16,185,129,0.09),transparent_55%)]"
      />
    );
  }

  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 opacity-25 dark:opacity-35">
      <BackgroundCubesGrid
        variant="isometric"
        cellSize={48}
        topColor="#1e293b"
        leftColor="#172033"
        rightColor="#0f172a"
        glowColor="#10b981"
        glow={0.5}
        idleRipples
      />
    </div>
  );
}

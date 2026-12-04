import fs from "node:fs";
import path from "node:path";

const devDir = path.resolve(process.cwd(), ".next-dev");
if (fs.existsSync(devDir)) {
  try {
    fs.rmSync(devDir, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
  } catch (err) {
    console.warn(`[predev] Warning cleaning ${devDir}:`, err?.message || err);
  }
}

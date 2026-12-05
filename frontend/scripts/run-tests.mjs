import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import ts from "typescript";

const outDir = path.resolve(".tmp-test");
fs.rmSync(outDir, { recursive: true, force: true });
fs.mkdirSync(outDir, { recursive: true });

function transpileFile(srcRel, outRel) {
  const src = fs.readFileSync(path.resolve(srcRel), "utf8");
  const { outputText } = ts.transpileModule(src, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2020,
      esModuleInterop: true,
    },
  });
  const dest = path.join(outDir, outRel);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.writeFileSync(dest, outputText, "utf8");
}

transpileFile("src/lib/utils.ts", "lib/utils.cjs");

const testSrc = fs.readFileSync(path.resolve("tests/frontend-unit.test.mjs"), "utf8");
fs.writeFileSync(path.join(outDir, "frontend-unit.test.mjs"), testSrc, "utf8");

const res = spawnSync(process.execPath, ["--test", path.join(outDir, "frontend-unit.test.mjs")], {
  stdio: "inherit",
});
fs.rmSync(outDir, { recursive: true, force: true });
process.exit(res.status ?? 1);

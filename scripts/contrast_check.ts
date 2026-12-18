/**
 * WCAG 2.1 contrast checker for Phantom Radar design tokens.
 *
 * Run via: `cd web && pnpm contrast` (or `node scripts/contrast_check.ts`).
 * Exits non-zero if any text/background pair is below 4.5:1 or any large-text/UI
 * pair is below 3.0:1.
 */

import { contrastRatio } from "../web/lib/contrast.ts";
import { CONTRAST_PAIRS } from "../web/lib/tokens.ts";

function main(): number {
  let failures = 0;
  for (const pair of CONTRAST_PAIRS) {
    const ratio = contrastRatio(pair.fg, pair.bg);
    const ok = ratio >= pair.minRatio;
    const status = ok ? "PASS" : "FAIL";
    console.log(
      `${status} [${pair.kind}] ${pair.id}: ${ratio.toFixed(2)}:1 (min ${pair.minRatio.toFixed(1)}:1)`,
    );
    if (!ok) {
      failures += 1;
    }
  }

  if (failures > 0) {
    console.error(
      `\nContrast check failed: ${failures} pair(s) below WCAG minimum.`,
    );
    return 1;
  }

  console.log(
    `\nContrast check passed (${CONTRAST_PAIRS.length} pairs verified).`,
  );
  return 0;
}

process.exitCode = main();

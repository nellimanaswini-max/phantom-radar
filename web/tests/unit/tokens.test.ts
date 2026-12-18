import fs from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { contrastRatio } from "@/lib/contrast";
import {
  BRAND,
  CONTRAST_PAIRS,
  CSS_VARS,
  FONTS,
  NEUTRAL,
  SIGNAL,
  SURFACE,
  TEXT,
  typeBadgeClasses,
} from "@/lib/tokens";

function extractHslHue(hslString: string): number | null {
  const m = /^hsl\(\s*([0-9.]+)\s+/i.exec(hslString.trim());
  return m ? Number.parseFloat(m[1]) : null;
}

function collectTsxFiles(dir: string): string[] {
  if (!fs.existsSync(dir)) return [];
  const results: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectTsxFiles(full));
    } else if (entry.name.endsWith(".tsx") || entry.name.endsWith(".ts")) {
      results.push(full);
    }
  }
  return results;
}

describe("design tokens", () => {
  it("exposes all required palette, font, and CSS custom property keys", () => {
    expect(BRAND.primary).toMatch(/^hsl\(/);
    expect(NEUTRAL["100"]).toMatch(/^hsl\(/);
    expect(NEUTRAL["900"]).toMatch(/^hsl\(/);
    expect(SIGNAL.phantomFg).toMatch(/^hsl\(/);
    expect(SIGNAL.misplacedFg).toMatch(/^hsl\(/);
    expect(SIGNAL.delistedFg).toMatch(/^hsl\(/);
    expect(SIGNAL.okFg).toMatch(/^hsl\(/);
    expect(SURFACE.page).toBe(NEUTRAL["100"]);
    expect(TEXT.primary).toBe(NEUTRAL["900"]);
    expect(FONTS.display).toBe("var(--font-bricolage)");
    expect(FONTS.sans).toBe("var(--font-dm-sans)");
    expect(FONTS.mono).toBe("var(--font-jetbrains-mono)");
    expect(Object.keys(CSS_VARS).length).toBeGreaterThanOrEqual(30);
  });

  it("never uses purple, violet, or indigo hues (240..320 deg)", () => {
    const colourValues = [
      ...Object.values(BRAND),
      ...Object.values(NEUTRAL),
      ...Object.values(SIGNAL),
      ...Object.values(SURFACE),
      ...Object.values(TEXT),
    ];

    for (const value of colourValues) {
      const hue = extractHslHue(value);
      if (hue !== null) {
        const isForbiddenPurple = hue >= 240 && hue <= 320;
        expect(isForbiddenPurple, `Forbidden hue ${hue} in ${value}`).toBe(
          false,
        );
      }
    }
  });

  it("satisfies WCAG contrast minimums on every declared token pair", () => {
    for (const pair of CONTRAST_PAIRS) {
      const ratio = contrastRatio(pair.fg, pair.bg);
      expect(ratio, `${pair.id} contrast`).toBeGreaterThanOrEqual(
        pair.minRatio,
      );
    }
  });

  it("maps every predicted_type variant to CSS variable classes", () => {
    for (const t of ["phantom", "misplaced", "delisted", ""] as const) {
      const classes = typeBadgeClasses(t);
      expect(classes.bg).toContain("var(--pr-");
      expect(classes.fg).toContain("var(--pr-");
      expect(classes.border).toContain("var(--pr-");
      expect(classes.bar).toContain("var(--pr-");
    }
  });

  it("contains zero hardcoded colour literals in components, app routes, or web/three", () => {
    const webRoot = path.resolve(__dirname, "../..");
    const files = [
      ...collectTsxFiles(path.join(webRoot, "components")),
      ...collectTsxFiles(path.join(webRoot, "app")),
      ...collectTsxFiles(path.join(webRoot, "three")),
    ];
    const literalPattern = /(#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\()/i;

    for (const filePath of files) {
      const source = fs.readFileSync(filePath, "utf8");
      const match = literalPattern.exec(source);
      expect(
        match,
        `Unexpected colour literal "${match?.[0]}" in ${path.relative(webRoot, filePath)}`,
      ).toBeNull();
    }
  });
});

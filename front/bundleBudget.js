import { gzipSync } from "node:zlib";

/**
 * Fail the build when what a page loads before anything else (an entry chunk and
 * everything it imports statically) grows past its budget: a shared dependency
 * that slipped out of the lazy-loaded pages.
 *
 * @param {Record<string, number>} budgets - Gzipped KiB by entry name.
 * @returns {import("vite").Plugin} The build plugin.
 */
export function bundleBudget(budgets) {
  return {
    name: "qm-bundle-budget",
    apply: "build",
    generateBundle(_options, bundle) {
      const seen = new Set();
      for (const entry of Object.values(bundle)) {
        if (entry.type !== "chunk" || !entry.isEntry) continue;
        seen.add(entry.name);
        const files = new Set();
        const collect = (file) => {
          const chunk = bundle[file];
          if (files.has(file) || chunk?.type !== "chunk") return;
          files.add(file);
          chunk.imports.forEach(collect);
        };
        collect(entry.fileName);
        const size = [...files].reduce((sum, file) => sum + gzipSync(bundle[file].code).length, 0) / 1024;
        const budget = budgets[entry.name];
        const report = `${entry.name}: ${size.toFixed(1)} KiB gzipped at first load`;
        if (budget === undefined) this.error(`${report}, no budget set (vite.config.js)`);
        if (size > budget)
          this.error(`${report}, over its ${budget} KiB budget:\n  ${[...files].join("\n  ")}`);
        this.info(`${report} (budget ${budget})`);
      }
      const missing = Object.keys(budgets).filter((name) => !seen.has(name));
      if (missing.length) this.error(`Budgets of unknown entries: ${missing.join(", ")}`);
    },
  };
}

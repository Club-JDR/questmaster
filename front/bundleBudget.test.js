import { describe, expect, it, vi } from "vitest";

import { bundleBudget } from "./bundleBudget.js";

const chunk = (fileName, { imports = [], dynamicImports = [], entry = false, size = 0 } = {}) => ({
  type: "chunk",
  name: fileName.replace(".js", ""),
  fileName,
  isEntry: entry,
  imports,
  dynamicImports,
  // Incompressible: the gzipped size follows the length.
  code: Array.from({ length: size * 1024 }, () => String.fromCharCode(33 + Math.random() * 90)).join(""),
});

function check(budgets, chunks) {
  const context = {
    info: vi.fn(),
    error: (message) => {
      throw new Error(message);
    },
  };
  bundleBudget(budgets).generateBundle.call(context, {}, Object.fromEntries(chunks.map((each) => [each.fileName, each])));
  return context.info.mock.calls.flat().join("\n");
}

describe("bundleBudget", () => {
  const shared = chunk("shared.js", { size: 4, imports: ["app.js"] }); // a cycle is followed once
  const page = chunk("page.js", { size: 40 });

  it("counts the entry and its static imports, not the lazy pages", () => {
    const app = chunk("app.js", { entry: true, size: 4, imports: ["shared.js"], dynamicImports: ["page.js"] });
    expect(check({ app: 10 }, [app, shared, page])).toContain("(budget 10)");
    expect(() => check({ app: 5 }, [app, shared, page])).toThrow(/over its 5 KiB budget:\s+app\.js\s+shared\.js$/);
  });

  it("fails when a lazy page is pulled in", () => {
    const app = chunk("app.js", { entry: true, size: 4, imports: ["shared.js", "page.js"] });
    expect(() => check({ app: 10 }, [app, shared, page])).toThrow("over its 10 KiB budget");
  });

  it("wants a budget for every entry, and an entry for every budget", () => {
    const app = chunk("app.js", { entry: true });
    expect(() => check({}, [app])).toThrow("no budget set");
    expect(() => check({ app: 10, gone: 10 }, [app])).toThrow("unknown entries: gone");
  });
});

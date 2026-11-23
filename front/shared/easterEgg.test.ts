import { afterEach, describe, expect, it, vi } from "vitest";

import { SEQUENCE, advance, installEasterEgg, isTyping } from "./easterEgg";

const KEYS = ["ArrowUp", "ArrowUp", "ArrowDown", "ArrowDown", "ArrowLeft", "ArrowRight"];
const CODE = [...KEYS, "ArrowLeft", "ArrowRight", "b", "a"];

function press(keys: string[], target: EventTarget = document.body, init: KeyboardEventInit = {}) {
  for (const key of keys) {
    target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, ...init }));
  }
}

let uninstall: (() => void) | undefined;
afterEach(() => {
  uninstall?.();
  document.body.innerHTML = "";
});

describe("the Konami code", () => {
  it("advances key by key and restarts on a wrong key", () => {
    expect(advance(0, "arrowup")).toBe(1);
    expect(advance(SEQUENCE.length - 1, "a")).toBe(SEQUENCE.length);
    expect(advance(5, "x")).toBe(0);
    expect(advance(4, "arrowup")).toBe(1);
    // A third ↑ keeps the visitor two steps in.
    expect(advance(2, "arrowup")).toBe(2);
  });

  it("plays once the whole code is typed", () => {
    const onComplete = vi.fn();
    uninstall = installEasterEgg(onComplete);
    press(CODE.slice(0, -1));
    expect(onComplete).not.toHaveBeenCalled();
    press(["A"]);
    expect(onComplete).toHaveBeenCalledOnce();
    // It starts over afterwards.
    press(CODE);
    expect(onComplete).toHaveBeenCalledTimes(2);
  });

  it("is ignored while typing or with a modifier", () => {
    const onComplete = vi.fn();
    uninstall = installEasterEgg(onComplete);
    const input = document.body.appendChild(document.createElement("input"));
    expect(isTyping(input)).toBe(true);
    press(CODE, input);
    press(CODE, document.body, { ctrlKey: true });
    expect(onComplete).not.toHaveBeenCalled();
  });

  it("stops listening once removed", () => {
    const onComplete = vi.fn();
    installEasterEgg(onComplete)();
    press(CODE);
    expect(onComplete).not.toHaveBeenCalled();
  });
});

import { describe, expect, it } from "vitest";
import { shallowRef } from "vue";

import { useOptimistic } from "./useOptimistic";

const add = (name: string) => (names: string[]) => (names.includes(name) ? names : [...names, name]);

describe("useOptimistic", () => {
  it("lays the patch over the data, and over a refresh landing before the answer", () => {
    const source = shallowRef<string[] | null>(["a"]);
    const shown = useOptimistic(source);
    shown.begin(add("me"));
    expect(shown.data.value).toEqual(["a", "me"]);
    expect(source.value).toEqual(["a"]);

    source.value = ["a", "b"];
    expect(shown.data.value).toEqual(["a", "b", "me"]);
    shown.drop();
    expect(shown.data.value).toEqual(["a", "b"]);
  });

  it("keeps a confirmed patch until the data is reloaded", () => {
    const source = shallowRef<string[] | null>(["a"]);
    const shown = useOptimistic(source);
    shown.begin(add("me"));
    shown.confirm();
    expect(shown.data.value).toEqual(["a", "me"]);

    source.value = ["a"]; // removed meanwhile
    expect(shown.state.value).toBe("idle");
    expect(shown.data.value).toEqual(["a"]);
  });

  it("ignores a confirmation once dropped, and missing data", () => {
    const shown = useOptimistic(shallowRef<string[] | null>(null));
    shown.begin(add("me"));
    expect(shown.data.value).toBeNull();
    shown.drop();
    shown.confirm();
    expect(shown.state.value).toBe("idle");
  });
});

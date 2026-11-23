import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "./api/client";
import { logUnexpected } from "./errors";

afterEach(() => vi.restoreAllMocks());

describe("logUnexpected", () => {
  it("traces bugs and network failures, not the API's refusals", () => {
    const logged = vi.spyOn(console, "error").mockImplementation(() => {});
    logUnexpected("Action failed", new ApiError(409, "RESOURCE_IN_USE", "used"));
    expect(logged).not.toHaveBeenCalled();

    const bug = new TypeError("undefined is not a function");
    logUnexpected("Action failed", bug);
    expect(logged).toHaveBeenCalledExactlyOnceWith("Action failed", bug);
  });
});

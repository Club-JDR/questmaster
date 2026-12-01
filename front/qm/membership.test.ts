import { describe, expect, it } from "vitest";

import { ApiError } from "@shared/api/client";

import {
  REASON_TEXT,
  checkoutError,
  checkoutErrorStep,
  formatPrice,
  parseCheckoutReturn,
  parseDonation,
  parsePrice,
} from "./membership";

describe("checkoutError", () => {
  it("words the eligibility reasons", () => {
    const error = new ApiError(409, "MEMBERSHIP_NOT_ELIGIBLE", "Not eligible", { reasons: ["NO_BADGE"] });
    expect(checkoutError(error)).toBe(REASON_TEXT.NO_BADGE);
  });

  it("words a refused field", () => {
    const error = new ApiError(400, "VALIDATION_ERROR", "Invalid", { fields: { email: ["Not a valid email."] } });
    expect(checkoutError(error)).toBe("Indiquez une adresse e-mail valide.");
  });

  it("words a field HelloAsso refused", () => {
    const error = new ApiError(400, "PAYER_REFUSED", "x", { field: "first_name" });
    expect(checkoutError(error)).toBe("HelloAsso refuse ce prénom : indiquez votre prénom réel.");
    expect(checkoutError(new ApiError(400, "PAYER_REFUSED", "x"))).toBe("HelloAsso refuse ces informations.");
  });

  it("words known codes, never the API's message", () => {
    expect(checkoutError(new ApiError(409, "ALREADY_MEMBER", "Already a member this season."))).toBe(
      "Vous êtes déjà adhérent·e cette saison.",
    );
    expect(checkoutError(new ApiError(429, "RATE_LIMITED", "Too many requests.", { retry_after: 42 }))).toBe(
      "Trop de tentatives de paiement d'un coup : réessayez dans quelques minutes.",
    );
    expect(checkoutError(new ApiError(500, "INTERNAL_ERROR", "boom"))).toBe("Le paiement n'a pas pu démarrer. Réessayez.");
    expect(checkoutError(new TypeError("network"))).toBe("Le paiement n'a pas pu démarrer. Réessayez.");
  });
});

describe("formatPrice", () => {
  it("formats euro cents the French way", () => {
    expect(formatPrice(1500).replace(/\s/g, " ")).toBe("15,00 €");
  });
});

describe("parseCheckoutReturn", () => {
  it("reads HelloAsso's return query", () => {
    expect(parseCheckoutReturn({ checkoutIntentId: "123", code: "succeeded" })).toEqual({ intentId: 123, refused: false });
    expect(parseCheckoutReturn({ checkoutIntentId: "123", code: "refused" })).toEqual({ intentId: 123, refused: true });
  });

  it("ignores a malformed id", () => {
    expect(parseCheckoutReturn({ checkoutIntentId: "12x" }).intentId).toBeNull();
    expect(parseCheckoutReturn({}).intentId).toBeNull();
  });
});

describe("parsePrice", () => {
  it("reads euros the French way", () => {
    expect(parsePrice("15")).toBe(1500);
    expect(parsePrice("15,50 €")).toBe(1550);
    expect(parsePrice("12.5")).toBe(1250);
  });

  it("refuses what is not a positive amount", () => {
    expect(parsePrice("0")).toBeNull();
    expect(parsePrice("-3")).toBeNull();
    expect(parsePrice("quinze")).toBeNull();
    expect(parsePrice("1,234")).toBeNull();
  });
});

describe("joining steps", () => {
  it("sends a refused field back to its step", () => {
    expect(checkoutErrorStep(new ApiError(400, "VALIDATION_ERROR", "x", { field: "accepts_rules" }))).toBe(1);
    expect(checkoutErrorStep(new ApiError(400, "PAYER_REFUSED", "x", { field: "email" }))).toBe(2);
    expect(checkoutErrorStep(new ApiError(400, "VALIDATION_ERROR", "x", { fields: { donation_cents: ["bad"] } }))).toBe(3);
    expect(checkoutErrorStep(new ApiError(502, "PAYMENT_PROVIDER_ERROR", "x"))).toBeNull();
    expect(checkoutErrorStep(new TypeError("network"))).toBeNull();
  });

  it("reads a donation in euros, empty as none, within the maximum", () => {
    expect(parseDonation("", 10000)).toBe(0);
    expect(parseDonation("7,50", 10000)).toBe(750);
    expect(parseDonation("101", 10000)).toBeNull();
    expect(parseDonation("-5", 10000)).toBeNull();
  });
});

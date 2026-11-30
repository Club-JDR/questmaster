/** The E2E stack's fake HelloAsso (fake_helloasso/server.py), read and steered by the scenarios. */
const FAKE = `${process.env.E2E_HELLOASSO_URL ?? "http://localhost:8103"}/__fake__`;
const APP = process.env.E2E_BASE_URL ?? "http://localhost:8100";

export interface Intent {
  /** What the app sent to create it. */
  body: {
    totalAmount: number;
    containsDonation: boolean;
    payer: { firstName: string; lastName: string; email: string };
    metadata: Record<string, string>;
  };
  state: "Authorized" | "Refunded" | null;
}

async function control(method: string, path: string): Promise<Response> {
  const response = await fetch(`${FAKE}${path}`, { method });
  if (!response.ok) throw new Error(`Fake HelloAsso: ${method} ${path} answered ${response.status}`);
  return response;
}

/** The checkout intents, by id. */
export async function intents(): Promise<Record<string, Intent>> {
  return (await (await control("GET", "/state")).json()) as Record<string, Intent>;
}

/** Refund a paid intent in the back office, then notify the app as HelloAsso does (membership id only). */
export async function refund(intentId: string, membershipId: string): Promise<void> {
  await control("POST", `/intents/${intentId}/refund`);
  const response = await fetch(`${APP}/api/v1/webhooks/helloasso/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ eventType: "Payment", data: {}, metadata: { membership_id: membershipId } }),
  });
  if (!response.ok) throw new Error(`Webhook answered ${response.status}`);
}

/** The E2E stack's fake Discord (fake_discord/server.py), read and steered by the scenarios. */
import { createPrivateKey, randomUUID, sign } from "node:crypto";

import { flask } from "./flask";

const FAKE = `${process.env.E2E_DISCORD_URL ?? "http://localhost:8101"}/__fake__`;

export interface Message {
  id: string;
  channel_id: string;
  content?: string;
  embeds?: {
    title?: string;
    url?: string;
    description?: string;
    fields?: { name: string; value: string }[];
    author?: { name: string };
    image?: { url: string };
  }[];
  components?: { components: { label: string; url?: string; custom_id?: string }[] }[];
  pinned_at: string | null;
  message_reference?: { message_id: string };
  /** The bot's emojis on it. */
  reactions?: string[];
}

export interface DiscordState {
  roles: { id: string; name: string; color: number }[];
  channels: {
    id: string;
    name: string;
    type: number;
    parent_id: string | null;
    permission_overwrites: { id: string; type: number; allow?: string }[];
  }[];
  members: { id: string; roles: string[] }[];
  messages: Message[];
  /** The bot's requests, oldest first. */
  journal: { method: string; path: string; body: Record<string, unknown>; status: number }[];
  /** What the slash commands answered after deferring (by interaction token). */
  followups: { token: string; content: string; flags?: number }[];
}

async function control(method: string, path: string, body?: unknown): Promise<Response> {
  const response = await fetch(`${FAKE}${path}`, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`Fake Discord: ${method} ${path} answered ${response.status}`);
  return response;
}

export async function discordState(): Promise<DiscordState> {
  return (await (await control("GET", "/state")).json()) as DiscordState;
}

/** The next `times` bot requests matching `path` (a regular expression) get `status`. */
export async function failNext(method: string, path: string, status: number, times = 1): Promise<void> {
  await control("POST", "/failures", { method, path, status, times });
}

/** Take a role away from a member, as a moderator would on Discord. */
export async function takeRole(userId: string, roleId: string): Promise<void> {
  await control("DELETE", `/members/${userId}/roles/${roleId}`);
}

/** A message a member writes in a channel. */
export async function writeMessage(channelId: string, author: { id: string; name: string }, content: string, attachments: object[] = []): Promise<Message> {
  const body = { channel_id: channelId, content, attachments, author: { id: author.id, username: author.name, global_name: author.name } };
  return (await (await control("POST", "/messages", body)).json()) as Message;
}

/** Run the due Discord tasks (the stack has no scheduler); the server afterwards. */
export async function drain(): Promise<DiscordState> {
  flask("drain-discord-outbox");
  return discordState();
}

/** As if the delay before a GM may retry a failed setup were over. */
export function endRetryDelays(): void {
  flask("e2e-end-retry-delays");
}

/** Run the daily access check, then the tasks it queued; the server afterwards. */
export async function reconcile(): Promise<DiscordState> {
  flask("reconcile-game-access");
  return drain();
}

/** As if a game's next session were two hours away (`flask e2e-session-soon`). */
export function sessionSoon(slug: string): void {
  flask(`e2e-session-soon ${slug}`);
}

/** Run a scheduler job now (the stack has no scheduler), then the tasks it queued. */
export async function runJob(
  name: "send_session_reminders" | "remind_todos" | "announce_posts" | "refresh_discord_directory",
): Promise<DiscordState> {
  flask(`e2e-run-job ${name}`);
  return drain();
}

/** Titles of the embeds posted in a channel, oldest first. */
export function titles(state: DiscordState, channelId: string): string[] {
  return state.messages
    .filter((message) => message.channel_id === channelId)
    .flatMap((message) => message.embeds?.map((embed) => embed.title ?? "") ?? []);
}

/** Roles a member holds. */
export function rolesOf(state: DiscordState, userId: string): string[] {
  return state.members.find((member) => member.id === userId)?.roles ?? [];
}

// The E2E stack's interactions key: its public half is DISCORD_PUBLIC_KEY in
// docker-compose.e2e.yml. A test key, signing for the fake Discord only.
const INTERACTIONS_SEED = "a9998f33556fe6bc4fdc229e17940d75aa43611d9eae15bbcb333f7258676a31";
const INTERACTIONS_KEY = createPrivateKey({
  key: Buffer.concat([Buffer.from("302e020100300506032b657004220420", "hex"), Buffer.from(INTERACTIONS_SEED, "hex")]),
  format: "der",
  type: "pkcs8",
});
const APP = process.env.E2E_BASE_URL ?? "http://localhost:8100";

/** Send an interaction to the app as Discord does: signed (or not, to be refused). */
export async function interact(body: object, { signed = true } = {}): Promise<Response> {
  const raw = JSON.stringify(body);
  const timestamp = String(Math.floor(Date.now() / 1000));
  const signature = signed
    ? sign(null, Buffer.from(timestamp + raw), INTERACTIONS_KEY).toString("hex")
    : "00".repeat(64);
  return fetch(`${APP}/discord/interactions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Signature-Ed25519": signature,
      "X-Signature-Timestamp": timestamp,
    },
    body: raw,
  });
}

/** A click on a message's button, or (with `inputs`) the form it opened sent back. */
export function component(
  customId: string,
  user: { id: string; name: string },
  { roles = [], inputs }: { roles?: string[]; inputs?: object[] } = {},
): object {
  return {
    type: inputs ? 5 : 3,
    id: randomUUID(),
    token: `e2e-${randomUUID()}`,
    member: { user: { id: user.id, username: user.name, global_name: user.name }, roles },
    data: { custom_id: customId, components: (inputs ?? []).map((input) => ({ type: 18, component: input })) },
  };
}

/** A command of a message's Apps menu (« Ajouter à la todo »), run by a member on that message. */
export function messageCommand(name: string, user: { id: string; name: string }, message: Message, roles: string[] = []): object {
  return {
    type: 2,
    id: randomUUID(),
    token: `e2e-${randomUUID()}`,
    channel_id: message.channel_id,
    member: { user: { id: user.id, username: user.name, global_name: user.name }, roles },
    data: { name, type: 3, target_id: message.id, resolved: { messages: { [message.id]: message } } },
  };
}

/** A click on a button of the bot's, by its `custom_id`; its token finds its follow-up. */
export function buttonClick(
  customId: string,
  user: { id: string; name: string },
  channelId: string,
): { token: string; type: number } & Record<string, unknown> {
  return { ...slashCommand("", user, {}, channelId), type: 3, data: { component_type: 2, custom_id: customId } };
}

/** A slash command run by a member, in a channel; its token finds its follow-up. */
export function slashCommand(
  name: string,
  user: { id: string; name: string },
  options: Record<string, string> = {},
  channelId?: string,
): { token: string; type: number } & Record<string, unknown> {
  return {
    type: 2,
    id: randomUUID(),
    application_id: "100000000000000030", // DISCORD_CLIENT_ID in docker-compose.e2e.yml
    token: `e2e-${randomUUID()}`,
    channel_id: channelId,
    member: { user: { id: user.id, username: user.name, global_name: user.name } },
    data: { name, options: Object.entries(options).map(([option, value]) => ({ name: option, value })) },
  };
}

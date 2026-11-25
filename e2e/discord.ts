/** The E2E stack's fake Discord (fake_discord/server.py), read and steered by the scenarios. */
import { flask } from "./flask";

const FAKE = `${process.env.E2E_DISCORD_URL ?? "http://localhost:8101"}/__fake__`;

export interface Message {
  id: string;
  channel_id: string;
  content?: string;
  embeds?: { title?: string; description?: string; fields?: { name: string; value: string }[] }[];
  components?: { components: { label: string; url: string }[] }[];
  pinned_at: string | null;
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

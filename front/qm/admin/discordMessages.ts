/**
 * Admin Discord messages: the compose/edit form (content, embeds, link
 * buttons), its API body, and the sent list's preview text.
 */

import type { Schemas } from "@shared/api/client";
import { hexColor, parseHexColor } from "@shared/format";

export type DiscordMessage = Schemas["DiscordMessage"];

/** Discord's limits (`DISCORD_EMBED_LIMIT`, five buttons per action row). */
export const MAX_EMBEDS = 10;
export const MAX_BUTTONS = 5;
/** Discord's blurple, the colour input's default. */
export const DEFAULT_EMBED_COLOR = "#5865f2";

export interface EmbedForm {
  title: string;
  description: string;
  color: string;
  footer: string;
  imageUrl: string;
}

export interface ButtonForm {
  label: string;
  url: string;
}

export interface MessageForm {
  channelId: string;
  content: string;
  embeds: EmbedForm[];
  buttons: ButtonForm[];
}

/** A blank embed block. */
export function blankEmbed(): EmbedForm {
  return { title: "", description: "", color: DEFAULT_EMBED_COLOR, footer: "", imageUrl: "" };
}

/** Whether an embed block holds anything but its colour (an empty one is not sent). */
export function embedHasContent(embed: EmbedForm): boolean {
  return [embed.title, embed.description, embed.footer, embed.imageUrl].some((value) => value.trim() !== "");
}

/**
 * The form's values: from a sent message, or blank (one empty embed block, as the Jinja form).
 *
 * @param message - The edited message, or null.
 * @returns The form.
 */
export function toMessageForm(message: DiscordMessage | null): MessageForm {
  const embeds = (message?.embeds ?? []).map((embed) => ({
    title: embed.title ?? "",
    description: embed.description ?? "",
    color: hexColor(embed.color) ?? DEFAULT_EMBED_COLOR,
    footer: embed.footer ?? "",
    imageUrl: embed.image_url ?? "",
  }));
  return {
    channelId: message?.channel_id ?? "",
    content: message?.content ?? "",
    embeds: embeds.length ? embeds : [blankEmbed()],
    buttons: (message?.buttons ?? []).map((button) => ({ label: button.label, url: button.url })),
  };
}

/**
 * The API body: empty embed blocks and blank button rows are left out.
 *
 * @param form - The form's values.
 * @returns The body of `POST /discord/messages/` and `PUT /discord/messages/<id>/`.
 */
export function messageBody(form: MessageForm): Schemas["DiscordMessageWrite"] {
  return {
    channel_id: form.channelId,
    content: form.content.trim() || null,
    embeds: form.embeds.filter(embedHasContent).map((embed) => ({
      title: embed.title.trim() || null,
      description: embed.description.trim() || null,
      color: parseHexColor(embed.color),
      footer: embed.footer.trim() || null,
      image_url: embed.imageUrl.trim() || null,
    })),
    buttons: form.buttons
      .filter((button) => button.label.trim() || button.url.trim())
      .map((button) => ({ label: button.label.trim(), url: button.url.trim() })),
  };
}

/**
 * A sent message's preview (`DiscordMessage.preview`): its content, else its
 * first embed's title or description.
 *
 * @param message - The message.
 * @returns The text, possibly empty.
 */
export function messagePreview(message: DiscordMessage): string {
  if (message.content) return message.content;
  for (const embed of message.embeds) {
    if (embed.title || embed.description) return embed.title || embed.description || "";
  }
  return "";
}

/** Wordings of the fields the API may refuse. */
export const MESSAGE_ERRORS: Record<string, string> = {
  channel: "Choisissez un salon de publication configuré.",
  channel_id: "Choisissez un salon de publication configuré.",
  content: "Un message doit avoir un contenu ou au moins un embed.",
  embed_title: `Un message a au plus ${MAX_EMBEDS} embeds.`,
  embeds: "Un embed est invalide (longueur, couleur ou adresse de l'image).",
  button_label: "Chaque bouton doit avoir un libellé (80 caractères au plus).",
  button_url: "Chaque bouton doit avoir une adresse http:// ou https://.",
  buttons: "Un bouton est invalide.",
};

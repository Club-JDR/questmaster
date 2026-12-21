<script setup lang="ts">
/**
 * One slash command of the Discord help page: a row that unfolds into its
 * description (the default slot) and its examples. The border and badge give
 * who may use it; the scope badge, where. Its anchor, `#commande-<name>`, is where a command
 * written in a text links to (core/utils/command_links.py).
 */
import { computed } from "vue";

export type CommandAudience = "player" | "gm" | "admin";

const props = withDefaults(
  defineProps<{
    name: string;
    args?: string;
    summary: string;
    /** Who may use it. */
    audience: CommandAudience;
    /** "channel": only in a game's channel; "anywhere": any channel. */
    scope?: "channel" | "anywhere";
    examples: string[];
    /** In the Apps menu of a message rather than typed. */
    inMenu?: boolean;
    /** Its anchor, when a command has a row per form (`commande-<name>` by default). */
    anchor?: string;
  }>(),
  { args: "", scope: "channel", inMenu: false, anchor: undefined },
);

// The start border only (`border-s-*`): the other sides keep the frosted rim.
const AUDIENCES: Record<CommandAudience, { border: string; badge: string; icon: string; label: string }> = {
  player: {
    border: "border-s-success",
    badge: "badge-success",
    icon: "ph-user",
    label: "Joueur·euses",
  },
  gm: {
    border: "border-s-[var(--cj-campaign)]",
    badge: "color-campaign",
    icon: "ph-crown",
    label: "MJ",
  },
  admin: {
    border: "border-s-error",
    badge: "badge-error",
    icon: "ph-shield-star",
    label: "Admins",
  },
};

const audience = computed(() => AUDIENCES[props.audience]);
</script>

<template>
  <!-- `border` opts out of the frosted surfaces' 1px rim, which would hide the coloured bar. -->
  <details
    :id="inMenu ? undefined : (anchor ?? `commande-${name}`)"
    class="collapse collapse-arrow bg-base-100 border border-[var(--frost-rim)] border-s-4 scroll-mt-24"
    :class="audience.border"
    :data-command="name"
  >
    <summary class="collapse-title min-h-0 py-3 pe-12">
      <span class="flex flex-wrap items-center gap-2">
        <code class="font-bold">{{ inMenu ? name : `/${name}` }}</code>
        <code v-if="args" class="text-base-content/70 text-sm">{{ args }}</code>
        <span class="grow"></span>
        <span v-if="scope === 'anywhere'" class="badge badge-outline badge-sm gap-1">
          <i class="ph ph-globe" aria-hidden="true"></i> Partout
        </span>
        <span v-else class="badge badge-outline badge-sm gap-1">
          <i class="ph ph-hash" aria-hidden="true"></i> Salon de partie
        </span>
        <span class="badge badge-sm gap-1" :class="audience.badge">
          <i class="ph" :class="audience.icon" aria-hidden="true"></i> {{ audience.label }}
        </span>
      </span>
      <span class="block text-sm text-base-content/70 mt-1">{{ summary }}</span>
    </summary>
    <div class="collapse-content space-y-3 text-sm">
      <p><slot /></p>
      <div>
        <div class="font-semibold mb-1">
          <i class="ph ph-terminal" aria-hidden="true"></i>
          {{ examples.length > 1 ? "Exemples" : "Exemple" }}
        </div>
        <pre
          class="bg-base-200 rounded-box p-3 overflow-x-auto"
        ><code>{{ examples.join("\n") }}</code></pre>
      </div>
    </div>
  </details>
</template>

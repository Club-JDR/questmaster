<script setup lang="ts">
/** The fields of an infraction (`_fields.html`), for the create and edit forms. */
import { SEVERITIES, SEVERITY_LABELS, type InfractionForm } from "../../admin/infractions";

const form = defineModel<InfractionForm>({ required: true });

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const OPTIONAL = "font-normal text-xs text-base-content/70";
</script>

<template>
  <div class="flex flex-col gap-1">
    <label for="rule_article" :class="LABEL">Article du règlement <span :class="OPTIONAL">(optionnel)</span></label>
    <input id="rule_article" v-model="form.ruleArticle" type="text" class="input input-bordered w-full" autocomplete="off" />
  </div>
  <div class="flex flex-col gap-1">
    <label for="severity" :class="LABEL">Gravité</label>
    <select id="severity" v-model.number="form.severity" class="select select-bordered w-full">
      <option v-for="severity in SEVERITIES" :key="severity" :value="severity">{{ SEVERITY_LABELS[severity] }}</option>
    </select>
  </div>
  <div class="flex flex-col gap-1">
    <label for="reason" :class="LABEL">Raison / détail</label>
    <textarea id="reason" v-model="form.reason" rows="3" class="textarea textarea-bordered w-full" required></textarea>
  </div>
  <div class="flex flex-col gap-1">
    <label for="message_link" :class="LABEL"
      >Lien vers le post de modération <span :class="OPTIONAL">(optionnel)</span></label
    >
    <input
      id="message_link"
      v-model="form.messageLink"
      type="url"
      class="input input-bordered w-full"
      placeholder="https://discord.com/channels/…"
      autocomplete="off"
    />
  </div>
  <div class="flex flex-col gap-1">
    <label for="created_at" :class="LABEL">Date <span :class="OPTIONAL">(pour l'historique)</span></label>
    <input id="created_at" v-model="form.createdAt" type="datetime-local" class="input input-bordered w-full" />
  </div>
</template>

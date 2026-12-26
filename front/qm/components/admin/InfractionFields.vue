<script setup lang="ts">
/**
 * The fields of an infraction, for the create and edit forms. The article breached is one of the
 * rules in force; the one an edited infraction names stays offered, as it read then. Then how, a
 * breach of its sanctions table: for a new infraction, the sanction the table plans for the member.
 */
import { computed, onMounted, ref, watch } from "vue";

import { timeName } from "@shared/sanctions";

import {
  articleName,
  loadRuleChoices,
  loadSanctionPlan,
  SEVERITIES,
  SEVERITY_LABELS,
  type CitedArticle,
  type InfractionForm,
  type RuleChoices,
  type SanctionPlan,
} from "../../admin/infractions";

const props = withDefaults(
  defineProps<{
    /** The article the edited infraction names. */
    cited?: CitedArticle | null;
    /** The text typed before the rules were in QuestMaster. */
    legacy?: string | null;
    /** The member, for a new infraction: the sanction the table plans for them is shown. */
    userId?: string | null;
  }>(),
  { cited: null, legacy: null, userId: null },
);
const form = defineModel<InfractionForm>({ required: true });

const choices = ref<RuleChoices[]>([]);
const failed = ref(false);
onMounted(async () => {
  try {
    choices.value = await loadRuleChoices();
  } catch {
    failed.value = true;
  }
});

/** The edited infraction's article when the rules in force no longer hold it as it read. */
const former = computed(() => {
  const cited = props.cited;
  if (!cited) return null;
  const name = articleName(cited);
  const current = choices.value.some((group) => group.articles.some((a) => a.id === cited.id && a.name === name));
  return current ? null : { id: cited.id, name: `${name} (version ${cited.version})` };
});

/** The chosen article's breaches; an edited infraction's own one stays offered, as it read then. */
const breaches = computed(() => {
  const article = choices.value.flatMap((group) => group.articles).find((a) => a.id === form.value.ruleArticleId);
  const offered = article?.breaches ?? [];
  const own = props.cited?.id === form.value.ruleArticleId ? props.cited?.breach : null;
  if (!own || offered.some((breach) => breach.id === own.id)) return offered;
  return [{ id: own.id, label: `${own.label} (version ${props.cited!.version})` }, ...offered];
});
// Another article: its own breaches (once the rules are loaded, an edited infraction's stays).
watch(breaches, (offered) => {
  if (choices.value.length && !offered.some((breach) => breach.id === form.value.ruleBreachId)) {
    form.value.ruleBreachId = null;
  }
});

const plan = ref<SanctionPlan | null>(null);
watch(
  () => [props.userId, form.value.ruleArticleId, form.value.ruleBreachId] as const,
  async ([userId, articleId, breachId]) => {
    plan.value = null;
    if (!userId || articleId === null || !breachId) return;
    try {
      const loaded = await loadSanctionPlan(userId, articleId, breachId);
      if (form.value.ruleBreachId === breachId) plan.value = loaded;
    } catch {
      // Only a proposal: without it, the admin chooses as before.
    }
  },
  { immediate: true },
);

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const OPTIONAL = "font-normal text-xs text-base-content/70";
</script>

<template>
  <div data-tour="infraction-article" class="flex flex-col gap-1">
    <label for="rule_article_id" :class="LABEL">Article du règlement <span :class="OPTIONAL">(optionnel)</span></label>
    <select
      id="rule_article_id"
      v-model="form.ruleArticleId"
      class="select select-bordered w-full"
      :aria-describedby="legacy || failed ? 'rule_article_hint' : undefined"
    >
      <option :value="null">Aucun</option>
      <option v-if="former" :value="former.id">{{ former.name }}</option>
      <optgroup v-for="group in choices" :key="group.name" :label="group.name">
        <option v-for="article in group.articles" :key="article.id" :value="article.id">{{ article.name }}</option>
      </optgroup>
    </select>
    <p v-if="failed" id="rule_article_hint" class="text-xs text-base-content/70">
      Le règlement n'a pas pu être chargé : rechargez la page pour choisir un article.
    </p>
    <p v-else-if="legacy" id="rule_article_hint" class="text-xs text-base-content/70">
      Saisi à l'époque : « {{ legacy }} ». Choisir un article remplace ce texte.
    </p>
  </div>
  <div v-if="breaches.length" data-tour="infraction-breach" class="flex flex-col gap-1">
    <label for="rule_breach_id" :class="LABEL">Manquement <span :class="OPTIONAL">(optionnel)</span></label>
    <select id="rule_breach_id" v-model="form.ruleBreachId" class="select select-bordered w-full">
      <option :value="null">Aucun en particulier</option>
      <option v-for="breach in breaches" :key="breach.id" :value="breach.id">{{ breach.label }}</option>
    </select>
    <output v-if="plan" class="block text-sm">
      C'est la {{ timeName(plan.occurrence) }} pour ce manquement : le tableau prévoit
      <strong>{{ plan.sanction.name }}</strong>. Avertissements déjà reçus : {{ plan.warnings }}.
    </output>
  </div>
  <div data-tour="infraction-severity" class="flex flex-col gap-1">
    <label for="severity" :class="LABEL">Gravité</label>
    <select id="severity" v-model.number="form.severity" class="select select-bordered w-full">
      <option v-for="severity in SEVERITIES" :key="severity" :value="severity">{{ SEVERITY_LABELS[severity] }}</option>
    </select>
  </div>
  <div data-tour="infraction-reason" class="flex flex-col gap-1">
    <label for="reason" :class="LABEL">Raison / détail</label>
    <textarea id="reason" v-model="form.reason" rows="3" class="textarea textarea-bordered w-full" required></textarea>
  </div>
  <div data-tour="infraction-link" class="flex flex-col gap-1">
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

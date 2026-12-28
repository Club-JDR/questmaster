<script setup lang="ts">
/**
 * A Lighthouse audit of a published page on demand (`pagespeed.ts`): Google's four
 * scores for a phone or a computer, and the link to the full report. Run from the
 * browser; nothing is stored.
 */
import { onBeforeUnmount, ref } from "vue";

import { frontConfig } from "@shared/config";

import {
  AuditError,
  auditError,
  CATEGORIES,
  CATEGORY_LABELS,
  reportUrl,
  runAudit,
  type Scores,
  type Strategy,
} from "../../admin/pagespeed";
import { SEO_BADGES, seoLevel } from "../../admin/site";
import { LABEL } from "@shared/forms";

const props = defineProps<{ url: string }>();

const config = frontConfig();
const strategy = ref<Strategy>("mobile");
const running = ref(false);
const scores = ref<Scores | null>(null);
const audited = ref<Strategy | null>(null);
const failure = ref<string | null>(null);
let controller: AbortController | null = null;

async function audit(): Promise<void> {
  controller?.abort();
  controller = new AbortController();
  running.value = true;
  failure.value = null;
  scores.value = null;
  const asked = strategy.value;
  try {
    scores.value = await runAudit(props.url, asked, config.pagespeedKey, controller.signal);
    audited.value = asked;
  } catch (error) {
    if (controller.signal.aborted) return;
    failure.value = auditError(error instanceof AuditError ? error.status : null);
  } finally {
    running.value = false;
  }
}
onBeforeUnmount(() => controller?.abort());
</script>

<template>
  <section aria-labelledby="pagespeed-heading" class="space-y-2">
    <h3 id="pagespeed-heading" class="font-semibold">Audit Lighthouse de la page en ligne</h3>
    <div class="flex flex-wrap items-end gap-2">
      <div class="flex flex-col gap-1">
        <label for="pagespeed-strategy" :class="LABEL">Appareil</label>
        <select id="pagespeed-strategy" v-model="strategy" class="select select-bordered select-sm" :disabled="running">
          <option value="mobile">Téléphone</option>
          <option value="desktop">Ordinateur</option>
        </select>
      </div>
      <button type="button" class="btn btn-sm gap-1" :disabled="running" @click="audit">
        <span v-if="running" class="loading loading-spinner loading-xs" aria-hidden="true"></span>
        <i v-else class="ph ph-gauge" aria-hidden="true"></i>
        Lancer l'audit
      </button>
      <a :href="reportUrl(url, strategy)" target="_blank" rel="noopener" class="btn btn-ghost btn-sm gap-1">
        <i class="ph ph-arrow-square-out" aria-hidden="true"></i> Voir le rapport complet
        <span class="sr-only">(PageSpeed Insights, nouvel onglet)</span>
      </a>
    </div>
    <div aria-live="polite" class="text-sm">
      <p v-if="running" class="text-base-content/70">Audit en cours par Google : cela peut prendre une minute.</p>
      <p v-else-if="failure" role="alert" class="text-sm text-error-accent">{{ failure }}</p>
      <template v-else-if="scores">
        <p class="sr-only">Audit terminé ({{ audited === "mobile" ? "téléphone" : "ordinateur" }}).</p>
        <ul class="flex flex-wrap gap-2" :aria-label="`Scores Lighthouse (${audited === 'mobile' ? 'téléphone' : 'ordinateur'})`">
          <li v-for="category in CATEGORIES" :key="category">
            <span v-if="scores[category] === null" class="badge badge-ghost">{{ CATEGORY_LABELS[category] }} : —</span>
            <span v-else class="badge gap-1" :class="SEO_BADGES[seoLevel(scores[category]!)].badge">
              <i class="ph" :class="SEO_BADGES[seoLevel(scores[category]!)].icon" aria-hidden="true"></i>
              {{ CATEGORY_LABELS[category] }} : {{ scores[category] }}<span class="sr-only"> sur 100</span>
            </span>
          </li>
        </ul>
      </template>
    </div>
    <p class="text-xs text-base-content/70">L'adresse publique de la page est envoyée à Google PageSpeed Insights.</p>
  </section>
</template>

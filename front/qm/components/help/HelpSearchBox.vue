<script setup lang="ts">
/**
 * The help centre's question box, on every page of the help (`/aide/`, `/aide/<slug>/`), held
 * at the top of the screen while scrolling. The question goes to the address (`/aide/?q=`)
 * once typing stops, which runs the search on the help centre's page.
 */
import { onBeforeUnmount, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";

/** Typing stops this long before the search runs. */
const SEARCH_DELAY_MS = 400;

const route = useRoute();
const router = useRouter();

const typed = ref(
  route.path === "/aide/" && typeof route.query.q === "string"
    ? route.query.q
    : "",
);

function search(value: string): void {
  const q = value.trim();
  const target = { path: "/aide/", query: q ? { q } : {} };
  // On the help centre the address follows the typing; from an article, it goes to the answers.
  void (route.path === "/aide/"
    ? router.replace(target)
    : q
      ? router.push(target)
      : undefined);
}

let timer: ReturnType<typeof setTimeout> | undefined;
watch(typed, (value) => {
  clearTimeout(timer);
  timer = setTimeout(() => search(value), SEARCH_DELAY_MS);
});
onBeforeUnmount(() => clearTimeout(timer));

function submit(): void {
  clearTimeout(timer);
  search(typed.value);
}
</script>

<template>
  <form
    role="search"
    class="card glass-nav bg-base-100 sticky top-16 sm:top-20 z-30"
    @submit.prevent="submit"
  >
    <div class="card-body p-3 sm:p-4 gap-1">
      <div class="flex flex-col sm:flex-row sm:items-center gap-2">
        <label for="help-question" class="font-bold shrink-0"
          >Votre question</label
        >
        <input
          id="help-question"
          v-model="typed"
          type="search"
          class="input input-bordered w-full"
          placeholder="Ex. : un joueur ne vient pas"
          autocomplete="off"
          aria-describedby="help-question-hint"
        />
      </div>
      <p id="help-question-hint" class="text-sm text-base-content/70">
        Quelques mots suffisent, les accents ne comptent pas. Sur Discord, tapez
        <code>/aide</code> suivi de votre question.
      </p>
    </div>
  </form>
</template>

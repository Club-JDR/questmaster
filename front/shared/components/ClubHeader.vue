<script setup lang="ts">
/**
 * Club JDR shared header: the Vue twin of `core/web/templates/club/_header.j2`
 * (same markup and classes; styles in assets/brand/components.css). Always on
 * the fixed "nuit" theme. Slots: `wordmark`, `nav` and `mobile` (<li> menu
 * items), `actions` (controls next to the burger).
 *
 * QuestMaster uses the sticky bar with a centred menu; the public site the
 * transparent `overlay` over its hero with the menu at the `end`.
 */
import { onBeforeUnmount, onMounted, ref } from "vue";

withDefaults(
  defineProps<{
    homeUrl: string;
    dense?: boolean;
    brandId?: string;
    overlay?: boolean;
    navPosition?: "center" | "end";
    logoSrc?: string;
  }>(),
  {
    dense: false,
    brandId: undefined,
    overlay: false,
    navPosition: "center",
    logoSrc: "/static/dist/brand/logo-256.webp",
  },
);

const LABEL = "Navigation principale";
const root = ref<HTMLElement | null>(null);

// Close an open <details> menu when clicking elsewhere (as main.js does on Jinja pages).
function closeMenus(event: MouseEvent): void {
  root.value?.querySelectorAll<HTMLDetailsElement>("details[open]").forEach((details) => {
    if (!details.contains(event.target as Node)) details.removeAttribute("open");
  });
}

// Escape closes the open menu and gives focus back to its summary (WCAG 2.1.2).
function closeOnEscape(event: KeyboardEvent): void {
  if (event.key !== "Escape") return;
  const details = (event.target as Element | null)?.closest?.("details[open]");
  if (!details) return;
  details.removeAttribute("open");
  details.querySelector<HTMLElement>("summary")?.focus();
}

onMounted(() => document.addEventListener("click", closeMenus));
onBeforeUnmount(() => document.removeEventListener("click", closeMenus));
</script>

<template>
  <header
    ref="root"
    data-theme="nuit"
    class="club-header navbar"
    :class="{
      'club-header-overlay': overlay,
      'club-header-solid shadow-lg': !overlay,
      'club-header-dense': dense,
      'club-header-nav-end': navPosition === 'end',
    }"
    @keydown="closeOnEscape"
  >
    <div class="navbar-start">
      <a :id="brandId" class="club-brand" :href="homeUrl" data-tour="nav-brand">
        <img :src="logoSrc" alt="" width="60" height="60" />
        <span><slot name="wordmark" /></span>
      </a>
    </div>
    <nav v-if="navPosition === 'center'" class="navbar-center hidden nav:flex" :aria-label="LABEL">
      <ul class="menu menu-horizontal px-1">
        <slot name="nav" />
      </ul>
    </nav>
    <div class="navbar-end">
      <nav v-if="navPosition === 'end'" class="hidden nav:flex" :aria-label="LABEL">
        <ul class="menu menu-horizontal px-1">
          <slot name="nav" />
        </ul>
      </nav>
      <slot name="actions" />
      <details class="dropdown dropdown-end nav:hidden">
        <summary
          class="btn btn-ghost btn-square club-burger"
          aria-label="Menu de navigation"
          data-tour="nav-burger"
        >
          <svg
            aria-hidden="true"
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2.4"
            stroke-linecap="round"
          >
            <path d="M4 7h16M4 12h16M4 17h16" />
          </svg>
        </summary>
        <nav :aria-label="`${LABEL} (mobile)`">
          <ul class="dropdown-content menu w-60 p-2">
            <slot name="mobile" />
          </ul>
        </nav>
      </details>
    </div>
  </header>
</template>

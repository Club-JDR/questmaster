<script setup lang="ts">
/**
 * "Add to my agenda" for one session: Google Agenda and Outlook.com links, or
 * an `.ics` file (Apple Calendar, desktop Outlook, any other agenda). Replaces
 * the add-to-calendar-button widget the Jinja page loaded from a CDN.
 */
import { computed } from "vue";

import { calendarLinks, type CalendarEntry } from "../../gameDetails";

const props = defineProps<{ entry: CalendarEntry; label: string }>();

const links = computed(() => calendarLinks(props.entry));
</script>

<template>
  <details class="dropdown dropdown-end">
    <summary class="btn btn-xs btn-square" :aria-label="label">
      <i class="ph ph-calendar-plus text-sm" aria-hidden="true"></i>
    </summary>
    <ul class="dropdown-content menu menu-sm bg-base-100 rounded-box shadow-lg border border-base-300 z-20 w-52 p-2">
      <li>
        <a :href="links.google" target="_blank" rel="noopener noreferrer">
          Google Agenda <span class="sr-only">(nouvel onglet)</span>
        </a>
      </li>
      <li>
        <a :href="links.outlook" target="_blank" rel="noopener noreferrer">
          Outlook.com <span class="sr-only">(nouvel onglet)</span>
        </a>
      </li>
      <li>
        <a :href="links.ics" download="session.ics">Fichier .ics (Apple, Outlook…)</a>
      </li>
    </ul>
  </details>
</template>

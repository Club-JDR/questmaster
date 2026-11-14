<script setup lang="ts">
/**
 * The club calendar (`/calendrier/`, public): every session, a month grid on
 * wide screens and a list on narrow ones. Each session links to its game.
 */
import { Calendar } from "fullcalendar";
import dayGridPlugin from "fullcalendar/daygrid";
import listPlugin from "fullcalendar/list";
import frLocale from "fullcalendar/locales/fr";
import classicThemePlugin from "fullcalendar/themes/classic";
import { onBeforeUnmount, onMounted, ref } from "vue";

import "fullcalendar/skeleton.css";
import "fullcalendar/themes/classic/theme.css";
import "fullcalendar/themes/classic/palette.css";
import "../../../assets/css/calendar-theme.css";

import { fetchEntries, isMobile, layoutFor } from "../calendar";

const element = ref<HTMLElement | null>(null);
const failed = ref(false);
let calendar: Calendar | null = null;
let mobile = isMobile(window.innerWidth);

function onResize(): void {
  const now = isMobile(window.innerWidth);
  if (now === mobile || !calendar) return;
  mobile = now;
  const layout = layoutFor(mobile);
  calendar.changeView(layout.initialView);
  calendar.setOption("headerToolbar", layout.headerToolbar);
}

onMounted(() => {
  if (!element.value) return;
  calendar = new Calendar(element.value, {
    plugins: [dayGridPlugin, listPlugin, classicThemePlugin],
    ...layoutFor(mobile),
    buttons: {
      today: { text: "Aujourd'hui" },
      dayGridMonth: { text: "Mois" },
      listMonth: { text: "Liste" },
    },
    locale: frLocale,
    timeZone: "local",
    contentHeight: "auto",
    events: (range, success, failure) => {
      fetchEntries(range).then(
        (entries) => {
          failed.value = false;
          success(entries);
        },
        (error: Error) => {
          failed.value = true;
          failure(error);
        },
      );
    },
  });
  calendar.render();
  window.addEventListener("resize", onResize);
});

onBeforeUnmount(() => {
  window.removeEventListener("resize", onResize);
  calendar?.destroy();
  calendar = null;
});
</script>

<template>
  <h1 class="text-center font-black text-2xl my-4">
    <i class="ph ph-calendar" aria-hidden="true"></i> Le Calendrier du Club
  </h1>
  <div v-if="failed" role="alert" class="alert alert-error mb-4">
    <i class="ph ph-x-circle text-lg" aria-hidden="true"></i>
    <span>Impossible de charger les sessions. Réessayez dans un instant.</span>
  </div>
  <div class="p-4">
    <div ref="element" class="w-full"></div>
  </div>
</template>

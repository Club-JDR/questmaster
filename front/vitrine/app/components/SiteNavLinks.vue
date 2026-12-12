<script setup lang="ts">
/**
 * Menu items, shared by the desktop menu and the hamburger menu (`mobile`
 * adds the Discord link, a button on wide screens).
 */
import type { Site } from "~/composables/usePublicApi";

const props = defineProps<{ layout: Site["PublicLayout"]; mobile?: boolean }>();
const route = useRoute();

const onNews = computed(() => route.path.startsWith("/actualites/"));
</script>

<template>
  <li><SiteLink to="/#club">Le club</SiteLink></li>
  <li><SiteLink to="/actualites/" :current="onNews">Actualités</SiteLink></li>
  <template v-for="item in props.layout.menu" :key="item.path">
    <!-- Sub-menu (disclosure): the sub-pages only; the parent page is reached
         through the sub-pages' breadcrumb. Wide enough for long labels as a
         drop-down; nested in the hamburger panel, it wraps within it. -->
    <li v-if="item.children.length">
      <details>
        <summary :class="{ 'club-current': route.path.startsWith(item.path) }">
          {{ item.label }}
        </summary>
        <ul :class="mobile ? 'whitespace-normal' : 'w-max min-w-60 max-w-80 p-2'">
          <li v-for="child in item.children" :key="child.path">
            <SiteLink :to="child.path" :current="route.path === child.path">
              {{ child.label }}
            </SiteLink>
          </li>
        </ul>
      </details>
    </li>
    <li v-else>
      <SiteLink :to="item.path" :current="route.path === item.path">{{ item.label }}</SiteLink>
    </li>
  </template>
  <li v-if="props.layout.questmaster_url">
    <a :href="`${props.layout.questmaster_url}/`">
      QuestMaster
      <svg
        class="ico"
        aria-hidden="true"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        stroke-width="2.4"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <path d="M7 17L17 7" />
        <path d="M8 7h9v9" />
      </svg>
      <span class="sr-only">(application du club, autre site)</span>
    </a>
  </li>
  <li v-if="mobile && props.layout.discord_url" class="menu-discord">
    <a :href="props.layout.discord_url">Rejoindre le Discord</a>
  </li>
</template>

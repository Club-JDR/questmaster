<script setup lang="ts">
/** The admin dashboard (`/admin/`): the sections the user may open, by group. */
import { computed } from "vue";

import type { Schemas } from "@shared/api/client";
import { useSession } from "@shared/composables/useSession";

import { visibleGroups } from "../../admin/sections";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import AdminSectionLink from "../../components/admin/AdminSectionLink.vue";

const { session } = useSession();
const groups = computed(() => visibleGroups(session.user as Schemas["User"] | null));
</script>

<template>
  <AdminPageHeader title="QuestMaster Admin" icon="ph-gauge" />
  <p class="text-base-content/70 mb-4">
    Panneau d'administration. Choisissez une section ci-dessous ou dans le menu latéral.
  </p>
  <!-- auto-rows-fr: every card as tall as the tallest one, whatever its row. -->
  <div class="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 auto-rows-fr gap-4">
    <section
      v-for="(group, index) in groups"
      :key="group.label"
      class="card bg-base-100 shadow-md h-full"
      :aria-labelledby="`admin-group-${index}`"
    >
      <div class="card-body p-4 gap-2">
        <h2 :id="`admin-group-${index}`" class="card-title text-lg">
          <i class="ph text-primary" :class="group.icon" aria-hidden="true"></i> {{ group.label }}
        </h2>
        <ul class="menu w-full p-0">
          <li v-for="section in group.sections" :key="section.href">
            <AdminSectionLink :href="section.href">
              <i class="ph text-xl" :class="section.icon" aria-hidden="true"></i> {{ section.label }}
            </AdminSectionLink>
          </li>
        </ul>
      </div>
    </section>
  </div>
</template>

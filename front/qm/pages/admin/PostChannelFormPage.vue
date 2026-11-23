<script setup lang="ts">
/** Add a channel admin messages may be sent to (`/admin/discord/channels/new`, `discord.send`). */
import { ref } from "vue";
import { useRouter } from "vue-router";

import { ApiError, apiSend } from "@shared/api/client";
import { useAction } from "@shared/composables/useAction";

import { adminError } from "../../admin/lists";
import AdminFormFooter from "../../components/admin/AdminFormFooter.vue";
import AdminPageHeader from "../../components/admin/AdminPageHeader.vue";
import { flashOnNextPage } from "../../flash";
import { useUnsavedGuard } from "../../unsaved";

const LABEL = "text-sm font-semibold text-base-content/70 mb-0.5 block";
const LIST = "/admin/discord/";

const router = useRouter();
const form = ref({ label: "", channelId: "" });
const { saved: markSaved } = useUnsavedGuard(() => form.value);
const { busy, run } = useAction();
const error = ref<string | null>(null);

async function submit(): Promise<void> {
  await run(
    async () => {
      error.value = null;
      await apiSend(
        "post",
        "/discord/channels/",
        {},
        { label: form.value.label.trim() || null, channel_id: form.value.channelId.trim() },
      );
      markSaved();
      flashOnNextPage({ category: "success", message: "Salon ajouté." });
      await router.push(LIST);
    },
    (failure) => {
      // The service refuses a channel listed twice on `channel_id`, the body's schema a malformed id.
      const listed = failure instanceof ApiError && failure.details.field === "channel_id";
      error.value = listed
        ? "Ce salon est déjà dans la liste."
        : adminError(failure, { channel_id: "L'ID du salon doit être un identifiant Discord (chiffres)." }, "L'ajout du salon a échoué.");
    },
  );
}
</script>

<template>
  <AdminPageHeader title="Nouveau salon de publication" icon="ph-hash" />
  <div class="card bg-base-100 shadow-md max-w-xl">
    <form class="card-body space-y-3" @submit.prevent="submit">
      <div class="flex flex-col gap-1">
        <label for="label" :class="LABEL">Nom</label>
        <input
          id="label"
          v-model="form.label"
          type="text"
          class="input input-bordered w-full"
          placeholder="Annonces"
          maxlength="128"
          autocomplete="off"
        />
      </div>
      <div class="flex flex-col gap-1">
        <label for="channel_id" :class="LABEL">ID du salon Discord</label>
        <input
          id="channel_id"
          v-model="form.channelId"
          type="text"
          inputmode="numeric"
          pattern="[0-9]+"
          class="input input-bordered w-full font-mono"
          placeholder="123456789012345678"
          autocomplete="off"
          required
        />
      </div>
      <AdminFormFooter :error="error" :busy="busy" :cancel="LIST" />
    </form>
  </div>
</template>

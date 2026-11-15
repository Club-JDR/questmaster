/**
 * An admin create/edit page (the Jinja `new` and `<id>/edit` routes): the
 * route's `:id` picks edit, its absence create. Saving goes back to the list
 * with a message for it; a refused save stays on the form with the French
 * wording of the refusal.
 */

import { computed, ref, watch, type ComputedRef, type Ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useResource, type Resource } from "@shared/composables/useResource";

import { flashOnNextPage } from "../flash";
import { adminError } from "./lists";

export interface AdminFormOptions<T, F> {
  /** Loads the edited row. */
  load: (id: number) => Promise<T>;
  /** The form's values: from the row, or the blank form (`null`). */
  toForm: (row: T | null) => F;
  /** Creates (`id` null) or updates the row from the form. */
  save: (id: number | null, form: F) => Promise<unknown>;
  /** The list to go back to. */
  list: string;
  messages: { created: string; updated: string };
  /** Wordings of the fields the API may refuse (`adminError`). */
  errors: Record<string, string>;
}

export interface AdminForm<T, F> {
  /** The edited row's id, null when creating. */
  id: ComputedRef<number | null>;
  /** The row being edited (null when creating, ready at once). */
  row: Resource<T | null>;
  form: Ref<F>;
  busy: Ref<boolean>;
  error: Ref<string | null>;
  submit: () => Promise<void>;
}

/**
 * Drive an admin create/edit form.
 *
 * @param options - How to load, convert and save the row.
 * @returns The form's state and its submit action.
 */
export function useAdminForm<T, F>(options: AdminFormOptions<T, F>): AdminForm<T, F> {
  const route = useRoute();
  const router = useRouter();
  const id = computed(() => (route.params.id ? Number(route.params.id) : null));

  const form = ref(options.toForm(null)) as Ref<F>;
  const row = useResource(async () => (id.value === null ? null : options.load(id.value)));
  watch(row.data, (loaded) => {
    if (loaded) form.value = options.toForm(loaded);
  });

  const busy = ref(false);
  const error = ref<string | null>(null);

  async function submit(): Promise<void> {
    if (busy.value) return;
    busy.value = true;
    error.value = null;
    try {
      await options.save(id.value, form.value);
      const message = id.value === null ? options.messages.created : options.messages.updated;
      flashOnNextPage({ category: "success", message });
      await router.push(options.list);
    } catch (failure) {
      error.value = adminError(failure, options.errors, "Les informations saisies sont invalides.");
    } finally {
      busy.value = false;
    }
  }

  return { id, row, form, busy, error, submit };
}

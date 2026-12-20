/**
 * An admin create/edit page (the `new` and `<id>/edit` routes): the
 * route's `:id` picks edit, its absence create. Saving goes back to the list
 * with a message for it; a refused save stays on the form with the French
 * wording of the refusal. Ids are numbers unless `parseId` says otherwise (a
 * Discord id is a string: it does not fit a Number).
 */

import { computed, ref, watch, type ComputedRef, type Ref } from "vue";
import { useRoute, useRouter } from "vue-router";

import { useAction } from "@shared/composables/useAction";
import { useResource, type Resource } from "@shared/composables/useResource";

import { flashOnNextPage } from "../flash";
import { useUnsavedGuard } from "../unsaved";
import { adminError } from "./lists";

export interface AdminFormOptions<T, F, I extends number | string = number> {
  /** Loads the edited row. */
  load: (id: I) => Promise<T>;
  /** The form's values: from the row, or the blank form (`null`). */
  toForm: (row: T | null) => F;
  /** When creating, values to start from in place of the blank ones. */
  proposed?: () => Promise<Partial<F>>;
  /** Creates (`id` null) or updates the row from the form. */
  save: (id: I | null, form: F) => Promise<unknown>;
  /** The list to go back to. */
  list: string;
  messages: { created: string; updated: string };
  /** Wordings of the fields the API may refuse (`adminError`). */
  errors: Record<string, string>;
  /** The route's `:id` as the row's id (default: a number). */
  parseId?: (raw: string) => I;
  /** Words a refusal `errors` cannot (a code with details); null leaves it to them. */
  worded?: (failure: unknown) => string | null;
  /** The message for any other refusal (default: the data is invalid). */
  failed?: string;
}

export interface AdminForm<T, F, I extends number | string = number> {
  /** The edited row's id, null when creating. */
  id: ComputedRef<I | null>;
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
export function useAdminForm<T, F, I extends number | string = number>(
  options: AdminFormOptions<T, F, I>,
): AdminForm<T, F, I> {
  const route = useRoute();
  const router = useRouter();
  const parseId = options.parseId ?? ((raw: string) => Number(raw) as I);
  const id = computed(() => (typeof route.params.id === "string" ? parseId(route.params.id) : null));

  const form = ref(options.toForm(null)) as Ref<F>;
  const { saved } = useUnsavedGuard(() => form.value);
  const row = useResource(async () => {
    if (id.value !== null) return options.load(id.value);
    if (options.proposed) {
      form.value = { ...options.toForm(null), ...(await options.proposed()) };
      saved();
    }
    return null;
  });
  watch(row.data, (loaded) => {
    if (!loaded) return;
    form.value = options.toForm(loaded);
    saved();
  });

  const { busy, run } = useAction();
  const error = ref<string | null>(null);

  async function submit(): Promise<void> {
    await run(
      async () => {
        error.value = null;
        await options.save(id.value, form.value);
        saved();
        const message = id.value === null ? options.messages.created : options.messages.updated;
        flashOnNextPage({ category: "success", message });
        await router.push(options.list);
      },
      (failure) => {
        error.value =
          options.worded?.(failure) ??
          adminError(failure, options.errors, options.failed ?? "Les informations saisies sont invalides.");
      },
    );
  }

  return { id, row, form, busy, error, submit };
}

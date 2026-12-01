<script setup lang="ts">
/**
 * A Markdown field with a formatting toolbar and a preview (EasyMDE): only the Markdown source is
 * edited and saved. The label is the parent's (`labelId`), tied to the editor's
 * own input. A required field's emptiness is the parent's to check on submit
 * (`invalid`): the browser cannot validate the hidden `<textarea>`.
 */
import EasyMDE from "easymde";
import "easymde/dist/easymde.min.css";
import { onBeforeUnmount, onMounted, ref, useId, watch } from "vue";

const props = withDefaults(
  defineProps<{
    labelId: string;
    placeholder?: string;
    minHeight?: string;
    required?: boolean;
    /** Show the "required" error (set by the parent when submitting empty). */
    invalid?: boolean;
    /** Offer an image button, for a GIF's link (kudos, letters: Giphy and Tenor only, server-side). */
    gifs?: boolean;
  }>(),
  { placeholder: "", minHeight: "150px", required: false, invalid: false, gifs: false },
);
const model = defineModel<string>({ required: true });

const textarea = ref<HTMLTextAreaElement | null>(null);
const errorId = useId();
let editor: EasyMDE | null = null;

// The saved Markdown is rendered with the `prose` classes: the preview matches it.
function togglePreviewWithProse(instance: EasyMDE): void {
  EasyMDE.togglePreview(instance);
  const preview = instance.codemirror.getWrapperElement().querySelector(".editor-preview-full");
  preview?.classList.add("prose", "prose-sm", "max-w-none", "p-4");
}

const GIF_BUTTON = {
  name: "image",
  action: EasyMDE.drawImage,
  className: "ph ph-gif",
  title: "GIF (lien d'une image Giphy ou Tenor)",
};

/** The toolbar with the GIF button after the link's. */
function withGif(toolbar: NonNullable<EasyMDE.Options["toolbar"]>): EasyMDE.Options["toolbar"] {
  if (toolbar === false || toolbar === true) return toolbar;
  const link = toolbar.findIndex((item) => typeof item === "object" && item.name === "link");
  return [...toolbar.slice(0, link + 1), GIF_BUTTON, ...toolbar.slice(link + 1)];
}

// Phosphor icons (the app's set) instead of EasyMDE's Font Awesome. Preview and
// help stay clickable in preview mode (`noDisable`), to get out of it.
const TOOLBAR: EasyMDE.Options["toolbar"] = [
  { name: "bold", action: EasyMDE.toggleBold, className: "ph ph-text-b", title: "Gras" },
  { name: "italic", action: EasyMDE.toggleItalic, className: "ph ph-text-italic", title: "Italique" },
  { name: "heading", action: EasyMDE.toggleHeadingSmaller, className: "ph ph-text-h", title: "Titre" },
  "|",
  { name: "quote", action: EasyMDE.toggleBlockquote, className: "ph ph-quotes", title: "Citation" },
  {
    name: "unordered-list",
    action: EasyMDE.toggleUnorderedList,
    className: "ph ph-list-bullets",
    title: "Liste à puces",
  },
  {
    name: "ordered-list",
    action: EasyMDE.toggleOrderedList,
    className: "ph ph-list-numbers",
    title: "Liste numérotée",
  },
  "|",
  { name: "link", action: EasyMDE.drawLink, className: "ph ph-link", title: "Lien" },
  "|",
  {
    name: "preview",
    action: togglePreviewWithProse,
    className: "ph ph-eye",
    title: "Aperçu",
    noDisable: true,
  },
  {
    name: "guide",
    action: "https://www.markdownguide.org/basic-syntax/",
    className: "ph ph-question",
    title: "Aide Markdown",
    noDisable: true,
  },
];

function describeInput(): void {
  const input = editor?.codemirror.getInputField();
  if (!input) return;
  input.setAttribute("aria-labelledby", props.labelId);
  input.setAttribute("aria-multiline", "true");
  if (props.required) input.setAttribute("aria-required", "true");
  if (props.invalid) {
    input.setAttribute("aria-invalid", "true");
    input.setAttribute("aria-describedby", errorId);
  } else {
    input.removeAttribute("aria-invalid");
    input.removeAttribute("aria-describedby");
  }
  // CodeMirror's style rule beats a utility class: mark the error inline.
  const wrapper = editor?.codemirror.getWrapperElement();
  wrapper?.style.setProperty("border-color", props.invalid ? "var(--color-error)" : "");
  wrapper?.style.setProperty("border-width", props.invalid ? "2px" : "");
}

onMounted(() => {
  if (!textarea.value) return;
  editor = new EasyMDE({
    element: textarea.value,
    initialValue: model.value,
    spellChecker: false,
    status: false,
    autoDownloadFontAwesome: false,
    toolbar: props.gifs ? withGif(TOOLBAR) : TOOLBAR,
    minHeight: props.minHeight,
    placeholder: props.placeholder,
  });
  editor.codemirror.on("change", () => {
    const value = editor?.value() ?? "";
    if (value !== model.value) model.value = value;
  });
  describeInput();
});

watch(model, (value) => {
  if (editor && editor.value() !== value) editor.value(value);
});
watch(() => props.invalid, describeInput);

onBeforeUnmount(() => {
  editor?.toTextArea();
  editor?.cleanup();
  editor = null;
});

/** Focus the editor and bring it into view (a failed submit). */
function focus(): void {
  editor?.codemirror.getWrapperElement().scrollIntoView({ behavior: "smooth", block: "center" });
  editor?.codemirror.focus();
}

defineExpose({ focus });
</script>

<template>
  <div>
    <textarea ref="textarea" class="textarea textarea-bordered w-full" :aria-labelledby="labelId"></textarea>
    <p v-if="invalid" :id="errorId" class="text-xs text-error-accent flex items-center gap-1 mt-1" role="alert">
      <i class="ph ph-warning" aria-hidden="true"></i> Ce champ est requis.
    </p>
  </div>
</template>

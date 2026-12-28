/**
 * A form field's label and its hint (charte, « Formulaires »): one pair in every form. The
 * label is 14 px bold in the theme's text colour; the hint 14 px at /70, 4 px under its field and
 * tied to it by `aria-describedby`; « (facultatif) » rather than a star on the required ones.
 */

/** A field's label (`<label :for>` or the `<span>` a typeahead's hidden label stands for). */
export const LABEL = "block text-sm font-bold text-base-content mb-1";

/** A field's hint, under it: give it an `id` and name it in the field's `aria-describedby`. */
export const HINT = "text-sm text-base-content/70 mt-1";

/** A note inside a label, after its name (« (facultatif) », what the field holds): the hint's tone. */
export const LABEL_NOTE = "font-normal text-base-content/70";

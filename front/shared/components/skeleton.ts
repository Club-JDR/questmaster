/**
 * The shapes `PageSkeleton.vue` draws. A page none of them fits draws its own in
 * `LoadStatus`'s `skeleton` slot, from `SkeletonTable`, `SkeletonForm`,
 * `SkeletonField` and plain `.skeleton` blocks.
 */
export type SkeletonKind =
  | "grid"
  | "table"
  | "boards"
  | "form"
  | "card"
  | "stats"
  | "game"
  | "lines";

/**
 * A form field loading (`SkeletonField.vue`): a labelled input or select, a textarea,
 * a Markdown editor, a media picker, a toggle.
 */
export type SkeletonFieldShape = "input" | "textarea" | "editor" | "picker" | "toggle";

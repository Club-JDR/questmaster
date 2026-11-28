/**
 * An address may point inside a closed `<details>` block: the old sub-pages of
 * a game folded into one page (`/jeux/appel-de-cthulhu-v7/#professions`, kept by
 * the redirections), or a table of contents entry under a folded section. The
 * browser cannot show what is folded: open the blocks on the way first.
 */

/**
 * The element a URL fragment points to, its enclosing `<details>` opened.
 *
 * @param hash - The fragment, with or without `#` (percent-encoded or not).
 * @param root - Where to look (the document).
 * @returns The element, or null when the fragment names nothing.
 */
export function revealAnchor(hash: string, root: Document = document): HTMLElement | null {
  const raw = hash.replace(/^#/, "");
  if (!raw) return null;
  let id = raw;
  try {
    id = decodeURIComponent(raw);
  } catch {
    // A stray "%": the fragment is the id as typed.
  }
  const target = root.getElementById(id);
  if (!target) return null;
  for (let node: Element | null = target; node; node = node.parentElement) {
    if (node instanceof HTMLDetailsElement && !node.open) node.open = true;
  }
  return target;
}

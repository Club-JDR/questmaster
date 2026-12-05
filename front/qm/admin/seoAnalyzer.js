// Live SEO analysis for the public site's content editor (pages, news).
//
// Runs entirely in the browser: no network call, no API key. Rules are a
// Yoast-like checklist adapted to French. Pure functions
// are exported so they can be reused or tested (types: seoAnalyzer.d.ts); the
// editor is pages/admin/SiteContentFormPage.vue.

const STOP_WORDS = new Set([
  "a", "au", "aux", "avec", "ce", "ces", "dans", "de", "des", "du", "en", "et", "la", "le",
  "les", "l", "d", "ou", "par", "pour", "sur", "un", "une", "votre", "vos", "nos", "notre",
]);

export const SEO_TITLE_MAX = 60;
export const SEO_TITLE_MIN = 30;
export const META_MIN = 120;
export const META_MAX = 160;

// Lowercase, strip accents and punctuation, so "Jeu de rôle" matches "jeu-de-role".
export function normalize(text) {
  return (text || "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function containsPhrase(text, phrase) {
  const haystack = ` ${normalize(text)} `;
  const needle = normalize(phrase);
  return needle !== "" && haystack.includes(` ${needle} `);
}

function countOccurrences(text, phrase) {
  const haystack = ` ${normalize(text)} `;
  const needle = ` ${normalize(phrase)} `;
  if (needle.trim() === "") return 0;
  let count = 0;
  let index = haystack.indexOf(needle);
  while (index !== -1) {
    count += 1;
    index = haystack.indexOf(needle, index + needle.length - 1);
  }
  return count;
}

export function words(text) {
  const clean = normalize(text);
  return clean ? clean.split(" ") : [];
}

// Rough French syllable count: vowel groups, minus a final mute "e"/"es"/"ent".
export function syllables(word) {
  const w = word.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  const groups = w.match(/[aeiouy]+/g);
  let count = groups ? groups.length : 1;
  if (count > 1 && /[^aeiouy](e|es|ent)$/.test(w)) count -= 1;
  return Math.max(1, count);
}

const ENTITIES = { "&nbsp;": " ", "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'" };

// Value of an attribute in a raw HTML tag, or null when absent.
function attribute(tag, name) {
  const match = tag.match(new RegExp(String.raw`\b${name}\s*=\s*("([^"]*)"|'([^']*)')`, "i"));
  return match ? (match[2] ?? match[3] ?? "") : null;
}

const stripTags = (html) => html.replace(/<[^>]+>/g, "");

// Turn the raw HTML found in content (e.g. imported from WordPress) into the
// Markdown equivalents the analysis understands, so <h2>, <a>, <img> and
// <p>/<div> count like ##, [](), ![]() and blank-line paragraphs.
export function htmlToMarkdown(source) {
  return source
    .replace(/<(script|style)\b[\s\S]*?<\/\1>/gi, " ")
    .replace(/<h([1-6])\b[^>]*>([\s\S]*?)<\/h\1>/gi, (_, level, text) => {
      const heading = stripTags(text).replace(/\s+/g, " ").trim();
      return `\n\n${"#".repeat(Number(level))} ${heading}\n\n`;
    })
    .replace(/<img\b[^>]*>/gi, (tag) => `![${attribute(tag, "alt") ?? ""}](${attribute(tag, "src") || "image"})`)
    .replace(/<a\b[^>]*>([\s\S]*?)<\/a>/gi, (tag, text) => `[${stripTags(text)}](${attribute(tag, "href") || "#"})`)
    .replace(/<\/(p|div|li|blockquote|figure|table)>|<br\s*\/?>/gi, "\n\n")
    .replace(/<[^>]+>/g, "")
    .replace(/&(nbsp|amp|lt|gt|quot|#39);/g, (entity) => ENTITIES[entity]);
}

// Split Markdown (possibly mixed with HTML) into what the analysis needs:
// headings, paragraphs, links, images and plain text (code blocks ignored).
export function parseMarkdown(markdown) {
  const withoutCode = (markdown || "").replace(/```[\s\S]*?```/g, "").replaceAll("\r\n", "\n");
  const source = htmlToMarkdown(withoutCode);
  const headings = [];
  const paragraphs = [];
  const links = [];
  const images = [];

  for (const match of source.matchAll(/!\[([^\]]*)\]\(([^)\s]+)[^)]*\)/g)) {
    images.push({ alt: match[1].trim(), src: match[2] });
  }
  const withoutImages = source.replace(/!\[[^\]]*\]\([^)]*\)/g, " ");
  for (const match of withoutImages.matchAll(/\[([^\]]*)\]\(([^)\s]+)[^)]*\)/g)) {
    links.push({ text: match[1], href: match[2] });
  }
  const plain = (text) =>
    text
      .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
      .replace(/[*_`>#~]/g, " ")
      .replace(/^\s*([-+]|\d+\.)\s+/gm, "")
      .trim();

  for (const block of withoutImages.split(/\n\s*\n/)) {
    const lines = block.trim().split("\n");
    const rest = [];
    for (const line of lines) {
      const heading = line.match(/^(#{1,6})\s+(.*)$/);
      if (heading) headings.push({ level: heading[1].length, text: plain(heading[2]) });
      else rest.push(line);
    }
    const text = plain(rest.join(" "));
    if (text) paragraphs.push(text);
  }
  return { headings, paragraphs, links, images, text: paragraphs.join(" ") };
}

export function sentences(text) {
  return (text || "")
    .split(/(?<=[.!?…])\s+/)
    .map((s) => s.trim())
    .filter((s) => words(s).length > 0);
}

// Kandel & Moles (1958), the French adaptation of Flesch reading ease.
export function kandelMoles(text) {
  const w = words(text);
  const s = sentences(text);
  if (w.length === 0 || s.length === 0) return null;
  const syl = w.reduce((total, word) => total + syllables(word), 0);
  return 207 - 1.015 * (w.length / s.length) - 73.6 * (syl / w.length);
}

const GOOD = "good";
const OK = "ok";
const BAD = "bad";

function check(status, message) {
  return { status, message };
}

// Where the keyphrase is: title, description, slug, first paragraph, subheadings.
function keyphrasePlacement(ctx) {
  const { doc, keyphrase, title, description, slug } = ctx;
  const results = [];
  if (normalize(title).startsWith(normalize(keyphrase))) {
    results.push(check(GOOD, "L'expression clé ouvre le titre SEO."));
  } else if (containsPhrase(title, keyphrase)) {
    results.push(check(OK, "L'expression clé est dans le titre SEO ; placez-la plutôt au début."));
  } else {
    results.push(check(BAD, "Ajoutez l'expression clé au titre SEO."));
  }
  results.push(
    containsPhrase(description, keyphrase)
      ? check(GOOD, "L'expression clé figure dans la méta-description.")
      : check(BAD, "Ajoutez l'expression clé à la méta-description."),
    containsPhrase(slug.replaceAll("-", " "), keyphrase)
      ? check(GOOD, "L'expression clé figure dans le slug.")
      : check(OK, "Le slug ne contient pas l'expression clé."),
    containsPhrase(doc.paragraphs[0] || "", keyphrase)
      ? check(GOOD, "L'expression clé apparaît dès le premier paragraphe.")
      : check(BAD, "Utilisez l'expression clé dans le premier paragraphe."),
  );
  const inSubheading = doc.headings.some((h) => h.level >= 2 && containsPhrase(h.text, keyphrase));
  results.push(
    inSubheading
      ? check(GOOD, "L'expression clé figure dans un sous-titre.")
      : check(OK, "Reprenez l'expression clé (ou un synonyme) dans un sous-titre."),
  );
  return results;
}

function keyphraseDensity({ doc, keyphrase, wordCount }) {
  if (wordCount === 0) return [];
  const density = (countOccurrences(doc.text, keyphrase) * words(keyphrase).length * 100) / wordCount;
  const rounded = density.toFixed(1).replace(".", ",");
  if (density < 0.5) return [check(BAD, `Densité de l'expression clé faible (${rounded} %) : visez 0,5 à 3 %.`)];
  if (density > 3) return [check(BAD, `Expression clé trop répétée (${rounded} %) : visez 0,5 à 3 %.`)];
  return [check(GOOD, `Densité de l'expression clé correcte (${rounded} %).`)];
}

function keyphraseChecks(ctx) {
  if (!ctx.keyphrase) {
    return [check(BAD, "Définissez une expression clé principale pour analyser le contenu.")];
  }
  return [...keyphrasePlacement(ctx), ...keyphraseDensity(ctx)];
}

function titleLengthCheck(title) {
  const length = title.length;
  if (length < SEO_TITLE_MIN) {
    return check(OK, `Titre SEO court (${length} caractères) : visez ${SEO_TITLE_MIN} à ${SEO_TITLE_MAX}.`);
  }
  if (length > SEO_TITLE_MAX) {
    return check(BAD, `Titre SEO trop long (${length} caractères) : il sera coupé au-delà de ${SEO_TITLE_MAX}.`);
  }
  return check(GOOD, `Longueur du titre SEO correcte (${length} caractères).`);
}

function descriptionLengthCheck(description) {
  const length = description.length;
  if (!description) return check(BAD, "Rédigez une méta-description : sinon, les moteurs en choisissent une.");
  if (length < META_MIN) {
    return check(OK, `Méta-description courte (${length} caractères) : visez ${META_MIN} à ${META_MAX}.`);
  }
  if (length > META_MAX) return check(BAD, `Méta-description trop longue (${length} caractères) : elle sera coupée.`);
  return check(GOOD, `Longueur de la méta-description correcte (${length} caractères).`);
}

function textLengthCheck(kind, wordCount) {
  const minWords = kind === "post" ? 250 : 300;
  if (wordCount >= minWords) return check(GOOD, `Texte suffisamment long (${wordCount} mots).`);
  const level = wordCount >= minWords / 2 ? OK : BAD;
  return check(level, `Texte court (${wordCount} mots) : visez au moins ${minWords} mots.`);
}

function structureChecks({ doc, wordCount }) {
  const results = [];
  if (doc.headings.some((h) => h.level === 1)) {
    results.push(check(BAD, "N'utilisez pas de titre de niveau 1 (#) dans le texte : le titre de la page l'est déjà."));
  }
  const levels = [1, ...doc.headings.map((h) => h.level)];
  if (levels.some((level, i) => i > 0 && level > levels[i - 1] + 1)) {
    results.push(check(OK, "Un niveau de titre est sauté (ex. ## puis ####)."));
  }
  if (wordCount <= 300) return results;
  const subheadings = doc.headings.filter((h) => h.level >= 2).length;
  results.push(
    subheadings < Math.floor(wordCount / 300)
      ? check(OK, "Ajoutez des sous-titres (environ un tous les 300 mots).")
      : check(GOOD, "Le texte est découpé en sous-titres."),
  );
  return results;
}

function linkAndImageChecks({ doc, siteUrl, hasShareImage }) {
  const site = (siteUrl || "").replace(/\/$/, "");
  const internal = doc.links.filter((l) => l.href.startsWith("/") || (site && l.href.startsWith(site)));
  const external = doc.links.length - internal.length;
  const missingAlt = doc.images.filter((i) => !i.alt).length;
  return [
    internal.length
      ? check(GOOD, `${internal.length} lien(s) interne(s) vers le site.`)
      : check(OK, "Ajoutez au moins un lien vers une autre page du site."),
    ...(external ? [check(GOOD, `${external} lien(s) externe(s).`)] : []),
    ...(missingAlt ? [check(BAD, `${missingAlt} image(s) sans texte alternatif.`)] : []),
    hasShareImage
      ? check(GOOD, "Une image de partage est définie.")
      : check(OK, "Choisissez une image de partage pour les réseaux sociaux."),
  ];
}

function slugChecks(slug) {
  const slugWords = slug.split("-").filter(Boolean);
  const results = [];
  if (slugWords.length > 5) results.push(check(OK, `Slug long (${slugWords.length} mots) : 5 mots au plus.`));
  if (slugWords.some((w) => STOP_WORDS.has(w))) results.push(check(OK, "Retirez les mots vides du slug (de, la, les…)."));
  return results;
}

function readingEaseCheck(text) {
  const score = kandelMoles(text);
  if (score === null) return [];
  const value = Math.round(score);
  if (value >= 60) return [check(GOOD, `Lecture facile (Kandel-Moles : ${value}).`)];
  if (value >= 40) {
    return [check(OK, `Lecture assez difficile (Kandel-Moles : ${value}) : raccourcissez les phrases.`)];
  }
  return [check(BAD, `Lecture difficile (Kandel-Moles : ${value}) : phrases et mots plus courts.`)];
}

function readabilityChecks({ doc, wordCount }) {
  if (wordCount < 50) return [];
  const results = readingEaseCheck(doc.text);
  const all = sentences(doc.text);
  const long = all.filter((s) => words(s).length > 25).length;
  if (all.length && long / all.length > 0.25) {
    results.push(check(OK, `${Math.round((long * 100) / all.length)} % des phrases dépassent 25 mots (25 % au plus).`));
  }
  if (doc.paragraphs.some((p) => words(p).length > 150)) {
    results.push(check(OK, "Un paragraphe dépasse 150 mots : découpez-le."));
  }
  return results;
}

// Analyse a content and return the score (0-100) with the detailed checks.
// `input`: { kind, title, seoTitle, metaDescription, excerpt, slug, keyphrase,
//            body, hasShareImage, siteUrl }
export function analyze(input) {
  const doc = parseMarkdown(input.body);
  const ctx = {
    doc,
    wordCount: words(doc.text).length,
    title: input.seoTitle || input.title || "",
    description: input.metaDescription || input.excerpt || "",
    keyphrase: (input.keyphrase || "").trim(),
    slug: input.slug || "",
    siteUrl: input.siteUrl,
    hasShareImage: input.hasShareImage,
  };
  const results = [
    ...keyphraseChecks(ctx),
    titleLengthCheck(ctx.title),
    descriptionLengthCheck(ctx.description),
    textLengthCheck(input.kind, ctx.wordCount),
    ...structureChecks(ctx),
    ...linkAndImageChecks(ctx),
    ...slugChecks(ctx.slug),
    ...readabilityChecks(ctx),
  ];
  return { score: scoreOf(results), results };
}

const POINTS = { [GOOD]: 100, [OK]: 50, [BAD]: 0 };

// The 0-100 score of a list of checks (the analysis', plus any made elsewhere).
export function scoreOf(results) {
  return results.length
    ? Math.round(results.reduce((total, r) => total + POINTS[r.status], 0) / results.length)
    : 0;
}

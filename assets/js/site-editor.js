// Admin editor for the public site: media picker thumbnails, character
// counters, Google result preview and live SEO analysis (seo-analyzer.js).
import { analyze } from "./seo-analyzer.js";

const DEBOUNCE_MS = 300;

function debounce(fn, delay) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

// ── Media picker: show the chosen image next to its <select> ──
function initMediaPickers() {
  document.querySelectorAll("[data-media-picker]").forEach((picker) => {
    const select = picker.querySelector("select");
    const preview = picker.querySelector("[data-media-preview]");
    if (!select || !preview) return;
    const update = () => {
      const option = select.selectedOptions[0];
      const src = option && option.dataset.src;
      preview.classList.toggle("hidden", !src);
      if (src) preview.src = src;
    };
    select.addEventListener("change", update);
    update();
  });
}

// ── Character counters (title ≤ 60, description ≤ 160) ──
function updateCounter(counter, length) {
  const max = Number(counter.dataset.max);
  const over = length > max;
  counter.textContent = `${length} / ${max} caractères${over ? " : trop long, le texte sera coupé" : ""}`;
  counter.classList.toggle("text-error-accent", over);
}

function value(form, name) {
  const field = form.elements.namedItem(name);
  return field ? field.value.trim() : "";
}

function slugPreview(text) {
  return text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

const ICONS = { good: "ph-check-circle", ok: "ph-warning-circle", bad: "ph-x-circle" };
const LABELS = { good: "Bon", ok: "À améliorer", bad: "Problème" };
const COLORS = { good: "text-success-accent", ok: "text-warning-accent", bad: "text-error-accent" };

function renderAnalysis(form) {
  const kind = form.dataset.kind;
  const title = value(form, "title");
  const slug = value(form, "slug") || slugPreview(title);
  const seoTitle = value(form, "seo_title");
  const meta = value(form, "meta_description");
  const excerpt = value(form, "excerpt");
  const siteUrl = form.dataset.siteUrl || "";
  const parent = form.elements.namedItem("parent_id");
  const parentOption = parent && parent.selectedOptions ? parent.selectedOptions[0] : null;
  if (parentOption) {
    form.dataset.pathPrefix = parentOption.dataset.slug ? `/${parentOption.dataset.slug}/` : "/";
    const prefix = form.querySelector("[data-path-prefix]");
    if (prefix) prefix.textContent = form.dataset.pathPrefix;
  }

  // Google preview
  const serpTitle = `${seoTitle || title || "Titre de la page"} · Club JDR`;
  const serpDescription = meta || excerpt || "Ajoutez une méta-description pour maîtriser ce texte.";
  document.getElementById("serp-url").textContent =
    `${siteUrl.replace(/^https?:\/\//, "")}${form.dataset.pathPrefix}${slug ? `${slug}/` : ""}`;
  document.getElementById("serp-title").textContent = serpTitle;
  document.getElementById("serp-description").textContent = serpDescription;

  form.querySelectorAll("[data-counter-for]").forEach((counter) => {
    const text = value(form, counter.dataset.counterFor);
    const fallback = counter.dataset.counterFor === "seo_title" ? title : excerpt;
    updateCounter(counter, (text || fallback).length);
  });

  const { score, results } = analyze({
    kind,
    title,
    seoTitle,
    metaDescription: meta,
    excerpt,
    slug,
    keyphrase: value(form, "focus_keyphrase"),
    body: form.elements.namedItem("body_md").value,
    hasShareImage: Boolean(value(form, "og_image_media_id") || value(form, "cover_media_id")),
    siteUrl,
  });

  form.elements.namedItem("seo_score").value = String(score);
  const level = score >= 80 ? "good" : score >= 50 ? "ok" : "bad";
  const badge = document.getElementById("seo-badge");
  badge.className = `badge gap-1 ${{ good: "badge-success", ok: "badge-warning", bad: "badge-error" }[level]}`;
  badge.innerHTML = "";
  const icon = document.createElement("i");
  icon.className = `ph ${ICONS[level]}`;
  icon.setAttribute("aria-hidden", "true");
  badge.append(icon, ` Score SEO : ${score}/100 (${{ good: "bon", ok: "à améliorer", bad: "insuffisant" }[level]})`);

  const list = document.getElementById("seo-checks");
  list.innerHTML = "";
  const order = { bad: 0, ok: 1, good: 2 };
  results
    .slice()
    .sort((a, b) => order[a.status] - order[b.status])
    .forEach((result) => {
      const item = document.createElement("li");
      item.className = "flex gap-2 items-start";
      const mark = document.createElement("i");
      mark.className = `ph ${ICONS[result.status]} ${COLORS[result.status]} mt-0.5`;
      mark.setAttribute("aria-hidden", "true");
      const label = document.createElement("span");
      label.className = "sr-only";
      label.textContent = `${LABELS[result.status]} : `;
      const text = document.createElement("span");
      text.append(label, result.message);
      item.append(mark, text);
      list.append(item);
    });
}

function initSeoForm() {
  const form = document.querySelector("form[data-seo-form]");
  if (!form) return;
  const run = debounce(() => renderAnalysis(form), DEBOUNCE_MS);
  form.addEventListener("input", run);
  form.addEventListener("change", run);
  renderAnalysis(form);
}

document.addEventListener("DOMContentLoaded", () => {
  initMediaPickers();
  initSeoForm();
});

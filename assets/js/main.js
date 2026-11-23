// @ts-ignore — no type declarations for this side-effect import
import "@phosphor-icons/web/regular";
// @ts-ignore
import "@phosphor-icons/web/bold";
// @ts-ignore
import "@phosphor-icons/web/fill";
import { themeChange } from "theme-change";
import { installEasterEgg } from "../../front/shared/easterEgg";

themeChange();
installEasterEgg();

// Mirror `data-theme` onto `data-color-scheme`, which FullCalendar's stock
// themes (see calendar.js) key their dark-mode palette off.
function syncColorScheme() {
  document.documentElement.dataset.colorScheme =
    document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}
syncColorScheme();
new MutationObserver(syncColorScheme).observe(document.documentElement, {
  attributes: true,
  attributeFilter: ["data-theme"],
});

document.addEventListener("click", (e) => {
  document.querySelectorAll(".menu details[open]").forEach((details) => {
    if (!details.contains(/** @type {Node} */ (e.target))) {
      details.removeAttribute("open");
    }
  });
});


document.addEventListener("DOMContentLoaded", () => {
  const toggle = /** @type {HTMLInputElement|null} */ (
    document.querySelector("input.theme-controller")
  );
  if (toggle) {
    toggle.checked = document.documentElement.dataset.theme === toggle.value;
  }
});

/**
 * Dashboard panels: lazy-load the agenda + stats fragment (heavy queries), wire
 * the per-session / per-annonce ratio toggle and the statistics period buttons.
 *
 * The fragment is fetched from the URL in #dashboard-panels[data-src]; the
 * period buttons ([data-stats-period], inside the fragment) re-fetch it with
 * ?period=. When no data-src is present (demo page) the panels are already
 * inline and only the toggle is initialised.
 */
(function () {
  let currentMode = "parties";

  /** Wire the Sessions/Annonces toggle for donuts, rhythm bars and top lists. */
  function initStats(root) {
    const donuts = root.querySelectorAll("[data-donut]");
    const toggles = root.querySelectorAll("[data-stat-toggle]");
    const panes = root.querySelectorAll("[data-statpane]");
    if (!donuts.length) return;

    function apply(mode) {
      currentMode = mode;
      panes.forEach(function (el) {
        el.classList.toggle("hidden", el.dataset.statpane !== mode);
      });
      donuts.forEach(function (el) {
        const pct = parseInt(el.dataset[mode], 10);
        const a = el.dataset.acolor, b = el.dataset.bcolor;
        const ring = el.querySelector("[data-ring]");
        ring.style.background =
          "conic-gradient(" + a + " 0 " + pct + "%, " + b + " " + pct + "% 100%)";
        ring.setAttribute("role", "img");
        ring.setAttribute(
          "aria-label",
          el.dataset.a + " " + pct + "%, " + el.dataset.b + " " + (100 - pct) + "%"
        );
        el.querySelector("[data-apct]").textContent = pct + "%";
        el.querySelector("[data-bpct]").textContent = 100 - pct + "%";
      });
      toggles.forEach(function (t) {
        const on = t.dataset.statToggle === mode;
        t.classList.toggle("btn-primary", on); // filled = active, plain = inactive
        t.classList.toggle("btn-active", on);
      });
    }

    toggles.forEach(function (t) {
      t.addEventListener("click", function () { apply(t.dataset.statToggle); });
    });
    apply(currentMode);
  }

  const panels = document.getElementById("dashboard-panels");
  if (!panels) return;

  const src = panels.dataset.src;
  if (!src) {
    initStats(panels); // already rendered inline (demo)
    return;
  }

  /**
   * Fetch the fragment and swap it in. When `focusPeriod` is given (a period
   * button was pressed), focus returns to that button once the new markup is in,
   * so keyboard and screen-reader users keep their place.
   */
  function loadPanels(url, focusPeriod) {
    panels.setAttribute("aria-busy", "true");
    return fetch(url)
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.text();
      })
      .then(function (html) {
        panels.innerHTML = html;
        initStats(panels);
        if (focusPeriod) {
          const button = panels.querySelector(
            '[data-stats-period="' + focusPeriod + '"]'
          );
          if (button) button.focus();
        }
      })
      .catch(function () {
        panels.innerHTML =
          '<div role="alert" class="alert alert-warning">' +
          '<i class="ph ph-warning"></i>' +
          "<span>Impossible de charger vos statistiques pour le moment.</span></div>";
      })
      .finally(function () {
        panels.removeAttribute("aria-busy");
      });
  }

  // Period buttons arrive with each fetched fragment: delegate from the container.
  panels.addEventListener("click", function (event) {
    const button = event.target.closest("[data-stats-period]");
    if (!button || button.getAttribute("aria-pressed") === "true") return;
    const url = new URL(src, window.location.origin);
    url.searchParams.set("period", button.dataset.statsPeriod);
    loadPanels(url.toString(), button.dataset.statsPeriod);
  });

  loadPanels(src);
})();

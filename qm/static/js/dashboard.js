/**
 * The demo dashboard's panels (demo_dashboard.j2, rendered inline from fake
 * data): wire the per-session / per-annonce ratio toggle of the donuts, rhythm
 * bars and top lists. The real dashboard is the Vue front's (DashboardPage.vue).
 */
(function () {
  const panels = document.getElementById("dashboard-panels");
  if (!panels) return;

  const donuts = panels.querySelectorAll("[data-donut]");
  const toggles = panels.querySelectorAll("[data-stat-toggle]");
  const statPanes = panels.querySelectorAll("[data-statpane]");
  if (!donuts.length) return;

  function apply(mode) {
    statPanes.forEach(function (el) {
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
  apply("parties");
})();

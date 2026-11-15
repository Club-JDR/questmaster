let _hintShown = false;
let _scrollListenerActive = false;

/**
 * @param {HTMLElement} container
 * @param {HTMLElement} indicator
 */
function syncActiveDot(container, indicator) {
  const first = /** @type {HTMLElement | null} */ (container.firstElementChild);
  if (!first) return;
  const cardWidth = first.offsetWidth;
  const gap = 12; // gap-3 = 12px
  const index = Math.min(
    Math.round(container.scrollLeft / (cardWidth + gap)),
    indicator.children.length - 1
  );
  Array.from(indicator.children).forEach(function (dot, i) {
    dot.classList.toggle("active", i === index);
  });
}

function buildCarouselDots() {
  const container = document.getElementById("game-cards-container");
  const indicator = document.getElementById("carousel-indicator");
  if (!container || !indicator) return;

  if (globalThis.innerWidth >= 640) {
    indicator.innerHTML = "";
    return;
  }

  const count = container.children.length;
  if (count <= 1) {
    indicator.innerHTML = "";
    return;
  }

  indicator.innerHTML = Array.from({ length: count }, function () {
    return "<div></div>";
  }).join("");

  if (!_scrollListenerActive) {
    _scrollListenerActive = true;
    container.addEventListener(
      "scroll",
      function () { syncActiveDot(container, indicator); },
      { passive: true }
    );
  }

  syncActiveDot(container, indicator);
}

/** @param {HTMLElement} container */
function maybeShowSwipeHint(container) {
  if (_hintShown) return;
  if (globalThis.innerWidth >= 640) return;
  if (localStorage.getItem("qm_swipe_hinted")) return;
  if (!container || container.children.length <= 1) return;

  _hintShown = true;

  if (globalThis.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    localStorage.setItem("qm_swipe_hinted", "1");
    return;
  }

  setTimeout(function () {
    container.scrollBy({ left: 70, behavior: "smooth" });
    setTimeout(function () {
      container.scrollBy({ left: -70, behavior: "smooth" });
      localStorage.setItem("qm_swipe_hinted", "1");
    }, 650);
  }, 900);
}

// The demo pages' cards (demo_games.j2, demo_dashboard.j2): carousel dots and the
// swipe hint. The real lists and dashboard are the Vue front's (GameCardGrid.vue).
const _c = document.getElementById("game-cards-container");
if (_c) { buildCarouselDots(); maybeShowSwipeHint(_c); }

/**
 * Fetch-and-swap of server-rendered Jinja fragments (dashboard panels, a game's
 * Discord status). Exposes window.qmFragment.
 */
(function () {
  /**
   * Fetch a fragment and put it in `container`, marked aria-busy meanwhile.
   * Resolves once the markup is in; rejects on a network or HTTP error (the
   * container is then left as it was).
   */
  function swap(container, url) {
    container.setAttribute("aria-busy", "true");
    return fetch(url, { headers: { Accept: "text/html" } })
      .then(function (response) {
        if (!response.ok) throw new Error("HTTP " + response.status);
        return response.text();
      })
      .then(function (html) {
        container.innerHTML = html;
      })
      .finally(function () {
        container.removeAttribute("aria-busy");
      });
  }

  window.qmFragment = { swap: swap };
})();

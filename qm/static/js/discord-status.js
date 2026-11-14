/**
 * Game page: while a publish's Discord setup is pending, re-fetch the
 * #discord-status fragment until it reports done/failed, so the channel link
 * appears without a reload. Polls every 5 s (the outbox drain interval), pauses
 * while the tab is hidden and gives up after 2 minutes. Once done, it reveals
 * the controls rendered hidden for lack of a channel ([data-needs-channel]) or
 * of an announcement ([data-needs-unannounced]). The container is an
 * aria-live="polite" region: the change is announced without moving focus.
 */
(function () {
  const POLL_MS = 5000;
  const GIVE_UP_MS = 120000;

  const container = document.getElementById("discord-status");
  if (!container || !container.dataset.src || !window.qmFragment) return;

  const src = container.dataset.src;
  const startedAt = Date.now();
  let timer = null;

  function state() {
    const marker = container.querySelector("[data-discord-sync]");
    return marker ? marker.dataset.discordSync : "pending";
  }

  /**
   * Once the setup is done, show the controls the page rendered hidden because
   * they need its result: "Notifier" needs the channel, "Publier" an announcement
   * still to post (the publish was silent).
   */
  function revealReadyControls() {
    const link = container.querySelector("[data-has-channel]");
    if (!link) return;
    document.querySelectorAll("[data-needs-channel]").forEach(function (el) {
      el.hidden = false;
    });
    if (!link.hasAttribute("data-announced")) {
      document.querySelectorAll("[data-needs-unannounced]").forEach(function (el) {
        el.hidden = false;
      });
    }
  }

  function giveUp() {
    container.innerHTML =
      '<p class="flex flex-1 items-center text-sm">' +
      "La création du salon Discord est toujours en cours, rafraîchissez la page dans un moment.</p>";
  }

  function schedule() {
    clearTimeout(timer);
    if (document.hidden) return; // resumed by visibilitychange
    timer = setTimeout(poll, POLL_MS);
  }

  function poll() {
    if (Date.now() - startedAt > GIVE_UP_MS) {
      giveUp();
      return;
    }
    window.qmFragment
      .swap(container, src)
      .catch(function () { /* transient: try again next tick */ })
      .then(function () {
        if (state() === "pending") schedule();
        else revealReadyControls();
      });
  }

  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && state() === "pending") schedule();
  });

  schedule();
})();

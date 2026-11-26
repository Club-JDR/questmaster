// QuestMaster's colour theme, set before the first paint: the saved choice
// (ThemeToggle.vue), else the system's. A file, not an inline script: the
// pages' Content-Security-Policy allows scripts from QuestMaster only.
document.documentElement.dataset.theme =
  localStorage.getItem("theme") ||
  (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

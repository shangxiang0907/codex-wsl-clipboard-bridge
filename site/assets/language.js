(() => {
  const links = document.querySelectorAll("[data-language]");
  const hint = document.getElementById("language-hint");

  links.forEach((link) => {
    link.addEventListener("click", () => {
      try {
        localStorage.setItem("codex-clipboard-language", link.dataset.language);
      } catch (_) {
        // Language selection still works when browser storage is unavailable.
      }
    });
  });

  if (!hint) return;

  let preferred;
  try {
    preferred = localStorage.getItem("codex-clipboard-language");
  } catch (_) {
    preferred = null;
  }

  if (!preferred) {
    const browserLanguages = navigator.languages || [navigator.language || "en"];
    preferred = browserLanguages.some((language) => language.toLowerCase().startsWith("zh")) ? "zh-CN" : "en";
  }

  const recommended = document.querySelector(`[data-language="${preferred}"]`);
  if (recommended) recommended.classList.add("recommended");
  hint.textContent = preferred === "zh-CN"
    ? "已根据浏览器语言突出显示简体中文；你仍可自由选择。"
    : "English is highlighted from your browser preference; you can still choose either language.";
})();

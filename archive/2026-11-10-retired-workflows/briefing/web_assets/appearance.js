/* Apply the saved appearance before styles paint; shared by both local pages. */
(() => {
  const key = 'briefing:theme';
  const fontKey = 'briefing:alternate-light-fonts';
  function readFontPair() {
    try { return localStorage.getItem(fontKey) === 'true'; } catch { return false; }
  }
  function applyFontPair(alternate) {
    document.documentElement.dataset.lightFonts = alternate ? 'fraunces-epilogue' : 'yeseva-josefin';
    const checkbox = document.querySelector('#alternate-light-fonts');
    if (checkbox) checkbox.checked = alternate;
    window.dispatchEvent(new Event('briefing-font-change'));
  }
  window.BriefingAppearance = {
    setAlternateLightFonts(alternate) {
      applyFontPair(Boolean(alternate));
      try { localStorage.setItem(fontKey, JSON.stringify(Boolean(alternate))); } catch {}
    }
  };
  function apply(theme) {
    const light = theme === 'light';
    document.documentElement.dataset.theme = light ? 'light' : 'dark';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', light ? '#fff1d5' : '#011101');
    document.querySelectorAll('[data-theme-toggle]').forEach(button => {
      button.textContent = light ? 'Dark mode' : 'Light mode';
      button.setAttribute('aria-label', `Switch to ${light ? 'dark' : 'light'} mode`);
      button.setAttribute('aria-pressed', String(light));
    });
    window.dispatchEvent(new Event('briefing-theme-change'));
  }
  function set(theme) {
    apply(theme);
    try { localStorage.setItem(key, document.documentElement.dataset.theme); } catch {}
  }
  let initial = 'dark';
  try { initial = localStorage.getItem(key) || initial; } catch {}
  applyFontPair(readFontPair());
  apply(initial);
  document.addEventListener('DOMContentLoaded', () => {
    apply(document.documentElement.dataset.theme);
    document.querySelectorAll('[data-theme-toggle]').forEach(button => {
      button.addEventListener('click', () => set(document.documentElement.dataset.theme === 'light' ? 'dark' : 'light'));
    });
  });
  window.addEventListener('storage', event => {
    if (event.key === key) apply(event.newValue);
    if (event.key === fontKey) applyFontPair(readFontPair());
  });
})();

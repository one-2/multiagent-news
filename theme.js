(function () {
  'use strict';
  var key = 'multiagent-news-theme';
  var saved = null;
  try { saved = localStorage.getItem(key); } catch (_) {}
  if (saved !== 'dark' && saved !== 'light') saved = null;
  var media = typeof window.matchMedia === 'function' ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  function apply(theme) {
    document.documentElement.dataset.theme = theme;
    var button = document.getElementById('theme-toggle');
    if (button) {
      button.textContent = theme === 'dark' ? 'Light mode' : 'Dark mode';
      button.setAttribute('aria-pressed', String(theme === 'dark'));
    }
  }
  apply(saved || (media && media.matches ? 'dark' : 'light'));
  if (media && typeof media.addEventListener === 'function') {
    media.addEventListener('change', function (event) {
      if (!saved) apply(event.matches ? 'dark' : 'light');
    });
  }
  document.addEventListener('DOMContentLoaded', function () {
    var button = document.getElementById('theme-toggle');
    if (!button) return;
    button.hidden = false;
    apply(document.documentElement.dataset.theme);
    button.addEventListener('click', function () {
      saved = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
      try { localStorage.setItem(key, saved); } catch (_) {}
      apply(saved);
    });
  });
}());

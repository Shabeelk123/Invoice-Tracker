// Restores the saved theme before the page paints (no flash). Kept as a separate file because the
// Content-Security-Policy does not allow inline scripts.
try {
  var t = localStorage.getItem('theme');
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t;
} catch (e) { /* storage unavailable */ }

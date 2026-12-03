// SPDX-License-Identifier: AGPL-3.0-only
(() => {
  const canonical = document.querySelector('link[rel="canonical"]');
  if (!canonical) return;
  const target = new URL(canonical.href);
  if (target.origin !== 'https://docs.cbnv.me' || !target.pathname.startsWith('/astrbot-resource-monitor/')) return;
  target.search = location.search;
  target.hash = location.hash;
  document.querySelector('#fallback').href = target.href;
  location.replace(target.href);
})();

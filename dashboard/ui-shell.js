(() => {
  const config = window.ASAP_UI_CONFIG || {};
  const storageKey = 'asap-ui-theme';

  function normalizePath(pathname) {
    if (pathname === '/' || pathname === '/index.html' || pathname === '/demo/index.html') {
      return '/demo/index.html';
    }
    return pathname;
  }

  function syncAriaCurrent() {
    const here = normalizePath(window.location.pathname);
    const hereStatic = new URLSearchParams(window.location.search).get('static') === '1';
    const links = document.querySelectorAll('.topbar-links a');
    links.forEach((link) => link.removeAttribute('aria-current'));
    let match = null;
    links.forEach((link) => {
      try {
        const linkURL = new URL(link.getAttribute('href'), window.location.href);
        const linkPath = normalizePath(linkURL.pathname);
        if (linkPath !== here) return;
        const linkStatic = linkURL.searchParams.get('static') === '1';
        if (linkStatic !== hereStatic) return;
        match = link;
      } catch (_) {}
    });
    if (match) match.setAttribute('aria-current', 'page');
  }

  function applyTheme(theme) {
    const nextTheme = theme === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.theme = nextTheme;
    const button = document.getElementById('themeToggle');
    if (button) {
      button.textContent = nextTheme === 'light' ? 'Dark' : 'Light';
      button.setAttribute('aria-label', `Switch to ${nextTheme === 'light' ? 'dark' : 'light'} theme`);
    }
  }

  function initialTheme() {
    const stored = window.localStorage?.getItem(storageKey);
    return stored || config.defaultTheme || 'dark';
  }

  function bootShell() {
    applyTheme(initialTheme());

    document.querySelectorAll('[data-real-chatroom-entry]').forEach((link) => {
      const realHref = link.dataset.realHref || 'chatroom.html';
      const disabledHref = link.dataset.disabledHref || 'operator-room.html';
      const isGatePage = /operator-room\.html$/.test(window.location.pathname);
      link.href = config.showRealChatroomEntry === true && !isGatePage ? realHref : disabledHref;
      link.title = config.showRealChatroomEntry === true
        ? 'Open the private local operator room'
        : 'Private operator room is disabled in public demo mode';
    });

    document.querySelectorAll('[data-live-dashboard-entry]').forEach((link) => {
      const realHref = link.dataset.realHref || 'index.html';
      const disabledHref = link.dataset.disabledHref || 'live-dashboard.html';
      const isGatePage = /live-dashboard\.html$/.test(window.location.pathname);
      link.href = config.showLiveDashboardEntry === true && !isGatePage ? realHref : disabledHref;
      link.title = config.showLiveDashboardEntry === true
        ? 'Open the live Case Review Console reading Band rooms through localhost'
        : 'Live Band dashboard is disabled in public demo mode';
    });

    syncAriaCurrent();

    const button = document.getElementById('themeToggle');
    if (!button) return;
    if (config.enableThemeToggle === false) {
      button.hidden = true;
      return;
    }
    button.addEventListener('click', () => {
      const current = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
      const next = current === 'light' ? 'dark' : 'light';
      window.localStorage?.setItem(storageKey, next);
      applyTheme(next);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootShell);
  } else {
    bootShell();
  }
})();

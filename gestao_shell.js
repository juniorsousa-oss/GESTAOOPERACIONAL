/* Navigation adapted from SETTA MRP 69e8491. */
(() => {
  if (window.__gestaoMenuCloseOnNavV2) return;
  window.__gestaoMenuCloseOnNavV2 = true;
  const sidebar = () => document.querySelector('section[data-testid="stSidebar"]');
  const collapseButton = () => sidebar()?.querySelector(
    'button[data-testid="stSidebarCollapseButton"],' +
    '[data-testid="stSidebarCollapseButton"] button,' +
    '[data-testid="stSidebarHeader"] button'
  );
  const openButton = () => document.querySelector(
    'button[data-testid="stExpandSidebarButton"],' +
    '[data-testid="stExpandSidebarButton"] button,' +
    '[data-testid="stSidebarCollapsedControl"] button,' +
    '[data-testid="collapsedControl"] button'
  );
  const topMenu = () => document.querySelector(".gestao-v2-menu-toggle");
  const html = document.documentElement;
  const setAttribute = (node, key, value) => {
    if (node.getAttribute(key) !== value) node.setAttribute(key, value);
  };
  const label = (button, text, name) => {
    if (!button || button.dataset.gestaoToggle === text) return;
    button.dataset.gestaoToggle = text;
    button.setAttribute("aria-label", name);
    button.title = name;
  };
  let initial = true;
  const controls = () => {
    const close = collapseButton();
    label(close, "Recolher", "Recolher menu lateral");
    const open = openButton();
    label(open, "Menu", "Abrir menu lateral");
    const panel = sidebar();
    const top = topMenu();
    const expanded = panel?.getAttribute("aria-expanded");
    if (top && (expanded === "true" ? close : expanded === "false" && open)) {
      if (!panel.id) panel.id = "gestao-side-navigation";
      setAttribute(top, "aria-controls", panel.id);
      setAttribute(top, "aria-expanded", expanded);
      setAttribute(top, "aria-label", expanded === "true" ? "Recolher menu lateral" : "Abrir menu lateral");
      html.dataset.gestaoMenuReady = "";
    } else {
      delete html.dataset.gestaoMenuReady;
    }
    sidebar()?.querySelectorAll('[class*="st-key-gestao_nav_btn_"] button').forEach(button => {
      const name = button.querySelector("p")?.textContent?.trim();
      if (name) button.setAttribute("aria-label", name);
      if (button.dataset.testid === "stBaseButton-primary") button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
    if (document.querySelector(".setta-login-wrap")) {
      initial = true;
    } else if (initial && sidebar()?.querySelector('[class*="st-key-gestao_nav_btn_"] button')) {
      if (expanded === "true" && close) {
        initial = false;
        close.click();
      } else if (expanded === "false") {
        initial = false;
      }
    }
  };
  let pending = false;
  new MutationObserver(() => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => { pending = false; controls(); });
  }).observe(document.getElementById("root"), {
    childList: true, subtree: true, attributes: true, attributeFilter: ["aria-expanded", "data-testid"]
  });
  controls();
  // No mobile, o Streamlit fecha na fase de mousedown fora da sidebar.
  // O acionador está no topo; deixe apenas o click abaixo decidir o estado.
  document.addEventListener("mousedown", (event) => {
    if (event.target instanceof Element && event.target.closest(".gestao-v2-menu-toggle")) {
      event.stopPropagation();
    }
  }, true);
  document.addEventListener("click", (event) => {
    const clicked = event.target instanceof Element ? event.target : null;
    if (clicked?.closest(".gestao-v2-menu-toggle")) {
      const current = sidebar()?.getAttribute("aria-expanded");
      if (current === "true") collapseButton()?.click();
      else if (current === "false") openButton()?.click();
      return;
    }
    const button = clicked?.closest("button");
    if (!button || button.disabled) return;
    const sideRoute = button.closest('[class*="st-key-gestao_nav_btn_"]') &&
      button.dataset.testid !== "stBaseButton-primary";
    if (!sideRoute) return;
    queueMicrotask(() => {
      const main = document.querySelector('[data-testid="stMain"]');
      if (main) main.scrollTop = 0;
      if (sidebar()?.getAttribute("aria-expanded") === "true") {
        collapseButton()?.click();
        if (event.detail === 0) topMenu()?.focus({preventScroll: true});
      }
    });
  }, true);
})();

(() => {
  if (window.__gestaoTabTransitionV2) return;
  window.__gestaoTabTransitionV2 = true;
  const html = document.documentElement;
  const mainSelector = '[data-testid="stMainBlockContainer"]';
  const navSelector = '[class*="st-key-gestao_nav_btn_"]';
  const header = () => document.querySelector('.gestao-v2-header[data-gestao-route]');
  const scriptState = () => document.querySelector('[data-testid="stApp"]')?.getAttribute('data-test-script-state');
  let stable = header()?.dataset.gestaoRoute ?? null;
  let pending = null;
  let frame = 0;
  const maxMaskMs = 12_000;

  const finish = (route) => {
    stable = route;
    pending = null;
    delete html.dataset.gestaoNavigating;
  };
  const begin = (route) => {
    if (pending?.target === route) return;
    pending = {target: route, since: performance.now(), seenRun: false};
    html.dataset.gestaoNavigating = 'true';
    tick();
  };
  const boundary = (heading) => {
    const main = heading.closest(mainSelector);
    let marker = heading.closest('[data-testid="stElementContainer"]');
    if (!main || !marker) return;
    while (marker.parentElement?.matches('[data-testid="stLayoutWrapper"]')) {
      marker = marker.parentElement;
    }
    if (!marker.hasAttribute('data-gestao-tab-boundary')) {
      marker.setAttribute('data-gestao-tab-boundary', '');
    }
  };
  const tick = () => {
    if (frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      const heading = header();
      if (!heading) {
        if (pending) finish(null); // logout ou tela no lugar do workspace
        stable = null;
        return;
      }
      boundary(heading);
      const route = heading.dataset.gestaoRoute;
      const appState = scriptState();
      const running = ['running', 'rerunRequested', 'stopRequested'].includes(appState);
      const stale = !!heading.closest(mainSelector)?.querySelector('[data-stale="true"]');
      if (stable === null) stable = route;
      // Atende também navegação programática, fora do clique no menu.
      if (!pending && stable !== route && (running || stale)) begin(route);
      if (!pending) {
        stable = route;
        return;
      }
      if (running || stale) pending.seenRun = true;
      const elapsed = performance.now() - pending.since;
      if (elapsed >= maxMaskMs || appState === 'compilationError' || (!running && !stale &&
          ((route === pending.target && (pending.seenRun || route !== stable)) ||
           (elapsed > 1500 && !pending.seenRun) ||
           (elapsed > 2500 && pending.seenRun && route !== pending.target)))) {
        finish(route);
        return;
      }
      tick();
    });
  };
  document.addEventListener('click', (event) => {
    const button = event.target instanceof Element ? event.target.closest('button') : null;
    const heading = header();
    if (!button || button.disabled || !heading) return;
    boundary(heading); // mascara o painel antes do próximo frame
    const item = button.closest(navSelector);
    if (item) {
      const match = String(item.className).match(/(?:^|\s)st-key-gestao_nav_btn_(\d+)(?=\s|$)/);
      if (match && (pending || heading.dataset.gestaoRoute !== match[1])) begin(match[1]);
    }
  }, true);
  const root = document.getElementById('root');
  if (root) new MutationObserver(tick).observe(root, {
    childList: true, subtree: true, attributes: true,
    attributeFilter: ['data-test-script-state', 'data-stale', 'data-gestao-route'],
  });
  tick();
})();

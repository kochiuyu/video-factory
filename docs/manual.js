(function () {
  'use strict';

  const search = document.getElementById('manual-search');
  const sidebar = document.getElementById('sidebar');
  const menuBtn = document.getElementById('menu-btn');
  const searchWrap = search && search.closest('.search-wrap');

  function copyText(text, btn) {
    const done = () => {
      const old = btn.textContent;
      btn.textContent = 'Copied';
      setTimeout(() => { btn.textContent = old; }, 1200);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
    } else {
      fallback();
    }
    function fallback() {
      const area = document.createElement('textarea');
      area.value = text;
      document.body.appendChild(area);
      area.select();
      try { document.execCommand('copy'); } catch (err) { /* Local file fallback. */ }
      area.remove();
      done();
    }
  }

  document.querySelectorAll('pre').forEach((pre) => {
    if (pre.querySelector('.copy-btn')) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'copy-btn';
    btn.textContent = 'Copy';
    const command = pre.textContent.trim();
    pre.dataset.copy = command;
    btn.addEventListener('click', () => copyText(pre.dataset.copy, btn));
    pre.appendChild(btn);
  });

  if (menuBtn && sidebar) {
    menuBtn.addEventListener('click', () => sidebar.classList.toggle('open'));
    sidebar.addEventListener('click', (ev) => {
      if (ev.target.closest('a')) sidebar.classList.remove('open');
    });
  }

  const page = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
  document.querySelectorAll('.chapters a').forEach((link) => {
    const href = (link.getAttribute('href') || '').toLowerCase();
    link.classList.toggle('active', href === page);
  });

  function scrollActiveChapterIntoView() {
    document.querySelectorAll('.chapters').forEach((chapters) => {
      if (chapters.scrollWidth <= chapters.clientWidth) return;
      const active = chapters.querySelector('a.active');
      if (active) {
        active.scrollIntoView({ inline: 'center', block: 'nearest' });
      }
    });
  }

  scrollActiveChapterIntoView();
  window.addEventListener('resize', scrollActiveChapterIntoView);

  const tocLinks = [...document.querySelectorAll("#sidebar a[href^='#']")];
  const tocTargets = tocLinks
    .map((a) => document.getElementById(a.getAttribute('href').slice(1)))
    .filter(Boolean);

  function syncActive() {
    if (!tocTargets.length) return;
    const mark = window.scrollY + 120;
    let current = tocTargets[0];
    tocTargets.forEach((sec) => {
      if (sec.offsetTop <= mark) current = sec;
    });
    tocLinks.forEach((a) => {
      a.classList.toggle('active', a.getAttribute('href') === `#${current.id}`);
    });
  }

  window.addEventListener('scroll', syncActive, { passive: true });
  window.addEventListener('resize', syncActive);
  syncActive();

  // Keep the new controls self-contained without requiring changes to manual.css.
  const controlStyles = document.createElement('style');
  controlStyles.textContent = `
    :where(.search-wrap) {
      position: relative;
    }

    :where(.search-wrap) .search-kbd {
      position: absolute;
      top: 50%;
      right: 0.75rem;
      transform: translateY(-50%);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      box-sizing: border-box;
      min-width: 1.35rem;
      height: 1.35rem;
      padding: 0 0.3rem;
      border: 1px solid currentColor;
      border-radius: 0.3rem;
      background: transparent;
      color: inherit;
      font: 0.8rem/1 ui-monospace, monospace;
      opacity: 0.5;
      pointer-events: none;
      user-select: none;
    }

    .search-wrap.has-value .search-kbd,
    .search-wrap:focus-within .search-kbd {
      visibility: hidden;
    }

    :where(.lightbox-frame) {
      position: relative;
    }

    :where(.lightbox-frame) .lightbox-prev,
    :where(.lightbox-frame) .lightbox-next {
      position: absolute;
      top: 50%;
      z-index: 2;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 2.75rem;
      height: 2.75rem;
      padding: 0;
      transform: translateY(-50%);
      border: 1px solid rgba(255, 255, 255, 0.35);
      border-radius: 50%;
      background: rgba(0, 0, 0, 0.6);
      color: #fff;
      font: 400 2rem/1 system-ui, sans-serif;
      cursor: pointer;
      touch-action: manipulation;
    }

    :where(.lightbox-frame) .lightbox-prev {
      left: 0.75rem;
    }

    :where(.lightbox-frame) .lightbox-next {
      right: 0.75rem;
    }

    :where(.lightbox-frame) .lightbox-prev:hover,
    :where(.lightbox-frame) .lightbox-next:hover {
      background: rgba(0, 0, 0, 0.85);
    }

    :where(.lightbox-frame) .lightbox-prev:focus-visible,
    :where(.lightbox-frame) .lightbox-next:focus-visible {
      outline: 2px solid #fff;
      outline-offset: 3px;
    }

    .lightbox-prev[hidden],
    .lightbox-next[hidden] {
      display: none;
    }

    :where(.lightbox-frame) .lightbox-counter {
      position: absolute;
      top: 0.75rem;
      left: 0.75rem;
      z-index: 2;
      padding: 0.35rem 0.65rem;
      border-radius: 999px;
      background: rgba(0, 0, 0, 0.65);
      color: #fff;
      font: 500 0.8125rem/1.4 system-ui, sans-serif;
      font-variant-numeric: tabular-nums;
      pointer-events: none;
    }
  `;
  document.head.appendChild(controlStyles);

  function syncSearchHint() {
    if (searchWrap) {
      searchWrap.classList.toggle('has-value', search.value.length > 0);
    }
  }

  if (searchWrap) {
    if (!searchWrap.querySelector('.search-kbd')) {
      const hint = document.createElement('kbd');
      hint.className = 'search-kbd';
      hint.setAttribute('aria-hidden', 'true');
      hint.textContent = '/';
      searchWrap.appendChild(hint);
    }
    search.addEventListener('input', syncSearchHint);
    search.addEventListener('change', syncSearchHint);
    window.addEventListener('pageshow', syncSearchHint);
    syncSearchHint();
  }

  const catalogs = [];
  let closeSearchResults = () => {};

  function filterCatalog(rootSel, emptySel, chipSel) {
    const root = document.querySelector(rootSel);
    if (!root) return;
    const empty = document.querySelector(emptySel);
    const chips = document.querySelector(chipSel);
    const items = [...root.querySelectorAll('[data-cat]')];
    let activeCat = 'all';

    function apply() {
      const q = ((search && search.value) || '').trim().toLowerCase();
      let shown = 0;
      items.forEach((el) => {
        const catOk = Boolean(q) || activeCat === 'all' || el.getAttribute('data-cat') === activeCat;
        const textOk = !q || el.textContent.toLowerCase().includes(q);
        const on = catOk && textOk;
        el.classList.toggle('hidden', !on);
        if (on) shown += 1;
        if (q && on) {
          el.querySelectorAll('details.snippet').forEach((d) => { d.open = true; });
        }
      });
      if (empty) empty.classList.toggle('hidden', shown > 0);
      if (chips) {
        chips.querySelectorAll('[data-cat]').forEach((btn) => {
          const id = btn.getAttribute('data-cat');
          btn.classList.toggle('active', q ? id === 'all' : id === activeCat);
        });
      }
    }

    function reset() {
      activeCat = 'all';
      apply();
    }

    catalogs.push({ root, apply, reset });

    if (chips) {
      chips.addEventListener('click', (ev) => {
        const btn = ev.target.closest('[data-cat]');
        if (!btn || !chips.contains(btn)) return;
        activeCat = btn.getAttribute('data-cat');
        if (search) {
          search.value = '';
          syncSearchHint();
        }
        closeSearchResults();
        catalogs.forEach((catalog) => catalog.apply());
        filterPage('');
      });
    }
    if (search) search.addEventListener('input', apply);
    apply();
  }

  function filterPage(q) {
    const query = (q || '').trim().toLowerCase();
    document.querySelectorAll('main section, main .hero, main article.visual, main article.scene').forEach((el) => {
      el.classList.toggle('hit', Boolean(query) && el.textContent.toLowerCase().includes(query));
    });
  }

  if (search) {
    search.addEventListener('input', () => filterPage(search.value));
  }

  filterCatalog('#visual-catalog', '#visual-empty', '#visual-filters');
  filterCatalog('#scene-catalog', '#scene-empty', '#scene-filters');
  filterCatalog('#cli-catalog', '#cli-empty', '#cli-filters');

  // Keep cross-chapter search independent of the current-page filters.
  function initCrossChapterSearch(input) {
    const wrap = input.closest('.search-wrap');
    if (!wrap) return;

    const allowedPages = new Set([
      'index.html',
      'guide.html',
      'schema.html',
      'visuals.html',
      'audio-captions.html',
      'manim.html',
      'cli-ops.html',
      'qa-ci.html'
    ]);
    const maxResults = 12;
    const panel = document.createElement('div');
    panel.id = 'manual-search-results';
    panel.className = 'search-results';
    panel.hidden = true;
    panel.setAttribute('role', 'region');
    panel.setAttribute('aria-label', 'Cross-chapter search results');
    wrap.appendChild(panel);

    input.setAttribute('autocomplete', 'off');
    input.setAttribute('aria-controls', panel.id);
    input.setAttribute('aria-expanded', 'false');
    if (!input.hasAttribute('aria-label') && !input.hasAttribute('aria-labelledby') && !input.labels?.length) {
      input.setAttribute('aria-label', 'Search the manual');
    }

    let indexPromise = null;
    let cachedIndex = null;
    let requestVersion = 0;
    let restoringFocus = false;

    function normalize(value) {
      return String(value || '').trim().toLowerCase();
    }

    function prepareIndex(data) {
      if (!Array.isArray(data)) throw new Error('Invalid manual search index');
      return data
        .filter((entry) => entry && typeof entry === 'object' &&
          allowedPages.has(entry.page) &&
          typeof entry.id === 'string' && entry.id.length > 0 &&
          typeof entry.title === 'string' && entry.title.trim().length > 0)
        .map((entry, order) => {
          const title = entry.title.trim();
          const snippet = typeof entry.snippet === 'string' ? entry.snippet.trim() : '';
          const chapter = typeof entry.chapter === 'string' ? entry.chapter.trim() : entry.page;
          return {
            page: entry.page,
            id: entry.id,
            title,
            chapter,
            snippet,
            titleKey: normalize(title),
            textKey: normalize(entry.text),
            snippetKey: normalize(snippet),
            chapterKey: normalize(chapter),
            order
          };
        });
    }

    // A shared promise prevents duplicate requests while the index is loading.
    function loadIndex() {
      if (indexPromise) return indexPromise;
      if (location.protocol === 'file:' || typeof window.fetch !== 'function') {
        indexPromise = Promise.resolve(null);
        return indexPromise;
      }
      indexPromise = Promise.resolve()
        .then(() => window.fetch('search-index.json'))
        .then((response) => {
          if (!response.ok) throw new Error(`Search index HTTP ${response.status}`);
          return response.json();
        })
        .then(prepareIndex)
        .then((entries) => {
          cachedIndex = entries;
          return entries;
        })
        .catch(() => null);
      return indexPromise;
    }

    function closeResults() {
      requestVersion += 1;
      panel.hidden = true;
      panel.removeAttribute('aria-busy');
      input.setAttribute('aria-expanded', 'false');
    }
    closeSearchResults = closeResults;

    function showResults() {
      panel.hidden = false;
      panel.scrollTop = 0;
      input.setAttribute('aria-expanded', 'true');
    }

    function showMessage(message, busy = false) {
      const hint = document.createElement('div');
      hint.className = 'search-results-empty';
      hint.setAttribute('role', 'status');
      hint.textContent = message;
      panel.textContent = '';
      panel.appendChild(hint);
      if (busy) panel.setAttribute('aria-busy', 'true');
      else panel.removeAttribute('aria-busy');
      showResults();
    }

    function rankMatches(entries, query) {
      const matches = [];
      entries.forEach((entry) => {
        let tier;
        let position = 0;
        if (entry.titleKey === query) {
          tier = 0;
        } else if (entry.titleKey.startsWith(query)) {
          tier = 1;
        } else if (entry.titleKey.includes(query)) {
          tier = 2;
          position = entry.titleKey.indexOf(query);
        } else if (entry.textKey.includes(query)) {
          tier = 3;
          position = entry.textKey.indexOf(query);
        } else if (entry.snippetKey.includes(query)) {
          tier = 4;
          position = entry.snippetKey.indexOf(query);
        } else if (entry.chapterKey.includes(query)) {
          tier = 5;
          position = entry.chapterKey.indexOf(query);
        } else {
          return;
        }
        matches.push({ entry, tier, position });
      });
      matches.sort((a, b) =>
        a.tier - b.tier ||
        a.position - b.position ||
        a.entry.titleKey.length - b.entry.titleKey.length ||
        a.entry.order - b.entry.order
      );
      return matches.slice(0, maxResults).map((match) => match.entry);
    }

    function shortSnippet(entry, query) {
      const source = (entry.snippet || entry.textKey).replace(/\s+/g, ' ').trim();
      const limit = 155;
      if (source.length <= limit) return source;
      const match = source.toLowerCase().indexOf(query);
      const start = match > 55 ? Math.max(0, Math.min(match - 45, source.length - limit)) : 0;
      const end = Math.min(start + limit, source.length);
      return `${start ? '…' : ''}${source.slice(start, end).trim()}${end < source.length ? '…' : ''}`;
    }

    function makeSpan(className, text) {
      const span = document.createElement('span');
      span.className = className;
      span.textContent = text;
      return span;
    }

    function renderResults(entries, query) {
      panel.removeAttribute('aria-busy');
      if (!entries) {
        showMessage(location.protocol === 'file:'
          ? 'Searching this page only. Open the manual through a web server to search all chapters.'
          : 'Cross-chapter search is unavailable. Current-page search still works.');
        return;
      }
      const matches = rankMatches(entries, query);
      if (!matches.length) {
        showMessage('No matches found across the manual.');
        return;
      }

      const fragment = document.createDocumentFragment();
      matches.forEach((entry) => {
        const link = document.createElement('a');
        link.className = 'search-result-item';
        link.setAttribute('href', `${entry.page}#${encodeURIComponent(entry.id)}`);
        link.dataset.page = entry.page;
        link.dataset.targetId = entry.id;
        link.appendChild(makeSpan('search-result-title', entry.title));
        link.appendChild(makeSpan('search-result-chapter', entry.chapter));
        const snippet = shortSnippet(entry, query);
        if (snippet) link.appendChild(makeSpan('search-result-snippet', snippet));
        fragment.appendChild(link);
      });
      panel.textContent = '';
      panel.appendChild(fragment);
      showResults();
    }

    function updateResults() {
      const query = normalize(input.value);
      const pending = loadIndex();
      if (query.length < 2) {
        closeResults();
        return;
      }
      const version = ++requestVersion;
      if (cachedIndex !== null) {
        renderResults(cachedIndex, query);
        return;
      }
      showMessage('Searching all chapters…', true);
      pending.then((entries) => {
        // Ignore an outdated query or a panel dismissed during the fetch.
        if (version !== requestVersion || normalize(input.value) !== query) return;
        renderResults(entries, query);
      });
    }

    function focusInput() {
      restoringFocus = true;
      try {
        input.focus({ preventScroll: true });
      } finally {
        restoringFocus = false;
      }
    }

    function revealTarget(target) {
      const hiddenItem = target.closest('[data-cat].hidden');
      if (hiddenItem) {
        input.value = '';
        syncSearchHint();
        catalogs.forEach((catalog) => {
          if (catalog.root.contains(target)) catalog.reset();
          else catalog.apply();
        });
        filterPage('');
      }
      let parent = target.parentElement;
      while (parent) {
        if (parent.tagName === 'DETAILS') parent.open = true;
        parent = parent.parentElement;
      }
    }

    input.addEventListener('focus', () => {
      if (!restoringFocus) updateResults();
    });
    input.addEventListener('input', updateResults);
    input.addEventListener('click', () => {
      if (panel.hidden && normalize(input.value).length >= 2) updateResults();
    });

    wrap.addEventListener('keydown', (ev) => {
      if (ev.isComposing) return;
      if (ev.key === 'Escape') {
        if (panel.hidden) return;
        ev.preventDefault();
        ev.stopPropagation();
        closeResults();
        focusInput();
        return;
      }
      if (ev.key !== 'ArrowDown' && ev.key !== 'ArrowUp') return;
      if (ev.altKey || ev.ctrlKey || ev.metaKey || ev.shiftKey) return;
      if (panel.hidden) {
        if (normalize(input.value).length < 2) return;
        updateResults();
      }
      const links = [...panel.querySelectorAll('.search-result-item')];
      if (!links.length) return;
      ev.preventDefault();
      const current = links.indexOf(document.activeElement);
      const down = ev.key === 'ArrowDown';
      let next;
      if (current === -1) {
        next = down ? 0 : links.length - 1;
      } else {
        next = current + (down ? 1 : -1);
        if (next < 0 || next >= links.length) {
          focusInput();
          return;
        }
      }
      links[next].focus({ preventScroll: true });
      links[next].scrollIntoView({ block: 'nearest', inline: 'nearest' });
    });

    panel.addEventListener('click', (ev) => {
      const link = ev.target.closest('a.search-result-item');
      if (!link || !panel.contains(link)) return;
      if (ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
      closeResults();
      if (link.dataset.page !== page) return;

      const target = document.getElementById(link.dataset.targetId);
      if (!target) return;
      ev.preventDefault();
      revealTarget(target);
      if (sidebar) sidebar.classList.remove('open');
      const hash = `#${encodeURIComponent(target.id)}`;
      if (location.hash !== hash) {
        try {
          history.pushState(null, '', hash);
        } catch (err) {
          location.hash = hash;
        }
      }
      if (!target.hasAttribute('tabindex') && !target.matches('a[href], button, input, select, textarea, summary')) {
        target.setAttribute('tabindex', '-1');
        target.addEventListener('blur', () => target.removeAttribute('tabindex'), { once: true });
      }
      target.focus({ preventScroll: true });
      target.scrollIntoView({ block: 'start', inline: 'nearest' });
      syncActive();
    });

    document.addEventListener('click', (ev) => {
      if (!wrap.contains(ev.target)) closeResults();
    });
    document.addEventListener('focusin', (ev) => {
      if (!wrap.contains(ev.target)) closeResults();
    });
    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && !panel.hidden) closeResults();
    });
    window.addEventListener('pagehide', closeResults);
  }

  if (search) initCrossChapterSearch(search);

  // Build a single reusable lightbox for all visible gallery images.
  const lightbox = document.createElement('div');
  lightbox.id = 'lightbox';
  lightbox.className = 'lightbox';
  lightbox.hidden = true;
  lightbox.innerHTML =
    '<div class="lightbox-backdrop" data-close="1"></div>' +
    '<figure class="lightbox-frame" role="dialog" aria-modal="true" aria-labelledby="lightbox-caption">' +
    '<button type="button" class="lightbox-close" data-close="1">Close</button>' +
    '<button type="button" class="lightbox-prev" aria-label="Previous image" hidden disabled>' +
    '<span aria-hidden="true">&#8249;</span></button>' +
    '<button type="button" class="lightbox-next" aria-label="Next image" hidden disabled>' +
    '<span aria-hidden="true">&#8250;</span></button>' +
    '<span class="lightbox-counter" role="status" aria-live="polite" aria-atomic="true"></span>' +
    '<img id="lightbox-img" alt="">' +
    '<figcaption id="lightbox-caption"></figcaption>' +
    '</figure>';
  document.body.appendChild(lightbox);

  const lightboxImg = lightbox.querySelector('#lightbox-img');
  const lightboxCaption = lightbox.querySelector('#lightbox-caption');
  const lightboxClose = lightbox.querySelector('.lightbox-close');
  const lightboxPrev = lightbox.querySelector('.lightbox-prev');
  const lightboxNext = lightbox.querySelector('.lightbox-next');
  const lightboxCounter = lightbox.querySelector('.lightbox-counter');

  let lightboxReturn = null;
  let currentZoom = null;

  function getVisibleZooms() {
    return [...document.querySelectorAll('.zoom')].filter((zoom) =>
      !zoom.closest('.hidden') && zoom.offsetParent !== null
    );
  }

  function renderLightbox(items, index) {
    const zoom = items[index];
    if (!zoom) return false;

    const image = zoom.querySelector('img');
    const src = zoom.getAttribute('data-full') || (image && image.getAttribute('src')) || '';
    if (!src) return false;

    const alt = (image && image.getAttribute('alt')) || '';
    const caption = zoom.getAttribute('data-caption') || alt;
    const canNavigate = items.length > 1;

    currentZoom = zoom;
    lightboxImg.alt = alt || caption || 'Rendered preview';
    lightboxImg.src = src;
    lightboxCaption.textContent = caption || alt || '';
    lightboxCounter.textContent = `${index + 1} / ${items.length}`;

    lightboxPrev.hidden = !canNavigate;
    lightboxPrev.disabled = !canNavigate;
    lightboxNext.hidden = !canNavigate;
    lightboxNext.disabled = !canNavigate;

    return true;
  }

  function openLightbox(zoom) {
    const items = getVisibleZooms();
    const index = items.indexOf(zoom);
    if (index === -1 || !renderLightbox(items, index)) return;

    closeSearchResults();
    lightboxReturn = zoom;
    lightbox.hidden = false;
    document.body.classList.add('lightbox-open');
    lightboxClose.focus({ preventScroll: true });
  }

  function closeLightbox() {
    if (lightbox.hidden) return;

    lightbox.hidden = true;
    lightboxImg.removeAttribute('src');
    document.body.classList.remove('lightbox-open');

    const trigger = lightboxReturn;
    lightboxReturn = null;
    currentZoom = null;

    if (trigger && trigger.isConnected && typeof trigger.focus === 'function') {
      trigger.focus({ preventScroll: true });
    }
  }

  function navigateLightbox(direction) {
    if (lightbox.hidden) return;

    // Refresh the gallery so navigation always respects the current filters.
    const items = getVisibleZooms();
    if (!items.length) {
      closeLightbox();
      return;
    }

    const current = items.indexOf(currentZoom);
    const index = current === -1
      ? (direction > 0 ? 0 : items.length - 1)
      : (current + direction + items.length) % items.length;

    renderLightbox(items, index);

    if (items.length <= 1) {
      lightboxClose.focus({ preventScroll: true });
    }
  }

  lightboxPrev.addEventListener('click', () => navigateLightbox(-1));
  lightboxNext.addEventListener('click', () => navigateLightbox(1));

  document.addEventListener('click', (ev) => {
    const zoom = ev.target.closest('.zoom');
    if (zoom) {
      ev.preventDefault();
      openLightbox(zoom);
      return;
    }
    if (ev.target.closest('[data-close]')) closeLightbox();
  });

  document.addEventListener('keydown', (ev) => {
    if (lightbox.hidden || ev.isComposing) return;

    switch (ev.key) {
      case 'Escape':
        ev.preventDefault();
        closeLightbox();
        break;

      case 'ArrowLeft':
        ev.preventDefault();
        navigateLightbox(-1);
        break;

      case 'ArrowRight':
        ev.preventDefault();
        navigateLightbox(1);
        break;

      case 'Tab': {
        // Keep keyboard focus within the modal while it is open.
        const controls = [lightboxClose, lightboxPrev, lightboxNext]
          .filter((btn) => !btn.hidden && !btn.disabled);
        const first = controls[0];
        const last = controls[controls.length - 1];
        const active = document.activeElement;

        if (!controls.includes(active)) {
          ev.preventDefault();
          (ev.shiftKey ? last : first).focus();
        } else if (ev.shiftKey && active === first) {
          ev.preventDefault();
          last.focus();
        } else if (!ev.shiftKey && active === last) {
          ev.preventDefault();
          first.focus();
        }
        break;
      }

      default:
        break;
    }
  });

  // Focus search with "/" without intercepting typing or modified shortcuts.
  if (search) {
    document.addEventListener('keydown', (ev) => {
      if (ev.key !== '/' || ev.ctrlKey || ev.metaKey || ev.altKey) return;
      if (ev.isComposing || ev.defaultPrevented || !lightbox.hidden) return;

      const active = document.activeElement;
      if (active && (
        active.tagName === 'INPUT' ||
        active.tagName === 'TEXTAREA' ||
        active.tagName === 'SELECT' ||
        active.isContentEditable
      )) return;

      ev.preventDefault();
      search.focus();
      search.select();
    });
  }

  const reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const showcaseVideos = [...document.querySelectorAll('.motion-card video')];
  showcaseVideos.forEach((video) => {
    video.muted = true;
    video.defaultMuted = true;
    video.playsInline = true;
    video.setAttribute('playsinline', '');
    if (reduceMotion) {
      video.removeAttribute('autoplay');
      video.pause();
    }
  });
  if (!reduceMotion && showcaseVideos.length) {
    const tryPlay = (video) => {
      const play = video.play();
      if (play && typeof play.catch === 'function') play.catch(() => {});
    };
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          const video = entry.target;
          if (entry.isIntersecting && entry.intersectionRatio >= 0.35) tryPlay(video);
          else video.pause();
        });
      }, { threshold: [0, 0.35, 0.7] });
      showcaseVideos.forEach((video) => io.observe(video));
    } else {
      showcaseVideos.forEach(tryPlay);
    }
  }

  // Mobile tables need a scroll container without changing native table layout.
  const narrowTables = window.matchMedia('(max-width: 820px)');
  const narrowChapters = window.matchMedia('(max-width: 768px)');
  const mobileMenu = window.matchMedia('(max-width: 900px)');
  const tableContainer = '.table-wrap, .table-scroll, .table-container';
  const scrollCues = new Map();

  function updateScrollCue(el) {
    const remaining = el.scrollWidth - el.clientWidth;
    const scrollable = el.clientWidth > 0 && remaining > 1;
    el.classList.toggle('can-scroll-left', scrollable && el.scrollLeft > 1);
    el.classList.toggle('can-scroll-right', scrollable && el.scrollLeft < remaining - 1);
  }

  function watchScrollCue(el) {
    if (scrollCues.has(el)) return;
    const update = () => updateScrollCue(el);
    el.classList.add('manual-scroll-cue');
    el.addEventListener('scroll', update, { passive: true });
    const observer = 'ResizeObserver' in window ? new ResizeObserver(update) : null;
    if (observer) {
      observer.observe(el);
      const table = el.querySelector('table');
      if (table) observer.observe(table);
    }
    scrollCues.set(el, { update, observer });
    update();
  }

  function unwatchScrollCue(el) {
    const entry = scrollCues.get(el);
    if (!entry) return;
    el.removeEventListener('scroll', entry.update);
    if (entry.observer) entry.observer.disconnect();
    el.classList.remove('manual-scroll-cue', 'can-scroll-left', 'can-scroll-right');
    scrollCues.delete(el);
  }

  function syncMobileScrollers() {
    if (narrowTables.matches) {
      document.querySelectorAll('main table').forEach((table) => {
        if (table.closest(tableContainer) || table.parentElement.closest('table')) return;
        const wrap = document.createElement('div');
        wrap.className = 'table-wrap manual-table-wrap';
        wrap.setAttribute('role', 'region');
        wrap.tabIndex = 0;
        const previous = table.previousElementSibling;
        const heading = previous && previous.matches('h2, h3, h4') ? previous : null;
        const caption = table.caption && table.caption.textContent.trim();
        const label = caption || (heading && heading.textContent.trim()) || 'Data';
        wrap.setAttribute('aria-label', `${label} table, scroll horizontally`);
        table.before(wrap);
        wrap.appendChild(table);
      });
      document.querySelectorAll(tableContainer).forEach((wrap) => {
        if (wrap.querySelector('table')) watchScrollCue(wrap);
      });
    } else {
      document.querySelectorAll(tableContainer).forEach(unwatchScrollCue);
      document.querySelectorAll('.manual-table-wrap').forEach((wrap) => {
        const table = wrap.querySelector('table');
        if (table) wrap.replaceWith(table);
      });
    }

    document.querySelectorAll('.chapters').forEach((nav) => {
      if (narrowChapters.matches) watchScrollCue(nav);
      else unwatchScrollCue(nav);
    });
  }

  function refreshScrollCues() {
    scrollCues.forEach(({ update }) => update());
  }

  function onMediaChange(query, handler) {
    if (query.addEventListener) query.addEventListener('change', handler);
    else query.addListener(handler);
  }

  syncMobileScrollers();
  onMediaChange(narrowTables, syncMobileScrollers);
  onMediaChange(narrowChapters, syncMobileScrollers);
  window.addEventListener('resize', refreshScrollCues, { passive: true });
  window.addEventListener('pageshow', refreshScrollCues);
  document.addEventListener('toggle', (ev) => {
    if (ev.target.open && narrowTables.matches) requestAnimationFrame(refreshScrollCues);
  }, true);
  if (document.fonts) document.fonts.ready.then(refreshScrollCues);

  // The existing click handler remains the sole owner of Menu toggling.
  if (menuBtn && sidebar) {
    const isMenuOpen = () => mobileMenu.matches && sidebar.classList.contains('open');
    const syncMenuState = () => {
      menuBtn.setAttribute('aria-expanded', String(isMenuOpen()));
    };

    function dismissMenu(restoreFocus = false) {
      if (!isMenuOpen()) return;
      sidebar.classList.remove('open');
      syncMenuState();
      if (restoreFocus) menuBtn.focus({ preventScroll: true });
    }

    syncMenuState();
    new MutationObserver(syncMenuState).observe(sidebar, {
      attributes: true,
      attributeFilter: ['class']
    });

    menuBtn.addEventListener('click', (ev) => {
      syncMenuState();
      if (!isMenuOpen()) return;
      closeSearchResults();
      // Keyboard and assistive-technology activation should reach the links directly.
      if (ev.detail === 0) {
        const first = sidebar.querySelector('a.active, a[aria-current="location"]') || sidebar.querySelector('a[href]');
        if (first) first.focus();
      }
    });

    function dismissOutsideMenu(ev) {
      if (!isMenuOpen() || menuBtn.contains(ev.target) || sidebar.contains(ev.target)) return;
      dismissMenu();
    }

    document.addEventListener('pointerdown', dismissOutsideMenu, true);
    document.addEventListener('click', dismissOutsideMenu);
    document.addEventListener('focusin', dismissOutsideMenu);
    document.addEventListener('keydown', (ev) => {
      if (ev.key !== 'Escape' || ev.isComposing || ev.defaultPrevented || !lightbox.hidden || !isMenuOpen()) return;
      ev.preventDefault();
      dismissMenu(true);
    });

    onMediaChange(mobileMenu, () => {
      sidebar.classList.remove('open');
      syncMenuState();
    });
  }
})();

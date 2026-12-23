(function () {
  'use strict';

  const search = document.getElementById('manual-search');
  const sidebar = document.getElementById('sidebar');
  const menuBtn = document.getElementById('menu-btn');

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
        if (search) search.value = '';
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

  const lightbox = document.createElement('div');
  lightbox.id = 'lightbox';
  lightbox.className = 'lightbox';
  lightbox.hidden = true;
  lightbox.innerHTML =
    '<div class="lightbox-backdrop" data-close="1"></div>' +
    '<figure class="lightbox-frame" role="dialog" aria-modal="true" aria-labelledby="lightbox-caption">' +
    '<button type="button" class="lightbox-close" data-close="1">Close</button>' +
    '<img id="lightbox-img" alt="">' +
    '<figcaption id="lightbox-caption"></figcaption>' +
    '</figure>';
  document.body.appendChild(lightbox);
  const lightboxImg = lightbox.querySelector('#lightbox-img');
  const lightboxCaption = lightbox.querySelector('#lightbox-caption');
  let lightboxReturn = null;

  function openLightbox(src, alt, caption) {
    closeSearchResults();
    lightboxReturn = document.activeElement;
    lightboxImg.src = src;
    lightboxImg.alt = alt || caption || 'Rendered preview';
    lightboxCaption.textContent = caption || alt || '';
    lightbox.hidden = false;
    document.body.classList.add('lightbox-open');
    const closeBtn = lightbox.querySelector('.lightbox-close');
    if (closeBtn) closeBtn.focus();
  }

  function closeLightbox() {
    if (lightbox.hidden) return;
    lightbox.hidden = true;
    lightboxImg.removeAttribute('src');
    document.body.classList.remove('lightbox-open');
    if (lightboxReturn && typeof lightboxReturn.focus === 'function') lightboxReturn.focus();
  }

  document.addEventListener('click', (ev) => {
    const zoom = ev.target.closest('.zoom');
    if (zoom) {
      ev.preventDefault();
      const image = zoom.querySelector('img');
      const src = zoom.getAttribute('data-full') || (image && image.getAttribute('src')) || '';
      const alt = (image && image.getAttribute('alt')) || '';
      const caption = zoom.getAttribute('data-caption') || alt;
      if (src) openLightbox(src, alt, caption);
      return;
    }
    if (ev.target.closest('[data-close]')) closeLightbox();
  });

  document.addEventListener('keydown', (ev) => {
    if (!lightbox.hidden && ev.key === 'Escape') {
      ev.preventDefault();
      closeLightbox();
    }
  });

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
})();

(function () {
  const search = document.getElementById("manual-search");
  const sidebar = document.getElementById("sidebar");
  const menuBtn = document.getElementById("menu-btn");

  function copyText(text, btn) {
    const done = () => {
      const old = btn.textContent;
      btn.textContent = "Copied";
      setTimeout(() => { btn.textContent = old; }, 1200);
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
    } else {
      fallback();
    }
    function fallback() {
      const area = document.createElement("textarea");
      area.value = text;
      document.body.appendChild(area);
      area.select();
      try { document.execCommand("copy"); } catch (err) { /* local file fallback */ }
      area.remove();
      done();
    }
  }

  document.querySelectorAll("pre").forEach((pre) => {
    if (pre.querySelector(".copy-btn")) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "copy-btn";
    btn.textContent = "Copy";
    const command = pre.textContent.trim();
    pre.dataset.copy = command;
    btn.addEventListener("click", () => copyText(pre.dataset.copy, btn));
    pre.appendChild(btn);
  });

  if (menuBtn && sidebar) {
    menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
    sidebar.addEventListener("click", (ev) => {
      if (ev.target.tagName === "A") sidebar.classList.remove("open");
    });
  }

  const page = (location.pathname.split("/").pop() || "index.html").toLowerCase();
  document.querySelectorAll(".chapters a").forEach((link) => {
    const href = (link.getAttribute("href") || "").toLowerCase();
    link.classList.toggle("active", href === page || (page === "" && href === "index.html"));
  });

  const tocLinks = [...document.querySelectorAll("#sidebar a[href^='#']")];
  const tocTargets = tocLinks
    .map((a) => document.querySelector(a.getAttribute("href")))
    .filter(Boolean);
  function syncActive() {
    if (!tocTargets.length) return;
    const mark = window.scrollY + 120;
    let current = tocTargets[0];
    tocTargets.forEach((sec) => {
      if (sec.offsetTop <= mark) current = sec;
    });
    tocLinks.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#${current.id}`));
  }
  window.addEventListener("scroll", syncActive, { passive: true });
  window.addEventListener("resize", syncActive);
  syncActive();

  function filterCatalog(rootSel, emptySel, chipSel) {
    const root = document.querySelector(rootSel);
    if (!root) return;
    const empty = document.querySelector(emptySel);
    const chips = document.querySelector(chipSel);
    let activeCat = "all";

    function apply() {
      const q = ((search && search.value) || "").trim().toLowerCase();
      const items = [...root.querySelectorAll("[data-cat]")];
      let shown = 0;
      items.forEach((el) => {
        const catOk = q || activeCat === "all" || el.getAttribute("data-cat") === activeCat;
        const textOk = !q || el.textContent.toLowerCase().includes(q);
        const on = catOk && textOk;
        el.classList.toggle("hidden", !on);
        if (on) shown += 1;
        if (q && on) {
          el.querySelectorAll("details.snippet").forEach((d) => { d.open = true; });
        }
      });
      if (empty) empty.classList.toggle("hidden", shown > 0);
      if (chips) {
        chips.querySelectorAll("[data-cat]").forEach((btn) => {
          const id = btn.getAttribute("data-cat");
          btn.classList.toggle("active", q ? id === "all" : id === activeCat);
        });
      }
    }

    if (chips) {
      chips.addEventListener("click", (ev) => {
        const btn = ev.target.closest("[data-cat]");
        if (!btn) return;
        activeCat = btn.getAttribute("data-cat");
        if (search) search.value = "";
        apply();
        filterPage("");
      });
    }
    if (search) search.addEventListener("input", apply);
    apply();
  }

  function filterPage(q) {
    const query = (q || "").trim().toLowerCase();
    document.querySelectorAll("main section, main .hero, main article.visual, main article.scene").forEach((el) => {
      el.classList.remove("hit");
      if (!query) return;
      if (el.textContent.toLowerCase().includes(query)) el.classList.add("hit");
    });
  }

  if (search) {
    search.addEventListener("input", () => filterPage(search.value));
  }

  filterCatalog("#visual-catalog", "#visual-empty", "#visual-filters");
  filterCatalog("#scene-catalog", "#scene-empty", "#scene-filters");
  filterCatalog("#cli-catalog", "#cli-empty", "#cli-filters");

  const lightbox = document.createElement("div");
  lightbox.id = "lightbox";
  lightbox.className = "lightbox";
  lightbox.hidden = true;
  lightbox.innerHTML =
    '<div class="lightbox-backdrop" data-close="1"></div>' +
    '<figure class="lightbox-frame" role="dialog" aria-modal="true" aria-labelledby="lightbox-caption">' +
    '<button type="button" class="lightbox-close" data-close="1">Close</button>' +
    '<img id="lightbox-img" alt="">' +
    '<figcaption id="lightbox-caption"></figcaption>' +
    "</figure>";
  document.body.appendChild(lightbox);
  const lightboxImg = lightbox.querySelector("#lightbox-img");
  const lightboxCaption = lightbox.querySelector("#lightbox-caption");
  let lightboxReturn = null;

  function openLightbox(src, alt, caption) {
    lightboxReturn = document.activeElement;
    lightboxImg.src = src;
    lightboxImg.alt = alt || caption || "Rendered preview";
    lightboxCaption.textContent = caption || alt || "";
    lightbox.hidden = false;
    document.body.classList.add("lightbox-open");
    const closeBtn = lightbox.querySelector(".lightbox-close");
    if (closeBtn) closeBtn.focus();
  }

  function closeLightbox() {
    if (lightbox.hidden) return;
    lightbox.hidden = true;
    lightboxImg.removeAttribute("src");
    document.body.classList.remove("lightbox-open");
    if (lightboxReturn && typeof lightboxReturn.focus === "function") lightboxReturn.focus();
  }

  document.addEventListener("click", (ev) => {
    const zoom = ev.target.closest(".zoom");
    if (zoom) {
      ev.preventDefault();
      const image = zoom.querySelector("img");
      const src = zoom.getAttribute("data-full") || (image && image.getAttribute("src")) || "";
      const alt = (image && image.getAttribute("alt")) || "";
      const caption = zoom.getAttribute("data-caption") || alt;
      if (src) openLightbox(src, alt, caption);
      return;
    }
    if (ev.target.closest("[data-close]")) closeLightbox();
  });

  document.addEventListener("keydown", (ev) => {
    if (!lightbox.hidden && ev.key === "Escape") {
      ev.preventDefault();
      closeLightbox();
    }
  });

  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const showcaseVideos = [...document.querySelectorAll(".motion-card video")];
  showcaseVideos.forEach((video) => {
    video.muted = true;
    video.defaultMuted = true;
    video.playsInline = true;
    video.setAttribute("playsinline", "");
    if (reduceMotion) {
      video.removeAttribute("autoplay");
      video.pause();
    }
  });
  if (!reduceMotion && showcaseVideos.length) {
    const tryPlay = (video) => {
      const play = video.play();
      if (play && typeof play.catch === "function") play.catch(() => {});
    };
    if ("IntersectionObserver" in window) {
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

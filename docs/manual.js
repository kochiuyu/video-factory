(function () {
  const VISUALS = [
    { id: "title_card", cat: "core", stages: "1", fields: "Centered title and kicker", notes: "Unstaged en / zh / zh_hk." },
    { id: "definition_card", cat: "core", stages: "2", fields: "formula or formula_tex, optional gloss_*", notes: "s1_* and s2_*." },
    { id: "two_column", cat: "core", stages: "3", fields: "left_*, right_*", notes: "s1_* … s3_*." },
    { id: "formula", cat: "core", stages: "2", fields: "formula or formula_tex, optional gloss_*", notes: "s1_* and s2_*." },
    { id: "takeaway", cat: "core", stages: "3", fields: "q1_*, q2_* required in EN / 简 / 繁", notes: "s1_* … s3_*." },
    { id: "example", cat: "core", stages: "3", fields: "setup_* and result_* (falls back to left_* / right_*)", notes: "s1_* … s3_*." },
    { id: "three_column", cat: "core", stages: "3", fields: "col1_*, col2_*, col3_*", notes: "s1_* … s3_*." },
    { id: "big_number", cat: "core", stages: "1", fields: "number (or formula), unit_*, caption_*", notes: "Unstaged speech." },
    { id: "module_open", cat: "core", stages: "1", fields: "Unit title plus item1_* … item4_*", notes: "Used on {MODULE}-IN. Beat kicker_* replaces OPEN." },
    { id: "module_close", cat: "core", stages: "1", fields: "Claim panel plus next_*", notes: "Used on {MODULE}-OUT. next_label_* can replace NEXT." },
    { id: "steps", cat: "tables", stages: "3, or 4–5 with step4/step5", fields: "step1_* … step3_*; optional step4_*/step5_*; optional ex1_* … ex5_*", notes: "layout: rows draws 1–3 steps as full-width rows. layout: calculation with exactly four steps paints the third row as the strong panel. Portrait paints 1–3 steps as rows." },
    { id: "payoff_matrix", cat: "tables", stages: "up to 5", fields: "row_player_*, col_player_*, row1_* row2_*, col1_* col2_*, c11 c12 c21 c22, optional note_*, highlight: c12", notes: "s1_* … s5_*." },
    { id: "table_grid", cat: "tables", stages: "3", fields: "rows 2–4, cols 2 or 3, row*_*, col*_*, c11…; optional footer_*, stamp_*, highlight, fmts, reveal: cols", notes: "s1_* … s3_*." },
    { id: "series", cat: "tables", stages: "3; reveal can change the count", fields: "row1/row2, col1–col6, c11–c26, optional footer, optional tag_*", notes: "Default: stage 2 fills row 1, stage 3 fills row 2 and the footer. reveal: cells keeps 3 stages. reveal: row_cells is one stage per row-1 cell. reveal: first_row is row 1, footer, then row 2." },
    { id: "pair", cat: "tables", stages: "3", fields: "left_* / right_* titles; left lc* cells; right rc*; optional footer_*, highlight, fmts", notes: "Stages: left table, right table, mark." },
    { id: "rank_line", cat: "charts", stages: "3", fields: "3–6 values; order, mark, labels, span, break, footer_*", notes: "Written values → ordered line → marked chips and footer." },
    { id: "freq_bars", cat: "charts", stages: "3", fields: "2–6 bars; counts, labels, mark, footer_*", notes: "Labels → bars and counts → tallest gold + footer." },
    { id: "balance_line", cat: "charts", stages: "3", fields: "3–6 values, mean (aliases center, fulcrum), labels, left_*/right_*, footer_*", notes: "Values → mean fulcrum → left/right pulls + footer." },
    { id: "box_line", cat: "charts", stages: "3", fields: "3–8 values; optional q1/q3/median/span_*/break/fences/footer_*", notes: "Values → Q1 and Q3 → box, span, footer. fences opts into an outlier screen." },
    { id: "dev_bars", cat: "charts", stages: "3", fields: "3–6 values, mean, optional power 1–4, mark, values_b, signed_first, standardize, tag_*, footer_*", notes: "Deviation, square, cube, or fourth-power bars around the mean." },
    { id: "ratio_bars", cat: "charts", stages: "3", fields: "2–4 means and sds, labels, unit_*, mark, tag_*/tag1_*…tag3_*, footer_*", notes: "CV as a slice of each shop's own average." },
    { id: "quad_scatter", cat: "charts", stages: "3", fields: "xs/ys (3–8 points) or mode: ruler with r; optional means, labels, axes, mark, tag_*, footer_*", notes: "Scatter: points → mean cross-hairs → gold marks. Ruler: ruler → clouds → pin at r." },
    { id: "pair_chart", cat: "charts", stages: "3", fields: "left_*/right_* titles; left_bars / right_bars; optional notes and footer_*", notes: "Left histogram, right histogram, notes." },
    { id: "pair_box", cat: "charts", stages: "3", fields: "left_*/right_* names; lo/q1/med/q3/hi/flag; ticks; flag_from", notes: "Two boxplots on one shared scale." },
    { id: "pair_slope", cat: "charts", stages: "3", fields: "left_*/right_* titles; left_points / right_points; left_fit / right_fit; optional footer_*", notes: "Left Monday, right Monday, the tilt." },
    { id: "redraw", cat: "charts", stages: "3", fields: "left_*/right_* titles; chips l1_*…l3_* and r1_*…r3_*", notes: "Two handfuls; the second right chip turns gold on the last still." },
    { id: "turns", cat: "charts", stages: "3", fields: "days, hold (1-based grey day), optional footer_*", notes: "The row, the held day, the note." },
    { id: "shrink", cat: "charts", stages: "3", fields: "full and pulled bar lengths; optional unit_*, footer_*", notes: "The copy, the pull, the note." },
    { id: "mix", cat: "charts", stages: "3", fields: "gap_*, left_*, right_*, optional footer_*", notes: "The gap, the split, the note." },
    { id: "coin", cat: "charts", stages: "3", fields: "left_* chosen face, right_* drawn face, optional footer_*", notes: "Chosen, drawn, the note." },
    { id: "schematic_chart", cat: "charts", stages: "3", fields: "chart: histogram, scatter, boxplot, two_line, residual, guesses; axes and chart-specific fields", notes: "s1_* … s3_*." },
    { id: "dag", cat: "charts", stages: "3", fields: "nodes n1_id + n1_* … n5_*; edges; highlight; optional role_*", notes: "Nodes, edges, highlight + role." },
    { id: "whatis_title", cat: "whatis", stages: "1", fields: "title_*; optional source_*", notes: "Opt-in. Unstaged speech. Centred question." },
    { id: "whatis_definition", cat: "whatis", stages: "1", fields: "sentence_*", notes: "One sentence in large navy type. Not a formula box." },
    { id: "whatis_example", cat: "whatis", stages: "1", fields: "body_*, stamp_*", notes: "stamp_* is required." },
    { id: "whatis_contrast", cat: "whatis", stages: "1, or 2+ authored s-stages", fields: "what_*, not_*", notes: "What it is, then What it is not. Authored s1… stages can raise the still count." },
    { id: "whatis_takeaway", cat: "whatis", stages: "1", fields: "rule_*", notes: "One rule in large navy type." },
    { id: "still_image", cat: "still", stages: "1", fields: "image (.jpg/.jpeg/.png in the repo), title_*; optional kicker_*, caption_* or footer_*", notes: "One still. Do not use s1_*. Art is contained, not cropped." },
    { id: "animated", cat: "anim", stages: "one spoken line per motion", fields: "scene plus scene parameters; s1_* …", notes: "Manim silent movie. Not a slide still. 36 registered scene names." }
  ];

  const CATS = [
    ["all", "All visuals"],
    ["core", "Core cards"],
    ["tables", "Tables / steps / matrices"],
    ["charts", "Charts & quantitative"],
    ["whatis", "What-is cards"],
    ["still", "Still image"],
    ["anim", "Animated / Manim"]
  ];

  const catalog = document.getElementById("visual-catalog");
  const chips = document.getElementById("visual-filters");
  const empty = document.getElementById("visual-empty");
  const search = document.getElementById("manual-search");
  const sidebar = document.getElementById("sidebar");
  const menuBtn = document.getElementById("menu-btn");
  let activeCat = "all";

  function renderChips() {
    const searching = Boolean((search.value || "").trim());
    chips.innerHTML = CATS.map(([id, label]) => {
      const on = searching ? id === "all" : id === activeCat;
      return `<button type="button" class="chip${on ? " active" : ""}" data-cat="${id}">${label}</button>`;
    }).join("");
  }

  function matches(item, q) {
    if (activeCat !== "all" && item.cat !== activeCat) return false;
    if (!q) return true;
    const hay = `${item.id} ${item.cat} ${item.stages} ${item.fields} ${item.notes}`.toLowerCase();
    return hay.includes(q);
  }

  function renderCatalog() {
    const q = (search.value || "").trim().toLowerCase();
    const rows = VISUALS.filter((item) => {
      if (q) {
        const hay = `${item.id} ${item.cat} ${item.stages} ${item.fields} ${item.notes}`.toLowerCase();
        return hay.includes(q);
      }
      return matches(item, q);
    });
    catalog.innerHTML = rows.map((item) => `
      <article class="card" data-visual="${item.id}">
        <h3><code>${item.id}</code></h3>
        <div class="meta">${item.cat} · stages: ${item.stages}</div>
        <p><strong>On-screen fields.</strong> ${item.fields}</p>
        <p>${item.notes}</p>
      </article>
    `).join("");
    empty.classList.toggle("hidden", rows.length > 0);
  }

  function filterPage(q) {
    const query = q.trim().toLowerCase();
    document.querySelectorAll("main section, main .hero").forEach((el) => {
      el.classList.remove("hit");
      if (!query) return;
      if (el.textContent.toLowerCase().includes(query)) el.classList.add("hit");
    });
    document.querySelectorAll("#sidebar a").forEach((link) => {
      link.classList.remove("hidden");
    });
  }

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
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "copy-btn";
    btn.textContent = "Copy";
    const command = pre.textContent.trim();
    pre.dataset.copy = command;
    btn.addEventListener("click", () => copyText(pre.dataset.copy, btn));
    pre.appendChild(btn);
  });

  chips.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-cat]");
    if (!btn) return;
    activeCat = btn.getAttribute("data-cat");
    search.value = "";
    renderChips();
    renderCatalog();
    filterPage("");
  });

  search.addEventListener("input", () => {
    renderChips();
    renderCatalog();
    filterPage(search.value);
  });

  menuBtn.addEventListener("click", () => sidebar.classList.toggle("open"));
  sidebar.addEventListener("click", (ev) => {
    if (ev.target.tagName === "A") sidebar.classList.remove("open");
  });

  const links = [...document.querySelectorAll("#sidebar a")];
  const sections = links.map((a) => document.querySelector(a.getAttribute("href"))).filter(Boolean);
  function syncActive() {
    const mark = window.scrollY + 96;
    let current = sections[0];
    sections.forEach((sec) => {
      if (sec.offsetTop <= mark) current = sec;
    });
    links.forEach((a) => a.classList.toggle("active", a.getAttribute("href") === `#${current.id}`));
  }
  window.addEventListener("scroll", syncActive, { passive: true });
  window.addEventListener("resize", syncActive);
  syncActive();

  renderChips();
  renderCatalog();
})();

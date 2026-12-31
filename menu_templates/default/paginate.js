// Splits the list into pages, then orders the pages for reading or for folding.
// Headings always stay with their wines. Result: window.menuResult (also posted to the parent).
(async () => {
  const root = document.documentElement;
  const sheets = document.getElementById("sheets");
  const imposition = document.body.dataset.imposition; // reading | fold | spreads
  const folded = document.body.dataset.folded === "true";
  await Promise.allSettled([...document.fonts].map((f) => f.load()));

  const sections = [...document.getElementById("list").content.querySelectorAll("section")].map(
    (s) =>
      [...s.querySelectorAll(".group")].map((g, i) => ({
        head: [...(i === 0 ? [s.querySelector("h2")] : []), ...g.querySelectorAll("h3")],
        country: g.querySelector("h3"),
        rows: [...g.querySelectorAll(".row")],
      })),
  );

  const newPage = () => {
    const page = document.createElement("div");
    page.className = "page";
    const body = page.appendChild(document.createElement("div"));
    body.className = "body";
    return page;
  };

  // A frame that isn't displayed yet measures everything as 0, so wait until it is.
  const probe = newPage();
  sheets.append(probe);
  while (!probe.firstChild.clientHeight) await new Promise((r) => setTimeout(r, 50));

  /**
   * Fill pages. "whole" keeps short sections together, "groups" keeps countries together.
   * "fill" is how much of each page may be used.
   */
  function layout(policy, fill = 1) {
    sheets.replaceChildren();
    const pages = [];
    let body;
    const open = () => {
      const page = newPage();
      pages.push(page);
      sheets.append(page);
      body = page.firstChild;
    };
    const fits = () => {
      const last = body.lastElementChild;
      return last.offsetTop + last.offsetHeight <= body.clientHeight * fill + 1;
    };
    const add = (els) => {
      body.append(...els);
      if (fits()) return true;
      els.forEach((e) => e.remove());
      return false;
    };
    /** Add here or on a new page; false if it is longer than a page. */
    const addWhole = (els) => {
      if (add(els)) return true;
      if (!body.childElementCount) return false;
      const before = body;
      open();
      if (add(els)) return true;
      pages.pop().remove();
      body = before;
      return false;
    };
    /** Row by row, never leaving one wine alone beside a heading or after a page break. */
    const addRows = ({ head, country, rows }) => {
      const units = rows.length < 4 ? [rows] : [rows.slice(0, 2), ...rows.slice(2, -2).map((r) => [r]), rows.slice(-2)];
      units.forEach((unit, i) => {
        const els = i === 0 ? [...head, ...unit] : unit;
        if (add(els)) return;
        if (body.childElementCount) open();
        if (i > 0 && country) {
          const again = country.cloneNode(true);
          again.insertAdjacentHTML("beforeend", ' <span class="more">(המשך)</span>');
          body.append(again);
        }
        body.append(...els);
      });
    };

    open();
    for (const groups of sections) {
      const all = groups.flatMap((g) => [...g.head, ...g.rows]);
      if (policy === "whole" ? addWhole(all) : add(all)) continue;
      for (const g of groups) {
        const els = [...g.head, ...g.rows];
        if (policy === "rows" ? add(els) : addWhole(els)) continue;
        addRows(g);
      }
    }
    return pages;
  }

  /** Move the second half of the longest page to a page of its own. False if nothing can move. */
  function splitLongest(pages) {
    const size = (p) => p.firstChild.childElementCount;
    const longest = pages.reduce((a, b) => (size(b) > size(a) ? b : a));
    const items = [...longest.firstChild.children];
    const isRow = (e) => e?.classList.contains("row");
    // Before a heading if possible, else between two wines. Never between a heading and its wine.
    const cuts = items.map((_, i) => i).filter((i) => i > 0 && isRow(items[i - 1]));
    const headings = cuts.filter((i) => !isRow(items[i]));
    const middle = (from) =>
      from.reduce((a, b) => (Math.abs(b - items.length / 2) < Math.abs(a - items.length / 2) ? b : a));
    if (!cuts.length) return false;
    const page = newPage();
    page.firstChild.append(...items.slice(middle(headings.length ? headings : cuts)));
    pages.splice(pages.indexOf(longest) + 1, 0, page);
    return true;
  }

  const POLICIES = ["whole", "groups", "rows"];
  const set = (fit, lead) => {
    root.style.setProperty("--fit", fit);
    root.style.setProperty("--lead", lead);
  };
  /** Pages including the cover. A folded booklet always has a multiple of 4. */
  const total = (n) => (folded ? Math.ceil((n + 1) / 4) * 4 : n + 1);

  // Shrink the text by up to 10%, but only if that saves pages.
  let fit = 1;
  const pagesAt = (f) => {
    set(f, 1);
    return Math.min(...POLICIES.map((p) => total(layout(p).length)));
  };
  let count = pagesAt(1);
  for (const smaller of [0.98, 0.96, 0.94, 0.92, 0.9]) {
    if (count <= (folded ? 4 : 2)) break;
    const n = pagesAt(smaller);
    if (n < count) {
      count = n;
      fit = smaller;
      break;
    }
  }

  // A little smaller still, if that keeps countries and short sections in one piece.
  const inOnePiece = (f) => {
    set(f, 1);
    return POLICIES.slice(0, 2).some((p) => layout(p).length <= count - 1);
  };
  fit = [fit, fit - 0.02, fit - 0.04].find((f) => f >= 0.9 && inOnePiece(f)) ?? fit;

  // Then open up the lines as far as the pages allow, so the text fills them.
  const room = count - 1;
  const widest = (policy) => {
    for (let lead = folded ? 2 : 1.45; lead > 1; lead -= 0.05) {
      set(fit, lead);
      if (layout(policy).length <= room) return lead;
    }
    set(fit, 1);
    return layout(policy).length <= room ? 1 : 0;
  };
  const leads = POLICIES.map(widest);
  // Keep sections or countries together unless that costs much of the space between lines.
  const pick = leads.findIndex((l) => l > 0 && l >= Math.max(...leads) * 0.9);
  const policy = POLICIES[pick];
  set(fit, leads[pick]);
  // Still too short for a booklet: end the pages earlier rather than leave some of them empty.
  let fill = 1;
  let filled = layout(policy).length;
  for (let f = 0.95; folded && filled < room && f > 0.05; f -= 0.05) {
    const n = layout(policy, f).length;
    if (n > room) break;
    if (n > filled) [fill, filled] = [f, n];
  }
  const content = layout(policy, fill); // last, because every layout moves the same rows
  while (content.length < room && splitLongest(content));

  const cover = newPage();
  cover.firstChild.replaceWith(document.getElementById("cover").content.cloneNode(true));
  const pages = [cover, ...content];
  while (pages.length < count) pages.push(newPage());

  // Fold order, right to left: outside of a sheet is [last, first], inside is [second, one before last].
  let order = pages.map((p) => [p]);
  if (imposition !== "reading") {
    order = [];
    for (let a = 0, b = pages.length - 1; a < b; a += 2, b -= 2) {
      order.push([pages[b], pages[a]], [pages[a + 1], pages[b - 1]]);
    }
    if (imposition === "fold") order = order.flat().map((p) => [p]);
  }
  sheets.replaceChildren(
    ...order.map((side) => {
      const sheet = document.createElement("div");
      sheet.className = "sheet";
      sheet.append(...side);
      return sheet;
    }),
  );

  const result = { pages: pages.length, blank: pages.length - content.length - 1, fit: Number(fit.toFixed(2)) };
  window.menuResult = result;

  if (window.parent !== window) {
    let width = 0;
    const show = () => {
      if (window.innerWidth === width) return;
      width = window.innerWidth;
      sheets.style.zoom = 1;
      sheets.style.zoom = Math.min(1, (width - 20) / (sheets.querySelector(".sheet").offsetWidth + 16));
      window.parent.postMessage({ type: "menu-preview", height: Math.ceil(sheets.getBoundingClientRect().height), ...result }, "*");
    };
    show();
    window.addEventListener("resize", show);
  }
})();

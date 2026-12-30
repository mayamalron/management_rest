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

  /** Fill pages. "whole" keeps short sections together, "groups" keeps countries together. */
  function layout(policy) {
    sheets.replaceChildren();
    const pages = [];
    let body;
    const open = () => {
      const page = newPage();
      pages.push(page);
      sheets.append(page);
      body = page.firstChild;
    };
    const fits = () => body.scrollHeight <= body.clientHeight + 1;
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

  const total = (n) => (folded ? Math.ceil((n + 1) / 4) * 4 : n + 1); // with the cover
  const setFit = (fit) => root.style.setProperty("--fit", fit);

  /** The nicest layout with the fewest pages at this text size. */
  function best(fit) {
    setFit(fit);
    const options = ["whole", "groups", "rows"].map((policy) => ({ policy, fit, n: layout(policy).length }));
    const cost = Math.min(...options.map((o) => total(o.n)));
    return { ...options.find((o) => total(o.n) === cost), cost };
  }

  // Shrink the text by up to 10%, but only if that saves pages.
  let choice = best(1);
  for (const fit of [0.98, 0.96, 0.94, 0.92, 0.9]) {
    if (choice.cost <= (folded ? 4 : 2)) break;
    const smaller = best(fit);
    if (smaller.cost < choice.cost) {
      choice = smaller;
      break;
    }
  }
  setFit(choice.fit);
  const content = layout(choice.policy);

  const cover = newPage();
  cover.firstChild.replaceWith(document.getElementById("cover").content.cloneNode(true));
  const pages = [cover, ...content];
  while (pages.length < choice.cost) pages.push(newPage());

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

  const result = { pages: pages.length, blank: pages.length - content.length - 1, fit: choice.fit };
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

import { createMenuCard, createDetailPhoto } from './menu-card.mjs?v=layout-r1';
import { HomeView } from './home.mjs?v=layout-r1';
import { money } from "./api.mjs?v=customer-p4-r5";
import { state } from "./state.mjs?v=customer-p4-r5";

// Category headings in the grid are a tablet/desktop feature; phones keep one list.
const wideLayout = window.matchMedia("(min-width: 768px)");
const PREFERRED_CATEGORIES = ["Makanan", "Minuman", "Camilan"];

/** Categories present in the catalog: the usual three first, then the rest in catalog order. */
export function categoryOrder() {
  const available = [...new Set(state.menu.map((item) => item.category))];
  return [
    ...PREFERRED_CATEGORIES.filter((name) => available.includes(name)),
    ...available.filter((name) => !PREFERRED_CATEGORIES.includes(name)),
  ];
}

function renderMenu() {
  const query = document.querySelector("#search").value.toLowerCase();
  const filtered = state.menu.filter(
    (item) =>
      (state.category === "Semua" || item.category === state.category) &&
      item.name.toLowerCase().includes(query),
  );
  const grid = document.querySelector("#menuGrid");
  document.querySelector("#menuCount").textContent = `${filtered.length} Menu`;
  grid.replaceChildren();

  if (!filtered.length) {
    const empty = document.createElement("div");
    empty.className = "col-12 text-center py-5 text-secondary";
    empty.textContent = "Menu tidak ditemukan.";
    grid.append(empty);
    return;
  }

  const grouped = state.category === "Semua" && wideLayout.matches;
  const items = grouped
    ? categoryOrder().flatMap((category) => filtered.filter((item) => item.category === category))
    : filtered;
  let currentCategory = null;

  items.forEach((item, index) => {
    if (grouped && item.category !== currentCategory) {
      currentCategory = item.category;
      grid.append(groupTitle(currentCategory, items.filter((entry) => entry.category === currentCategory).length));
    }
    const column = document.createElement("div");
    column.className = "col-6";
    column.append(createMenuCard(item, { eager: index < 2 }));
    grid.append(column);
  });
}

function groupTitle(category, count) {
  const title = document.createElement("h3");
  title.className = "col-12 menu-group-title";
  const total = document.createElement("span");
  total.textContent = `· ${count} menu`;
  title.append(category, " ", total);
  return title;
}

function renderCategories() {
  const categories = ["Semua", ...categoryOrder()];
  const counts = (category) =>
    category === "Semua" ? state.menu.length : state.menu.filter((item) => item.category === category).length;
  // Phone/tablet chips and the desktop sidebar share the same buttons and handler.
  for (const [selector, className] of [["#categories", "category-chip"], ["#categorySidebar", "category-link"]]) {
    const container = document.querySelector(selector);
    if (!container) continue;
    container.replaceChildren();
    categories.forEach((category) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = className + (category === state.category ? " active" : "");
      button.setAttribute("aria-pressed", String(category === state.category));
      button.dataset.category = category;
      const count = document.createElement("span");
      count.className = "category-count";
      count.textContent = counts(category);
      button.append(category, count);
      container.append(button);
    });
  }
}

/** Switch to the menu screen filtered to one category (used by the home category tiles). */
export function showCategory(category) {
  state.category = category;
  document.querySelector("#search").value = "";
  renderCategories();
  renderMenu();
  window.location.hash = "#menu";
}

export function openItem(id, line = null) {
  state.editingLine = line?.id || null;
  state.chosen = state.menu.find((item) => item.id === id);
  if (!state.chosen) {
    return;
  }
  document.querySelector("#modalTitle").textContent = state.chosen.name;
  document.querySelector("#itemBasePrice").textContent = money(state.chosen.price);
  document.querySelector("#modalDescription").textContent = state.chosen.description || "";
  const modalImage = document.querySelector("#modalImage");
  modalImage.replaceChildren();
  modalImage.append(createDetailPhoto(state.chosen));

  const body = document.querySelector("#modalBody");
  body.replaceChildren();
  state.chosen.variants.forEach((group) => {
    const section = document.createElement("div");
    section.className = "choice-section mb-3";
    const title = document.createElement("label");
    title.className = "form-label fw-semibold small d-flex align-items-center gap-2";
    title.textContent = group.name;
    const requirement = document.createElement("span");
    requirement.className = `badge ${group.required ? "bg-success-subtle text-success" : "bg-light text-secondary"}`;
    requirement.textContent = group.required ? "Wajib pilih" : "Opsional";
    title.append(requirement);
    section.append(title);

    const chips = document.createElement("div");
    chips.className = "variant-chips";
    group.options.forEach((option) => {
      const row = document.createElement("div");
      row.className = "option-row mb-2 d-flex align-items-center gap-2";
      const input = document.createElement("input");
      input.className = "form-check-input variant-choice";
      input.type = "radio";
      input.name = `group-${group.id}`;
      input.value = option.id;
      input.required = group.required;
      input.setAttribute("aria-label", option.name);
      input.checked = group.required && group.options[0].id === option.id;
      input.dataset.price = option.price_adjustment;
      const label = document.createElement("label");
      label.className = "form-check-label small";
      label.textContent =
        `${option.name} ` +
        (Number(option.price_adjustment)
          ? `+${money(option.price_adjustment)}`
          : "");
      row.append(input, label);
      row.addEventListener("click", (event) => {
        if (event.target !== input) {
          input.click();
        }
      });
      chips.append(row);
    });
    section.append(chips);
    if (group.required) {
      section.querySelector(".variant-choice").checked = true;
    }
    body.append(section);
  });

  if (state.chosen.addons.length) {
    const section = document.createElement("div");
    section.className = "choice-section mb-3";
    const title = document.createElement("label");
    title.className = "form-label fw-semibold small d-flex align-items-center gap-2";
    title.innerHTML = 'Tambahan <span class="badge bg-light text-secondary">Opsional</span>';
    section.append(title);
    state.chosen.addons.forEach((addon) => {
      const row = document.createElement("div");
      row.className = "option-row mb-2 d-flex align-items-center gap-2";
      const input = document.createElement("input");
      input.className = "form-check-input addon-choice";
      input.type = "checkbox";
      input.value = addon.id;
      input.setAttribute("aria-label", addon.name);
      input.dataset.price = addon.price;
      const label = document.createElement("label");
      label.className = "form-check-label small";
      const addonName = document.createElement("span");
      addonName.textContent = addon.name;
      const addonPrice = document.createElement("strong");
      addonPrice.className = "accent";
      addonPrice.textContent = `+${money(addon.price)}`;
      label.append(addonName, addonPrice);
      row.append(input, label);
      row.addEventListener("click", (event) => {
        if (event.target !== input) {
          input.click();
        }
      });
      section.append(row);
    });
    body.append(section);
  }

  const noteLabel = document.createElement("label");
  noteLabel.className = "form-label kitchen-label";
  noteLabel.htmlFor = "itemNote";
  noteLabel.textContent = "Catatan untuk dapur (opsional)";
  const note = document.createElement("textarea");
  note.id = "itemNote";
  note.className = "form-control kitchen-note";
  note.maxLength = 500;
  note.rows = 2;
  note.placeholder = "Sambal dipisah, ya.";
  note.value = line?.note || "";
  const row = document.createElement("div");
  row.className = "item-quantity-row";
  const stepper = document.createElement("div");
  stepper.className = "item-stepper";
  const quantity = document.createElement("input");
  quantity.id = "itemQty";
  quantity.type = "number";
  quantity.min = "1";
  quantity.step = "1";
  quantity.max = "99";
  quantity.value = line?.quantity || 1;
  quantity.setAttribute("aria-label", "Jumlah porsi");
  const less = document.createElement("button"), more = document.createElement("button");
  less.type = more.type = "button";
  less.textContent = "−"; more.textContent = "+";
  less.setAttribute("aria-label","Kurangi porsi"); more.setAttribute("aria-label","Tambah porsi");
  stepper.append(less,quantity,more);
  const total = document.createElement("strong");
  total.className = "accent item-total";
  row.append(stepper, total);
  body.append(noteLabel,note,row);
  if (line) {
    body.querySelectorAll(".variant-choice").forEach(input => input.checked = line.variant_ids.includes(Number(input.value)));
    body.querySelectorAll(".addon-choice").forEach(input => input.checked = line.addon_ids.includes(Number(input.value)));
  }
  const updateTotal = () => {
    const count = Number(quantity.value);
    const extra = [...body.querySelectorAll("input:checked")].reduce((sum,input)=>sum+Number(input.dataset.price||0),0);
    const value = (Number(state.chosen.price)+extra) * (Number.isFinite(count) ? count : 0);
    total.textContent = money(value);
    less.disabled = count <= 1;
    more.disabled = count >= 99;
    document.querySelector("#itemFooterTotal").textContent = `${count || 0} porsi · Total ${money(value)}`;
    document.querySelector("#confirmAdd").textContent = line ? "Simpan pilihan" : "Tambah ke keranjang";
  };
  less.onclick = () => { quantity.value = Math.max(1,Number(quantity.value)-1); updateTotal(); };
  more.onclick = () => { quantity.value = Math.min(99,Number(quantity.value)+1); updateTotal(); };
  body.onchange = updateTotal;
  quantity.addEventListener("input",updateTotal);
  updateTotal();

  bootstrap.Modal.getOrCreateInstance(
    document.querySelector("#itemModal"),
  ).show();
}

export function bindMenu() {
  document.querySelector("#search").addEventListener("input", renderMenu);
  const selectCategory = (event) => {
    const button = event.target.closest("button[data-category]");
    if (!button) {
      return;
    }
    state.category = button.dataset.category;
    renderCategories();
    renderMenu();
  };
  document.querySelector("#categories").addEventListener("click", selectCategory);
  document.querySelector("#categorySidebar")?.addEventListener("click", selectCategory);
  wideLayout.addEventListener("change", renderMenu);
  document.querySelector("#menuGrid").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-menu-id]");
    if (button) {
      openItem(Number(button.dataset.menuId));
    }
  });
}

export function renderCatalog() {
  renderCategories();
  renderMenu();
  new HomeView({ state, openItem, showCategory, categoryOrder }).render();
}

import { createFoodVisual } from './menu-card.mjs?v=layout-r1';
import { money } from "./api.mjs?v=customer-p4-r5";

/**
 * Renders the home screen from the loaded catalog: hero with its featured dish,
 * category tiles and favourites. Menu actions are injected to avoid a circular import.
 * Tablet/desktop-only parts are hidden on phones by responsive.css.
 */
export class HomeView {
  static #favoriteCount = 6; // responsive.css shows 2 on phones and more on wider screens

  #state;
  #openItem;
  #showCategory;
  #categoryOrder;

  constructor({ state, openItem, showCategory, categoryOrder }) {
    this.#state = state;
    this.#openItem = openItem;
    this.#showCategory = showCategory;
    this.#categoryOrder = categoryOrder;
  }

  render() {
    this.renderHero();
    this.renderCategoryTiles();
    this.renderFavorites();
  }

  renderHero() {
    const hero = document.querySelector("#homeHero");
    const featured = this.#state.menu.find((item) => item.image_url) || this.#state.menu[0];
    hero.replaceChildren();
    if (!featured) return;
    hero.append(createFoodVisual(featured, { eager: true }), this.#featureCard(featured));
  }

  renderCategoryTiles() {
    const container = document.querySelector("#homeCategories");
    container.replaceChildren();
    for (const category of this.#categoryOrder()) {
      const items = this.#state.menu.filter((item) => item.category === category);
      const sample = items.find((item) => item.image_url) || items[0];
      const tile = document.createElement("a");
      tile.className = "home-category-tile";
      tile.href = "#menu";
      tile.addEventListener("click", (event) => {
        event.preventDefault();
        this.#showCategory(category);
      });
      const name = document.createElement("strong");
      name.textContent = category;
      const count = document.createElement("small");
      count.textContent = `${items.length} menu`;
      tile.append(createFoodVisual(sample), name, count);
      container.append(tile);
    }
  }

  renderFavorites() {
    const favorites = document.querySelector("#homeFavorites");
    favorites.replaceChildren();
    this.#state.menu.slice(0, HomeView.#favoriteCount).forEach((item) => {
      const card = this.#menuLink(item, "favorite-card");
      const name = document.createElement("strong");
      name.textContent = item.name;
      card.append(createFoodVisual(item), name);
      favorites.append(card);
    });
    if (!this.#state.menu.length) favorites.textContent = "Menu belum tersedia.";
  }

  #featureCard(item) {
    const card = document.createElement("div");
    card.className = "home-hero__feature";
    const text = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = item.name;
    const price = document.createElement("span");
    price.textContent = money(item.price);
    text.append(name, price);
    const order = this.#menuLink(item, "btn btn-primary-app");
    order.textContent = "Pesan +";
    order.setAttribute("aria-label", `Pesan ${item.name}`);
    card.append(text, order);
    return card;
  }

  /** Link that switches to the menu screen and opens the item's options. */
  #menuLink(item, className) {
    const link = document.createElement("a");
    link.href = "#menu";
    link.className = className;
    link.addEventListener("click", () => this.#openItem(item.id));
    return link;
  }
}

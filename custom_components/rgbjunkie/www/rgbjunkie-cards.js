/**
 * Dashboard cards for RGBJunkie. The integration loads this file by itself.
 *
 *   type: custom:rgbjunkie-card           picture, on/off, brightness, and pickers
 *   type: custom:rgbjunkie-gallery-card   a wall of pictures, tap one to use it
 *
 * Both take `device`: the Lights3D desk, one of its devices, HUD, or a HUD panel.
 */

// While it starts, Home Assistant replaces the page's list of custom elements. A
// card made before that is lost, and the dashboard says it does not exist.
await customElements.whenDefined("home-assistant");

const DOMAIN = "rgbjunkie";
const USE_DESK_EFFECT = "Use desk effect";
const KINDS = {
  effect: { one: "Effect", many: "Effects", icon: "mdi:palette" },
  scene: { one: "Scene", many: "Scenes", icon: "mdi:image-multiple" },
  theme: { one: "Theme", many: "Themes", icon: "mdi:monitor-dashboard" },
};
/** Translation keys of the select entities, and what each one picks. */
const SELECT_KINDS = {
  effect: "effect",
  device_effect: "effect",
  scene: "scene",
  hud_scene: "scene",
  hud_theme: "theme",
};
const SEARCH_FROM = 13;

// ---------------------------------------------------------------- Home Assistant

/** The entities of one RGBJunkie device, by what they do. */
function findParts(hass, deviceId) {
  const device = hass.devices?.[deviceId];
  if (!device) return null;
  const parts = {
    id: deviceId,
    name: device.name_by_user || device.name || "RGBJunkie",
    isHud: String(device.model || "").startsWith("HUD"),
    selects: {},
    ownGallery: true,
  };
  let isOurs = false;
  for (const entity of Object.values(hass.entities)) {
    if (entity.device_id !== deviceId || entity.platform !== DOMAIN) continue;
    isOurs = true;
    const id = entity.entity_id;
    const domain = id.split(".")[0];
    if (domain === "light") parts.light = id;
    else if (domain === "image") parts.image = id;
    else if (domain === "media_player") parts.gallery = id;
    else if (domain === "switch" && entity.translation_key === "paused") parts.paused = id;
    else if (domain === "select" && SELECT_KINDS[entity.translation_key]) {
      parts.selects[SELECT_KINDS[entity.translation_key]] = id;
    }
  }
  if (!isOurs) return null;
  if (!parts.gallery && device.via_device_id) {
    // A Lights3D device has no gallery of its own. It uses the desk's effects.
    const desk = Object.values(hass.entities).find(
      (entity) =>
        entity.device_id === device.via_device_id &&
        entity.platform === DOMAIN &&
        entity.entity_id.startsWith("media_player.")
    );
    parts.gallery = desk?.entity_id;
    parts.ownGallery = false;
  }
  parts.kinds = Object.keys(KINDS).filter((kind) => parts.selects[kind]);
  return parts;
}

/** `findParts`, again only when Home Assistant's devices or entities change. */
class PartsFinder {
  get(hass, deviceId) {
    if (
      this._devices !== hass.devices ||
      this._entities !== hass.entities ||
      this._deviceId !== deviceId
    ) {
      this._devices = hass.devices;
      this._entities = hass.entities;
      this._deviceId = deviceId;
      this._parts = findParts(hass, deviceId);
    }
    return this._parts;
  }
}

function ourDevices(hass) {
  const ids = new Set();
  for (const entity of Object.values(hass?.entities || {})) {
    if (entity.platform === DOMAIN && entity.device_id) ids.add(entity.device_id);
  }
  const order = ["Lights3D Desk", "HUD", "HUD Panel", "Lights3D Device"];
  const rank = (id) => order.indexOf(hass.devices[id]?.model) + 1 || order.length + 1;
  return [...ids].filter((id) => hass.devices[id]).sort((a, b) => rank(a) - rank(b));
}

const isUsable = (state) => !!state && state.state !== "unavailable";

/** Home Assistant already shows the error, so only stop it from going further. */
async function call(hass, domain, service, data, entityId) {
  try {
    await hass.callService(domain, service, data, { entity_id: entityId });
  } catch (err) {
    console.debug("RGBJunkie card:", err);
  }
}

/** The picture of what is on now. `key` changes only when the picture does. */
function currentPicture(hass, parts) {
  const gallery = parts.ownGallery && hass.states[parts.gallery];
  if (isUsable(gallery) && gallery.attributes.entity_picture) {
    const url = gallery.attributes.entity_picture;
    return { url: hass.hassUrl(url), key: url };
  }
  const image = hass.states[parts.image];
  if (isUsable(image) && image.attributes.entity_picture) {
    // This address gets a new token every few minutes for the same picture.
    const url = image.attributes.entity_picture;
    return { url: hass.hassUrl(`${url}&state=${image.state}`), key: parts.image + image.state };
  }
  return null;
}

// ---------------------------------------------------------------- Page helpers

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key.includes("-") || key === "role") node.setAttribute(key, value);
    else node[key] = value;
  }
  node.append(...children);
  return node;
}

const icon = (name) => el("ha-icon", { icon: name });

function iconButton(name, label, onclick) {
  return el("button", { class: "round", type: "button", title: label, "aria-label": label, onclick }, [
    icon(name),
  ]);
}

function setIcon(button, name, label) {
  button.firstChild.icon = name;
  button.title = label;
  button.setAttribute("aria-label", label);
}

/** The same name always gets the same colors, for things without a picture. */
function nameColors(name) {
  let hash = 0;
  for (const char of name) hash = (hash * 31 + char.codePointAt(0)) % 360;
  return `linear-gradient(135deg, hsl(${hash} 55% 38%), hsl(${(hash + 70) % 360} 60% 24%))`;
}

const BASE_CSS = `
  :host { display: block; height: 100%; }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  ha-card { height: 100%; overflow: hidden; display: flex; flex-direction: column; }
  button { font: inherit; color: inherit; border: 0; background: none; padding: 0; cursor: pointer; }
  button:focus-visible, select:focus-visible, input:focus-visible {
    outline: 2px solid var(--primary-color); outline-offset: 2px;
  }
  .message { padding: 24px 16px; text-align: center; color: var(--secondary-text-color); }
`;

// ---------------------------------------------------------------- Picture wall

const GRID_CSS = `
  :host { display: flex; flex-direction: column; min-height: 0; }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  button { font: inherit; color: inherit; border: 0; background: none; padding: 0; cursor: pointer; }
  button:focus-visible, input:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
  .bar { display: flex; flex-wrap: wrap; gap: 8px; padding-bottom: 12px; }
  .tabs { display: flex; gap: 4px; }
  .tabs button {
    padding: 0 14px; height: 36px; border-radius: 18px; color: var(--secondary-text-color);
  }
  .tabs button[aria-pressed="true"] {
    background: var(--primary-color); color: var(--text-primary-color, #fff);
  }
  .search {
    flex: 1 1 120px; min-width: 0; height: 36px; padding: 0 14px; border-radius: 18px;
    border: 1px solid var(--divider-color); background: transparent;
    color: var(--primary-text-color); font: inherit;
  }
  .scroll { overflow-y: auto; min-height: 0; flex: 1 1 auto; max-height: var(--wall-height, none); }
  .wall {
    display: grid; gap: 8px; padding: 3px;
    grid-template-columns: repeat(auto-fill, minmax(min(var(--tile, 112px), 45%), 1fr));
  }
  .tile {
    position: relative; aspect-ratio: 4 / 3; border-radius: 10px; overflow: hidden;
    background: #14161c; text-align: start;
  }
  .tile img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
  .hud .tile img { object-fit: contain; padding-bottom: 24px; }
  .tile span {
    position: absolute; inset: auto 0 0 0; padding: 14px 8px 6px; color: #fff;
    font-size: 12px; line-height: 1.25; white-space: nowrap; overflow: hidden;
    text-overflow: ellipsis; background: linear-gradient(transparent, rgba(0, 0, 0, .8));
  }
  .tile[aria-pressed="true"] { box-shadow: 0 0 0 3px var(--primary-color); }
  .tile.busy { animation: busy .7s ease-in-out infinite alternate; }
  @keyframes busy { to { opacity: .45; } }
  @media (hover: hover) { .tile:hover img { filter: brightness(1.15); } }
  @media (prefers-reduced-motion: reduce) { .tile.busy { animation: none; opacity: .6; } }
  .message { padding: 24px 8px; text-align: center; color: var(--secondary-text-color); }
`;

class RgbjunkiePictureWall extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._items = [];
    this._loadId = 0;
    this._onReady = () => this._reload();
    this._tabs = el("div", { class: "tabs" });
    this._search = el("input", {
      class: "search",
      type: "search",
      placeholder: "Search",
      "aria-label": "Search",
      oninput: () => this._filter(),
    });
    this._bar = el("div", { class: "bar" }, [this._tabs, this._search]);
    this._wall = el("div", { class: "wall" });
    this._message = el("div", { class: "message", hidden: true });
    this.shadowRoot.append(
      el("style", { textContent: GRID_CSS }),
      this._bar,
      el("div", { class: "scroll" }, [this._wall, this._message])
    );
  }

  connectedCallback() {
    this._listen();
    // Pictures can change while the page was closed.
    if (this._hass) this._reload();
  }

  disconnectedCallback() {
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection = undefined;
  }

  /** Picture addresses stop working when Home Assistant restarts. */
  _listen() {
    if (!this.isConnected || this._connection === this._hass?.connection) return;
    this._connection?.removeEventListener("ready", this._onReady);
    this._connection = this._hass?.connection;
    this._connection?.addEventListener("ready", this._onReady);
  }

  update(hass, parts, kinds) {
    this._hass = hass;
    this._listen();
    const partsChanged = this._parts !== parts;
    this._parts = parts;
    if (partsChanged || this._kindsKey !== kinds.join()) {
      this._kindsKey = kinds.join();
      this._kinds = kinds;
      if (!kinds.includes(this._kind)) this._kind = kinds[0];
      this._wall.classList.toggle("hud", parts.isHud);
      this._drawTabs();
    }
    const select = hass.states[parts.selects[this._kind]];
    const options = select?.attributes.options;
    const usable = isUsable(hass.states[parts.gallery]);
    if (partsChanged || options !== this._options || usable !== this._usable) {
      this._options = options;
      this._usable = usable;
      this._reload();
    }
    if (this._current !== select?.state) {
      this._current = select?.state;
      this._mark();
    }
  }

  _drawTabs() {
    this._tabs.hidden = this._kinds.length < 2;
    this._tabs.replaceChildren(
      ...this._kinds.map((kind) =>
        el("button", {
          type: "button",
          textContent: KINDS[kind].many,
          "aria-pressed": String(kind === this._kind),
          onclick: () => {
            if (kind === this._kind) return;
            this._kind = kind;
            this._search.value = "";
            this._items = [];
            this._options = this._current = undefined;
            this._draw();
            this._drawTabs();
            this.update(this._hass, this._parts, this._kinds);
          },
        })
      )
    );
  }

  async _reload() {
    if (!this._parts || !this._kind) return;
    const loadId = ++this._loadId;
    const kind = this._kind;
    const options = this._options || [];
    let items;
    if (this._usable) {
      try {
        const folder = await this._hass.callWS({
          type: "media_player/browse_media",
          entity_id: this._parts.gallery,
          media_content_type: "folder",
          media_content_id: kind,
        });
        items = folder.children.map((row) => ({
          id: row.media_content_id,
          name: row.title,
          url: row.thumbnail,
        }));
        if (!this._parts.ownGallery && options.includes(USE_DESK_EFFECT)) {
          items.unshift({ name: USE_DESK_EFFECT });
        }
      } catch (err) {
        console.debug("RGBJunkie card:", err);
      }
    }
    if (loadId !== this._loadId) return;
    // Older apps have no pictures. The names still work.
    items ??= options.map((name) => ({ name }));
    if (JSON.stringify(items) === JSON.stringify(this._items) && items.length) return;
    this._items = items;
    this._draw();
  }

  _draw() {
    this._tiles = this._items.map((item) => {
      const tile = el(
        "button",
        { class: "tile", type: "button", title: item.name, onclick: () => this._pick(item, tile) },
        [el("span", { textContent: item.name })]
      );
      tile.style.background = item.url ? "" : nameColors(item.name);
      if (item.url) {
        tile.prepend(
          el("img", {
            loading: "lazy",
            decoding: "async",
            alt: "",
            onerror: (event) => {
              event.target.remove();
              tile.style.background = nameColors(item.name);
            },
            src: this._hass.hassUrl(item.url),
          })
        );
      }
      return tile;
    });
    this._wall.replaceChildren(...this._tiles);
    this._search.hidden = this._items.length < SEARCH_FROM;
    this._bar.hidden = this._search.hidden && this._tabs.hidden;
    this._mark();
    this._filter();
  }

  _mark() {
    this._tiles?.forEach((tile, index) =>
      tile.setAttribute("aria-pressed", String(this._items[index].name === this._current))
    );
  }

  _filter() {
    const words = this._search.value.trim().toLowerCase();
    let shown = 0;
    this._tiles.forEach((tile, index) => {
      tile.hidden = !this._items[index].name.toLowerCase().includes(words);
      if (!tile.hidden) shown += 1;
    });
    this._message.hidden = shown > 0;
    this._message.textContent = words ? "Nothing with that name." : "Nothing to show yet.";
  }

  async _pick(item, tile) {
    tile.classList.add("busy");
    if (this._parts.ownGallery && item.id !== undefined) {
      await call(
        this._hass,
        "media_player",
        "play_media",
        { media_content_type: this._kind, media_content_id: item.id },
        this._parts.gallery
      );
    } else {
      await call(
        this._hass,
        "select",
        "select_option",
        { option: item.name },
        this._parts.selects[this._kind]
      );
    }
    tile.classList.remove("busy");
  }
}

// ---------------------------------------------------------------- Shared by both cards

class RgbjunkieBaseCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._finder = new PartsFinder();
  }

  setConfig(config) {
    if (config.device !== undefined && typeof config.device !== "string") {
      throw new Error("device must be a device ID");
    }
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _render() {
    if (!this._hass || !this._config) return;
    const parts = this._config.device && this._finder.get(this._hass, this._config.device);
    if (!parts) {
      this._built = false;
      this.shadowRoot.replaceChildren(
        el("style", { textContent: BASE_CSS }),
        el("ha-card", {}, [
          el("div", {
            class: "message",
            textContent: this._config.device
              ? "This RGBJunkie device is not in Home Assistant anymore. Edit the card and pick another one."
              : "Edit this card and pick an RGBJunkie device.",
          }),
        ])
      );
      return;
    }
    if (!this._built) {
      this._built = true;
      this._build();
    }
    this._update(this._hass, parts);
  }

  _wallHeight(fallback) {
    // In a sections view the card can be resized, and then the pictures fill it.
    return typeof this._config.grid_options?.rows === "number" ? "none" : fallback;
  }

  static getStubConfig(hass) {
    return { device: ourDevices(hass)[0] ?? "" };
  }
}

// ---------------------------------------------------------------- Control card

const CONTROL_CSS = `
  .hero {
    position: relative; flex: 1 1 auto; min-height: 170px; overflow: hidden; color: #fff;
    background: #14161c; display: flex; flex-direction: column; justify-content: space-between;
  }
  .art, .glow { position: absolute; inset: 0; width: 100%; height: 100%; transition: filter .3s; }
  .art { object-fit: cover; }
  .glow { object-fit: cover; filter: blur(22px) brightness(.55); transform: scale(1.2); }
  .hud .art { object-fit: contain; }
  .hero::after {
    content: ""; position: absolute; inset: 0; pointer-events: none;
    background: linear-gradient(rgba(0,0,0,.45), transparent 35%, transparent 45%, rgba(0,0,0,.8));
  }
  .off .art, .off .glow { filter: grayscale(.8) brightness(.35); }
  .top, .bottom { position: relative; z-index: 1; display: flex; align-items: center; gap: 8px; padding: 12px; }
  .top { justify-content: space-between; }
  .bottom { align-items: flex-end; }
  .names { flex: 1; min-width: 0; text-shadow: 0 1px 3px rgba(0, 0, 0, .7); }
  .names div { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .device { font-size: 14px; font-weight: 500; min-width: 0; text-shadow: 0 1px 3px rgba(0, 0, 0, .7);
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .title { font-size: 20px; font-weight: 500; line-height: 1.3; }
  .kind { font-size: 12px; opacity: .85; }
  .round {
    width: 40px; height: 40px; border-radius: 50%; flex: none; display: grid; place-items: center;
    background: rgba(0, 0, 0, .45); color: #fff;
  }
  .round:disabled { opacity: .4; cursor: default; }
  .power[aria-pressed="true"] { background: var(--primary-color); color: var(--text-primary-color, #fff); }
  .body { padding: 14px 16px 16px; display: flex; flex-direction: column; gap: 12px; min-height: 0; overflow-y: auto; }
  .body > * { flex: none; }
  .pickers { display: flex; flex-direction: column; gap: 12px; }
  .row { display: flex; align-items: center; gap: 12px; min-height: 40px; }
  .row ha-icon { color: var(--secondary-text-color); flex: none; }
  .row output { width: 42px; text-align: end; font-variant-numeric: tabular-nums; }
  .row select {
    flex: 1; min-width: 0; height: 40px; padding: 0 10px; border-radius: 10px; font: inherit;
    color: var(--primary-text-color); border: 1px solid var(--divider-color);
    background: var(--card-background-color, #fff);
  }
  .slider {
    --fill: 0%; flex: 1; min-width: 0; height: 36px; margin: 0; border-radius: 10px; cursor: pointer;
    appearance: none; -webkit-appearance: none; overflow: hidden; touch-action: pan-y;
    background: linear-gradient(to right, var(--primary-color) var(--fill), var(--divider-color) var(--fill));
  }
  .slider::-webkit-slider-thumb {
    -webkit-appearance: none; width: 6px; height: 22px; border-radius: 3px; background: #fff;
    box-shadow: 0 0 3px rgba(0, 0, 0, .4);
  }
  .slider::-moz-range-thumb { width: 6px; height: 22px; border: 0; border-radius: 3px; background: #fff; }
  .slider::-moz-range-track { background: transparent; }
  .more {
    display: flex; align-items: center; justify-content: center; gap: 6px; height: 36px;
    border-radius: 10px; color: var(--primary-color); font-weight: 500;
  }
  rgbjunkie-picture-wall { --wall-height: 340px; }
`;

class RgbjunkieCard extends RgbjunkieBaseCard {
  _build() {
    this._glow = el("img", { class: "glow", alt: "", hidden: true });
    this._art = el("img", { class: "art", alt: "", hidden: true });
    this._pictureKey = undefined;
    this._device = el("div", { class: "device" });
    this._title = el("div", { class: "title" });
    this._kindLabel = el("div", { class: "kind" });
    this._power = iconButton("mdi:power", "Turn on", () =>
      call(this._hass, "light", this._isOn ? "turn_off" : "turn_on", {}, this._parts.light)
    );
    this._power.classList.add("power");
    this._previous = iconButton("mdi:skip-previous", "Previous", () => this._step("select_previous"));
    this._next = iconButton("mdi:skip-next", "Next", () => this._step("select_next"));
    this._pause = iconButton("mdi:pause", "Pause", () =>
      call(this._hass, "switch", "toggle", {}, this._parts.paused)
    );
    this._hero = el("div", { class: "hero" }, [
      this._glow,
      this._art,
      el("div", { class: "top" }, [this._device, this._power]),
      el("div", { class: "bottom" }, [
        el("div", { class: "names" }, [this._kindLabel, this._title]),
        this._previous,
        this._pause,
        this._next,
      ]),
    ]);

    this._percent = el("output");
    this._slider = el("input", {
      class: "slider",
      type: "range",
      min: 1,
      max: 100,
      "aria-label": "Brightness",
      oninput: () => {
        this._sliding = true;
        this._showPercent(Number(this._slider.value));
      },
      onchange: async () => {
        const percent = Number(this._slider.value);
        await call(this._hass, "light", "turn_on", { brightness_pct: percent }, this._parts.light);
        this._sliding = false;
        this._render();
      },
    });
    this._brightness = el("div", { class: "row" }, [
      icon("mdi:brightness-6"),
      this._slider,
      this._percent,
    ]);
    this._pickers = el("div", { class: "pickers" });
    this._pickerParts = undefined;
    this._more = el("button", { class: "more", type: "button", onclick: () => this._toggleWall() });
    this._body = el("div", { class: "body" }, [this._brightness, this._pickers, this._more]);
    this._wall = undefined;
    this._card = el("ha-card", {}, [this._hero, this._body]);
    this.shadowRoot.replaceChildren(
      el("style", { textContent: BASE_CSS + CONTROL_CSS }),
      this._card
    );
  }

  _update(hass, parts) {
    this._parts = parts;
    const light = hass.states[parts.light];
    const usable = isUsable(light);
    this._isOn = light?.state === "on";
    this._card.classList.toggle("hud", parts.isHud);
    this._card.classList.toggle("off", !this._isOn);
    this._device.textContent = this._config.name || parts.name;

    // The picture shows the effect, or the theme on a panel, or the scene on HUD.
    this._mainKind = ["effect", "theme", "scene"].find((kind) => parts.selects[kind]);
    const main = hass.states[parts.selects[this._mainKind]];
    const hasMain = isUsable(main) && main.state !== "unknown";
    const app = parts.isHud ? "HUD" : "Lights3D";
    this._title.textContent = !usable
      ? `${app} is not connected`
      : hasMain
        ? main.state
        : `No ${KINDS[this._mainKind]?.one.toLowerCase() ?? "effect"} yet`;
    this._kindLabel.textContent = usable
      ? this._isOn
        ? (KINDS[this._mainKind]?.one ?? "")
        : "Off"
      : "";
    this._showPicture(usable ? currentPicture(hass, parts) : null);

    this._power.disabled = !usable;
    this._power.setAttribute("aria-pressed", String(this._isOn));
    setIcon(this._power, "mdi:power", this._isOn ? "Turn off" : "Turn on");
    this._previous.disabled = this._next.disabled = !isUsable(main);
    const paused = hass.states[parts.paused];
    this._pause.hidden = !paused;
    this._pause.disabled = !isUsable(paused);
    if (paused?.state === "on") setIcon(this._pause, "mdi:play", "Resume");
    else setIcon(this._pause, "mdi:pause", "Pause");

    this._body.hidden = !usable;
    this._brightness.hidden = !parts.light;
    if (!this._sliding) {
      const level = light?.attributes.brightness;
      this._showPercent(this._isOn && level ? Math.max(1, Math.round((level / 255) * 100)) : 0);
    }
    this._updatePickers(hass, parts);

    const kinds = parts.kinds;
    this._more.hidden = !kinds.length;
    if (this._moreKey !== `${kinds}${!!this._wall}`) {
      this._moreKey = `${kinds}${!!this._wall}`;
      const text = this._wall
        ? "Hide pictures"
        : `Browse ${kinds.map((kind) => KINDS[kind].many.toLowerCase()).join(" and ")}`;
      this._more.replaceChildren(
        icon(this._wall ? "mdi:chevron-up" : "mdi:view-grid"),
        document.createTextNode(text)
      );
      this._more.setAttribute("aria-expanded", String(!!this._wall));
    }
    this._wall?.update(hass, parts, kinds);
  }

  _showPercent(percent) {
    this._slider.value = percent;
    this._slider.style.setProperty("--fill", `${percent}%`);
    this._percent.textContent = percent ? `${percent}%` : "Off";
  }

  _showPicture(picture) {
    if (this._pictureKey === picture?.key) return;
    this._pictureKey = picture?.key;
    const show = (url) => {
      for (const image of [this._art, this._glow]) {
        image.hidden = !url || (image === this._glow && !this._parts.isHud);
        if (url) image.src = url;
      }
      this._hero.style.background = url ? "" : nameColors(this._title.textContent);
    };
    if (!picture) return show(null);
    // Keep the old picture up until the new one is here.
    const next = new Image();
    const isLatest = () => this._pictureKey === picture.key;
    next.onload = () => isLatest() && show(picture.url);
    next.onerror = () => isLatest() && show(null);
    next.src = picture.url;
  }

  _updatePickers(hass, parts) {
    if (this._pickerParts !== parts) {
      this._pickerParts = parts;
      this._selects = parts.kinds.map((kind) => {
        const select = el("select", {
          "aria-label": KINDS[kind].one,
          onchange: () =>
            call(hass, "select", "select_option", { option: select.value }, parts.selects[kind]),
        });
        return { kind, select };
      });
      this._pickers.replaceChildren(
        ...this._selects.map(({ kind, select }) =>
          el("div", { class: "row", title: KINDS[kind].one }, [icon(KINDS[kind].icon), select])
        )
      );
    }
    for (const row of this._selects) {
      const state = hass.states[parts.selects[row.kind]];
      const options = state?.attributes.options || [];
      const known = options.includes(state?.state);
      if (row.options !== options || row.known !== known) {
        row.options = options;
        row.known = known;
        row.select.replaceChildren(
          ...(known ? [] : [el("option", { value: "", textContent: `Pick a ${row.kind}`, disabled: true })]),
          ...options.map((name) => el("option", { value: name, textContent: name }))
        );
        row.state = undefined;
      }
      if (row.state !== state?.state) {
        row.state = state?.state;
        row.select.value = known ? state.state : "";
      }
      row.select.disabled = !isUsable(state);
    }
  }

  _step(service) {
    return call(this._hass, "select", service, { cycle: true }, this._parts.selects[this._mainKind]);
  }

  _toggleWall() {
    if (this._wall) {
      this._wall.remove();
      this._wall = undefined;
    } else {
      this._wall = el("rgbjunkie-picture-wall");
      this._body.append(this._wall);
    }
    this._render();
  }

  getCardSize() {
    return 7;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  static getConfigElement() {
    return document.createElement("rgbjunkie-card-editor");
  }
}

// ---------------------------------------------------------------- Gallery card

const GALLERY_CSS = `
  .head { padding: 14px 16px 0; font-size: 16px; font-weight: 500; }
  rgbjunkie-picture-wall { padding: 12px 13px 13px; flex: 1 1 auto; }
`;

class RgbjunkieGalleryCard extends RgbjunkieBaseCard {
  _build() {
    this._head = el("div", { class: "head" });
    this._wall = el("rgbjunkie-picture-wall");
    this._message = el("div", { class: "message", hidden: true });
    this.shadowRoot.replaceChildren(
      el("style", { textContent: BASE_CSS + GALLERY_CSS }),
      el("ha-card", {}, [this._head, this._wall, this._message])
    );
  }

  _update(hass, parts) {
    const { show, name } = this._config;
    const kinds = parts.kinds.includes(show) ? [show] : parts.kinds;
    this._head.textContent = name ?? parts.name;
    this._head.hidden = name === "";
    const usable = kinds.some((kind) => isUsable(hass.states[parts.selects[kind]]));
    this._wall.hidden = !usable;
    this._message.hidden = usable;
    this._message.textContent = `${parts.isHud ? "HUD" : "Lights3D"} is not connected`;
    this._wall.style.setProperty("--wall-height", this._wallHeight("420px"));
    this._wall.style.setProperty("--tile", this._config.size === "large" ? "180px" : "112px");
    if (usable) this._wall.update(hass, parts, kinds);
  }

  getCardSize() {
    return 9;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto", min_rows: 4 };
  }

  static getConfigElement() {
    return document.createElement("rgbjunkie-gallery-card-editor");
  }
}

// ---------------------------------------------------------------- Card settings

const DEVICE_FIELD = {
  name: "device",
  required: true,
  selector: { device: { filter: { integration: DOMAIN } } },
};
const NAME_FIELD = { name: "name", selector: { text: {} } };
const LABELS = {
  device: "Desk, device, or panel",
  name: "Title (optional)",
  show: "Show",
  size: "Picture size",
};

function choice(name, options) {
  return {
    name,
    selector: {
      select: {
        mode: "dropdown",
        options: Object.entries(options).map(([value, label]) => ({ value, label })),
      },
    },
  };
}

class RgbjunkieCardEditor extends HTMLElement {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  _schema() {
    return [DEVICE_FIELD, NAME_FIELD];
  }

  _defaults() {
    return {};
  }

  async _render() {
    if (!this._hass || !this._config) return;
    if (!this._form) {
      this._form = el("ha-form", {
        computeLabel: (field) => LABELS[field.name],
        "onvalue-changed": (event) => this._changed(event),
      });
      this.append(this._form);
      loadForm();
    }
    this._form.hass = this._hass;
    this._form.schema = this._schema();
    this._form.data = { ...this._defaults(), ...this._config };
  }

  _changed(event) {
    event.stopPropagation();
    const config = { ...event.detail.value };
    for (const [key, value] of Object.entries(this._defaults())) {
      if (config[key] === value) delete config[key];
    }
    if (!config.name) delete config.name;
    this.dispatchEvent(
      new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true })
    );
  }
}

class RgbjunkieGalleryCardEditor extends RgbjunkieCardEditor {
  _schema() {
    const kinds = this._hass && findParts(this._hass, this._config.device)?.kinds;
    const fields = [DEVICE_FIELD, NAME_FIELD, choice("size", { small: "Small", large: "Large" })];
    if (kinds?.length > 1) {
      const labels = Object.fromEntries(kinds.map((kind) => [kind, KINDS[kind].many]));
      fields.push(choice("show", { all: "Everything", ...labels }));
    }
    return fields;
  }

  _defaults() {
    return { size: "small", show: "all" };
  }
}

/** Home Assistant loads its form only when one of its own editors needs it. */
async function loadForm() {
  if (customElements.get("ha-form")) return;
  const helpers = await window.loadCardHelpers?.();
  const card = await helpers?.createCardElement({ type: "entities", entities: [] });
  await card?.constructor.getConfigElement?.();
}

// ---------------------------------------------------------------- Sign up

const ELEMENTS = {
  "rgbjunkie-picture-wall": RgbjunkiePictureWall,
  "rgbjunkie-card": RgbjunkieCard,
  "rgbjunkie-gallery-card": RgbjunkieGalleryCard,
  "rgbjunkie-card-editor": RgbjunkieCardEditor,
  "rgbjunkie-gallery-card-editor": RgbjunkieGalleryCardEditor,
};
if (!customElements.get("rgbjunkie-card")) {
  for (const [name, element] of Object.entries(ELEMENTS)) customElements.define(name, element);
  window.customCards = window.customCards || [];
  window.customCards.push(
    {
      type: "rgbjunkie-card",
      name: "RGBJunkie",
      description: "The picture, power, brightness, and effect of your desk, a device, or a HUD panel.",
      preview: true,
      documentationURL: "https://github.com/RGBJunkie/homeassistant-rgbjunkie#dashboard-cards",
    },
    {
      type: "rgbjunkie-gallery-card",
      name: "RGBJunkie Gallery",
      description: "Your effects, scenes, or themes as pictures. Tap one to use it.",
      preview: true,
      documentationURL: "https://github.com/RGBJunkie/homeassistant-rgbjunkie#dashboard-cards",
    }
  );
}

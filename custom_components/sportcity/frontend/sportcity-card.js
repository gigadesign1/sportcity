/* SportCity card: your upcoming bookings, and the class list to watch full classes.
 * type: custom:sportcity-card
 * entity: the "next class" sensor (default: found by itself)
 * max: how many bookings to show before "Toon alles" (default 2)
 */
const TZ = "Europe/Amsterdam";
const DAYS_AHEAD = 12;

// Pure helpers, separate from the drawing so they can be tested.
export const dayKey = (d) => new Intl.DateTimeFormat("sv-SE", { timeZone: TZ, dateStyle: "short" }).format(d);
export const clock = (iso) => new Date(iso).toLocaleTimeString("nl-NL", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
export const span = (c) => (c.end ? `${clock(c.start)}–${clock(c.end)}` : clock(c.start));
export const club = (name) => (name || "").replace(/^(Amsterdam|Rotterdam|Utrecht|Den Haag|Haarlem|Leiden|Groningen|Eindhoven|Breda|Dordrecht|Alkmaar|Amersfoort|Arnhem) (?=\S)/, "");
const fmt = (d, o) => d.toLocaleDateString("nl-NL", { timeZone: TZ, ...o });
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

export function dayName(iso, now, short) {
  const d = new Date(iso), k = dayKey(d);
  if (k === dayKey(now)) return "Vandaag";
  if (k === dayKey(new Date(+now + 864e5))) return "Morgen";
  return cap(fmt(d, short ? { weekday: "short", day: "numeric", month: "short" } : { weekday: "long", day: "numeric", month: "long" }));
}

export function countdown(iso, now) {
  const m = Math.round((new Date(iso) - now) / 6e4);
  if (m < 1) return "begint nu";
  if (m < 60) return `over ${m} min`;
  if (m < 24 * 60) return `over ${Math.floor(m / 60)} u${m % 60 ? ` ${m % 60} min` : ""}`;
  return "";
}

export function spotsText(c) {
  if (c.status === "CANCELED") return "Geannuleerd";
  if (c.status === "FULL" || c.spots === 0) return "Vol";
  if (c.spots == null) return "";
  return c.spots === 1 ? "Nog 1 plek" : `${c.spots} plekken vrij`;
}

// "Lijnbaan · May · Zaal 1", or "Lijnbaan (May) of Conradstraat (Rick)".
export function where(venues) {
  if (venues.length === 1) return [club(venues[0].name), venues[0].instructor, venues[0].room].filter(Boolean).join(" · ");
  return venues.map((v) => club(v.name) + (v.instructor ? ` (${v.instructor})` : "")).join(" of ");
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
// The start time, with the end time below it.
function times(c) {
  const e = el("div", "t", clock(c.start));
  if (c.end) e.append(el("span", "", clock(c.end)));
  return e;
}
function icon(name) {
  const e = document.createElement("ha-icon");
  e.setAttribute("icon", name);
  return e;
}

const CSS = `
:host{display:block;--sc:#f7b52c}
ha-card{overflow:hidden}
.top{display:flex;align-items:center;justify-content:space-between;padding:10px 12px 6px 16px}
.logo{font-weight:800;letter-spacing:.06em;font-size:16px}.logo i{color:var(--sc);font-style:normal}
.tabs{display:flex;background:rgba(127,127,127,.16);border-radius:18px;padding:3px}
button{font:inherit;color:inherit;background:none;border:0;cursor:pointer;padding:0}
button:focus-visible{outline:2px solid var(--sc);outline-offset:2px}
.tabs button{padding:6px 12px;border-radius:15px;font-size:13px}
.tabs button[aria-selected=true]{background:var(--sc);color:#1b1b1b;font-weight:600}
.hero{margin:2px 12px 4px;padding:9px 14px 10px;border-radius:12px;background:linear-gradient(120deg,#f7b52c,#f08a24);color:#1b1b1b}
.hero div{display:flex;justify-content:space-between;align-items:baseline;gap:12px}
.hero span{white-space:nowrap}.hero span:first-child{min-width:0;overflow:hidden;text-overflow:ellipsis}
.hero .n{font-size:19px;line-height:1.25;font-weight:700}.hero .n span+span{font-size:15px}
.hero .m{font-size:13px}
.hero.off{background:linear-gradient(120deg,#6b6b6b,#4a4a4a);color:#fff}.hero.off .n span:first-child{text-decoration:line-through}
.row{display:flex;align-items:center;gap:12px;padding:9px 16px;min-height:44px;box-sizing:border-box}
.row+.row{border-top:1px solid var(--divider-color,rgba(127,127,127,.2))}
.row.b{padding:3px 12px 3px 16px}
.more{flex:none;min-height:44px;padding:0 6px;font-size:13px;font-weight:600;color:var(--sc)}
.t{width:44px;flex:none;font-size:15px;font-weight:600}
.t span{display:block;font-size:13px;font-weight:400;color:var(--secondary-text-color)}
.x{flex:1;min-width:0}
.x div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.x .n{font-size:15px;font-weight:600}
.x .m{font-size:13px;color:var(--secondary-text-color)}
.p{font-size:12px;flex:none;color:var(--secondary-text-color);text-align:right}
.off .n{text-decoration:line-through}.bad{color:var(--error-color,#db4437)!important;font-weight:600}
.bell{flex:none;width:44px;height:44px;margin:-6px -10px -6px 0;border-radius:50%;display:grid;place-items:center;color:var(--secondary-text-color)}
.bell[aria-pressed=true]{color:var(--sc)}
.bar{display:flex;gap:6px;overflow-x:auto;padding:4px 16px 8px;scrollbar-width:none}.bar::-webkit-scrollbar{display:none}
.bar button{flex:none;padding:8px 12px;border-radius:16px;background:rgba(127,127,127,.14);font-size:13px;text-align:center}
.bar button[aria-pressed=true]{background:var(--sc);color:#1b1b1b;font-weight:600}
.bar button:disabled{opacity:.35;cursor:default}
.bar.days button{padding:5px 0;width:46px;border-radius:12px}.bar.days b{display:block;font-size:16px}
.list{max-height:340px;overflow-y:auto}
.row.clash{min-height:30px;padding:2px 16px;opacity:.55}
.clash .t,.clash .n,.clash .m,.clash .p{font-size:12px;font-weight:400}
.clash .x{display:flex;gap:8px}.clash .n{flex:none}.clash .m{min-width:0}
.clash .bell{height:36px;margin-block:-4px;--mdc-icon-size:18px}
.day{padding:10px 16px 2px;font-size:13px;font-weight:700;color:var(--sc)}
.star{--mdc-icon-size:14px;color:var(--sc);margin-left:5px;vertical-align:1px}
.list.fit .row{border-top:0;padding-block:5px}.list.fit .m{white-space:normal}
.msg{padding:14px 16px 18px;color:var(--secondary-text-color);font-size:14px;line-height:1.4}
.warn{padding:6px 16px 12px;font-size:12px;color:var(--secondary-text-color)}
`;

class SportCityCard extends HTMLElement {
  static getStubConfig() { return {}; }
  setConfig(config) {
    this._c = { max: 2, ...config };
    this._tab ??= "bookings";
    this._key = null;
  }
  set hass(hass) {
    this._hass = hass;
    const s = this._state();
    const key = `${s?.entity_id}|${s?.last_updated}|${s?.state}`;
    if (key !== this._key) { this._key = key; this._draw(); }
  }
  connectedCallback() { this._timer = setInterval(() => (this._tab === "classes" ? this._load() : this._draw()), 60000); }
  disconnectedCallback() { clearInterval(this._timer); }
  getCardSize() { return 3; }
  getGridOptions() { return { columns: 12, rows: "auto", min_columns: 6 }; }

  _state() {
    const all = this._hass?.states || {};
    if (this._c.entity) return all[this._c.entity];
    return Object.values(all).find((s) => s.entity_id.startsWith("sensor.") && s.attributes.bookings && s.attributes.venues && s.attributes.watched);
  }

  _draw() {
    if (!this._hass) return;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" }).innerHTML = `<style>${CSS}</style><ha-card><div class="top"><div class="logo">SPORTCITY<i>.</i></div><div class="tabs" role="tablist"></div></div><div class="body"></div></ha-card>`;
    }
    const tabs = [["bookings", "Boekingen"], ["classes", "Lessen"]].map(([id, text]) => {
      const b = el("button", "", text);
      b.setAttribute("role", "tab");
      b.setAttribute("aria-selected", String(this._tab === id));
      b.addEventListener("click", () => { this._tab = id; this._draw(); if (id === "classes") this._load(); });
      return b;
    });
    this.shadowRoot.querySelector(".tabs").replaceChildren(...tabs);
    const body = this.shadowRoot.querySelector(".body"), s = this._state();
    if (!s || s.state === "unavailable") {
      body.replaceChildren(el("div", "msg", "SportCity is nu niet beschikbaar in Home Assistant."));
      return;
    }
    const scroll = [...body.querySelectorAll(".bar,.list")].map((e) => [e.scrollLeft, e.scrollTop]);
    body.replaceChildren(...(this._tab === "bookings" ? this._bookings(s) : this._classes(s)));
    [...body.querySelectorAll(".bar,.list")].forEach((e, i) => { if (scroll[i]) [e.scrollLeft, e.scrollTop] = scroll[i]; });
  }

  _bookings(s) {
    const now = new Date();
    const list = s.attributes.bookings.filter((b) => new Date(b.end || b.start) > now);
    if (!list.length) return [el("div", "msg", "Je hebt geen lessen geboekt. Boek een les in de SportCity-app, dan verschijnt hij hier vanzelf.")];
    const out = [], max = Math.max(1, Number(this._c.max) || 2), first = list[0], off = first.status === "CANCELED";
    const line = (cls, left, right) => { const e = el("div", cls); e.append(el("span", "", left), el("span", "", right)); return e; };
    const hero = el("div", off ? "hero off" : "hero");
    hero.append(
      line("n", first.name, `${dayName(first.start, now, true)} ${span(first)}`),
      line("m", [club(first.venue) || "Club nog onbekend", first.room, first.instructor].filter(Boolean).join(" · "), off ? "Geannuleerd" : countdown(first.start, now)),
    );
    out.push(hero);
    for (const b of this._all ? list.slice(1) : list.slice(1, max)) {
      const gone = b.status === "CANCELED", d = new Date(b.start), row = el("div", gone ? "row b off" : "row b"), x = el("div", "x");
      x.append(el("div", "n", b.name), el("div", "m", `${fmt(d, { weekday: "short", day: "numeric" })} · ${span(b)} · ${club(b.venue) || "Club nog onbekend"}`));
      row.append(x);
      if (gone) row.append(el("div", "p bad", "Geannuleerd"));
      out.push(row);
    }
    if (list.length > max) {
      const more = el("button", "more", this._all ? "Toon minder" : `Toon alles (${list.length})`);
      more.setAttribute("aria-expanded", String(!!this._all));
      more.addEventListener("click", () => { this._all = !this._all; this._draw(); });
      // In the second line, so that it takes no height and stays in place.
      if (out[1]) out[1].append(more);
      else { const row = el("div", "row b"); row.append(el("div", "x"), more); out.push(row); }
    }
    if (s.attributes.schedule_ok === false) out.push(el("div", "warn", "Het rooster van SportCity is nu niet bereikbaar. Annuleringen kunnen verouderd zijn."));
    return out;
  }

  async _load() {
    const ask = (this._ask = (this._ask || 0) + 1);
    this._error = null;
    try {
      this._venues ??= await this._hass.callWS({ type: "sportcity/venues" });
      if (!this._venue) {
        const picks = await this._hass.callWS({ type: "sportcity/recommend" });
        if (ask !== this._ask) return;
        this._picks = picks;
        this._draw();
        return;
      }
      this._day ??= dayKey(new Date());
      const list = await this._hass.callWS({ type: "sportcity/classes", venue_id: this._venue, day: this._day });
      if (ask !== this._ask) return; // another club or day was chosen in the meantime
      this._list = list;
    } catch {
      if (ask !== this._ask) return;
      this._list = this._picks = null;
      this._error = "Het rooster van SportCity is nu niet bereikbaar.";
    }
    this._draw();
  }
  _pick(change) { Object.assign(this, change, { _list: null }); this._draw(); this._load(); }

  _classes(s) {
    const now = new Date(), out = [], watched = new Set(s.attributes.watched || []);
    const booked = new Set(s.attributes.bookings.map((b) => b.id));
    const chip = (on, act) => { const b = el("button"); b.setAttribute("aria-pressed", String(on)); b.addEventListener("click", act); return b; };
    if (this._venues) {
      const clubs = el("div", "bar");
      const fit = chip(!this._venue, () => this._pick({ _venue: null }));
      fit.textContent = "Voor jou";
      clubs.append(fit);
      for (const v of this._venues) { const b = chip(v.id === this._venue, () => this._pick({ _venue: v.id })); b.textContent = club(v.name); clubs.append(b); }
      const days = el("div", "bar days");
      for (let i = 0; i <= DAYS_AHEAD; i++) {
        const d = new Date(+now + i * 864e5), k = dayKey(d), b = this._venue ? chip(k === this._day, () => this._pick({ _day: k })) : chip(false, () => this._jump(k));
        if (!this._venue) b.disabled = !this._picks?.some((c) => dayKey(new Date(c.start)) === k);
        b.append(el("span", "", i ? fmt(d, { weekday: "short" }) : "nu"), el("b", "", fmt(d, { day: "numeric" })));
        days.append(b);
      }
      out.push(clubs, days);
    }
    if (this._error) return [...out, el("div", "msg", this._error)];
    if (!this._venue) return [...out, this._forYou(now)];
    if (!this._list) return [...out, el("div", "msg", "Lessen laden…")];
    const list = this._list.filter((c) => new Date(c.start) > now);
    if (!list.length) return [...out, el("div", "msg", "Geen lessen meer op deze dag.")];
    const box = el("div", "list");
    for (const c of list) {
      const gone = c.status === "CANCELED", full = !gone && (c.status === "FULL" || c.spots === 0);
      const clash = c.clash && !booked.has(c.id);
      const row = el("div", `row${gone ? " off" : ""}${clash ? " clash" : ""}`), x = el("div", "x");
      x.append(el("div", "n", c.name), el("div", "m", booked.has(c.id) ? "Geboekt" : clash ? `tot ${clock(c.end)}, tijdens ${c.clash}` : [c.instructor, c.room].filter(Boolean).join(" · ")));
      row.append(clash ? el("div", "t", clock(c.start)) : times(c), x, el("div", gone || full ? "p bad" : "p", spotsText(c)));
      const on = watched.has(c.id);
      if ((full && !booked.has(c.id)) || on) {
        const bell = el("button", "bell");
        bell.setAttribute("aria-pressed", String(on));
        bell.setAttribute("aria-label", on ? `Stop met volgen van ${c.name}` : `Waarschuw als er een plek vrijkomt bij ${c.name}`);
        bell.append(icon(on ? "mdi:bell-ring" : "mdi:bell-outline"));
        bell.addEventListener("click", () => this._watch(c, !on, bell));
        row.append(bell);
      }
      box.append(row);
    }
    return [...out, box];
  }
  _jump(day) {
    const box = this.shadowRoot.querySelector(".list.fit"), head = box?.querySelector(`[data-day="${day}"]`);
    if (head) box.scrollTop += head.getBoundingClientRect().top - box.getBoundingClientRect().top;
  }
  // Classes of all clubs that fit your calendar, grouped by day.
  _forYou(now) {
    if (!this._picks) return el("div", "msg", "Lessen zoeken die in je agenda passen…");
    const picks = this._picks.filter((c) => new Date(c.start) > now);
    if (!picks.length) return el("div", "msg", "Geen vrije lessen gevonden die in je agenda passen. Kies een club om alles te zien.");
    const box = el("div", "list fit");
    let day = null;
    for (const c of picks) {
      if (dayKey(new Date(c.start)) !== day) {
        day = dayKey(new Date(c.start));
        const head = el("div", "day", dayName(c.start, now));
        head.dataset.day = day;
        box.append(head);
      }
      const row = el("div", "row"), x = el("div", "x"), name = el("div", "n", c.name);
      if (c.done) {
        const star = icon("mdi:star");
        star.className = "star";
        star.title = `Al ${c.done}× gedaan of geboekt`;
        name.append(star);
      }
      x.append(name, el("div", "m", where(c.venues)));
      row.append(times(c), x, el("div", "p", spotsText(c)));
      box.append(row);
    }
    return box;
  }
  async _watch(c, on, bell) {
    bell.disabled = true;
    try {
      await this._hass.callWS({ type: "sportcity/watch", class_id: c.id, venue_id: this._venue, day: this._day, on });
    } catch {
      this.dispatchEvent(new CustomEvent("hass-notification", { bubbles: true, composed: true, detail: { message: "Volgen is niet gelukt. Probeer het opnieuw." } }));
    }
    bell.disabled = false;
  }
}

if (!customElements.get("sportcity-card")) {
  customElements.define("sportcity-card", SportCityCard);
  window.customCards = window.customCards || [];
  window.customCards.push({ type: "sportcity-card", name: "SportCity", description: "Je geboekte lessen, en een seintje als er een plek vrijkomt." });
}

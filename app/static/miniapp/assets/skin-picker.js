(() => {
"use strict";
const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
const params = new URLSearchParams(window.location.search);
const mode = params.get("mode") === "main_hero" ? "main_hero" : "skins";
const initialHeroKey = params.get("mainHero") || "";
const MAX_SKINS = 6;
const MAIN_PAGE = 24;
const BROWSER_PAGE = 18;
const selected = new Set((params.get("selected") || "").split(",").filter(Boolean).slice(0, MAX_SKINS));
const state = {
  heroes: [], skins: [], mainHeroKey: "", activeHeroKey: initialHeroKey,
  visited: [], mainVisible: MAIN_PAGE, browserVisible: BROWSER_PAGE
};
const rarityLabels = {
  basic: "Oddiy", elite: "Elite", special: "Special", epic: "Epic",
  collector: "Collector", legend: "Legend", starlight: "Starlight",
  zodiac: "Zodiac", collaboration: "Collaboration", limited: "Limited"
};
const $ = id => document.getElementById(id);
function esc(value) {
  return String(value == null ? "" : value).replace(/&/g,"&amp;")
    .replace(/</g,"&lt;").replace(/>/g,"&gt;")
    .replace(/"/g,"&quot;").replace(/'/g,"&#39;");
}
function heroByKey(key) { return state.heroes.find(item => item.key === key); }
function imageMarkup(url, name) {
  if (url) return '<img src="' + esc(url) + '" alt="' + esc(name) + '" loading="lazy">';
  return '<div class="placeholder">' + esc(String(name || "?").slice(0,1).toUpperCase()) + '</div>';
}
function toast(message) {
  const node = $("toast");
  node.textContent = message;
  node.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => node.classList.remove("show"), 2300);
}
function addVisited(key) {
  if (key && !state.visited.includes(key)) state.visited.push(key);
}
function filteredHeroes(query) {
  const q = String(query || "").trim().toLowerCase();
  return state.heroes.filter(hero =>
    !q || hero.name.toLowerCase().includes(q) ||
    String(hero.role || "").toLowerCase().includes(q)
  );
}
function renderMainHeroes() {
  const query = $("hero-search").value;
  const all = filteredHeroes(query);
  const visible = all.slice(0, state.mainVisible);
  $("hero-count").textContent = all.length + " ta";
  $("hero-empty").hidden = visible.length > 0;
  $("hero-grid").innerHTML = visible.map(hero =>
    '<button type="button" class="hero-card ' +
    (state.mainHeroKey === hero.key ? "selected" : "") +
    '" data-main-hero="' + esc(hero.key) + '">' +
    '<div class="hero-art">' + imageMarkup(hero.image, hero.name) + '</div>' +
    '<div class="hero-meta"><span class="hero-name">' + esc(hero.name) +
    '</span><span class="hero-role">' + esc(hero.role || "MLBB Hero") +
    '</span></div></button>'
  ).join("");
  $("hero-more").hidden = visible.length >= all.length;
  $("selection-count").textContent = state.mainHeroKey ? heroByKey(state.mainHeroKey).name : "Hero tanlanmagan";
  $("selection-note").textContent = state.mainHeroKey ? "Asosiy qahramon tanlandi" : "Asosiy qahramonni belgilang";
  $("confirm-button").disabled = !state.mainHeroKey;
}
function renderHeroBrowser() {
  const all = filteredHeroes($("skin-hero-search").value);
  const visible = all.slice(0, state.browserVisible);
  $("hero-browser-count").textContent = all.length + " ta";
  $("hero-browser-grid").innerHTML = visible.map(hero =>
    '<button type="button" class="hero-browser-card ' +
    (state.activeHeroKey === hero.key ? "active" : "") +
    '" data-add-hero="' + esc(hero.key) + '">' +
    '<div class="hero-browser-art">' + imageMarkup(hero.image, hero.name) + '</div>' +
    '<span>' + esc(hero.name) + '</span></button>'
  ).join("");
  $("hero-browser-more").hidden = visible.length >= all.length;
}
function renderHeroTabs() {
  $("hero-tabs").innerHTML = state.visited.map(key => {
    const hero = heroByKey(key);
    if (!hero) return "";
    return '<button type="button" class="hero-tab ' +
      (key === state.activeHeroKey ? "active" : "") +
      '" data-switch-hero="' + esc(key) + '">' +
      imageMarkup(hero.image, hero.name) + '<span>' + esc(hero.name) + '</span></button>';
  }).join("");
}
function renderSkins() {
  const hero = heroByKey(state.activeHeroKey);
  $("active-hero-name").textContent = hero ? hero.name : "Skinlar";
  const skins = state.skins.filter(item => item.heroKey === state.activeHeroKey);
  $("skin-count").textContent = skins.length + " ta skin";
  $("skin-empty").hidden = skins.length > 0;
  $("skin-grid").innerHTML = skins.map(skin => {
    const isSelected = selected.has(skin.key);
    return '<button type="button" class="skin-card ' +
      (isSelected ? "selected" : "") + '" data-skin-key="' + esc(skin.key) + '">' +
      '<div class="skin-art">' + imageMarkup(skin.image, skin.name) +
      '<span class="skin-badge">' + (isSelected ? "✓" : "+") + '</span></div>' +
      '<div class="skin-meta"><span class="skin-name">' + esc(skin.name) +
      '</span><span class="skin-rarity">' +
      esc(rarityLabels[skin.rarity] || skin.rarity || "Skin") +
      '</span></div></button>';
  }).join("");
  $("selection-count").textContent = selected.size + " / " + MAX_SKINS + " ta skin tanlandi";
  $("selection-note").textContent = "Istalgan hero'dan jami 6 tagacha";
  $("confirm-button").disabled = false;
}
function setActiveHero(key) {
  if (!heroByKey(key)) return;
  state.activeHeroKey = key;
  addVisited(key);
  $("skin-hero-search").value = "";
  state.browserVisible = BROWSER_PAGE;
  renderHeroBrowser();
  renderHeroTabs();
  renderSkins();
}
function sendResult(payload) {
  if (!tg || typeof tg.sendData !== "function") {
    toast("Bu oynani Telegram bot ichidan oching.");
    return;
  }
  tg.sendData(JSON.stringify(payload));
}
function setupMode() {
  $("hero-mode").hidden = mode !== "main_hero";
  $("skin-mode").hidden = mode !== "skins";
  $("skip-button").hidden = mode !== "skins";
  if (mode === "main_hero") {
    $("step-label").textContent = "01 / 02";
    $("page-title").textContent = "Asosiy qahramon";
    $("page-subtitle").textContent = "133 ta qahramonni qidirib yoki rasmidan tanlang.";
    $("confirm-button").innerHTML = 'Hero tanlash <span>→</span>';
  } else {
    $("step-label").textContent = "02 / 02";
    $("page-title").textContent = "Muhim skinlar";
    $("page-subtitle").textContent = "Boshqa hero'larni ham oching. Turli qahramonlardan jami 6 ta skin tanlang.";
    $("confirm-button").innerHTML = 'Tanlovni saqlash <span>→</span>';
  }
}
async function init() {
  if (tg) {
    try { tg.ready(); tg.expand(); tg.setHeaderColor("#080d18"); tg.setBackgroundColor("#080d18"); } catch (_) {}
  }
  setupMode();
  try {
    const response = await fetch("/miniapp/catalog", { cache: "no-store" });
    if (!response.ok) throw new Error("Katalogni yuklab bo'lmadi.");
    const data = await response.json();
    state.heroes = Array.isArray(data.heroes) ? data.heroes : [];
    state.skins = Array.isArray(data.skins) ? data.skins : [];
    if (!state.heroes.length) throw new Error("Hero katalogi bo'sh.");

    const skinKeys = new Set(state.skins.map(item => item.key));
    for (const key of Array.from(selected)) {
      if (!skinKeys.has(key)) selected.delete(key);
    }
    if (mode === "main_hero") {
      renderMainHeroes();
    } else {
      const firstHero = heroByKey(initialHeroKey) || state.heroes[0];
      state.activeHeroKey = firstHero.key;
      addVisited(firstHero.key);
      renderHeroBrowser();
      renderHeroTabs();
      renderSkins();
    }
  } catch (error) {
    $("hero-grid").innerHTML = "";
    $("hero-browser-grid").innerHTML = "";
    $("skin-grid").innerHTML = "";
    $("hero-empty").hidden = false;
    $("hero-empty").textContent = error.message || "Katalog yuklanmadi.";
    $("skin-empty").hidden = false;
    $("skin-empty").textContent = error.message || "Katalog yuklanmadi.";
    $("confirm-button").disabled = true;
  }
}
$("hero-search").addEventListener("input", () => {
  state.mainVisible = MAIN_PAGE;
  renderMainHeroes();
});
$("clear-search").addEventListener("click", () => {
  $("hero-search").value = "";
  state.mainVisible = MAIN_PAGE;
  renderMainHeroes();
});
$("hero-more").addEventListener("click", () => {
  state.mainVisible += MAIN_PAGE;
  renderMainHeroes();
});
$("skin-hero-search").addEventListener("input", () => {
  state.browserVisible = BROWSER_PAGE;
  renderHeroBrowser();
});
$("clear-skin-search").addEventListener("click", () => {
  $("skin-hero-search").value = "";
  state.browserVisible = BROWSER_PAGE;
  renderHeroBrowser();
});
$("hero-browser-more").addEventListener("click", () => {
  state.browserVisible += BROWSER_PAGE;
  renderHeroBrowser();
});
document.addEventListener("click", event => {
  const mainHero = event.target.closest("[data-main-hero]");
  if (mainHero && mode === "main_hero") {
    state.mainHeroKey = mainHero.dataset.mainHero;
    renderMainHeroes();
    return;
  }
  const addHero = event.target.closest("[data-add-hero]");
  if (addHero && mode === "skins") {
    setActiveHero(addHero.dataset.addHero);
    return;
  }
  const tab = event.target.closest("[data-switch-hero]");
  if (tab && mode === "skins") {
    setActiveHero(tab.dataset.switchHero);
    return;
  }
  const skin = event.target.closest("[data-skin-key]");
  if (skin && mode === "skins") {
    const key = skin.dataset.skinKey;
    if (selected.has(key)) {
      selected.delete(key);
    } else {
      if (selected.size >= MAX_SKINS) {
        toast("Bir e'londa turli hero'lardan jami 6 ta muhim skin tanlash mumkin.");
        return;
      }
      selected.add(key);
    }
    renderSkins();
  }
});
$("confirm-button").addEventListener("click", () => {
  if (mode === "main_hero") {
    const hero = heroByKey(state.mainHeroKey);
    if (hero) sendResult({action:"select_main_hero",heroKey:hero.key,heroName:hero.name});
  } else {
    sendResult({action:"select_important_skins",skinKeys:Array.from(selected).slice(0,MAX_SKINS)});
  }
});
$("skip-button").addEventListener("click", () =>
  sendResult({action:"select_important_skins",skinKeys:[]})
);
init();
})();
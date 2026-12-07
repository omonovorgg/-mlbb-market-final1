(() => {
  "use strict";

  const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;

  let fullscreenRequested = false;
  let fullscreenConfirmed = !!(tg && tg.isFullscreen);

  function syncTelegramViewport() {
    if (!tg) return;
    const root = document.documentElement;
    const height = Number(tg.viewportStableHeight || tg.viewportHeight || 0);
    if (height > 0) root.style.setProperty("--tg-viewport-height", height + "px");

    // Telegram fullscreen reports both OS safe areas (notch/home indicator)
    // and Telegram content insets. Keep them separate so CSS can combine them
    // without pushing the whole interface underneath the iOS status bar.
    const systemInsets = tg.safeAreaInset || {};
    const contentInsets = tg.contentSafeAreaInset || {};
    ["top", "right", "bottom", "left"].forEach(side => {
      const systemValue = Number(systemInsets[side] || 0);
      const contentValue = Number(contentInsets[side] || 0);
      root.style.setProperty("--tg-safe-area-inset-" + side, Math.max(0, systemValue) + "px");
      root.style.setProperty("--tg-content-safe-area-inset-" + side, Math.max(0, contentValue) + "px");
    });
    root.classList.toggle("telegram-fullscreen", !!tg.isFullscreen);
  }

  function askTelegramFullscreen(force) {
    if (!tg) return;
    try { tg.expand(); } catch (_) {}

    const supported = typeof tg.isVersionAtLeast === "function" &&
      tg.isVersionAtLeast("8.0") &&
      typeof tg.requestFullscreen === "function";
    if (!supported || tg.isFullscreen || (fullscreenRequested && !force)) {
      syncTelegramViewport();
      return;
    }

    fullscreenRequested = true;
    try {
      // Register response handlers before sending the request. The old code
      // sent it first and registered fullscreenFailed afterwards.
      tg.requestFullscreen();
    } catch (error) {
      console.warn("Telegram fullscreen request failed:", error);
      fullscreenRequested = false;
      try { tg.expand(); } catch (_) {}
    }
    syncTelegramViewport();
  }

  function maximizeTelegramApp() {
    if (!tg) return;
    try { tg.ready(); } catch (_) {}
    try { tg.setHeaderColor("#090d18"); tg.setBackgroundColor("#090d18"); } catch (_) {}

    // The previous implementation requested fullscreen before listening for
    // Telegram's reply, so iOS failures were silently ignored.
    try {
      tg.onEvent("viewportChanged", syncTelegramViewport);
      tg.onEvent("safeAreaChanged", syncTelegramViewport);
      tg.onEvent("contentSafeAreaChanged", syncTelegramViewport);
      window.addEventListener("resize", syncTelegramViewport, { passive: true });
      tg.onEvent("fullscreenChanged", event => {
        fullscreenConfirmed = !!(event && event.is_fullscreen);
        syncTelegramViewport();
      });
      tg.onEvent("fullscreenFailed", event => {
        fullscreenRequested = false;
        fullscreenConfirmed = false;
        console.warn("Telegram fullscreen unavailable:", event && event.error);
        try { tg.expand(); } catch (_) {}
        syncTelegramViewport();
      });
    } catch (_) {}

    askTelegramFullscreen(false);
    syncTelegramViewport();

    // Some Telegram iOS WebViews ignore the first startup request. Retry
    // once after the page has settled and once within the first user gesture.
    window.setTimeout(() => {
      if (!fullscreenConfirmed && !tg.isFullscreen) {
        askTelegramFullscreen(true);
      }
    }, 450);
    document.addEventListener("pointerdown", () => {
      if (!fullscreenConfirmed && !tg.isFullscreen) {
        askTelegramFullscreen(true);
      }
    }, { once: true, passive: true });
  }

  maximizeTelegramApp();

  // Graceful fallback for deleted/blocked remote artwork URLs.
  document.addEventListener("error", event => {
    const image = event.target;
    if (image && image.tagName === "IMG" && image.classList.contains("art-stage-image")) {
      const stage = image.closest(".art-stage");
      if (stage) stage.classList.add("image-error");
    }
  }, true);

  const $ = (selector, root) => (root || document).querySelector(selector);
  const $$ = (selector, root) => Array.from((root || document).querySelectorAll(selector));
  const money = value => new Intl.NumberFormat("uz-UZ").format(Number(value || 0)) + " so'm";
  const num = value => new Intl.NumberFormat("uz-UZ").format(Number(value || 0));
  const esc = value => String(value === undefined || value === null ? "" : value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  const authData = tg && tg.initData ? tg.initData : "";
  const state = {
    tab: "home",
    me: null,
    catalog: { heroes: [], skins: [] },
    listings: [],
    ads: [],
    orders: [],
    selectedSkins: [],
    filters: { q: "", rank: "", peakRank: "", minPrice: "", maxPrice: "", minWinRate: "", minSkins: "", minHeroes: "", minCollectionValue: "", maxCollectionValue: "" },
    sort: "new",
    detailId: null,
    orderId: null,
    adminCatalog: null,
    adminStats: null,
    adminOrders: [],
    adminLoading: false,
    adminError: "",
    searchTimer: null
  };

  async function api(path, options) {
    const opts = Object.assign({ method: "GET", headers: {} }, options || {});
    if (authData) opts.headers.Authorization = "tma " + authData;
    if (opts.body && typeof opts.body !== "string") {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(path, opts);
    const raw = await response.text();
    let data = {};
    try { data = raw ? JSON.parse(raw) : {}; } catch (_) { data = { message: raw }; }
    if (!response.ok) {
      const message = data.message || data.error || raw || ("HTTP " + response.status);
      throw new Error(message);
    }
    return data;
  }

  function toast(message) {
    const node = $("#toast");
    node.textContent = message;
    node.classList.add("show");
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => node.classList.remove("show"), 2600);
  }

  function openSheet(title, html) {
    $("#sheet-title").textContent = title;
    $("#sheet-content").innerHTML = html;
    $("#sheet").classList.add("open");
    $("#sheet").setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
  }

  function closeSheet() {
    $("#sheet").classList.remove("open");
    $("#sheet").setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
  }

  function skinByKey(key) {
    return state.catalog.skins.find(s => s.key === key);
  }
  function heroByKey(key) {
    return state.catalog.heroes.find(h => h.key === key);
  }
  function imageOrFallback(image, name, className) {
    if (image) return '<img class="' + (className || "") + '" src="' + esc(image) + '" alt="' + esc(name) + '" loading="lazy">';
    return '<div class="' + (className || "skin-art") + '">' + esc((name || "?").slice(0, 1).toUpperCase()) + '</div>';
  }
  function artworkStage(image, name, kind) {
    const label = esc(name || "MLBB artwork");
    const frameClass = "art-stage " + (kind === "hero" ? "hero-art-stage" : "skin-art-stage");
    if (!image) {
      return '<div class="' + frameClass + ' art-stage-missing"><div class="art-stage-monogram">' +
        esc((name || "?").slice(0, 1).toUpperCase()) +
        '</div><span>Rasm hozircha yo‘q</span></div>';
    }
    const src = esc(image);
    return '<div class="' + frameClass + '">' +
      '<img class="art-stage-backdrop" src="' + src + '" alt="" aria-hidden="true" loading="lazy">' +
      '<img class="art-stage-image" src="' + src + '" alt="' + label + '" loading="lazy">' +
      '<div class="art-stage-fallback" aria-hidden="true"><strong>' + esc((name || "?").slice(0, 1).toUpperCase()) + '</strong><small>Artwork yuklanmadi</small></div>' +
      '</div>';
  }
  function skinArtwork(skin) {
    return artworkStage(skin.image, skin.name, "skin") +
      '<span class="skin-art-badge ' + rarityClass(skin.rarity) + '">' +
      esc(rarityLabel(skin.rarity)) + '</span>';
  }
  function rarityClass(rarity) {
    return "rarity-" + String(rarity || "basic").toLowerCase().replace(/[^a-z]/g, "");
  }
  function rarityLabel(rarity) {
    const labels = { basic:"Basic", elite:"Elite", special:"Special", epic:"Epic", collector:"Collector", legend:"Legend", starlight:"Starlight", zodiac:"Zodiac", collaboration:"Collab", limited:"Limited" };
    return labels[rarity] || rarity || "Basic";
  }

  async function loadBase() {
    try {
      const requests = [
        api("/miniapp/catalog").catch(() => ({ heroes: [], skins: [] })),
        api("/miniapp/v2/listings").catch(() => ({ items: [] })),
        api("/miniapp/ads?page=home").catch(() => ({ items: [] }))
      ];
      if (authData) {
        requests.push(api("/miniapp/me").catch(() => null));
        requests.push(api("/miniapp/orders").catch(() => ({ items: [] })));
      }
      const result = await Promise.all(requests);
      state.catalog = result[0] || { heroes: [], skins: [] };
      state.listings = result[1].items || [];
      state.ads = result[2].items || [];
      if (authData) {
        state.me = result[3] && result[3].user ? result[3].user : null;
        state.orders = result[4] && result[4].items ? result[4].items : [];
      }
      updateTopbar();
      render();

      const launchId = getLaunchListingId();
      if (launchId) await openListingDetail(launchId);
    } catch (error) {
      console.error("Mini App yuklash/render xatosi:", error);
      $("#view").innerHTML = emptyState("Sahifani ko‘rsatib bo‘lmadi", "Interfeys xatoligi yuz berdi. Sahifani qayta oching.", "↻");
    }
  }

  function getLaunchListingId() {
    const params = new URLSearchParams(window.location.search);
    const explicit = params.get("listing") || params.get("listing_id") || "";
    const startParam = (tg && tg.initDataUnsafe && tg.initDataUnsafe.start_param) ||
      params.get("tgWebAppStartParam") || "";
    const fromStart = String(startParam).match(/^listing[_-]?(\d+)$/i);
    const raw = explicit || (fromStart ? fromStart[1] : "");
    return /^\d{1,12}$/.test(String(raw)) ? Number(raw) : 0;
  }

  function updateTopbar() {
    const user = state.me;
    $("#top-balance").textContent = user ? num(user.balance) : "Guest";
    $("#avatar").textContent = user ? String(user.name || user.username || "U").slice(0, 1).toUpperCase() : "?";
  }

  function emptyState(title, description, icon) {
    return '<div class="empty-state"><div class="empty-icon">' + (icon || "⌕") + '</div><strong>' + esc(title) + '</strong><p>' + esc(description) + '</p></div>';
  }

  function adMarkup() {
    const ad = state.ads.find(a => a.image_url || a.imageUrl) || state.ads[0];
    if (!ad) return "";
    const image = ad.image_url || ad.imageUrl || "";
    const title = ad.title || "MLBB Market";
    const description = ad.description || "Marketplace yangiliklari va maxsus takliflar";
    return '<button class="ad-banner" data-action="ad-click" data-id="' + esc(ad.id) + '">' +
      (image ? '<img src="' + esc(image) + '" alt="">' : '<div class="promo-icon">✦</div>') +
      '<div><strong>' + esc(title) + '</strong><span>' + esc(description) + '</span></div></button>';
  }

  function heroTiles() {
    const heroes = state.catalog.heroes.slice(0, 6);
    if (!heroes.length) return emptyState("Hero katalogi tayyorlanmoqda", "Admin paneldan tasdiqlangan MLBB hero rasmlari va nomlarini qo‘shish mumkin.", "♢");
    return '<div class="hero-grid">' + heroes.map(hero =>
      '<button class="hero-tile" data-action="choose-hero" data-key="' + esc(hero.key) + '">' +
      artworkStage(hero.image, hero.name, "hero") +
      '<strong>' + esc(hero.name) + '</strong></button>'
    ).join("") + '</div>';
  }

  function skinTiles() {
    const skins = [];
    const usedHeroes = new Set();
    const rarityOrder = ["legend", "collector", "epic", "zodiac", "collaboration", "special", "starlight", "elite", "basic", "limited"];

    // Feature a real mix of skin grades instead of showing the first
    // database row for each hero (which happened to be mostly LIMITED).
    for (const rarity of rarityOrder) {
      const skin = state.catalog.skins.find(item =>
        String(item.rarity || "basic").toLowerCase() === rarity &&
        !usedHeroes.has(item.heroKey)
      );
      if (skin) {
        skins.push(skin);
        usedHeroes.add(skin.heroKey);
      }
      if (skins.length >= 10) break;
    }

    // Fill any remaining slots with different heroes, preserving variety.
    if (skins.length < 10) {
      for (const skin of state.catalog.skins) {
        if (usedHeroes.has(skin.heroKey)) continue;
        skins.push(skin);
        usedHeroes.add(skin.heroKey);
        if (skins.length >= 10) break;
      }
    }

    if (!skins.length) return emptyState("Skin katalogi bo‘sh", "Admin katalogdagi skinlarga artwork qo‘shishi mumkin.", "✧");
    return '<div class="skin-row">' + skins.map(skin =>
      '<button class="skin-chip ' + rarityClass(skin.rarity) + '-card" data-action="choose-skin" data-key="' + esc(skin.key) + '">' +
      skinArtwork(skin) +
      '<strong>' + esc(skin.name) + '</strong>' +
      '<small class="skin-meta"><span class="rarity ' + rarityClass(skin.rarity) + '">' + esc(rarityLabel(skin.rarity)) + '</span><span class="skin-hero-name">' + esc(heroByKey(skin.heroKey)?.name || "") + '</span></small></button>'
    ).join("") + '</div>';
  }

  function listingCard(listing) {
    const selected = (listing.importantSkins || []).map(skinByKey).filter(Boolean).slice(0, 6);
    const badge = listing.isTop ? '<span class="listing-badge top">✦ TOP</span>' :
      (listing.promo && listing.promo !== "NONE" ? '<span class="listing-badge top">' + esc(listing.promo) + '</span>' : "");
    const mainHeroName = String(listing.mainHero || "").trim().toLowerCase();
    const mainHero = state.catalog.heroes.find(hero =>
      hero.key.toLowerCase() === mainHeroName || hero.name.toLowerCase() === mainHeroName
    );
    const artwork = selected.length
      ? '<div class="listing-art-skins">' + selected.map(skin =>
          skin.image
            ? '<img src="' + esc(skin.image) + '" alt="' + esc(skin.name) + '" loading="lazy">'
            : '<span class="listing-art-fallback">' + esc(skin.name) + '</span>'
        ).join("") + '</div>'
      : (mainHero && mainHero.image
          ? '<img class="listing-art-main-hero" src="' + esc(mainHero.image) + '" alt="' + esc(mainHero.name) + '" loading="lazy">'
          : '<div class="listing-art-main-fallback">' + esc(mainHero ? mainHero.name : (listing.mainHero || listing.rank || "MLBB")) + '</div>');
    return '<button class="listing-card" data-action="detail" data-id="' + listing.id + '">' +
      '<div class="listing-art">' + artwork + badge +
      '<span class="rank-label">' + esc(listing.rank || "Account") + '</span></div>' +
      '<div class="listing-content"><h3>' + esc(listing.title) + '</h3>' +
      '<div class="listing-price">' + money(listing.price) + '</div>' +
      '<div class="listing-stats"><span>🎯 ' + esc(listing.winRate || 0) + '% WR</span><span>🦸 ' + num(listing.heroCount) + ' hero</span><span>🎨 ' + num(listing.skinCount) + ' skin</span></div>' +
      (listing.collectionValue ? '<div class="listing-collection">💎 Kolleksiya · ' + num(listing.collectionValue) + ' ball</div>' : '') +
      '</div></button>';
  }

  function renderHome() {
    const totalSkins = state.catalog.skins.length;
    const featured = state.listings.slice(0, 4);
    return '<section class="hero-banner">' +
      '<p class="eyebrow">NEXT-GEN ACCOUNT MARKETPLACE</p><h1>Kerakli skinli akkauntni <span style="color:var(--cyan)">toping.</span></h1>' +
      '<p class="subtext">Hero va skin bo‘yicha qidiring. Rank, win rate va kolleksiya qiymatini solishtiring.</p>' +
      '<div class="button-row"><button class="btn btn-primary" data-tab="market">Akkaunt topish <span>↗</span></button><button class="btn btn-secondary" data-action="open-skin-finder">Skin tanlash</button></div>' +
      '<span class="hero-glow-word">MLBB</span></section>' +
      '<div class="stat-grid"><div class="stat-card"><strong class="stat-accent">' + num(state.listings.length) + '</strong><small>Faol akkauntlar</small></div>' +
      '<div class="stat-card"><strong>' + num(state.catalog.heroes.length) + '</strong><small>Hero katalogi</small></div>' +
      '<div class="stat-card"><strong>' + num(totalSkins) + '</strong><small>Skin katalogi</small></div></div>' +
      adMarkup() +
      '<div class="section-head"><div><p class="eyebrow">EXPLORE</p><h2>Hero bo‘yicha toping</h2><p class="subtext">Hero tanlang, keyin kerakli skinlarni belgilang</p></div><button class="text-link" data-action="open-skin-finder">Barchasi ↗</button></div>' +
      heroTiles() +
      '<div class="section-head"><div><p class="eyebrow">SKIN COLLECTION</p><h2>Skinlar katalogi</h2></div><button class="text-link" data-action="open-skin-finder">Tanlash ↗</button></div>' +
      skinTiles() +
      '<div class="section-head"><div><p class="eyebrow">JUST LISTED</p><h2>Yangi akkauntlar</h2></div><button class="text-link" data-tab="market">Hammasi ↗</button></div>' +
      (featured.length ? '<div class="listing-grid">' + featured.map(listingCard).join("") + '</div>' : emptyState("Hali e'lon yo‘q", "Birinchi akkaunt e'lonlari joylangach shu yerda ko‘rinadi.", "◈"));
  }

  function filterTags() {
    const tags = [];
    if (state.selectedSkins.length) tags.push(state.selectedSkins.length + " ta skin");
    if (state.filters.rank) tags.push("Rank: " + state.filters.rank);
    if (state.filters.peakRank) tags.push("Peak: " + state.filters.peakRank);
    if (state.filters.minWinRate) tags.push("WR ≥ " + state.filters.minWinRate + "%");
    if (state.filters.minPrice || state.filters.maxPrice) tags.push("Narx bo‘yicha");
    if (state.filters.minSkins) tags.push("Skin ≥ " + state.filters.minSkins);
    if (state.filters.minHeroes) tags.push("Hero ≥ " + state.filters.minHeroes);
    if (state.filters.minCollectionValue || state.filters.maxCollectionValue) tags.push("Kolleksiya bo‘yicha");
    return tags.length ? '<div class="filter-summary">' + tags.map(t => '<span class="filter-tag">' + esc(t) + '</span>').join("") + '</div>' : "";
  }

  function sortedListings() {
    let items = state.listings.slice();
    if (state.sort === "cheap") items.sort((a,b) => Number(a.price)-Number(b.price));
    if (state.sort === "expensive") items.sort((a,b) => Number(b.price)-Number(a.price));
    if (state.sort === "winrate") items.sort((a,b) => Number(b.winRate)-Number(a.winRate));
    return items;
  }

  function renderMarket() {
    const items = sortedListings();
    return '<div class="section-head" style="margin-top:2px"><div><p class="eyebrow">ACCOUNT FINDER</p><h1 style="font-size:29px">Akkaunt qidirish</h1><p class="subtext">Kerakli skinlarni tanlang — mos akkauntlarni saralaymiz.</p></div></div>' +
      '<div class="search-bar"><input id="market-query" class="search-input" value="' + esc(state.filters.q) + '" placeholder="Rank, hero yoki sotuvchi..." autocomplete="off"><button class="filter-button" data-action="filters">☷ Filtr</button></div>' +
      '<div class="quick-filters"><button data-action="quick-filter" data-filter="heroes50">🦸 50+ hero</button><button data-action="quick-filter" data-filter="skins100">🎨 100+ skin</button><button data-action="quick-filter" data-filter="wr55">🎯 55%+ WR</button><button data-action="quick-filter" data-filter="reset">↺ Tozalash</button></div>' +
      filterTags() +
      '<div class="results-meta"><span>' + num(items.length) + ' ta natija</span><select id="sort-select" class="sort-select"><option value="new"' + (state.sort==="new"?" selected":"") + '>Yangi e’lonlar</option><option value="cheap"' + (state.sort==="cheap"?" selected":"") + '>Arzon narx</option><option value="expensive"' + (state.sort==="expensive"?" selected":"") + '>Qimmat narx</option><option value="winrate"' + (state.sort==="winrate"?" selected":"") + '>Yuqori Win Rate</option></select></div>' +
      (items.length ? '<div class="listing-grid">' + items.map(listingCard).join("") + '</div>' : emptyState("Mos akkaunt topilmadi", "Filtrlarni yengillashtiring yoki keyinroq qayta qidiring.", "⌕")) +
      '<div style="height:18px"></div>';
  }

  function renderOrders() {
    if (!authData) return authRequired("Buyurtmalar");
    if (!state.orders.length) return '<div class="section-head"><div><p class="eyebrow">YOUR ACTIVITY</p><h1>Buyurtmalar</h1></div></div>' +
      emptyState("Buyurtmalar hozircha yo‘q", "Akkaunt sotib olish uchun qidiruvdan e'lon tanlang.", "▤") +
      '<div class="button-row"><button class="btn btn-primary btn-wide" data-tab="market">Akkaunt qidirish</button></div>';
    return '<div class="section-head"><div><p class="eyebrow">YOUR ACTIVITY</p><h1>Buyurtmalar</h1><p class="subtext">To‘lov va buyurtma holatlarini shu yerdan kuzating.</p></div></div>' +
      state.orders.map(order => '<article class="order-card"><div class="order-top"><div><strong>#' + order.id + ' · ' + esc(order.title) + '</strong><br><small>' + esc(order.role || "BUYER") + '</small></div><span class="status-pill">' + esc(order.status) + '</span></div><div class="order-meta"><span>' + money(order.priceSom) + '</span><span>' + (order.paymentId ? esc(order.paymentId) : "") + '</span></div>' +
        (["PENDING_PAYMENT","PAYMENT_SENT"].includes(order.status) ? '<div class="button-row"><button class="btn btn-quiet btn-wide" data-action="cancel-order" data-id="' + order.id + '">Buyurtmani bekor qilish</button></div>' : "") +
        '</article>').join("");
  }

  function authRequired(section) {
    return '<div class="section-head"><div><p class="eyebrow">TELEGRAM SESSION</p><h1>' + esc(section) + '</h1></div></div>' +
      emptyState("Telegram ichida oching", "Profil va buyurtmalar xavfsizligi uchun Mini App Telegram ichidan ochilishi kerak.", "◎");
  }

  function renderProfile() {
    if (!state.me) return authRequired("Profil");
    const user = state.me;
    const isAdmin = !!user.admin;
    return '<section class="profile-card"><div class="profile-head"><div class="profile-avatar">' + esc(String(user.name || user.username || "U").slice(0,1).toUpperCase()) + '</div><div><strong>' + esc(user.name || user.username || "MLBB Player") + '</strong><span>@' + esc(user.username || "telegram-user") + '</span></div></div>' +
      '<div class="balance-grid balance-grid-single"><div class="balance-card"><small>Hisobingizdagi balans</small><strong>' + money(user.balance) + '</strong></div></div></section>' +
      '<div class="menu-list">' +
      menuRow("▤","Buyurtmalarim","Sotib olishlar va to‘lov holati","orders") +
      menuRow("＋","Yangi e’lon berish","Yangi akkauntni marketplace’ga joylash","continue-sell") +
      menuRow("▣","Mening e’lonlarim","E’lonlarni bot orqali boshqarish","my-listings") +
      menuRow("＋","Balansni to‘ldirish","So‘m balansini to‘ldirish","deposit") +
      menuRow("🎮", user.mlbbGameId ? "MLBB ID ulangan" : "MLBB ID’ni saqlash", user.mlbbGameId ? ("ID " + user.mlbbGameId + " · Server " + user.mlbbZoneId + " · tasdiqlanmagan") : "Game ID va Server ID ma’lumotlarini saqlash", "mlbb-account") +
      (isAdmin ? menuRow("⚙","Admin panel","Hero, skin va buyurtmalarni boshqarish","admin") : "") +
      '</div><p class="form-note" style="margin-top:14px">User ID: ' + esc(user.id) + '</p>';
  }

  function openMlbbAccountSheet() {
    const user = state.me || {};
    const gameId = user.mlbbGameId || "";
    const zoneId = user.mlbbZoneId || "";
    openSheet("MLBB akkaunt ID", 
      '<p class="form-note">Game ID va Server ID faqat profilingizga saqlanadi. Bu ulanish egalikni tasdiqlamaydi va inventar yoki skinlarni avtomatik o‘qimaydi.</p>' +
      '<div class="form-field"><label>Game ID</label><input id="mlbb-game-id" inputmode="numeric" autocomplete="off" maxlength="24" placeholder="Masalan: 123456789" value="' + esc(gameId) + '"></div>' +
      '<div class="form-field"><label>Server ID (qavs ichidagi raqam)</label><input id="mlbb-zone-id" inputmode="numeric" autocomplete="off" maxlength="16" placeholder="Masalan: 1234" value="' + esc(zoneId) + '"></div>' +
      '<div class="admin-card"><strong>Maxfiylik</strong><p class="form-note">Parol, email paroli yoki SMS/pochta OTP kodini kiritmang. Bu forma bunday ma’lumotlarni so‘ramaydi.</p></div>' +
      '<div class="button-row"><button class="btn btn-primary" data-action="save-mlbb-account" style="flex:1">ID’ni saqlash</button>' +
      (gameId ? '<button class="btn btn-quiet" data-action="unlink-mlbb-account">O‘chirish</button>' : '') +
      '</div>');
  }

  async function saveMlbbAccount() {
    const gameId = ($("#mlbb-game-id")?.value || "").trim();
    const zoneId = ($("#mlbb-zone-id")?.value || "").trim();
    if (!/^\d{3,24}$/.test(gameId)) {
      toast("Game ID 3–24 ta raqam bo‘lishi kerak.");
      return;
    }
    if (!/^\d{1,16}$/.test(zoneId)) {
      toast("Server ID faqat raqamlardan iborat bo‘lishi kerak.");
      return;
    }
    try {
      const result = await api("/miniapp/mlbb-account", { method:"POST", body:{ gameId:gameId, zoneId:zoneId } });
      if (!state.me) state.me = {};
      state.me.mlbbGameId = result.account.gameId;
      state.me.mlbbZoneId = result.account.zoneId;
      closeSheet();
      render();
      toast("MLBB ID profilingizga saqlandi. Inventar avtomatik tekshirilmagan.");
    } catch (error) {
      toast(error.message || "MLBB ID saqlanmadi.");
    }
  }

  async function unlinkMlbbAccount() {
    if (!confirm("Saqlangan Game ID va Server ID o‘chirilsinmi?")) return;
    try {
      await api("/miniapp/mlbb-account", { method:"DELETE" });
      if (state.me) {
        state.me.mlbbGameId = "";
        state.me.mlbbZoneId = "";
      }
      closeSheet();
      render();
      toast("MLBB ID ma’lumotlari o‘chirildi.");
    } catch (error) {
      toast(error.message || "ID o‘chirilmadi.");
    }
  }

  function menuRow(icon, title, subtitle, action) {
    return '<button type="button" class="menu-row" data-action="' + action + '"><span class="menu-icon">' + icon + '</span><span><strong>' + esc(title) + '</strong><small>' + esc(subtitle) + '</small></span><span class="chevron">›</span></button>';
  }

  function renderSell() {
    return '<section class="hero-banner"><p class="eyebrow">SELL YOUR ACCOUNT</p><h1>Akkauntingizga munosib xaridor toping.</h1><p class="subtext">E’lon joylash botdagi tasdiqlangan oqim orqali amalga oshadi. Rank, statistika, media va muhim skinlarni kiriting.</p><div class="button-row"><button class="btn btn-primary" data-action="continue-sell">Botda e’lon yaratish ↗</button></div><span class="hero-glow-word">SELL</span></section>' +
      '<div class="section-head"><div><p class="eyebrow">HOW IT WORKS</p><h2>3 ta oddiy qadam</h2></div></div>' +
      '<div class="menu-list">' +
      menuRow("01","Akkaunt ma’lumotlari","Rank, hero soni, Win Rate va narx","sell-info") +
      menuRow("02","Muhim skinlarni belgilang","Hero tanlab, sizdagi skinlarni ko‘rsating","sell-skins") +
      menuRow("03","Media va tasdiqlash","Rasm/video yuboring va e’lonni tasdiqlang","sell-publish") +
      '</div><p class="form-note" style="margin-top:13px">E’lon joylash narxi va barcha amallar botda ko‘rsatiladi. Tasdiqlashsiz hech qanday to‘lov olinmaydi.</p>';
  }

  function render() {
    const view = $("#view");
    if (state.tab === "home") view.innerHTML = renderHome();
    else if (state.tab === "market") view.innerHTML = renderMarket();
    else if (state.tab === "sell") view.innerHTML = renderSell();
    else if (state.tab === "orders") view.innerHTML = renderOrders();
    else if (state.tab === "profile") view.innerHTML = renderProfile();
    else if (state.tab === "admin") view.innerHTML = renderAdmin();
    else view.innerHTML = renderHome();
    const activeNavTab = state.tab === "admin" ? "profile" : state.tab;
    $$(".nav-item").forEach(button => button.classList.toggle("active", button.dataset.tab === activeNavTab));
  }

  function setTab(tab) {
    if (tab === "orders" && !authData) { state.tab = "orders"; render(); return; }
    state.tab = tab;
    render();
    if (tg && tg.BackButton) {
      if (tab === "home") tg.BackButton.hide();
      else { tg.BackButton.show(); tg.BackButton.onClick(backToHome); }
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  function backToHome() {
    if ($("#sheet").classList.contains("open")) { closeSheet(); return; }
    setTab("home");
  }

  function openFilters() {
    const ranks = ["Warrior","Elite","Master","Grandmaster","Epic","Legend","Mythic","Mythical Honor","Mythical Glory","Mythical Immortal"];
    openSheet("Filtrlar", '<div class="form-grid"><div class="form-field"><label>Hozirgi rank</label><select id="f-rank"><option value="">Barchasi</option>' + ranks.map(r => '<option value="' + esc(r) + '"' + (state.filters.rank===r?" selected":"") + '>' + esc(r) + '</option>').join("") + '</select></div><div class="form-field"><label>Peak rank</label><select id="f-peak-rank"><option value="">Barchasi</option>' + ranks.map(r => '<option value="' + esc(r) + '"' + (state.filters.peakRank===r?" selected":"") + '>' + esc(r) + '</option>').join("") + '</select></div></div>' +
      '<div class="form-grid"><div class="form-field"><label>Minimal narx</label><input id="f-min-price" type="number" min="0" placeholder="0" value="' + esc(state.filters.minPrice) + '"></div><div class="form-field"><label>Maksimal narx</label><input id="f-max-price" type="number" min="0" placeholder="Cheklanmagan" value="' + esc(state.filters.maxPrice) + '"></div></div>' +
      '<div class="form-grid"><div class="form-field"><label>Minimal Win Rate (%)</label><input id="f-winrate" type="number" min="0" max="100" value="' + esc(state.filters.minWinRate) + '" placeholder="Masalan 55"></div><div class="form-field"><label>Minimal skin soni</label><input id="f-skins" type="number" min="0" value="' + esc(state.filters.minSkins) + '" placeholder="0"></div></div>' +
      '<div class="form-field"><label>Minimal hero soni</label><input id="f-heroes" type="number" min="0" value="' + esc(state.filters.minHeroes) + '" placeholder="0"></div>' +
      '<div class="form-grid"><div class="form-field"><label>Minimal kolleksiya qiymati</label><input id="f-min-collection" type="number" min="0" value="' + esc(state.filters.minCollectionValue) + '" placeholder="0"></div><div class="form-field"><label>Maksimal kolleksiya qiymati</label><input id="f-max-collection" type="number" min="0" value="' + esc(state.filters.maxCollectionValue) + '" placeholder="Cheklanmagan"></div></div>' +
      '<div class="form-field"><label>Kerakli muhim skinlar</label><button class="btn btn-secondary btn-wide" data-action="open-skin-finder">✦ ' + (state.selectedSkins.length ? state.selectedSkins.length + " ta skin tanlangan" : "Hero va skin tanlash") + '</button></div>' +
      '<div class="button-row"><button class="btn btn-quiet" data-action="clear-filters">Tozalash</button><button class="btn btn-primary" data-action="apply-filters" style="flex:1">Natijalarni ko‘rsatish</button></div>');
  }

  function openSkinFinder() {
    const heroButtons = state.catalog.heroes.map(hero =>
      '<button class="menu-row" data-action="skin-hero" data-key="' + esc(hero.key) + '">' +
      imageOrFallback(hero.image, hero.name, "catalog-fallback") +
      '<span><strong>' + esc(hero.name) + '</strong><small>' + state.catalog.skins.filter(s => s.heroKey === hero.key).length + ' ta skin</small></span><span class="chevron">›</span></button>'
    ).join("");
    openSheet("Hero va skin tanlash", '<p class="form-note">Avval hero tanlang. Keyingi oynada faqat shu heroga tegishli skinlar ko‘rsatiladi.</p>' +
      '<div class="hero-picker-list">' + (heroButtons || emptyState("Hero katalogi bo‘sh","Admin panelga hero va rasm qo‘shilishi kerak.","♢")) + '</div>' +
      '<div class="button-row"><button class="btn btn-quiet" data-action="clear-skins">Tanlovni tozalash</button><button class="btn btn-primary" data-action="apply-skins" style="flex:1">Tanlanganlarni qo‘llash · ' + state.selectedSkins.length + '</button></div>');
  }

  function openHeroSkins(heroKey) {
    const hero = heroByKey(heroKey);
    if (!hero) return;
    const skins = state.catalog.skins.filter(s => s.heroKey === heroKey);
    const selected = new Set(state.selectedSkins);
    openSheet(hero.name + " skinlari", '<p class="form-note">Qidirayotgan akkauntda bo‘lishi shart bo‘lgan skinlarni belgilang.</p>' +
      '<div class="detail-skins">' + skins.map(skin =>
        '<button class="detail-skin" data-action="toggle-search-skin" data-key="' + esc(skin.key) + '" style="outline:' + (selected.has(skin.key) ? "2px solid var(--cyan)" : "none") + '">' +
        skinArtwork(skin) +
        '<strong>' + (selected.has(skin.key) ? "✓ " : "") + esc(skin.name) + '</strong><span class="rarity ' + rarityClass(skin.rarity) + '" style="margin:0 6px 6px">' + esc(rarityLabel(skin.rarity)) + '</span></button>'
      ).join("") + '</div>' +
      (skins.length ? "" : emptyState("Skin topilmadi","Admin ushbu hero uchun skin katalogini to‘ldirishi kerak.","✧")) +
      '<div class="button-row"><button class="btn btn-quiet" data-action="open-skin-finder">Orqaga</button><button class="btn btn-primary" data-action="apply-skins" style="flex:1">Tanlashni yakunlash · ' + selected.size + '</button></div>');
  }

  async function openListingDetail(id) {
    const listingId = Number(id);
    if (!Number.isSafeInteger(listingId) || listingId <= 0) {
      toast("E'lon raqami noto'g'ri.");
      return;
    }

    let listing = state.listings.find(item => Number(item.id) === listingId);
    if (!listing) {
      try {
        const result = await api("/miniapp/v2/listings?id=" + encodeURIComponent(listingId));
        listing = (result.items || []).find(item => Number(item.id) === listingId);
        if (listing) state.listings.unshift(listing);
      } catch (error) {
        toast(error.message || "E'lonni yuklab bo'lmadi.");
        return;
      }
    }
    if (!listing) {
      toast("Bu e'lon faol emas yoki topilmadi.");
      return;
    }
    state.detailId = listing.id;
    const skins = (listing.importantSkins || []).map(skinByKey).filter(Boolean).slice(0, 6);
    const skinCards = skins.map(skin =>
      '<article class="detail-skin">' + skinArtwork(skin) +
      '<strong>' + esc(skin.name) + '</strong>' +
      '<span class="detail-skin-hero">' + esc(heroByKey(skin.heroKey)?.name || "") + '</span></article>'
    ).join("");
    const skinGallery = skins.length
      ? '<section class="detail-skin-section"><div class="detail-skin-heading"><h3>Muhim skinlar</h3><span>' + skins.length + ' ta</span></div><div class="detail-skins detail-skin-gallery">' + skinCards + '</div></section>'
      : "";
    const mainHeroName = String(listing.mainHero || "").trim().toLowerCase();
    const mainHero = state.catalog.heroes.find(hero =>
      hero.key.toLowerCase() === mainHeroName || hero.name.toLowerCase() === mainHeroName
    );
    const rankMarkup = '<span class="detail-art-rank">' + esc(listing.rank || "MLBB Account") + '</span>';
    const detailArtwork = skins.length
      ? '<div class="detail-art detail-art-skins" style="grid-template-columns:repeat(' + Math.min(skins.length, 3) + ',minmax(0,1fr));grid-template-rows:repeat(' + Math.ceil(skins.length / 3) + ',minmax(0,1fr))">' +
          skins.map(skin => skin.image
            ? '<img src="' + esc(skin.image) + '" alt="' + esc(skin.name) + '" loading="lazy">'
            : '<span class="detail-art-fallback">' + esc(skin.name) + '</span>'
          ).join("") + rankMarkup + '</div>'
      : (mainHero && mainHero.image
          ? '<div class="detail-art detail-art-main"><img src="' + esc(mainHero.image) + '" alt="' + esc(mainHero.name) + '" loading="lazy">' + rankMarkup + '</div>'
          : '<div class="detail-art detail-art-main detail-art-no-image"><span>' + esc(mainHero ? mainHero.name : (listing.mainHero || listing.rank || "MLBB Account")) + '</span>' + rankMarkup + '</div>');
    const currentUserId = Number(
      (tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id) ||
      (state.me && state.me.id) || 0
    );
    const isOwnListing = currentUserId > 0 && Number(listing.ownerId) === currentUserId;
    const sellerName = listing.sellerUsername
      ? "@" + String(listing.sellerUsername).replace(/^@/, "")
      : (listing.seller || "Sotuvchi");
    const purchaseAction = isOwnListing
      ? '<div class="listing-owner-note">Bu siz joylagan e’lon. Xaridorlar siz bilan Telegram orqali bog‘lanadi.</div>'
      : '<div class="seller-contact-note">Sotib olishni davom ettirish uchun sotuvchiga bevosita yozing. To‘lovni u bilan kelishasiz.</div>' +
        '<button class="btn btn-primary" data-action="contact-seller" data-id="' + listing.id + '" style="flex:1">Sotib olish →</button>';
    openSheet("Akkaunt haqida", detailArtwork +
      '<p class="eyebrow">QISQA MA’LUMOT · #' + listing.id + '</p><h2>' + esc(listing.title) + '</h2>' +
      '<div class="detail-price">' + money(listing.price) + '</div><p class="subtext">Sotuvchi: ' + esc(sellerName) + '</p>' +
      '<div class="detail-grid"><div class="detail-stat"><strong>' + esc(listing.winRate || 0) + '%</strong><small>Win Rate</small></div><div class="detail-stat"><strong>' + num(listing.heroCount) + '</strong><small>Hero</small></div><div class="detail-stat"><strong>' + num(listing.skinCount) + '</strong><small>Skin</small></div><div class="detail-stat"><strong>' + esc(listing.peakRank || "—") + '</strong><small>Peak rank</small></div></div>' +
      skinGallery +
      '<p class="form-note">To‘liq tavsif va qo‘shimcha media e’lon kanalida.</p>' +
      '<div class="button-row">' +
      (listing.channelUrl ? '<button class="btn btn-secondary" data-action="open-channel-post" data-url="' + esc(listing.channelUrl) + '" style="flex:1">To‘liq e’lon ↗</button>' : '<button class="btn btn-secondary" disabled style="flex:1">Kanal havolasi tayyor emas</button>') +
      purchaseAction + '</div>');
  }

  function contactSeller(id) {
    const listing = state.listings.find(item => Number(item.id) === Number(id));
    if (!listing) {
      toast("E'lon ma'lumoti topilmadi. Qayta ochib ko‘ring.");
      return;
    }
    const currentUserId = Number(
      (tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.id) ||
      (state.me && state.me.id) || 0
    );
    if (currentUserId && Number(listing.ownerId) === currentUserId) {
      toast("Bu sizning e’loningiz.");
      return;
    }
    const username = String(listing.sellerUsername || "").trim().replace(/^@/, "");
    if (username && /^[A-Za-z0-9_]{5,32}$/.test(username)) {
      const url = "https://t.me/" + username;
      if (tg && typeof tg.openTelegramLink === "function") tg.openTelegramLink(url);
      else window.open(url, "_blank", "noopener");
      return;
    }
    const sellerId = Number(listing.ownerId);
    if (Number.isSafeInteger(sellerId) && sellerId > 0) {
      const link = document.createElement("a");
      link.href = "tg://user?id=" + sellerId;
      link.style.display = "none";
      document.body.appendChild(link);
      link.click();
      link.remove();
      toast("Sotuvchining Telegram profili ochilmoqda.");
      return;
    }
    toast("Sotuvchining Telegram manzili topilmadi. Kanal e’lonidan foydalaning.");
  }

  async function markPaid(id) {
    try {
      await api("/miniapp/orders/" + id + "/paid", { method:"POST", body:{} });
      toast("To‘lov xabari yuborildi. Admin tekshiruvini kuting.");
      closeSheet();
      await refreshOrders();
      setTab("orders");
    } catch (error) { toast(error.message || "Xatolik yuz berdi"); }
  }

  async function refreshOrders() {
    if (!authData) return;
    try { const data = await api("/miniapp/orders"); state.orders = data.items || []; } catch (_) {}
  }

  function renderAdmin() {
    if (!state.me || !state.me.admin) return emptyState("Ruxsat yo‘q","Admin panel faqat administratorlar uchun.","⚿");
    const heading = '<div class="section-head"><div><p class="eyebrow">CONTROL CENTER</p><h1>Admin panel</h1><p class="subtext">Hero, skin va buyurtmalarni boshqaring.</p></div></div>';
    if (state.adminLoading) {
      return heading + '<div class="loading-state" style="min-height:34vh"><div class="loader-ring"></div><span>Admin ma’lumotlari yuklanmoqda...</span></div>';
    }
    const stats = state.adminStats && state.adminStats.stats ? state.adminStats.stats : {};
    const errorNotice = state.adminError
      ? '<div class="admin-error" role="alert"><strong>Ba’zi ma’lumotlar yuklanmadi</strong><p>' + esc(state.adminError) + '</p><button type="button" class="btn btn-secondary btn-wide" data-action="admin-refresh">Qayta urinish ↻</button></div>'
      : '';
    return heading + errorNotice +
      '<div class="stat-grid"><div class="stat-card"><strong>' + num(stats.users) + '</strong><small>Foydalanuvchilar</small></div><div class="stat-card"><strong>' + num(stats.activeListings) + '</strong><small>Faol e’lonlar</small></div><div class="stat-card"><strong>' + num((state.adminCatalog && state.adminCatalog.skins || []).length) + '</strong><small>Skinlar</small></div></div>' +
      '<div class="admin-card"><strong style="font-size:12px">MLBB katalogi</strong><p class="form-note" style="margin:5px 0 10px">Hero va skinlarni boshqaring. Rasmlarni yuklash yoki keyin qo‘shish mumkin.</p><div class="button-row" style="margin-top:0"><button type="button" class="btn btn-primary" data-action="admin-add-hero">＋ Hero qo‘shish</button><button type="button" class="btn btn-secondary" data-action="admin-add-skin">＋ Skin qo‘shish</button></div></div>' +
      '<div class="section-head"><div><p class="eyebrow">ORDERS</p><h2>To‘lov tekshiruvlari</h2></div><button type="button" class="text-link" data-action="admin-refresh">Yangilash ↻</button></div>' +
      adminOrderRows() +
      '<div class="section-head"><div><p class="eyebrow">CATALOG</p><h2>Hero va skinlar</h2></div></div>' +
      adminCatalogRows();
  }

  function adminOrderRows() {
    const rows = state.adminOrders || [];
    if (!rows.length) return emptyState("Tekshiriladigan buyurtma yo‘q","Yangi to‘lov yuborilganda shu yerda ko‘rinadi.","✓");
    return rows.map(order => '<article class="order-card"><div class="order-top"><div><strong>#' + order.id + ' · ' + esc(order.title) + '</strong><br><small>Buyer: ' + esc(order.buyer) + ' · ID ' + esc(order.buyerId) + '</small></div><span class="status-pill">' + esc(order.status) + '</span></div><div class="order-meta"><strong>' + money(order.priceSom) + '</strong><span>' + esc(order.paymentId || "") + '</span></div><div class="button-row"><button class="btn btn-danger" data-action="admin-order-reject" data-id="' + order.id + '">Rad etish</button><button class="btn btn-primary" data-action="admin-order-confirm" data-id="' + order.id + '">Tasdiqlash</button></div></article>').join("");
  }

  async function adminOrderAction(id, action) {
    if (!confirm(action === "confirm" ? "To‘lovni tasdiqlaysizmi?" : "Buyurtmani rad etasizmi?")) return;
    try {
      await api("/miniapp/admin/orders/" + id, { method:"POST", body:{ action:action } });
      state.adminOrders = (await api("/miniapp/admin/orders")).items || [];
      state.adminStats = await api("/miniapp/admin");
      render();
      toast(action === "confirm" ? "Buyurtma tasdiqlandi." : "Buyurtma rad etildi.");
    } catch (error) { toast(error.message || "Amal bajarilmadi"); }
  }

  function adminCatalogRows() {
    const catalog = state.adminCatalog || { heroes: [], skins: [] };
    const heroes = catalog.heroes || [];
    const skins = catalog.skins || [];
    const activeHeroes = heroes.filter(h => h.active);
    const activeSkins = skins.filter(s => s.active);
    const missingHeroImages = activeHeroes.filter(h => !h.image).length;
    const missingSkinImages = activeSkins.filter(s => !s.image).length;
    const heroRows = heroes.length ? heroes.map(hero => {
      const count = skins.filter(s => s.heroKey === hero.key && s.active).length;
      const imageLabel = hero.image ? "Rasm tayyor" : "Rasm qo‘shilmagan";
      return '<div class="catalog-row" data-catalog-kind="hero" data-catalog-name="' + esc(hero.name.toLowerCase()) + '">' +
        imageOrFallback(hero.image, hero.name, hero.image ? "" : "catalog-fallback") +
        '<span><strong>' + esc(hero.name) + '</strong><small>' + count + ' ta skin · ' + imageLabel + ' · ' + (hero.active ? "Faol" : "Yashirin") + '</small></span>' +
        '<div class="catalog-actions">' +
        '<button class="text-link" data-action="admin-add-skin" data-key="' + esc(hero.key) + '">＋ Skin</button>' +
        '<button class="text-link" data-action="admin-edit-hero" data-key="' + esc(hero.key) + '">Tahrirlash</button>' +
        (hero.active ? '<button class="text-link" data-action="admin-delete-hero" data-key="' + esc(hero.key) + '">Yashirish</button>' : '') +
        '</div></div>';
    }).join("") : emptyState("Hero yo‘q", "Yuqoridagi tugma orqali hero nomini kiriting. Rasmni hozir yoki keyin yuklashingiz mumkin.", "♢");
    const skinRows = activeSkins.length ? activeSkins.map(skin => {
      return '<div class="catalog-row" data-catalog-kind="skin" data-catalog-name="' + esc((skin.name + " " + (heroByKey(skin.heroKey)?.name || "")).toLowerCase()) + '">' +
        imageOrFallback(skin.image, skin.name, skin.image ? "" : "catalog-fallback") +
        '<span><strong>' + esc(skin.name) + '</strong><small>' + esc(heroByKey(skin.heroKey)?.name || skin.heroKey) + ' · ' + esc(rarityLabel(skin.rarity)) + (skin.image ? '' : ' · Rasm qo‘shilmagan') + '</small></span>' +
        '<div class="catalog-actions">' +
        '<button class="text-link" data-action="admin-edit-skin" data-key="' + esc(skin.key) + '">Tahrirlash</button>' +
        '<button class="text-link" data-action="admin-delete-skin" data-key="' + esc(skin.key) + '">Yashirish</button>' +
        '</div></div>';
    }).join("") : emptyState("Skinlar hali qo‘shilmagan", "Hero qatoridagi “＋ Skin” tugmasi orqali skinni aynan kerakli heroga biriktiring.", "✧");
    return '<div class="admin-card"><div class="stat-grid"><div class="stat-card"><strong>' + num(activeHeroes.length) + '</strong><small>Faol hero</small></div><div class="stat-card"><strong>' + num(activeSkins.length) + '</strong><small>Faol skin</small></div><div class="stat-card"><strong>' + num(missingHeroImages + missingSkinImages) + '</strong><small>Rasm kutilmoqda</small></div></div><p class="form-note">MLBB katalogi: 133 hero va 1 091 skin. Topilgan original artwork manzillari biriktirilgan; rasm topilmagan 12 ta skinni keyin qo‘lda to‘ldirish mumkin.</p></div>' +
      '<div class="section-head"><div><p class="eyebrow">HERO LIBRARY</p><h2>Hero katalogi · ' + num(heroes.length) + '</h2></div><button class="text-link" data-action="admin-add-hero">＋ Hero</button></div>' +
      '<div class="search-bar"><input id="admin-hero-search" class="search-input" placeholder="Hero nomini qidiring..." autocomplete="off"></div>' +
      '<div class="menu-list" id="admin-hero-rows">' + heroRows + '</div>' +
      '<div class="section-head"><div><p class="eyebrow">SKIN LIBRARY</p><h2>Skinlar · ' + num(activeSkins.length) + '</h2></div><button class="text-link" data-action="admin-add-skin">＋ Skin</button></div>' +
      '<div class="search-bar"><input id="admin-skin-search" class="search-input" placeholder="Skin yoki hero nomini qidiring..." autocomplete="off"></div>' +
      '<div class="menu-list" id="admin-skin-rows">' + skinRows + '</div>';
  }
  async function loadAdmin() {
    state.tab = "admin";
    if (tg && tg.BackButton) tg.BackButton.show();
    if (!state.me || !state.me.admin) {
      state.adminLoading = false;
      state.adminError = "Admin ruxsati topilmadi. Telegram hisobingizni tekshiring.";
      render();
      return;
    }

    state.adminLoading = true;
    state.adminError = "";
    render();

    const results = await Promise.allSettled([
      api("/miniapp/admin"),
      api("/miniapp/admin/catalog"),
      api("/miniapp/admin/orders")
    ]);
    const errors = [];

    if (results[0].status === "fulfilled") state.adminStats = results[0].value;
    else errors.push("Statistika: " + (results[0].reason?.message || "xatolik"));

    if (results[1].status === "fulfilled") state.adminCatalog = results[1].value;
    else errors.push("Katalog: " + (results[1].reason?.message || "xatolik"));

    if (results[2].status === "fulfilled") state.adminOrders = results[2].value.items || [];
    else errors.push("Buyurtmalar: " + (results[2].reason?.message || "xatolik"));

    state.adminLoading = false;
    state.adminError = errors.join(" · ");
    render();
    if (errors.length) toast("Admin panel qisman yuklandi. Xatolikni panelda ko‘rishingiz mumkin.");
  }

  async function compressImage(file) {
    if (!file) return "";
    if (file.type && !file.type.startsWith("image/")) {
      throw new Error("Rasm faylini tanlang (JPG, PNG, WebP yoki telefon rasmi).");
    }

    let source;
    let objectUrl = "";
    try {
      if (typeof createImageBitmap === "function") {
        try {
          source = await createImageBitmap(file, { imageOrientation: "from-image" });
        } catch (_) {
          source = await createImageBitmap(file);
        }
      }
    } catch (_) {
      source = null;
    }

    // Safari/iOS fallback for formats that createImageBitmap cannot decode.
    if (!source) {
      objectUrl = URL.createObjectURL(file);
      source = await new Promise((resolve, reject) => {
        const image = new Image();
        image.onload = () => resolve(image);
        image.onerror = () => reject(new Error("Telefon rasmi ochilmadi. JPG yoki PNG qilib yuboring."));
        image.src = objectUrl;
      });
    }

    const width = Number(source.width || source.naturalWidth || 0);
    const height = Number(source.height || source.naturalHeight || 0);
    if (!width || !height) {
      if (source && typeof source.close === "function") source.close();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      throw new Error("Rasm o‘lchamini aniqlab bo‘lmadi.");
    }

    const canvas = document.createElement("canvas");
    const ctx = canvas.getContext("2d", { alpha: false });
    if (!ctx) {
      if (source && typeof source.close === "function") source.close();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      throw new Error("Rasmni tayyorlash uchun canvas ochilmadi.");
    }

    const limits = [1280, 1120, 960, 800, 680, 560, 440, 340];
    const qualities = [0.82, 0.74, 0.66, 0.58, 0.50, 0.42, 0.34];
    const maxDataUrlLength = 570000;
    let result = "";

    try {
      for (const maxDimension of limits) {
        const scale = Math.min(1, maxDimension / Math.max(width, height));
        canvas.width = Math.max(1, Math.round(width * scale));
        canvas.height = Math.max(1, Math.round(height * scale));
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(source, 0, 0, canvas.width, canvas.height);

        for (const quality of qualities) {
          // WebP first; JPEG fallback is more compatible with older iOS WebViews.
          const webp = canvas.toDataURL("image/webp", quality);
          if (webp.startsWith("data:image/webp;") && webp.length <= maxDataUrlLength) {
            result = webp;
            break;
          }

          const jpeg = canvas.toDataURL("image/jpeg", quality);
          if (jpeg.startsWith("data:image/jpeg;") && jpeg.length <= maxDataUrlLength) {
            result = jpeg;
            break;
          }
        }
        if (result) break;
      }
    } finally {
      if (source && typeof source.close === "function") source.close();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      canvas.width = 1;
      canvas.height = 1;
    }

    if (!result) {
      throw new Error("Rasmni avtomatik siqib bo‘lmadi. Boshqa surat tanlab ko‘ring.");
    }
    return result;
  }

  function heroForm(heroKey) {
    const hero = heroKey ? (state.adminCatalog.heroes || []).find(h => h.key === heroKey) : null;
    const imageValue = String(hero && hero.image || "");
    const imageUrl = hero && (imageValue.startsWith("http://") || imageValue.startsWith("https://")) ? imageValue : "";
    const roleOptions = ["Tank","Fighter","Assassin","Mage","Marksman","Support"];
    const roleSelect = '<option value="">Tanlanmagan</option>' + roleOptions.map(role => '<option value="' + role + '"' + (hero && hero.role === role ? ' selected' : '') + '>' + role + '</option>').join("");
    openSheet(hero ? "Hero tahrirlash" : "Hero qo‘shish", '<form id="hero-form">' +
      (hero ? '<input type="hidden" name="key" value="' + esc(hero.key) + '">' : '') +
      '<div class="form-field"><label>Hero nomi</label><input name="name" required maxlength="96" value="' + esc(hero ? hero.name : "") + '" placeholder="Masalan: Miya"></div>' +
      '<div class="form-field"><label>Unique key</label><input ' + (hero ? 'value="' + esc(hero.key) + '" disabled' : 'name="key" maxlength="32" placeholder="miya"') + '></div>' +
      '<div class="form-field"><label>Role</label><select name="role">' + roleSelect + '</select></div>' +
      '<div class="form-field"><label>Hero rasmi</label><input name="image" type="file" accept="image/*"></div>' +
      '<div class="form-field"><label>Yoki HTTPS rasm URL</label><input name="imageUrl" type="url" value="' + esc(imageUrl) + '" placeholder="https://..."></div>' +
      '<p class="form-note">Rasm avtomatik kichraytiriladi va siqiladi. Telefon kamerasi bilan olingan katta suratlar ham qabul qilinadi.</p>' +
      '<button class="btn btn-primary btn-wide" type="submit">' + (hero ? "O‘zgarishlarni saqlash" : "Hero saqlash") + '</button></form>');
  }

  function skinForm(heroKey, skinKey) {
    const heroes = (state.adminCatalog && state.adminCatalog.heroes || []).filter(h => h.active);
    const skin = skinKey ? (state.adminCatalog.skins || []).find(s => s.key === skinKey) : null;
    if (!heroes.length) { toast("Avval hero qo‘shing."); heroForm(); return; }
    const selectedHeroKey = (skin && skin.heroKey) || heroKey || heroes[0].key;
    const imageValue = String(skin && skin.image || "");
    const imageUrl = skin && (imageValue.startsWith("http://") || imageValue.startsWith("https://")) ? imageValue : "";
    openSheet(skin ? "Skin tahrirlash" : "Hero uchun skin qo‘shish", '<form id="skin-form">' +
      (skin ? '<input type="hidden" name="key" value="' + esc(skin.key) + '">' : '') +
      '<div class="form-field"><label>Hero</label><select name="heroKey" required>' + heroes.map(h => '<option value="' + esc(h.key) + '"' + (h.key === selectedHeroKey ? ' selected' : '') + '>' + esc(h.name) + '</option>').join("") + '</select></div>' +
      '<div class="form-field"><label>Skin nomi</label><input name="name" required maxlength="120" value="' + esc(skin ? skin.name : "") + '" placeholder="Masalan: Epic Skin"></div>' +
      '<div class="form-field"><label>Unique key</label><input ' + (skin ? 'value="' + esc(skin.key) + '" disabled' : 'name="key" maxlength="40" placeholder="miya-epic"') + '></div>' +
      '<div class="form-field"><label>Skin darajasi / turi</label><select name="rarity">' + ["basic","elite","special","epic","collector","legend","starlight","zodiac","collaboration","limited"].map(r => '<option value="' + r + '"' + ((skin ? skin.rarity : "basic") === r ? ' selected' : '') + '>' + rarityLabel(r) + '</option>').join("") + '</select></div>' +
      '<div class="form-field"><label>Skin rasmi</label><input name="image" type="file" accept="image/png,image/jpeg,image/webp"></div>' +
      '<div class="form-field"><label>Yoki HTTPS rasm URL</label><input name="imageUrl" type="url" value="' + esc(imageUrl) + '" placeholder="https://..."></div>' +
      '<p class="form-note">Skin tanlangan heroga biriktiriladi. Katta telefon rasmlari avtomatik siqiladi; rasmni hozir yoki keyin qo‘shishingiz mumkin.</p>' +
      '<button class="btn btn-primary btn-wide" type="submit">' + (skin ? "O‘zgarishlarni saqlash" : "Skin saqlash") + '</button></form>');
  }

  async function saveCatalogForm(form, type) {
    try {
      const data = new FormData(form);
      const file = data.get("image");
      const imageData = file && file.size ? await compressImage(file) : "";
      const payload = {};
      ["key","name","role","heroKey","rarity","imageUrl"].forEach(k => { if (data.get(k)) payload[k] = data.get(k); });
      if (imageData) payload.imageData = imageData;
      await api("/miniapp/admin/catalog/" + type, { method:"POST", body:payload });
      toast(type === "hero" ? "Hero saqlandi." : "Skin saqlandi.");
      closeSheet();
      const result = await api("/miniapp/admin/catalog");
      state.adminCatalog = result;
      const pub = await api("/miniapp/catalog");
      state.catalog = pub;
      render();
    } catch (error) { toast(error.message || "Saqlashda xatolik"); }
  }

  async function hideCatalogItem(type, key) {
    if (!confirm("Bu element katalogdan yashirilsinmi?")) return;
    try {
      await api("/miniapp/admin/catalog/" + type + "/" + encodeURIComponent(key), { method:"DELETE" });
      state.adminCatalog = await api("/miniapp/admin/catalog");
      state.catalog = await api("/miniapp/catalog");
      render();
      toast("Katalog yangilandi.");
    } catch (error) { toast(error.message || "O‘chirishda xatolik"); }
  }

  function applyFilters() {
    const read = id => $(id) ? $(id).value.trim() : "";
    state.filters.rank = read("#f-rank");
    state.filters.peakRank = read("#f-peak-rank");
    state.filters.minPrice = read("#f-min-price");
    state.filters.maxPrice = read("#f-max-price");
    state.filters.minWinRate = read("#f-winrate");
    state.filters.minSkins = read("#f-skins");
    state.filters.minHeroes = read("#f-heroes");
    state.filters.minCollectionValue = read("#f-min-collection");
    state.filters.maxCollectionValue = read("#f-max-collection");
    const minPrice = Number(state.filters.minPrice || 0);
    const maxPrice = Number(state.filters.maxPrice || 0);
    const win = Number(state.filters.minWinRate || 0);
    const minCollection = Number(state.filters.minCollectionValue || 0);
    const maxCollection = Number(state.filters.maxCollectionValue || 0);
    if (minPrice < 0 || maxPrice < 0 || (maxPrice && minPrice > maxPrice) || win < 0 || win > 100 || minCollection < 0 || maxCollection < 0 || (maxCollection && minCollection > maxCollection)) {
      toast("Filtr qiymatlarini tekshiring."); return;
    }
    closeSheet();
    reloadListings();
  }

  function clearFilters() {
    state.filters = { q:"", rank:"", peakRank:"", minPrice:"", maxPrice:"", minWinRate:"", minSkins:"", minHeroes:"", minCollectionValue:"", maxCollectionValue:"" };
    state.selectedSkins = [];
    closeSheet();
    reloadListings();
  }

  function applySkinSelection() {
    closeSheet();
    reloadListings();
    if (state.tab !== "market") setTab("market");
    else render();
  }

  async function reloadListings() {
    try {
      const params = new URLSearchParams();
      Object.keys(state.filters).forEach(k => { if (state.filters[k]) params.set(k, state.filters[k]); });
      if (state.selectedSkins.length) params.set("skinKeys", state.selectedSkins.join(","));
      const data = await api("/miniapp/v2/listings?" + params.toString());
      state.listings = data.items || [];
      render();
    } catch (error) { toast(error.message || "Qidiruvda xatolik"); }
  }

  function continueBotAction(action) {
    if (!tg) {
      toast("Bu amalni Telegram bot ichida oching.");
      return;
    }
    closeSheet();
    const username = state.me && state.me.botUsername;
    if (username && typeof tg.openTelegramLink === "function") {
      tg.openTelegramLink("https://t.me/" + encodeURIComponent(username) + "?start=" + encodeURIComponent(action));
      return;
    }
    // Compatibility fallback for older keyboard-launched Mini Apps.
    if (typeof tg.sendData === "function") tg.sendData(JSON.stringify({ action: action }));
    else toast("Bot havolasi olinmadi. Botni qayta oching.");
  }

  async function cancelOrder(id) {
    if (!confirm("Buyurtmani bekor qilasizmi?")) return;
    try {
      await api("/miniapp/orders/" + id + "/cancel", { method:"POST", body:{} });
      await refreshOrders();
      render();
      toast("Buyurtma bekor qilindi.");
    } catch (error) { toast(error.message || "Bekor qilish amalga oshmadi"); }
  }

  async function adClick(id) {
    try {
      const data = await api("/miniapp/ads/" + id + "/click", { method:"POST", body:{} });
      if (data.targetUrl && /^https?:\/\//i.test(data.targetUrl)) {
        if (tg) tg.openLink(data.targetUrl); else window.open(data.targetUrl, "_blank", "noopener");
      }
    } catch (_) {}
  }

  function handleAction(action, target) {
    if (action === "close-sheet") closeSheet();
    else if (action === "filters") openFilters();
    else if (action === "quick-filter") {
      const key = target.dataset.filter;
      if (key === "heroes50") state.filters.minHeroes = "50";
      else if (key === "skins100") state.filters.minSkins = "100";
      else if (key === "wr55") state.filters.minWinRate = "55";
      else if (key === "reset") {
        state.filters = { q:"", rank:"", peakRank:"", minPrice:"", maxPrice:"", minWinRate:"", minSkins:"", minHeroes:"", minCollectionValue:"", maxCollectionValue:"" };
        state.selectedSkins = [];
      }
      reloadListings();
    }
    else if (action === "open-skin-finder") openSkinFinder();
    else if (action === "choose-hero" || action === "skin-hero") openHeroSkins(target.dataset.key);
    else if (action === "choose-skin") { state.selectedSkins = [target.dataset.key]; setTab("market"); reloadListings(); }
    else if (action === "toggle-search-skin") {
      const key = target.dataset.key;
      const index = state.selectedSkins.indexOf(key);
      if (index >= 0) state.selectedSkins.splice(index, 1); else state.selectedSkins.push(key);
      const hero = target.closest(".sheet-panel") ? state.catalog.heroes.find(h => state.catalog.skins.some(s => s.key === key && s.heroKey === h.key)) : null;
      if (hero) openHeroSkins(hero.key);
    }
    else if (action === "apply-skins") applySkinSelection();
    else if (action === "clear-skins") { state.selectedSkins = []; openSkinFinder(); }
    else if (action === "apply-filters") applyFilters();
    else if (action === "clear-filters") clearFilters();
    else if (action === "detail") openListingDetail(target.dataset.id);
    else if (action === "contact-seller") contactSeller(target.dataset.id);
    else if (action === "open-channel-post") {
      const url = target.dataset.url || "";
      if (url && tg && typeof tg.openTelegramLink === "function") tg.openTelegramLink(url);
      else if (url && tg && typeof tg.openLink === "function") tg.openLink(url);
      else if (url) window.open(url, "_blank", "noopener");
    }
    else if (action === "mark-paid") markPaid(target.dataset.id);
    else if (action === "continue-sell") continueBotAction("create_listing");
    else if (action === "ad-click") adClick(target.dataset.id);
    else if (action === "admin") loadAdmin();
    else if (action === "admin-refresh") loadAdmin();
    else if (action === "admin-add-hero") heroForm();
    else if (action === "admin-add-skin") skinForm(target.dataset.key || "");
    else if (action === "admin-edit-hero") heroForm(target.dataset.key);
    else if (action === "admin-edit-skin") skinForm("", target.dataset.key);
    else if (action === "admin-delete-hero") hideCatalogItem("hero", target.dataset.key);
    else if (action === "admin-delete-skin") hideCatalogItem("skin", target.dataset.key);
    else if (action === "admin-order-confirm") adminOrderAction(target.dataset.id, "confirm");
    else if (action === "admin-order-reject") adminOrderAction(target.dataset.id, "reject");
    else if (action === "orders") setTab("orders");
    else if (action === "profile") setTab("profile");
    else if (action === "my-listings") continueBotAction("my_listings");
    else if (action === "deposit") continueBotAction("balance");
    else if (action === "cancel-order") cancelOrder(target.dataset.id);
    else if (action === "mlbb-account") openMlbbAccountSheet();
    else if (action === "save-mlbb-account") saveMlbbAccount();
    else if (action === "unlink-mlbb-account") unlinkMlbbAccount();
    else if (action === "sell-info" || action === "sell-skins" || action === "sell-publish") continueBotAction("create_listing");
  }

  document.addEventListener("click", event => {
    const tab = event.target.closest("[data-tab]");
    if (tab) { setTab(tab.dataset.tab); return; }
    const action = event.target.closest("[data-action]");
    if (action) { event.preventDefault(); handleAction(action.dataset.action, action); }
  });

  document.addEventListener("input", event => {
    if (event.target.id === "admin-hero-search" || event.target.id === "admin-skin-search") {
      const kind = event.target.id === "admin-hero-search" ? "hero" : "skin";
      const q = event.target.value.toLowerCase().trim();
      document.querySelectorAll('[data-catalog-kind="' + kind + '"]').forEach(row => {
        row.hidden = !String(row.dataset.catalogName || "").includes(q);
      });
    }
    if (event.target.id === "f-min-price") state.filters.minPrice = event.target.value;
    if (event.target.id === "f-min-collection") state.filters.minCollectionValue = event.target.value;
    if (event.target.id === "f-max-collection") state.filters.maxCollectionValue = event.target.value;
    if (event.target.id === "f-max-price") state.filters.maxPrice = event.target.value;
    if (event.target.id === "f-winrate") state.filters.minWinRate = event.target.value;
    if (event.target.id === "f-skins") state.filters.minSkins = event.target.value;
    if (event.target.id === "f-heroes") state.filters.minHeroes = event.target.value;
    if (event.target.id === "market-query") {
      state.filters.q = event.target.value;
      clearTimeout(state.searchTimer);
      state.searchTimer = setTimeout(reloadListings, 300);
    }
  });

  document.addEventListener("change", event => {
    if (event.target.id === "sort-select") { state.sort = event.target.value; render(); }
    if (event.target.id === "f-rank") state.filters.rank = event.target.value;
    if (event.target.id === "f-peak-rank") state.filters.peakRank = event.target.value;
  });

  document.addEventListener("submit", event => {
    if (event.target.id === "hero-form") { event.preventDefault(); saveCatalogForm(event.target, "hero"); }
    if (event.target.id === "skin-form") { event.preventDefault(); saveCatalogForm(event.target, "skin"); }
  });

  document.addEventListener("click", event => {
    const card = event.target.closest("[data-action='detail']");
    if (card && card.closest(".sheet-panel")) return;
  });

  if (tg && tg.BackButton) tg.BackButton.onClick(backToHome);
  loadBase();
})();
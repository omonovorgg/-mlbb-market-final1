(() => {
"use strict";
const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
const params = new URLSearchParams(window.location.search);
const mode = params.get("mode") === "main_hero" ? "main_hero" : "skins";
const MAX_SKINS = 6;
const PAGE_SIZE = 24;
const selected = new Set((params.get("selected") || "").split(",").filter(Boolean).slice(0, MAX_SKINS));
const state = {heroes:[],skins:[],mainHeroKey:"",activeHeroKey:"",view:"heroes",mainVisible:PAGE_SIZE,browserVisible:PAGE_SIZE};
const rarityLabels = {basic:"Basic",elite:"Elite",special:"Special",epic:"Epic",collector:"Collector",legend:"Legend",starlight:"Starlight",zodiac:"Zodiac",collaboration:"Collaboration",limited:"Limited"};
const $ = id => document.getElementById(id);
function esc(v){return String(v==null?"":v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;");}
function heroByKey(key){return state.heroes.find(hero=>hero.key===key);}
function skinByKey(key){return state.skins.find(skin=>skin.key===key);}
function imageMarkup(url,name){return url?'<img src="'+esc(url)+'" alt="'+esc(name)+'" loading="lazy">':'<div class="placeholder">'+esc(String(name||"?").slice(0,1).toUpperCase())+'</div>';}
function toast(message){const node=$("toast");node.textContent=message;node.classList.add("show");clearTimeout(toast.timer);toast.timer=setTimeout(()=>node.classList.remove("show"),2300);}
function filteredHeroes(query){const q=String(query||"").trim().toLowerCase();return state.heroes.filter(h=>!q||h.name.toLowerCase().includes(q)||String(h.role||"").toLowerCase().includes(q));}
function selectedForHero(key){return state.skins.filter(s=>s.heroKey===key&&selected.has(s.key));}
function updateFooter(){
  const count=selected.size;
  $("selection-count").textContent=mode==="main_hero"?(state.mainHeroKey?heroByKey(state.mainHeroKey).name:"Hero tanlanmagan"):count+" / "+MAX_SKINS+" ta skin tanlandi";
  $("selection-note").textContent=mode==="main_hero"?"Bitta asosiy qahramonni belgilang":(state.view==="skins"?"Boshqa hero'ga o‘tish uchun Tanlash'ni bosing":"Tanlangan skinlar pastda saqlanadi");
  const strip=$("selected-skins-strip");
  if(mode!=="skins"||!count){strip.hidden=true;strip.innerHTML="";return;}
  strip.hidden=false;
  strip.innerHTML=Array.from(selected).map(key=>{
    const skin=skinByKey(key);if(!skin)return "";
    return '<button type="button" class="selected-skin-thumb" data-remove-skin="'+esc(key)+'" title="'+esc(skin.name)+'">'+imageMarkup(skin.image,skin.name)+'<span>×</span></button>';
  }).join("");
}
function renderMainHeroes(){
  const all=filteredHeroes($("hero-search").value);
  const visible=all.slice(0,state.mainVisible);
  $("hero-count").textContent=all.length+" ta";
  $("hero-empty").hidden=visible.length>0;
  $("hero-grid").innerHTML=visible.map(hero=>'<button type="button" class="hero-card '+(state.mainHeroKey===hero.key?"selected":"")+'" data-main-hero="'+esc(hero.key)+'"><div class="hero-art">'+imageMarkup(hero.image,hero.name)+'</div><div class="hero-meta"><span class="hero-name">'+esc(hero.name)+'</span><span class="hero-role">'+esc(hero.role||"MLBB Hero")+'</span></div></button>').join("");
  $("hero-more").hidden=visible.length>=all.length;
  $("confirm-button").disabled=!state.mainHeroKey;
  $("confirm-button").innerHTML='Hero tanlash <span>→</span>';
  $("skip-button").hidden=true;
  updateFooter();
}
function renderHeroBrowser(){
  const all=filteredHeroes($("skin-hero-search").value);
  const visible=all.slice(0,state.browserVisible);
  $("hero-browser-count").textContent=all.length+" ta";
  $("hero-browser-grid").innerHTML=visible.map(hero=>{
    const count=selectedForHero(hero.key).length;
    return '<button type="button" class="hero-browser-card '+(hero.key===state.activeHeroKey?"active":"")+'" data-open-hero="'+esc(hero.key)+'"><div class="hero-browser-art">'+imageMarkup(hero.image,hero.name)+(count?'<span class="hero-picked-count">'+count+' ✓</span>':"")+'</div><span>'+esc(hero.name)+'</span></button>';
  }).join("");
  $("hero-browser-more").hidden=visible.length>=all.length;
}
function showHeroBrowser(){
  state.view="heroes";
  $("hero-browser-view").hidden=false;
  $("hero-skins-view").hidden=true;
  $("step-label").textContent="02 / 02";
  $("page-title").textContent="Hero tanlang";
  $("page-subtitle").textContent="Boshqa qahramonni bosing — skinlari alohida ochiladi.";
  $("confirm-button").disabled=selected.size===0;
  $("confirm-button").innerHTML='Tanlovni saqlash <span>→</span>';
  $("skip-button").hidden=false;
  renderHeroBrowser();
  updateFooter();
}
function showHeroSkins(key){
  const hero=heroByKey(key);if(!hero)return;
  state.view="skins";state.activeHeroKey=key;
  $("hero-browser-view").hidden=true;
  $("hero-skins-view").hidden=false;
  $("step-label").textContent="SKINLAR";
  $("page-title").textContent=hero.name;
  $("page-subtitle").textContent="Kerakli skinlarni belgilang, so‘ng Tanlash tugmasini bosing.";
  $("active-hero-name").textContent=hero.name;
  $("active-hero-art").innerHTML=imageMarkup(hero.image,hero.name);
  const skins=state.skins.filter(s=>s.heroKey===key);
  $("skin-count").textContent=skins.length+" ta skin";
  $("skin-empty").hidden=skins.length>0;
  $("skin-grid").innerHTML=skins.map(skin=>{
    const chosen=selected.has(skin.key);
    return '<button type="button" class="skin-card '+(chosen?"selected":"")+'" data-skin-key="'+esc(skin.key)+'"><div class="skin-art">'+imageMarkup(skin.image,skin.name)+'<span class="skin-badge">'+(chosen?"✓":"+")+'</span></div><div class="skin-meta"><span class="skin-name">'+esc(skin.name)+'</span><span class="skin-rarity">'+esc(rarityLabels[skin.rarity]||skin.rarity||"Skin")+'</span></div></button>';
  }).join("");
  $("confirm-button").disabled=false;
  $("confirm-button").innerHTML='Tanlash · '+selectedForHero(key).length+' <span>✓</span>';
  $("skip-button").hidden=true;
  updateFooter();
}
function sendResult(payload){if(!tg||typeof tg.sendData!=="function"){toast("Bu oynani Telegram bot ichidan oching.");return;}tg.sendData(JSON.stringify(payload));}
function setupMode(){
  $("hero-mode").hidden=mode!=="main_hero";
  $("skin-mode").hidden=mode!=="skins";
  $("skip-button").hidden=mode!=="skins";
  if(mode==="main_hero"){$("step-label").textContent="01 / 02";$("page-title").textContent="Asosiy qahramon";$("page-subtitle").textContent="133 ta qahramonni qidirib yoki rasmlaridan tanlang.";}
  else{$("step-label").textContent="02 / 02";$("page-title").textContent="Hero tanlang";$("page-subtitle").textContent="Hero ustiga bosing — uning skinlari alohida ochiladi.";}
}
async function init(){
  if(tg){try{tg.ready();tg.expand();tg.setHeaderColor("#080d18");tg.setBackgroundColor("#080d18");}catch(_){}}
  setupMode();
  try{
    const response=await fetch("/miniapp/catalog",{cache:"no-store"});
    if(!response.ok)throw new Error("Katalogni yuklab bo‘lmadi.");
    const data=await response.json();
    state.heroes=Array.isArray(data.heroes)?data.heroes:[];
    state.skins=Array.isArray(data.skins)?data.skins:[];
    if(!state.heroes.length)throw new Error("Hero katalogi bo‘sh.");
    const valid=new Set(state.skins.map(s=>s.key));
    for(const key of Array.from(selected))if(!valid.has(key))selected.delete(key);
    if(mode==="main_hero")renderMainHeroes();else showHeroBrowser();
  }catch(error){
    $("hero-grid").innerHTML="";$("hero-browser-grid").innerHTML="";$("skin-grid").innerHTML="";
    $("hero-empty").hidden=false;$("hero-empty").textContent=error.message||"Katalog yuklanmadi.";
    $("skin-empty").hidden=false;$("skin-empty").textContent=error.message||"Katalog yuklanmadi.";
    $("confirm-button").disabled=true;
  }
}
$("hero-search").addEventListener("input",()=>{state.mainVisible=PAGE_SIZE;renderMainHeroes();});
$("clear-search").addEventListener("click",()=>{$("hero-search").value="";state.mainVisible=PAGE_SIZE;renderMainHeroes();});
$("hero-more").addEventListener("click",()=>{state.mainVisible+=PAGE_SIZE;renderMainHeroes();});
$("skin-hero-search").addEventListener("input",()=>{state.browserVisible=PAGE_SIZE;renderHeroBrowser();});
$("clear-skin-search").addEventListener("click",()=>{$("skin-hero-search").value="";state.browserVisible=PAGE_SIZE;renderHeroBrowser();});
$("hero-browser-more").addEventListener("click",()=>{state.browserVisible+=PAGE_SIZE;renderHeroBrowser();});
$("back-to-heroes").addEventListener("click",showHeroBrowser);
document.addEventListener("click",event=>{
  const mainHero=event.target.closest("[data-main-hero]");
  if(mainHero&&mode==="main_hero"){state.mainHeroKey=mainHero.dataset.mainHero;renderMainHeroes();return;}
  const openHero=event.target.closest("[data-open-hero]");
  if(openHero&&mode==="skins"){showHeroSkins(openHero.dataset.openHero);return;}
  const skin=event.target.closest("[data-skin-key]");
  if(skin&&mode==="skins"&&state.view==="skins"){
    const key=skin.dataset.skinKey;
    if(selected.has(key))selected.delete(key);
    else{if(selected.size>=MAX_SKINS){toast("Bitta e'londa turli hero'lardan jami 6 ta muhim skin tanlash mumkin.");return;}selected.add(key);}
    showHeroSkins(state.activeHeroKey);return;
  }
  const remove=event.target.closest("[data-remove-skin]");
  if(remove&&mode==="skins"){
    selected.delete(remove.dataset.removeSkin);
    if(state.view==="skins")showHeroSkins(state.activeHeroKey);
    else{renderHeroBrowser();updateFooter();$("confirm-button").disabled=selected.size===0;}
  }
});
$("confirm-button").addEventListener("click",()=>{
  if(mode==="main_hero"){const hero=heroByKey(state.mainHeroKey);if(hero)sendResult({action:"select_main_hero",heroKey:hero.key,heroName:hero.name});return;}
  if(state.view==="skins"){showHeroBrowser();return;}
  if(!selected.size){toast("Avval kamida bitta muhim skin tanlang yoki o‘tkazib yuboring.");return;}
  sendResult({action:"select_important_skins",skinKeys:Array.from(selected).slice(0,MAX_SKINS)});
});
$("skip-button").addEventListener("click",()=>sendResult({action:"select_important_skins",skinKeys:[]}));
init();
})();
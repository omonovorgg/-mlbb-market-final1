(() => {
"use strict";
const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
const params = new URLSearchParams(window.location.search);
const mode = params.get("mode") === "main_hero" ? "main_hero" : "skins";
const initialHeroKey = params.get("mainHero") || "";
const selected = new Set((params.get("selected") || "").split(",").filter(Boolean));
const rarityLabels = {basic:"Oddiy",elite:"Elite",special:"Special",epic:"Epic",collector:"Collector",legend:"Legend",starlight:"Starlight",zodiac:"Zodiac",collaboration:"Collaboration",limited:"Limited"};
const state = {heroes:[],skins:[],activeHeroKey:initialHeroKey,mainHeroKey:"",visited:[]};
const $ = id => document.getElementById(id);
function esc(v){return String(v==null?"":v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;");}
function heroByKey(key){return state.heroes.find(h=>h.key===key);}
function imageMarkup(url,name){return url?'<img src="'+esc(url)+'" alt="'+esc(name)+'" loading="lazy">':'<div class="placeholder">'+esc(String(name||"?").slice(0,1).toUpperCase())+'</div>';}
function toast(message){const node=$("toast");node.textContent=message;node.classList.add("show");clearTimeout(toast.timer);toast.timer=setTimeout(()=>node.classList.remove("show"),2300);}
function addVisited(key){if(key&&!state.visited.includes(key))state.visited.push(key);}
function renderMainHeroes(){
 const q=$("hero-search").value.trim().toLowerCase();
 const list=state.heroes.filter(h=>!q||h.name.toLowerCase().includes(q)||String(h.role||"").toLowerCase().includes(q));
 const shown=q?list.slice(0,30):list.slice(0,18);
 $("hero-count").textContent=list.length+" ta";$("hero-empty").hidden=shown.length>0;
 $("hero-grid").innerHTML=shown.map(h=>'<button type="button" class="hero-card '+(state.mainHeroKey===h.key?"selected":"")+'" data-hero-key="'+esc(h.key)+'"><div class="hero-art">'+imageMarkup(h.image,h.name)+'</div><div class="hero-meta"><span class="hero-name">'+esc(h.name)+'</span><span class="hero-role">'+esc(h.role||"MLBB Hero")+'</span></div></button>').join("");
 $("selection-count").textContent=state.mainHeroKey?heroByKey(state.mainHeroKey).name:"Hero tanlanmagan";
 $("selection-note").textContent=state.mainHeroKey?"Asosiy qahramon tanlandi":"Bitta asosiy qahramonni belgilang";
 $("confirm-button").disabled=!state.mainHeroKey;
}
function renderHeroSearchResults(){
 const q=$("skin-hero-search").value.trim().toLowerCase();
 if(!q){$("hero-results").hidden=true;$("hero-results").innerHTML="";return;}
 const matches=state.heroes.filter(h=>h.name.toLowerCase().includes(q)).slice(0,8);
 $("hero-results").hidden=false;
 $("hero-results").innerHTML=matches.map(h=>'<button type="button" class="hero-result" data-add-hero="'+esc(h.key)+'">'+imageMarkup(h.image,h.name)+'<span>'+esc(h.name)+'</span></button>').join("")||'<div class="empty-state">Qahramon topilmadi.</div>';
}
function renderHeroTabs(){
 $("hero-tabs").innerHTML=state.visited.map(key=>{const h=heroByKey(key);if(!h)return "";return '<button type="button" class="hero-tab '+(key===state.activeHeroKey?"active":"")+'" data-switch-hero="'+esc(key)+'">'+imageMarkup(h.image,h.name)+'<span>'+esc(h.name)+'</span></button>';}).join("");
}
function renderSkins(){
 const hero=heroByKey(state.activeHeroKey);$("active-hero-name").textContent=hero?hero.name:"Skinlar";
 const list=state.skins.filter(s=>s.heroKey===state.activeHeroKey);$("skin-count").textContent=list.length+" ta skin";$("skin-empty").hidden=list.length>0;
 $("skin-grid").innerHTML=list.map(s=>{const yes=selected.has(s.key);return '<button type="button" class="skin-card '+(yes?"selected":"")+'" data-skin-key="'+esc(s.key)+'"><div class="skin-art">'+imageMarkup(s.image,s.name)+'<span class="skin-badge">'+(yes?"✓":"+")+'</span></div><div class="skin-meta"><span class="skin-name">'+esc(s.name)+'</span><span class="skin-rarity">'+esc(rarityLabels[s.rarity]||s.rarity||"Skin")+'</span></div></button>';}).join("");
 $("selection-count").textContent=selected.size+" ta skin tanlandi";$("selection-note").textContent="Ko‘pi bilan 30 ta muhim skin";$("confirm-button").disabled=false;
}
function setActiveHero(key){if(!heroByKey(key))return;state.activeHeroKey=key;addVisited(key);$("skin-hero-search").value="";$("hero-results").hidden=true;renderHeroTabs();renderSkins();}
function sendResult(payload){if(!tg||typeof tg.sendData!=="function"){toast("Oynani Telegram bot ichidan oching.");return;}tg.sendData(JSON.stringify(payload));}
function setupMode(){
 $("hero-mode").hidden=mode!=="main_hero";$("skin-mode").hidden=mode!=="skins";$("skip-button").hidden=mode!=="skins";
 if(mode==="main_hero"){$("step-label").textContent="01 / 02";$("page-title").textContent="Asosiy qahramon";$("page-subtitle").textContent="Qidiruvdan foydalaning yoki qahramonni rasmlaridan tanlang.";$("confirm-button").innerHTML='Hero tanlash <span>→</span>';}
 else{$("step-label").textContent="02 / 02";$("page-title").textContent="Muhim skinlar";$("page-subtitle").textContent="Skin nomini yodlash shart emas — rasmiga qarab belgilang. Boshqa hero ham qo‘shish mumkin.";$("confirm-button").innerHTML='Tanlovni saqlash <span>→</span>';}
}
async function init(){
 if(tg){try{tg.ready();tg.expand();tg.setHeaderColor("#080d18");tg.setBackgroundColor("#080d18");}catch(_){}}
 setupMode();
 try{
  const response=await fetch("/miniapp/catalog",{cache:"no-store"});if(!response.ok)throw new Error("Katalogni yuklab bo‘lmadi.");
  const data=await response.json();state.heroes=Array.isArray(data.heroes)?data.heroes:[];state.skins=Array.isArray(data.skins)?data.skins:[];
  if(!state.heroes.length)throw new Error("Hero katalogi bo‘sh.");
  if(mode==="main_hero")renderMainHeroes();
  else{const first=heroByKey(initialHeroKey)||state.heroes[0];state.activeHeroKey=first.key;addVisited(first.key);renderHeroTabs();renderSkins();}
 }catch(error){$("hero-grid").innerHTML="";$("skin-grid").innerHTML="";$("hero-empty").hidden=false;$("hero-empty").textContent=error.message||"Katalog yuklanmadi.";$("skin-empty").hidden=false;$("skin-empty").textContent=error.message||"Katalog yuklanmadi.";$("confirm-button").disabled=true;}
}
$("hero-search").addEventListener("input",renderMainHeroes);
$("clear-search").addEventListener("click",()=>{$("hero-search").value="";renderMainHeroes();});
$("skin-hero-search").addEventListener("input",renderHeroSearchResults);
$("clear-skin-search").addEventListener("click",()=>{$("skin-hero-search").value="";renderHeroSearchResults();});
document.addEventListener("click",event=>{
 const hero=event.target.closest("[data-hero-key]");if(hero&&mode==="main_hero"){state.mainHeroKey=hero.dataset.heroKey;renderMainHeroes();return;}
 const add=event.target.closest("[data-add-hero]");if(add&&mode==="skins"){setActiveHero(add.dataset.addHero);return;}
 const tab=event.target.closest("[data-switch-hero]");if(tab&&mode==="skins"){setActiveHero(tab.dataset.switchHero);return;}
 const skin=event.target.closest("[data-skin-key]");if(skin&&mode==="skins"){const key=skin.dataset.skinKey;if(selected.has(key))selected.delete(key);else{if(selected.size>=30){toast("Bir e’londa ko‘pi bilan 30 ta muhim skin tanlash mumkin.");return;}selected.add(key);}renderSkins();}
});
$("confirm-button").addEventListener("click",()=>{
 if(mode==="main_hero"){const hero=heroByKey(state.mainHeroKey);if(hero)sendResult({action:"select_main_hero",heroKey:hero.key,heroName:hero.name});}
 else sendResult({action:"select_important_skins",skinKeys:Array.from(selected)});
});
$("skip-button").addEventListener("click",()=>sendResult({action:"select_important_skins",skinKeys:[]}));
init();
})();
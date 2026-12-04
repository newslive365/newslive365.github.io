// NewsLive365 front-end — reads news-data.json (same-origin file) and renders it.
// news-data.json is produced/refreshed by scripts/fetch_news.py, normally run on a schedule
// by .github/workflows/update-news.yml. This file never calls any external API itself —
// it only reads the JSON that already sits next to it.

const REFRESH_MS = 5 * 60 * 1000; // re-read the local JSON every 5 minutes
let newsData = null;

function fmtTime(iso){
  try{
    const d = new Date(iso);
    return d.toLocaleString('hi-IN', { day:'2-digit', month:'short', hour:'2-digit', minute:'2-digit' });
  }catch(e){ return ''; }
}

function cardHTML(item, big){
  const sample = (item.link === '#') ? '<span class="sample-flag">सैंपल</span>' : '';
  if (big){
    return `
      <a class="hero-main" href="${item.link}" target="_blank" rel="noopener">
        <span class="cat-pill">${item.category || ''}</span>
        <h1>${item.title}</h1>
        <p>${item.summary || ''}</p>
        ${sample}
        <div class="meta"><span>${item.source || ''}</span><span>${fmtTime(item.time)}</span></div>
      </a>`;
  }
  return `
    <a class="news-card" href="${item.link}" target="_blank" rel="noopener">
      <span class="cat-pill">${item.category || ''}</span>
      <h3>${item.title}</h3>
      <p>${item.summary || ''}</p>
      ${sample}
      <div class="meta"><span>${item.source || ''}</span><span>${fmtTime(item.time)}</span></div>
    </a>`;
}

function renderGrid(elId, items, limit){
  const el = document.getElementById(elId);
  if (!el) return;
  const list = (items || []).slice(0, limit || 6);
  el.innerHTML = list.map(it => cardHTML(it, false)).join('') ||
    '<p style="color:var(--muted)">इस श्रेणी में अभी कोई खबर उपलब्ध नहीं है।</p>';
}

function renderHero(items){
  const el = document.getElementById('heroGrid');
  if (!el || !items || !items.length) return;
  const [main, ...rest] = items;
  const side = rest.slice(0, 3).map(it => cardHTML(it, false)).join('');
  el.innerHTML = cardHTML(main, true) + `<div class="hero-side">${side}</div>`;
}

function renderTicker(allItems){
  const track = document.getElementById('tickerTrack');
  if (!track) return;
  const headlines = allItems.slice(0, 12).map(it => it.title).join('   ★   ') || 'कोई ब्रेकिंग न्यूज़ नहीं';
  track.innerHTML = `<span>${headlines}</span>`;
}

function flattenAll(categories){
  return Object.values(categories || {}).flat();
}

function renderAll(data){
  const cats = data.categories || {};
  renderHero(cats.home || []);
  renderGrid('grid-india', cats.india, 6);
  renderGrid('grid-world', cats.world, 6);
  renderGrid('grid-sports', cats.sports, 6);
  renderGrid('grid-entertainment', cats.entertainment, 6);
  renderGrid('grid-business', cats.business, 6);
  renderGrid('grid-tech', cats.tech, 6);
  renderTicker((cats.home || []).concat(cats.india || []));

  const updStatus = document.getElementById('updateStatus');
  const footerUpdated = document.getElementById('footerUpdated');
  const when = data.updated ? fmtTime(data.updated) : '—';
  if (updStatus) updStatus.textContent = (data.note ? data.note + ' · ' : '') + 'अंतिम अपडेट: ' + when;
  if (footerUpdated) footerUpdated.textContent = when;
}

async function loadNews(){
  try{
    const res = await fetch('news-data.json', { cache: 'no-store' });
    const data = await res.json();
    newsData = data;
    renderAll(data);
  }catch(err){
    const updStatus = document.getElementById('updateStatus');
    if (updStatus) updStatus.textContent = 'खबरें लोड नहीं हो पाईं। news-data.json जांचें।';
    console.error('NewsLive365: failed to load news-data.json', err);
  }
}

function startClock(){
  const el = document.getElementById('liveClock');
  if (!el) return;
  const tick = () => {
    el.textContent = new Date().toLocaleString('hi-IN', {
      weekday:'short', day:'2-digit', month:'short', year:'numeric',
      hour:'2-digit', minute:'2-digit', second:'2-digit'
    });
  };
  tick();
  setInterval(tick, 1000);
}

function wireNav(){
  const toggle = document.getElementById('menuToggle');
  const nav = document.getElementById('mainNav');
  if (toggle && nav){
    toggle.addEventListener('click', () => nav.classList.toggle('open'));
  }
  document.querySelectorAll('.nav-link').forEach(link => {
    link.addEventListener('click', () => {
      document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));
      link.classList.add('active');
      if (nav) nav.classList.remove('open');
    });
  });
  const refreshBtn = document.getElementById('refreshBtn');
  if (refreshBtn) refreshBtn.addEventListener('click', loadNews);
}

document.getElementById('year') && (document.getElementById('year').textContent = new Date().getFullYear());
wireNav();
startClock();
loadNews();
setInterval(loadNews, REFRESH_MS);

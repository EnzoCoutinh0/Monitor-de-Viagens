/* Funções compartilhadas por todas as páginas. */
'use strict';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const esc = value =>
  String(value ?? '').replace(
    /[&<>'"]/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[c],
  );
const moneyFmt = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
const money = value => moneyFmt.format(Number(value) || 0);
const parseMoney = text => {
  let s = String(text ?? '').replace(/[^\d,.-]/g, '');
  if (s.includes(',')) s = s.replace(/\./g, '').replace(',', '.');
  const n = parseFloat(s);
  return Number.isFinite(n) ? n : NaN;
};
const capitalize = s => {
  const v = String(s ?? '').trim();
  return v ? v[0].toLocaleUpperCase('pt-BR') + v.slice(1) : '';
};
const csrfToken = () => $('meta[name="csrf-token"]')?.content || '';

/* Datas no fuso local (evita o “dia anterior” do toISOString). */
const isoDate = (d = new Date()) => {
  const x = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return x.toISOString().slice(0, 10);
};
const addDays = (n, base = new Date()) => {
  const d = new Date(base);
  d.setDate(d.getDate() + n);
  return d;
};
const brDate = (iso, opts = {}) => new Date(iso + 'T12:00:00').toLocaleDateString('pt-BR', opts);

/* Chamada à API com CSRF e mensagens de erro claras. */
async function api(url, { method = 'GET', body } = {}) {
  const headers = { Accept: 'application/json' };
  if (method !== 'GET') headers['X-CSRFToken'] = csrfToken();
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new Error('Sem conexão com o servidor. Verifique sua internet.');
  }
  if (response.status === 401) {
    location.href = '/?next=' + encodeURIComponent(location.pathname + location.search);
    throw new Error('Sua sessão expirou.');
  }
  let data = {};
  try {
    data = await response.json();
  } catch {
    /* resposta vazia */
  }
  if (!response.ok) throw new Error(data.error || 'Não foi possível concluir. Tente de novo.');
  return data;
}

/* Avisos rápidos no rodapé (no lugar de alert()). */
function toast(message, type = 'ok') {
  const box = $('#toasts');
  if (!box) return;
  const el = document.createElement('div');
  el.className = 'toast' + (type === 'error' ? ' error' : '');
  el.textContent = message;
  box.append(el);
  while (box.children.length > 3) box.firstElementChild.remove();
  setTimeout(() => el.remove(), type === 'error' ? 6000 : 3500);
}

/* Envolve uma ação assíncrona: desativa o botão e mostra o erro, se houver. */
async function withButton(button, action) {
  if (button) button.disabled = true;
  try {
    return await action();
  } catch (err) {
    toast(err.message, 'error');
  } finally {
    if (button) button.disabled = false;
  }
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    window.prompt('Copie o link abaixo:', text);
    return false;
  }
}

const emptyState = (title, detail = '') =>
  `<div class="empty-state"><strong>${esc(title)}</strong>${detail ? `<p>${esc(detail)}</p>` : ''}</div>`;
const loading = (text = 'Carregando...') => `<div class="loading">${esc(text)}</div>`;

/* Autocompletar de cidades, com navegação pelo teclado. */
function autocomplete(input) {
  const list = input?.parentElement?.querySelector('.suggestions');
  if (!input || !list) return;
  let timer = 0,
    items = [],
    active = -1;
  const close = () => {
    list.classList.remove('open');
    active = -1;
  };
  const choose = i => {
    if (items[i]) {
      input.value = items[i].label;
      close();
      input.dispatchEvent(new Event('change'));
    }
  };
  const render = () => {
    list.innerHTML = items
      .map(
        (x, i) =>
          `<button type="button" class="suggestion${i === active ? ' active' : ''}" data-i="${i}" role="option"><b>${esc(x.nome)}</b><span>${esc(x.uf)}</span></button>`,
      )
      .join('');
    list.classList.toggle('open', items.length > 0);
  };
  list.addEventListener('pointerdown', e => {
    const b = e.target.closest('.suggestion');
    if (b) {
      e.preventDefault();
      choose(Number(b.dataset.i));
    }
  });
  input.addEventListener('input', () => {
    clearTimeout(timer);
    const q = input.value.trim();
    if (!q) {
      items = [];
      close();
      return;
    }
    timer = setTimeout(async () => {
      try {
        items = await api('/api/cidades?q=' + encodeURIComponent(q));
        active = -1;
        render();
      } catch {
        close();
      }
    }, 150);
  });
  input.addEventListener('keydown', e => {
    if (!list.classList.contains('open')) return;
    if (e.key === 'ArrowDown') {
      active = Math.min(items.length - 1, active + 1);
      render();
      e.preventDefault();
    } else if (e.key === 'ArrowUp') {
      active = Math.max(0, active - 1);
      render();
      e.preventDefault();
    } else if (e.key === 'Enter' && active >= 0) {
      choose(active);
      e.preventDefault();
    } else if (e.key === 'Escape') close();
  });
  input.addEventListener('blur', () => setTimeout(close, 150));
}

/* Mapa com marcadores. Retorna o mapa (ou null se o Leaflet não carregou). */
function drawMap(el, points, previous) {
  if (previous) previous.remove();
  if (!el) return null;
  if (!window.L) {
    el.innerHTML = emptyState('Mapa indisponível', 'Não foi possível carregar o mapa.');
    return null;
  }
  const map = L.map(el, { scrollWheelZoom: false }).setView([-14.235, -51.925], 4);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(map);
  const valid = points
    .filter(p => p.lat != null && p.lon != null && Number.isFinite(Number(p.lat)) && Number.isFinite(Number(p.lon)))
    .map(p => ({ ...p, lat: Number(p.lat), lon: Number(p.lon) }));
  valid.forEach(p =>
    L.marker([p.lat, p.lon])
      .addTo(map)
      .bindPopup(`<b>${esc(p.title)}</b>${p.detail ? '<br>' + esc(p.detail) : ''}`),
  );
  if (valid.length === 1) map.setView([valid[0].lat, valid[0].lon], 14);
  else if (valid.length)
    map.fitBounds(
      valid.map(p => [p.lat, p.lon]),
      { padding: [30, 30], maxZoom: 15 },
    );
  setTimeout(() => map.invalidateSize(), 120);
  return map;
}

/* comportamentos comuns a todas as páginas */

// Menu lateral no celular
(() => {
  const toggle = $('.menu-toggle'),
    menu = $('#menu'),
    backdrop = $('.menu-backdrop');
  if (!toggle || !menu) return;
  const set = open => {
    menu.classList.toggle('open', open);
    backdrop.hidden = !open;
    toggle.setAttribute('aria-expanded', String(open));
    document.body.style.overflow = open ? 'hidden' : '';
  };
  toggle.addEventListener('click', () => set(!menu.classList.contains('open')));
  backdrop.addEventListener('click', () => set(false));
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') set(false);
  });
})();

// Mostrar/ocultar senha
$$('[data-toggle-password]').forEach(btn =>
  btn.addEventListener('click', () => {
    const input = document.getElementById(btn.dataset.togglePassword);
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    btn.setAttribute('aria-pressed', String(show));
    btn.setAttribute('aria-label', show ? 'Ocultar senha' : 'Mostrar senha');
  }),
);

// Contador de caracteres da senha no cadastro
(() => {
  const hint = $('[data-password-hint]'),
    input = $('#senha');
  if (!hint || !input) return;
  const min = Number(hint.dataset.min),
    original = hint.textContent;
  input.addEventListener('input', () => {
    const n = input.value.length;
    hint.textContent = n === 0 ? original : n < min ? `Faltam ${min - n} caracteres.` : 'Tamanho de senha ok.';
    hint.classList.toggle('ok', n >= min);
  });
})();

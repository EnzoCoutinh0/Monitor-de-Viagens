/* Pesquisa de viagem (dashboard). */
'use strict';

const ICON = {
  plane:
    '<svg class="icon" viewBox="0 0 24 24"><path d="M10.5 13.5 4 11l1.5-1.5 7 1 4-4c1-1 2.6-1.4 3.2-.7.7.6.3 2.2-.7 3.2l-4 4 1 7L14.5 21.5 12 15"/></svg>',
  bus: '<svg class="icon" viewBox="0 0 24 24"><rect x="4.5" y="3.5" width="15" height="14" rx="3"/><path d="M4.5 11h15M8 20.5v-3M16 20.5v-3"/></svg>',
  bed: '<svg class="icon" viewBox="0 0 24 24"><path d="M3 18.5V6M3 14h18v4.5M21 14v-2.5a3 3 0 0 0-3-3h-7V14"/><circle cx="7" cy="10.5" r="1.8"/></svg>',
  pin: '<svg class="icon" viewBox="0 0 24 24"><path d="M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11Z"/><circle cx="12" cy="10" r="2.3"/></svg>',
  ext: '<svg class="icon" viewBox="0 0 24 24"><path d="M14 4.5h5.5V10M19.5 4.5 11 13M18 14v4.5a1 1 0 0 1-1 1H5.5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1H10"/></svg>',
  heart:
    '<svg class="icon" viewBox="0 0 24 24"><path d="M12 20s-7.5-4.6-7.5-10.2A4.3 4.3 0 0 1 12 7.2a4.3 4.3 0 0 1 7.5 2.6C19.5 15.4 12 20 12 20Z"/></svg>',
};

let result = null,
  searchMap = null,
  favoriteNames = new Set();

function cartButton(categoria, nome, preco, label = 'Adicionar ao orçamento') {
  return `<button class="btn secondary sm" data-cart="${esc(JSON.stringify({ categoria, nome, preco_unitario: preco }))}">${esc(label)}</button>`;
}
function saveButtons(name, item) {
  const fav = favoriteNames.has(name);
  return `<button class="heart${fav ? ' is-favorite' : ''}" data-fav="${esc(JSON.stringify({ nome: name, tipo: item.type, latitude: item.lat, longitude: item.lon }))}" aria-pressed="${fav}" aria-label="${fav ? 'Salvo nos favoritos' : 'Salvar nos favoritos'}">${ICON.heart}</button>`;
}
const sortBy = (items, key) => {
  const a = [...items],
    n = (x, k) => Number(x[k] ?? Infinity);
  if (key === 'price') a.sort((x, y) => n(x, 'preco') - n(y, 'preco'));
  if (key === 'distance') a.sort((x, y) => n(x, 'distance_km') - n(y, 'distance_km'));
  if (key === 'rating') a.sort((x, y) => Number(y.rating ?? -1) - Number(x.rating ?? -1));
  if (key === 'name') a.sort((x, y) => String(x.name).localeCompare(String(y.name), 'pt-BR'));
  if (key === 'departure') a.sort((x, y) => String(x.saida).localeCompare(String(y.saida)));
  return a;
};
function sortBar(count, options) {
  return `<div class="sortbar"><strong>${count} opção(ões)</strong><select aria-label="Ordenar">${options.map(([v, l]) => `<option value="${v}">${l}</option>`).join('')}</select></div>`;
}
function linkCard(href, icon, title, text) {
  return `<a class="compare-link" href="${esc(href)}" target="_blank" rel="noopener noreferrer">${icon}<span><b>${esc(title)}</b><small>${esc(text)}</small></span>${ICON.ext}</a>`;
}

/* abas */
function renderHotels() {
  const box = $('#hotels'),
    items = result.hotels || [],
    demo = result.data_sources?.demo;
  $('[data-count="hotels"]').textContent = items.length || '';
  if (!items.length) {
    box.innerHTML =
      emptyState('Nenhum hotel encontrado no mapa', result.hotel_message || '') +
      `<p class="center mt">${linkCard(result.links.hoteis, ICON.bed, 'Procurar no Booking', 'Datas e destino já preenchidos')}</p>`;
    return;
  }
  const draw = list => {
    box.innerHTML =
      sortBar(
        list.length,
        demo
          ? [
              ['', 'Mais relevantes'],
              ['price', 'Menor preço'],
              ['rating', 'Melhor avaliados'],
              ['distance', 'Mais próximos'],
            ]
          : [
              ['', 'Mais próximos'],
              ['name', 'Nome A–Z'],
              ['rating', 'Com estrelas primeiro'],
            ],
      ) +
      `<div class="cards-grid">${list
        .map(
          x => `
        <article class="result-card">
          ${saveButtons(x.name, x)}
          <span class="meta">${esc(x.type)}${x.rating ? ` · ${'★'.repeat(Math.round(x.rating))}` : ''}</span>
          <h3>${esc(x.name)}</h3>
          <p class="meta">${x.distance_km != null ? x.distance_km + ' km do centro' : ''}</p>
          ${
            x.preco != null
              ? `<div class="price">${money(x.preco)} <small>${result.noites} noite(s) · ${money(x.preco_noite)}/noite</small></div>
               <div class="card-foot">${cartButton('hotel', 'Hotel ' + x.name, x.preco)}<span class="badge demo">fictício</span></div>`
              : `<div class="card-foot">
                 <a class="btn secondary sm" href="${esc(result.links.hoteis)}" target="_blank" rel="noopener noreferrer">Ver preços ${ICON.ext}</a>
                 ${x.website ? `<a class="btn ghost sm" href="${esc(x.website)}" target="_blank" rel="noopener noreferrer">Site</a>` : ''}
               </div>`
          }
        </article>`,
        )
        .join('')}</div>`;
    $('select', box).onchange = e => draw(e.target.value ? sortBy(items, e.target.value) : items);
  };
  draw(items);
}

function renderPlaces() {
  const box = $('#places'),
    items = result.attractions || [];
  $('[data-count="places"]').textContent = items.length || '';
  if (!items.length) {
    box.innerHTML = emptyState('Nenhum ponto turístico encontrado', result.activity_message || '');
    return;
  }
  const draw = list => {
    box.innerHTML =
      sortBar(list.length, [
        ['', 'Mais próximos'],
        ['name', 'Nome A–Z'],
      ]) +
      `<div class="cards-grid">${list
        .map(
          x => `
        <article class="result-card">
          ${saveButtons(x.name, x)}
          <span class="meta">${esc(x.type)}</span>
          <h3>${esc(x.name)}</h3>
          <p class="meta">${x.distance_km != null ? x.distance_km + ' km do centro' : ''}</p>
          <div class="card-foot">
            <a class="btn secondary sm" href="/roteiro?destino=${encodeURIComponent($('#destino').value)}&atividade=${encodeURIComponent(x.name)}">Pôr no roteiro</a>
            <button class="btn ghost sm" data-visit="${esc(JSON.stringify({ nome: x.name, tipo: x.type, latitude: x.lat, longitude: x.lon }))}">Quero visitar</button>
          </div>
        </article>`,
        )
        .join('')}</div>`;
    $('select', box).onchange = e => draw(e.target.value ? sortBy(items, e.target.value) : items);
  };
  draw(items);
}

function renderTransport(id, items, link, kind) {
  const box = $('#' + id),
    isFlight = kind === 'voo';
  const linkTitle = isFlight ? 'Comparar no Google Voos' : 'Buscar passagens de ônibus';
  const extra = linkCard(link, isFlight ? ICON.plane : ICON.bus, linkTitle, 'Origem, destino e data já preenchidos');
  if (!items?.length) {
    box.innerHTML = `<div class="empty-state"><strong>${isFlight ? 'Preços de voo em tempo real' : 'Horários e preços de ônibus'}</strong>
      <p>${esc(isFlight ? result.flight_message : result.bus_message)}</p></div><div class="compare-links one mt">${extra}</div>`;
    return;
  }
  const draw = list => {
    box.innerHTML =
      `<div class="alert info">Ofertas fictícias do modo demonstração, para testar o orçamento.</div>` +
      sortBar(list.length, [
        ['', 'Padrão'],
        ['price', 'Menor preço'],
        ['departure', 'Saída mais cedo'],
      ]) +
      `<div class="cards-grid">${list
        .map(
          x => `
        <article class="result-card">
          <span class="meta">${isFlight ? ICON.plane : ICON.bus} ${esc(x.companhia)}</span>
          <h3>${esc(x.saida)} → ${esc(x.chegada)}</h3>
          <p class="meta">${isFlight ? (x.escalas ? `${x.escalas} escala(s)` : 'Voo direto') + (x.duracao_min ? ` · ${Math.floor(x.duracao_min / 60)}h${String(x.duracao_min % 60).padStart(2, '0')}` : '') : 'Ônibus convencional'}</p>
          <div class="price">${money(x.preco)}</div>
          <div class="card-foot">${cartButton(isFlight ? 'voo' : 'ônibus', `${isFlight ? 'Voo' : 'Ônibus'} ${x.companhia} ${x.saida}`, x.preco)}<span class="badge demo">fictício</span></div>
        </article>`,
        )
        .join('')}</div><div class="compare-links one mt">${extra}</div>`;
    $('select', box).onchange = e => draw(e.target.value ? sortBy(items, e.target.value) : items);
  };
  draw(items);
}

function renderMap() {
  const points = [...(result.attractions || []), ...(result.hotels || [])]
    .filter(x => x.lat != null && x.lon != null)
    .map(x => ({ lat: Number(x.lat), lon: Number(x.lon), title: x.name, detail: x.type }));
  const el = $('#searchMap');
  if (!points.some(p => Number.isFinite(p.lat))) {
    if (searchMap) {
      searchMap.remove();
      searchMap = null;
    }
    el.innerHTML = emptyState(
      'Sem pontos para mostrar no mapa',
      result.data_sources?.demo ? 'O modo demonstração não tem localização real. Desligue-o para ver o mapa.' : '',
    );
    return;
  }
  el.innerHTML = '';
  searchMap = drawMap(el, points, searchMap);
}

function showTab(name) {
  $$('.tab').forEach(t => t.classList.toggle('active', t.dataset.tab === name));
  $$('.tab-content').forEach(c => {
    c.hidden = c.id !== name;
  });
  if (name === 'mapTab') renderMap();
}

/* ações nos resultados (delegação) */
$('#results').addEventListener('click', async e => {
  const cart = e.target.closest('[data-cart]');
  const fav = e.target.closest('[data-fav]');
  const visit = e.target.closest('[data-visit]');
  const tab = e.target.closest('.tab');
  if (tab) return showTab(tab.dataset.tab);
  if (cart)
    return withButton(cart, async () => {
      await api('/api/carrinho', { method: 'POST', body: JSON.parse(cart.dataset.cart) });
      cart.textContent = '✓ No orçamento';
      cart.classList.add('done');
      toast('Adicionado ao orçamento.');
    });
  if (fav || visit) {
    const btn = fav || visit,
      data = JSON.parse(btn.dataset.fav || btn.dataset.visit);
    return withButton(btn, async () => {
      await api('/api/favoritos', {
        method: 'POST',
        body: { ...data, cidade: $('#destino').value, lista: fav ? 'favorito' : 'visitar' },
      });
      if (fav) {
        btn.classList.add('is-favorite');
        btn.setAttribute('aria-pressed', 'true');
        favoriteNames.add(data.nome);
      } else {
        btn.textContent = '✓ Na lista';
        btn.classList.add('done');
      }
      toast(fav ? 'Salvo nos favoritos.' : 'Adicionado em “Quero visitar”.');
    });
  }
});

/* pesquisa */
async function search(e) {
  e?.preventDefault();
  const origem = $('#origem').value.trim(),
    destino = $('#destino').value.trim();
  const data_ida = $('#data_ida').value,
    noites = Number($('#noites').value) || 1,
    demo = $('#demoMode').checked;
  const status = $('#searchStatus'),
    btn = $('#searchBtn');
  if (!origem || !destino || !data_ida) {
    status.innerHTML = '<div class="alert error mt">Informe origem, destino e data.</div>';
    return;
  }
  btn.disabled = true;
  status.innerHTML = loading(
    demo ? 'Montando a demonstração...' : 'Buscando hotéis e pontos turísticos no OpenStreetMap...',
  );
  try {
    result = await api('/api/viagens/pesquisar', { method: 'POST', body: { origem, destino, data_ida, noites, demo } });
    try {
      favoriteNames = new Set((await api('/api/favoritos')).items.map(x => x.nome));
    } catch {
      /* opcional */
    }
    status.innerHTML = '';
    $('#results').hidden = false;
    $('#resultTitle').textContent = `${origem} → ${destino}`;
    const badge = $('#modeBadge');
    badge.textContent = demo ? 'Modo demonstração · dados fictícios' : 'Dados do OpenStreetMap';
    badge.className = 'badge' + (demo ? ' demo' : '');
    const L_ = result.links;
    $('#compareLinks').innerHTML =
      linkCard(L_.voos, ICON.plane, 'Voos', 'Google Voos') +
      linkCard(L_.onibus, ICON.bus, 'Ônibus', 'Busca no Google') +
      linkCard(L_.hoteis, ICON.bed, 'Hotéis', 'Booking.com') +
      linkCard(L_.passeios, ICON.pin, 'O que fazer', 'Ideias de passeios');
    renderHotels();
    renderPlaces();
    renderTransport('flights', result.flights, L_.voos, 'voo');
    renderTransport('buses', result.buses, L_.onibus, 'onibus');
    showTab('hotels');
    $('#results').scrollIntoView({ behavior: 'smooth', block: 'start' });
  } catch (err) {
    status.innerHTML = `<div class="alert error mt">${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
  }
}

/* início */
autocomplete($('#origem'));
autocomplete($('#destino'));
const dateInput = $('#data_ida');
dateInput.min = isoDate();
dateInput.max = isoDate(addDays(730));
dateInput.value = isoDate(addDays(7));
$('#searchForm').addEventListener('submit', search);
$$('.history-item[data-origem]').forEach(b =>
  b.addEventListener('click', () => {
    $('#origem').value = b.dataset.origem;
    $('#destino').value = b.dataset.destino;
    $('#data_ida').value = b.dataset.data < isoDate() ? isoDate(addDays(7)) : b.dataset.data;
    search();
  }),
);
const params = new URLSearchParams(location.search);
if (params.get('destino')) {
  $('#destino').value = params.get('destino');
  $('#origem').focus();
}

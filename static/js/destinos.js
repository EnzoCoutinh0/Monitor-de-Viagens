/* 50 destinos: filtro, região e favoritos. */
'use strict';

const cards = $$('.dest-card');
const normalize = v =>
  String(v ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '');
let region = '';

const grid = cards[0]?.parentElement;
const cityOf = card => normalize(card.querySelector('h3').textContent);

function filter() {
  const q = normalize($('#destinationSearch').value);
  let visible = 0;
  // Quem digita o nome de uma cidade vê essa cidade primeiro; depois, as que só citam o termo nas atrações.
  const ordered = q
    ? [...cards].sort(
        (a, b) =>
          (cityOf(a).startsWith(q) ? 0 : cityOf(a).includes(q) ? 1 : 2) -
          (cityOf(b).startsWith(q) ? 0 : cityOf(b).includes(q) ? 1 : 2),
      )
    : cards;
  ordered.forEach(card => grid.append(card));
  cards.forEach(card => {
    const okRegion =
      !region || (region === 'favoritos' ? card.dataset.favorite === 'sim' : card.dataset.region === region);
    const show = okRegion && (!q || normalize(card.dataset.search).includes(q));
    card.hidden = !show;
    if (show) visible++;
  });
  $('#destinationCount').textContent = `${visible} destino(s)`;
  $('#destinationEmpty').hidden = visible > 0;
}

$('#destinationSearch').addEventListener('input', filter);
$$('.segmented button').forEach(b =>
  b.addEventListener('click', () => {
    $$('.segmented button').forEach(x => x.classList.toggle('active', x === b));
    region = b.dataset.region;
    filter();
  }),
);

$$('.dest-card .heart').forEach(btn =>
  btn.addEventListener('click', () =>
    withButton(btn, async () => {
      const { favorited } = await api('/api/favoritos/destino', {
        method: 'POST',
        body: { cidade: btn.dataset.city, pais: btn.dataset.country, uf: btn.dataset.uf },
      });
      btn.classList.toggle('is-favorite', favorited);
      btn.setAttribute('aria-pressed', String(favorited));
      btn.setAttribute(
        'aria-label',
        `${favorited ? 'Remover' : 'Favoritar'} ${btn.dataset.city}${favorited ? ' dos favoritos' : ''}`,
      );
      btn.closest('.dest-card').dataset.favorite = favorited ? 'sim' : 'nao';
      toast(favorited ? `${btn.dataset.city} salvo nos favoritos.` : `${btn.dataset.city} removido dos favoritos.`);
      if (region === 'favoritos') filter();
    }),
  ),
);

filter();

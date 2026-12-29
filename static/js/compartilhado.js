/* Roteiro compartilhado: participantes e edição colaborativa. */
'use strict';

async function loadRoutes() {
  const box = $('#sharedRouteList');
  try {
    const { roteiros } = await api('/api/roteiros');
    box.innerHTML = roteiros.length
      ? roteiros
          .map(
            r => `
      <article class="result-card">
        <span class="meta">${r.papel === 'owner' ? 'Você é o dono' : 'Você colabora'}</span>
        <h3>${esc(capitalize(r.destino))}</h3>
        <p class="meta">${r.dias} dia(s) · ${esc(brDate(r.data_inicio))}</p>
        <div class="card-foot"><button class="btn primary sm" data-open="${r.id}">Abrir</button></div>
      </article>`,
          )
          .join('')
      : emptyState(
          'Nenhum roteiro ainda',
          'Crie um em “Meu roteiro” e envie o link de convite para quem vai com você.',
        );
  } catch (err) {
    box.innerHTML = emptyState('Não foi possível carregar os roteiros', err.message);
  }
}

async function openRoute(id) {
  await Planner.open(id);
  $('#planner').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

$('#sharedRouteList').addEventListener('click', e => {
  const b = e.target.closest('[data-open]');
  if (b) withButton(b, () => openRoute(b.dataset.open));
});

$('#shareRoute').addEventListener('click', e =>
  withButton(e.currentTarget, async () => {
    const { link } = await api(`/api/roteiros/${Planner.current().id}/compartilhar`, { method: 'POST' });
    if (await copyText(link)) toast('Link copiado! Quem abrir e entrar na conta passa a editar o roteiro.');
  }),
);

const params = new URLSearchParams(location.search);
loadRoutes().then(() => {
  if (params.get('abrir')) withButton(null, () => openRoute(params.get('abrir')));
});

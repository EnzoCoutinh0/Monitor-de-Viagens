/* Meu roteiro: criar, abrir, compartilhar e excluir roteiros. */
'use strict';

const params = new URLSearchParams(location.search);
const pendingActivity = params.get('atividade');

async function loadRoutes() {
  const box = $('#routeList');
  try {
    const { roteiros } = await api('/api/roteiros');
    box.innerHTML = roteiros.length
      ? roteiros
          .map(
            r => `
      <article class="result-card">
        <span class="meta">${r.papel === 'owner' ? 'Meu roteiro' : 'Compartilhado comigo'}</span>
        <h3>${esc(capitalize(r.destino))}</h3>
        <p class="meta">${r.dias} dia(s) · começa em ${esc(brDate(r.data_inicio))}</p>
        <div class="card-foot">
          <button class="btn primary sm" data-open="${r.id}">Abrir</button>
          ${r.papel === 'owner' ? `<button class="btn ghost sm danger-text" data-delete="${r.id}">Excluir</button>` : ''}
        </div>
      </article>`,
          )
          .join('')
      : emptyState('Nenhum roteiro ainda', 'Crie o primeiro no formulário acima.');
  } catch (err) {
    box.innerHTML = emptyState('Não foi possível carregar os roteiros', err.message);
  }
}

async function openRoute(id) {
  const route = await Planner.open(id);
  $('#createTrip').hidden = true;
  if (pendingActivity && !$('#activityTitle').value) $('#activityTitle').value = pendingActivity;
  $('#planner').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

$('#routeList').addEventListener('click', e => {
  const open = e.target.closest('[data-open]'),
    del = e.target.closest('[data-delete]');
  if (open) withButton(open, () => openRoute(open.dataset.open));
  if (del && confirm('Excluir este roteiro e todas as atividades?'))
    withButton(del, async () => {
      await api('/api/roteiros/' + del.dataset.delete, { method: 'DELETE' });
      if (String(Planner.current()?.id) === del.dataset.delete) {
        Planner.close();
        $('#createTrip').hidden = false;
      }
      await loadRoutes();
      toast('Roteiro excluído.');
    });
});

$('#tripCreateForm').addEventListener('submit', e => {
  e.preventDefault();
  withButton($('button[type="submit"]', e.target), async () => {
    const { id } = await api('/api/roteiros', {
      method: 'POST',
      body: {
        destino: $('#routeDestination').value,
        data_inicio: $('#routeStart').value,
        dias: $('#routeDays').value,
      },
    });
    await loadRoutes();
    await openRoute(id);
    toast('Roteiro criado. Agora adicione as atividades de cada dia.');
  });
});

$('#shareRoute').addEventListener('click', e =>
  withButton(e.currentTarget, async () => {
    const { link } = await api(`/api/roteiros/${Planner.current().id}/compartilhar`, { method: 'POST' });
    if (await copyText(link))
      toast('Link copiado! Quem abrir o link e entrar na conta passa a editar o roteiro com você.');
  }),
);

$('#closeRoute').addEventListener('click', () => {
  Planner.close();
  $('#createTrip').hidden = false;
});

autocomplete($('#routeDestination'));
$('#routeStart').min = isoDate();
$('#routeStart').value = isoDate(addDays(7));
if (params.get('destino')) $('#routeDestination').value = params.get('destino');
if (pendingActivity) toast(`Crie ou abra um roteiro para incluir “${pendingActivity}”.`);
loadRoutes().then(() => {
  if (params.get('abrir')) withButton(null, () => openRoute(params.get('abrir')));
});

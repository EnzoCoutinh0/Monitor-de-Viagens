/* Planejamento por dias, compartilhado por “Meu roteiro” e “Roteiro compartilhado”. */
'use strict';

const Planner = (() => {
  let route = null,
    items = [],
    day = 1,
    map = null;

  const dayDate = n =>
    brDate(addDaysIso(route.data_inicio, n - 1), { weekday: 'short', day: '2-digit', month: '2-digit' });
  function addDaysIso(iso, n) {
    const d = new Date(iso + 'T12:00:00');
    d.setDate(d.getDate() + n);
    return isoDate(d);
  }

  function renderTabs() {
    const used = new Set(items.map(x => x.dia));
    $('#dayTabs').innerHTML = Array.from({ length: route.dias }, (_, i) => i + 1)
      .map(
        n => `
      <button type="button" class="day-tab${n === day ? ' active' : ''}" role="tab" aria-selected="${n === day}" data-day="${n}">
        Dia ${n}${used.has(n) ? '<span class="dot" aria-label="tem atividades"></span>' : ''}<small>${esc(dayDate(n))}</small>
      </button>`,
      )
      .join('');
  }

  function renderDay() {
    const list = items.filter(x => x.dia === day);
    $('#dayList').innerHTML = list.length
      ? list
          .map(
            x => `
      <div class="timeline-item">
        <time>${esc(x.horario_inicio)}–${esc(x.horario_fim)}</time>
        <div><strong>${esc(capitalize(x.titulo))}</strong><small>${esc(capitalize(x.tipo))}${x.notas ? ' · ' + esc(x.notas) : ''}</small></div>
        <button class="icon-btn danger-text" data-remove="${x.id}" aria-label="Retirar ${esc(x.titulo)}">
          <svg class="icon" viewBox="0 0 24 24"><path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5"/></svg>
        </button>
      </div>`,
          )
          .join('')
      : emptyState(`Nada programado no dia ${day}`, 'Escolha um horário e adicione a primeira atividade.');
    map = drawMap(
      $('#routeMap'),
      list.map(x => ({
        lat: x.latitude,
        lon: x.longitude,
        title: capitalize(x.titulo),
        detail: `${x.horario_inicio}–${x.horario_fim}`,
      })),
      map,
    );
  }

  function render() {
    renderTabs();
    renderDay();
  }

  async function reload() {
    const d = await api('/api/roteiros/' + route.id);
    route = d.roteiro;
    items = d.itens;
    day = Math.min(day, route.dias);
    render();
  }

  /** Abre um roteiro. keepDay=true mantém o dia escolhido (usado após adicionar/retirar). */
  async function open(id, { keepDay = false } = {}) {
    const d = await api('/api/roteiros/' + id);
    if (!keepDay || !route || route.id !== d.roteiro.id) day = 1;
    route = d.roteiro;
    items = d.itens;
    $('#planner').hidden = false;
    $('#routeTitle').textContent = capitalize(route.destino);
    $('#routeSummary').textContent =
      `${route.dias} dia(s) · começa em ${brDate(route.data_inicio)} · ${route.papel === 'owner' ? 'você é o dono' : 'você é colaborador'}`;
    render();
    return route;
  }

  $('#dayTabs').addEventListener('click', e => {
    const b = e.target.closest('[data-day]');
    if (!b) return;
    day = Number(b.dataset.day);
    render();
  });

  $('#dayList').addEventListener('click', e => {
    const b = e.target.closest('[data-remove]');
    if (b)
      withButton(b, async () => {
        await api(`/api/roteiros/${route.id}/itens/${b.dataset.remove}`, { method: 'DELETE' });
        await reload();
        toast('Atividade retirada.');
      });
  });

  $('#activityForm').addEventListener('submit', e => {
    e.preventDefault();
    const btn = $('button[type="submit"]', e.target);
    withButton(btn, async () => {
      const body = {
        dia: day,
        horario_inicio: $('#startTime').value,
        horario_fim: $('#endTime').value,
        titulo: $('#activityTitle').value,
        tipo: $('#activityType').value,
        notas: $('#activityNotes').value,
      };
      const added = await api(`/api/roteiros/${route.id}/itens`, { method: 'POST', body });
      // Sugere o próximo horário a partir do fim desta atividade.
      const fim = body.horario_fim,
        [h, m] = fim.split(':').map(Number),
        prox = Math.min(23, h + 2);
      $('#activityTitle').value = '';
      $('#activityNotes').value = '';
      $('#startTime').value = fim;
      $('#endTime').value = `${String(prox).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
      await reload();
      toast(added.latitude != null ? 'Atividade adicionada e localizada no mapa.' : 'Atividade adicionada.');
      $('#activityTitle').focus();
    });
  });

  /* participantes e convites */
  async function loadMembers() {
    if (!$('#routeMembers')) return;
    const { membros, papel } = await api(`/api/roteiros/${route.id}/membros`);
    const owner = papel === 'owner';
    $('#routeMembers').innerHTML = membros
      .map(
        m => `
      <span class="chip"><span class="avatar">${esc((m.nome[0] || '?').toUpperCase())}</span>${esc(m.nome)}
        ${m.papel === 'owner' ? '<em>dono</em>' : owner ? `<button type="button" data-remove-member="${m.id}" aria-label="Remover ${esc(m.nome)}">✕</button>` : ''}
      </span>`,
      )
      .join('');
    if ($('#inviteForm')) $('#inviteForm').hidden = !owner;
    if ($('#ownerPanel')) $('#ownerPanel').hidden = !owner;
    if ($('#shareRoute')) $('#shareRoute').hidden = !owner;
  }

  $('#routeMembers')?.addEventListener('click', e => {
    const b = e.target.closest('[data-remove-member]');
    if (b && confirm('Remover esta pessoa do roteiro?'))
      withButton(b, async () => {
        await api(`/api/roteiros/${route.id}/membros/${b.dataset.removeMember}`, { method: 'DELETE' });
        await loadMembers();
        toast('Pessoa removida.');
      });
  });

  $('#inviteForm')?.addEventListener('submit', e => {
    e.preventDefault();
    const input = $('#inviteEmail');
    withButton($('button', e.target), async () => {
      const d = await api(`/api/roteiros/${route.id}/convidar`, { method: 'POST', body: { email: input.value } });
      if (d.adicionado) await loadMembers();
      if (d.enviado) {
        toast(
          d.tem_conta
            ? `Convite enviado. ${input.value} já tinha conta e entrou no roteiro.`
            : `Convite enviado para ${input.value}.`,
        );
      } else {
        const copiado = await copyText(d.link);
        const motivo = d.erro_email
          ? `O e-mail não foi enviado: ${d.erro_email.replace(/\.$/, '')}.`
          : 'O envio de e-mails não está configurado.';
        toast(
          `${motivo} ${copiado ? 'O link do convite foi copiado: mande por WhatsApp ou outro app.' : ''}`.trim(),
          d.erro_email ? 'error' : 'ok',
        );
      }
      input.value = '';
    });
  });

  async function openWithMembers(id, opts) {
    const r = await open(id, opts);
    await loadMembers();
    return r;
  }

  return {
    open: openWithMembers,
    loadMembers,
    current: () => route,
    close: () => {
      route = null;
      $('#planner').hidden = true;
    },
  };
})();

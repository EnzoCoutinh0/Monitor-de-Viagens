/* Viagem em grupo: criar, convidar, somar gastos e dividir por pessoa. */
'use strict';

let grupo = null;

async function loadPackages() {
  try {
    const { packages } = await api('/api/pacotes');
    $('#groupPackages').innerHTML = packages
      .map(
        p => `
      <article class="result-card">
        <h3>${esc(p.destino)}</h3>
        <p class="meta">${p.dias} dias · ${esc(p.destaque)}</p>
        <div class="price">${money(p.total)} <small>por pessoa</small></div>
        <div class="card-foot"><button class="btn secondary sm" data-package="${esc(JSON.stringify(p))}">Usar este</button></div>
      </article>`,
      )
      .join('');
  } catch (err) {
    $('#groupPackages').innerHTML = emptyState('Pacotes indisponíveis', err.message);
  }
}

async function loadGroups() {
  const { grupos } = await api('/api/grupos');
  $('#groupList').innerHTML = grupos.length
    ? grupos
        .map(
          g => `
    <article class="result-card">
      <span class="meta">${g.papel === 'owner' ? 'Você criou' : 'Você participa'}</span>
      <h3>${esc(g.nome)}</h3>
      <p class="meta">${esc(g.destino)} · ${g.dias} dia(s)${g.data_inicio ? ' · ' + esc(brDate(g.data_inicio)) : ''}</p>
      <div class="card-foot"><button class="btn primary sm" data-open="${g.id}">Abrir</button></div>
    </article>`,
        )
        .join('')
    : emptyState('Nenhuma viagem em grupo ainda', 'Crie uma acima e envie o convite para o grupo.');
}

async function openGroup(id, { scroll = true } = {}) {
  const d = await api('/api/grupos/' + id);
  grupo = d.grupo;
  const owner = grupo.papel === 'owner';
  $('#groupWorkspace').hidden = false;
  $('#groupTitle').textContent = grupo.nome;
  $('#groupSummary').textContent = [
    grupo.destino,
    `${grupo.dias} dia(s)`,
    grupo.data_inicio && brDate(grupo.data_inicio),
    grupo.descricao,
  ]
    .filter(Boolean)
    .join(' · ');
  $('#deleteGroup').hidden = !owner;
  $('#memberForm').hidden = !owner;
  $('#groupTotal').textContent = money(d.total);
  $('#groupPerPerson').textContent =
    d.membros.length > 1
      ? `${money(d.por_pessoa)} por pessoa (${d.membros.length} pessoas)`
      : 'Convide o grupo para dividir os gastos.';
  $('#groupItems').innerHTML = d.itens.length
    ? d.itens
        .map(
          i => `
    <div class="row"><span><b>${esc(i.nome)}</b><small>${esc(capitalize(i.categoria))} · por ${esc(i.autor)}</small></span>
      <strong>${money(i.preco * i.quantidade)}</strong>
      ${i.pode_remover ? `<button class="icon-btn danger-text" data-remove-item="${i.id}" aria-label="Remover ${esc(i.nome)}"><svg class="icon" viewBox="0 0 24 24"><path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5"/></svg></button>` : ''}
    </div>`,
        )
        .join('')
    : emptyState('Nenhum gasto ainda', 'Qualquer participante pode adicionar hotel, passagens e passeios.');
  $('#memberList').innerHTML = d.membros
    .map(
      m => `
    <div class="row"><span><b>${esc(m.nome)}</b><small>${esc(m.email)}${m.papel === 'owner' ? ' · criou a viagem' : ''}</small></span>
      ${owner && m.papel !== 'owner' ? `<button class="btn ghost sm danger-text" data-remove-member="${m.id}">Remover</button>` : ''}
    </div>`,
    )
    .join('');
  if (scroll) $('#groupWorkspace').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

document.addEventListener('click', e => {
  const pkg = e.target.closest('[data-package]');
  const open = e.target.closest('[data-open]');
  const rmItem = e.target.closest('[data-remove-item]');
  const rmMember = e.target.closest('[data-remove-member]');
  if (pkg) {
    const p = JSON.parse(pkg.dataset.package);
    $('#groupName').value = `Viagem para ${p.destino.split(',')[0]}`;
    $('#groupDestination').value = p.destino;
    $('#groupDays').value = p.dias;
    $('#groupDescription').value = p.destaque;
    $('#groupName').focus();
    $('#groupCreateForm').scrollIntoView({ behavior: 'smooth', block: 'center' });
  }
  if (open) withButton(open, () => openGroup(open.dataset.open));
  if (rmItem)
    withButton(rmItem, async () => {
      await api(`/api/grupos/${grupo.id}/itens/${rmItem.dataset.removeItem}`, { method: 'DELETE' });
      await openGroup(grupo.id, { scroll: false });
    });
  if (rmMember && confirm('Remover esta pessoa da viagem?'))
    withButton(rmMember, async () => {
      await api(`/api/grupos/${grupo.id}/membros/${rmMember.dataset.removeMember}`, { method: 'DELETE' });
      await openGroup(grupo.id, { scroll: false });
    });
});

$('#groupCreateForm').addEventListener('submit', e => {
  e.preventDefault();
  withButton($('button[type="submit"]', e.target), async () => {
    const { id } = await api('/api/grupos', {
      method: 'POST',
      body: {
        nome: $('#groupName').value,
        destino: $('#groupDestination').value,
        data_inicio: $('#groupDate').value,
        dias: $('#groupDays').value,
        descricao: $('#groupDescription').value,
      },
    });
    e.target.reset();
    $('#groupDays').value = 5;
    await loadGroups();
    await openGroup(id);
    toast('Viagem criada! Copie o convite e envie para o grupo.');
  });
});

$('#groupItemForm').addEventListener('submit', e => {
  e.preventDefault();
  const preco = parseMoney($('#groupItemPrice').value);
  if (!(preco >= 0)) return toast('Informe um valor válido, como 350 ou 350,90.', 'error');
  withButton($('button', e.target), async () => {
    await api(`/api/grupos/${grupo.id}/itens`, {
      method: 'POST',
      body: { categoria: $('#groupItemCategory').value, nome: $('#groupItemName').value, preco, quantidade: 1 },
    });
    $('#groupItemName').value = '';
    $('#groupItemPrice').value = '';
    await openGroup(grupo.id, { scroll: false });
    $('#groupItemName').focus();
  });
});

$('#memberForm').addEventListener('submit', e => {
  e.preventDefault();
  withButton($('button', e.target), async () => {
    await api(`/api/grupos/${grupo.id}/membros`, { method: 'POST', body: { email: $('#memberEmail').value } });
    $('#memberEmail').value = '';
    await openGroup(grupo.id, { scroll: false });
    toast('Pessoa adicionada.');
  });
});

$('#copyGroupLink').addEventListener('click', async () => {
  if (await copyText(grupo.link)) toast('Convite copiado! Quem abrir o link e entrar na conta entra no grupo.');
});

$('#deleteGroup').addEventListener('click', e => {
  if (!confirm('Excluir a viagem em grupo para todos os participantes?')) return;
  withButton(e.currentTarget, async () => {
    await api('/api/grupos/' + grupo.id, { method: 'DELETE' });
    $('#groupWorkspace').hidden = true;
    grupo = null;
    await loadGroups();
    toast('Viagem excluída.');
  });
});

$('#groupDate').min = isoDate();
loadPackages();
const params = new URLSearchParams(location.search);
loadGroups()
  .then(() => {
    if (params.get('abrir')) withButton(null, () => openGroup(params.get('abrir')));
  })
  .catch(err => toast(err.message, 'error'));

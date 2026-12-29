/* Orçamento: carrinho da viagem e simulador de destinos. */
'use strict';

function renderCart({ items, total }) {
  $('#cartTotal').textContent = money(total);
  $('#cartList').innerHTML = items.length
    ? items
        .map(
          x => `
    <div class="row"><span><b>${esc(x.nome)}</b><small>${esc(capitalize(x.categoria))}${x.quantidade > 1 ? ` · ${x.quantidade} × ${money(x.preco_unitario)}` : ''}</small></span>
      <strong>${money(x.total)}</strong>
      <button class="icon-btn danger-text" data-remove="${x.id}" aria-label="Remover ${esc(x.nome)}"><svg class="icon" viewBox="0 0 24 24"><path d="M4.5 7h15M9.5 7V4.5h5V7M6.5 7l1 12.5h9l1-12.5"/></svg></button>
    </div>`,
        )
        .join('')
    : emptyState(
        'Seu orçamento está vazio',
        'Adicione itens pela pesquisa de viagem, pelos pacotes abaixo ou no campo acima.',
      );
  const byCat = {};
  items.forEach(x => {
    byCat[x.categoria] = (byCat[x.categoria] || 0) + x.total;
  });
  $('#cartByCategory').innerHTML = Object.entries(byCat)
    .sort((a, b) => b[1] - a[1])
    .map(([c, v]) => `<div><span>${esc(capitalize(c))}</span><span>${money(v)}</span></div>`)
    .join('');
  $('#finishCart').disabled = !items.length;
}

const loadCart = async () => renderCart(await api('/api/carrinho'));

async function searchBudget(e) {
  e?.preventDefault();
  const box = $('#budgetPackages');
  box.innerHTML = loading('Calculando...');
  try {
    const q = new URLSearchParams({
      orcamento: $('#budgetValue').value || 0,
      pessoas: $('#budgetPeople').value || 1,
      noites: $('#budgetNights').value || 4,
    });
    const { packages } = await api('/api/orcamento/destinos?' + q);
    box.innerHTML = packages.length
      ? packages
          .map(
            p => `
      <article class="result-card">
        <span class="badge demo">exemplo fictício</span>
        <h3>${esc(p.destino)}</h3>
        <p class="meta">${esc(p.destaque)} · ${p.dias} noite(s) · ${p.pessoas} pessoa(s)</p>
        <p class="meta">Voo ${money(p.voo)} · Hotel ${money(p.hotel)}<br>Passeios ${money(p.passeios)} · Transporte ${money(p.transporte)} · Comida ${money(p.alimentacao)}</p>
        <div class="price">${money(p.total)}</div>
        <div class="card-foot"><button class="btn secondary sm" data-add="${esc(JSON.stringify({ categoria: 'pacote', nome: 'Pacote ' + p.destino, preco_unitario: p.total }))}">Adicionar ao orçamento</button></div>
      </article>`,
          )
          .join('')
      : emptyState('Nenhum destino coube nesse valor', 'Aumente o orçamento ou diminua noites e pessoas.');
  } catch (err) {
    box.innerHTML = emptyState('Não foi possível calcular', err.message);
  }
}

document.addEventListener('click', e => {
  const rm = e.target.closest('[data-remove]'),
    add = e.target.closest('[data-add]');
  if (rm) withButton(rm, async () => renderCart(await api('/api/carrinho/' + rm.dataset.remove, { method: 'DELETE' })));
  if (add)
    withButton(add, async () => {
      renderCart(await api('/api/carrinho', { method: 'POST', body: JSON.parse(add.dataset.add) }));
      add.textContent = '✓ No orçamento';
      add.classList.add('done');
    });
});

$('#manualItemForm').addEventListener('submit', e => {
  e.preventDefault();
  const preco = parseMoney($('#manualPrice').value);
  if (!(preco >= 0)) return toast('Informe um valor válido, como 120 ou 120,50.', 'error');
  withButton($('button', e.target), async () => {
    renderCart(
      await api('/api/carrinho', {
        method: 'POST',
        body: {
          categoria: $('#manualCategory').value,
          nome: $('#manualName').value,
          preco_unitario: preco,
          quantidade: Number($('#manualQty').value) || 1,
          origem: 'manual',
        },
      }),
    );
    $('#manualName').value = '';
    $('#manualPrice').value = '';
    $('#manualQty').value = 1;
    $('#manualName').focus();
  });
});

$('#finishCart').addEventListener('click', e =>
  withButton(e.currentTarget, async () => {
    const d = await api('/api/carrinho/finalizar', { method: 'POST' });
    toast(`Orçamento #${d.id} salvo (${money(d.total)}). Ele aparece no seu perfil.`);
  }),
);

$('#budgetForm').addEventListener('submit', searchBudget);
loadCart().catch(err => toast(err.message, 'error'));
searchBudget();

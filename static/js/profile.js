/* Perfil: remover favoritos/alertas, criar alertas e mostrar alertas atingidos. */
'use strict';

document.addEventListener('click', e => {
  const fav = e.target.closest('[data-remove-fav]'),
    alertBtn = e.target.closest('[data-remove-alert]');
  const target = fav || alertBtn;
  if (!target) return;
  withButton(target, async () => {
    await api(fav ? '/api/favoritos/' + fav.dataset.removeFav : '/api/alertas/' + alertBtn.dataset.removeAlert, {
      method: 'DELETE',
    });
    target.closest('.row').remove();
    toast('Removido.');
  });
});

$('#alertForm').addEventListener('submit', e => {
  e.preventDefault();
  const preco = parseMoney($('#alertPreco').value);
  if (!(preco > 0)) return toast('Informe um preço válido, como 3000.', 'error');
  withButton($('button', e.target), async () => {
    const d = await api('/api/alertas', {
      method: 'POST',
      body: { destino: $('#alertDestino').value, preco_alvo: preco },
    });
    if (d.emails_enviados)
      sessionStorage.setItem('tm-aviso', 'Alerta criado e já atingido: enviamos um e-mail para você.');
    else if (d.erro_email) sessionStorage.setItem('tm-aviso', 'Alerta criado, mas o e-mail falhou: ' + d.erro_email);
    else
      sessionStorage.setItem(
        'tm-aviso',
        d.email_ativo ? 'Alerta criado. Você recebe um e-mail quando o preço for atingido.' : 'Alerta criado.',
      );
    location.reload();
  });
});

api('/api/alertas/verificar')
  .then(({ hits }) => {
    if (!hits.length) return;
    $('#alertHits').innerHTML = `<div class="alert success"><b>Alerta atingido!</b><br>${hits
      .map(h => `${esc(h.destino)}: ${money(h.preco)} (seu limite: ${money(h.alvo)})`)
      .join('<br>')}</div>`;
  })
  .catch(() => {});

const aviso = sessionStorage.getItem('tm-aviso');
if (aviso) {
  sessionStorage.removeItem('tm-aviso');
  toast(aviso, aviso.includes('falhou') ? 'error' : 'ok');
}

$('#emailTest')?.addEventListener('click', e =>
  withButton(e.currentTarget, async () => {
    const d = await api('/api/email/teste', { method: 'POST' });
    toast(`E-mail de teste enviado para ${d.para}. Confira a caixa de entrada e o spam.`);
  }),
);

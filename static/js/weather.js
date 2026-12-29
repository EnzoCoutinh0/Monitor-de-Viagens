/* Previsão do tempo (Open-Meteo via servidor). */
'use strict';

const WEATHER = {
  0: ['☀️', 'Céu limpo'],
  1: ['🌤️', 'Quase limpo'],
  2: ['⛅', 'Parcialmente nublado'],
  3: ['☁️', 'Nublado'],
  45: ['🌫️', 'Névoa'],
  48: ['🌫️', 'Névoa com geada'],
  51: ['🌦️', 'Garoa leve'],
  53: ['🌦️', 'Garoa'],
  55: ['🌧️', 'Garoa forte'],
  61: ['🌦️', 'Chuva leve'],
  63: ['🌧️', 'Chuva'],
  65: ['🌧️', 'Chuva forte'],
  71: ['🌨️', 'Neve leve'],
  73: ['🌨️', 'Neve'],
  75: ['❄️', 'Neve forte'],
  80: ['🌦️', 'Pancadas leves'],
  81: ['🌧️', 'Pancadas'],
  82: ['⛈️', 'Pancadas fortes'],
  95: ['⛈️', 'Trovoada'],
  96: ['⛈️', 'Trovoada com granizo'],
  99: ['⛈️', 'Trovoada forte'],
};
const round = v => (v == null ? '—' : Math.round(v));

$('#weatherForm').addEventListener('submit', async e => {
  e.preventDefault();
  const box = $('#weatherResult'),
    btn = $('button', e.target);
  box.innerHTML = loading('Consultando a previsão...');
  btn.disabled = true;
  try {
    const q = new URLSearchParams({ destino: $('#weatherDestination').value.trim(), data: $('#weatherDate').value });
    const d = await api('/api/clima?' + q);
    box.innerHTML = d.previsao.length
      ? `<p class="weather-place">Previsão para <b>${esc(d.destino)}</b></p>
      <div class="weather-grid">${d.previsao
        .map(w => {
          const [ic, label] = WEATHER[w.codigo] || ['🌡️', 'Tempo variável'];
          return `<article class="weather-card">
          <span class="day">${esc(brDate(w.data, { weekday: 'short', day: '2-digit', month: '2-digit' }))}</span>
          <span class="wx" aria-hidden="true">${ic}</span><small>${esc(label)}</small>
          <b>${round(w.max)}° <span>/ ${round(w.min)}°</span></b>
          <small>Chuva ${round(w.chuva ?? 0)}% · ${(Number(w.chuva_mm) || 0).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mm</small>
        </article>`;
        })
        .join('')}</div>`
      : emptyState('Previsão indisponível para essa data');
  } catch (err) {
    box.innerHTML = `<div class="alert error mt">${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
  }
});

autocomplete($('#weatherDestination'));
const input = $('#weatherDate');
input.min = isoDate();
input.max = isoDate(addDays(15));
input.value = isoDate();

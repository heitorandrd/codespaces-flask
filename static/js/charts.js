/* Gráfico evolutivo (Chart.js): peso e % de gordura por periodicidade, cruzados com a linha de alvo
   das metas ativas. Lê os dados do <script id="dados-grafico" type="application/json"> do dashboard. */
(function () {
  'use strict';

  var COR_PESO = '#1a5a49';
  var COR_GORDURA = '#2aa59a';
  var COR_META = '#e08a00';

  /* ---------- Funções puras (não dependem do navegador) ---------- */
  function formatarData(iso, filtro) {
    var partes = iso.split('-'); // AAAA-MM-DD
    return filtro === 'mensal' ? partes[1] + '/' + partes[0] : partes[2] + '/' + partes[1] + '/' + partes[0];
  }

  function filtrarRegistros(registros, filtro) {
    return registros.filter(function (r) { return filtro === 'todos' || r.periodicidade === filtro; });
  }

  function montarConfiguracao(dados, filtro) {
    var registros = filtrarRegistros(dados.registros || [], filtro);
    var rotulos = registros.map(function (r) { return formatarData(r.data, filtro); });

    var conjuntos = [
      {
        label: 'Peso (kg)',
        data: registros.map(function (r) { return r.peso; }),
        borderColor: COR_PESO,
        backgroundColor: COR_PESO,
        yAxisID: 'y',
        tension: 0.3
      },
      {
        label: '% Gordura',
        data: registros.map(function (r) { return r.gordura; }),
        borderColor: COR_GORDURA,
        backgroundColor: COR_GORDURA,
        yAxisID: 'y1',
        tension: 0.3
      }
    ];

    // uma linha tracejada horizontal para cada meta ativa, no eixo correspondente
    (dados.metas || []).forEach(function (meta) {
      var gordura = meta.tipo === 'gordura';
      conjuntos.push({
        label: 'Meta: ' + meta.titulo + ' (' + meta.valor_alvo + (gordura ? '%' : ' kg') + ')',
        data: registros.map(function () { return meta.valor_alvo; }),
        borderColor: COR_META,
        backgroundColor: COR_META,
        borderDash: [6, 4],
        borderWidth: 2,
        pointRadius: 0,
        pointHoverRadius: 0,
        yAxisID: gordura ? 'y1' : 'y',
        tension: 0
      });
    });

    return {
      vazio: registros.length === 0,
      config: {
        type: 'line',
        data: { labels: rotulos, datasets: conjuntos },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: { mode: 'index', intersect: false },
          plugins: { legend: { position: 'top' } },
          scales: {
            y: { type: 'linear', position: 'left', title: { display: true, text: 'Peso (kg)' } },
            y1: {
              type: 'linear',
              position: 'right',
              title: { display: true, text: '% Gordura' },
              grid: { drawOnChartArea: false }
            }
          }
        }
      }
    };
  }

  /* ---------- Ligação com a página ---------- */
  function iniciar() {
    var elementoDados = document.getElementById('dados-grafico');
    var canvas = document.getElementById('grafico-evolucao');
    if (!elementoDados || !canvas) { return; }

    var vazio = document.getElementById('grafico-vazio');
    var botoes = document.querySelectorAll('[data-filtro]');
    var dados;
    try {
      dados = JSON.parse(elementoDados.textContent);
    } catch (erro) {
      dados = { registros: [], metas: [] };
    }

    if (typeof Chart === 'undefined') {
      vazio.textContent = 'Não foi possível carregar a biblioteca do gráfico. Verifique a sua conexão com a internet.';
      vazio.hidden = false;
      return;
    }

    var grafico = null;

    function desenhar(filtro) {
      var resultado = montarConfiguracao(dados, filtro);
      if (grafico) { grafico.destroy(); grafico = null; }
      canvas.hidden = resultado.vazio;
      vazio.hidden = !resultado.vazio;
      if (!resultado.vazio) {
        grafico = new Chart(canvas, resultado.config);
      }
    }

    botoes.forEach(function (botao) {
      botao.addEventListener('click', function () {
        botoes.forEach(function (outro) { outro.classList.toggle('ativo', outro === botao); });
        desenhar(botao.dataset.filtro);
      });
    });

    desenhar('todos');
  }

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { formatarData: formatarData, filtrarRegistros: filtrarRegistros, montarConfiguracao: montarConfiguracao };
  }
  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', iniciar);
    } else {
      iniciar();
    }
  }
})();
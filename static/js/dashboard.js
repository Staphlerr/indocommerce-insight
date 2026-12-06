(() => {
  const toggle = document.querySelector('[data-menu-toggle]');
  const sidebar = document.querySelector('[data-sidebar]');
  const shade = document.querySelector('[data-menu-shade]');
  const setMenu = (open) => {
    sidebar?.classList.toggle('-translate-x-full', !open);
    shade?.classList.toggle('hidden', !open);
    toggle?.setAttribute('aria-expanded', String(open));
  };
  toggle?.addEventListener('click', () => setMenu(sidebar?.classList.contains('-translate-x-full')));
  shade?.addEventListener('click', () => setMenu(false));
  document.querySelectorAll('[data-sidebar] a').forEach((link) => link.addEventListener('click', () => setMenu(false)));

  if (!window.Chart) return;
  Chart.defaults.font.family = 'Segoe UI, Arial, sans-serif';
  Chart.defaults.color = '#859080';
  const charts = document.querySelectorAll('canvas[data-chart]');
  for (const canvas of charts) {
    const data = JSON.parse(document.getElementById(canvas.dataset.source).textContent);
    const type = canvas.dataset.chart;
    const isLine = type === 'line';
    const isDoughnut = type === 'doughnut';
    new Chart(canvas, {
      type,
      data: { labels: data.labels, datasets: [{
        data: data.values,
        borderColor: isLine ? '#426e52' : undefined,
        backgroundColor: isLine ? 'rgba(66,110,82,.04)' : ['#477355', '#8ba285', '#c0c9b1', '#cbb690', '#e1e5d8'],
        borderWidth: isLine ? 3 : 0,
        fill: isLine,
        tension: .15,
        pointRadius: isLine ? 3 : 0,
        pointHoverRadius: 5,
        borderRadius: type === 'bar' ? 2 : 0,
        maxBarThickness: 28,
      }] },
      options: {
        responsive: true, maintainAspectRatio: false,
        cutout: isDoughnut ? '73%' : undefined,
        plugins: { legend: { display: isDoughnut, position: 'bottom', labels: { usePointStyle: true, pointStyle: 'circle', boxWidth: 7, padding: 18 } }, tooltip: { backgroundColor: '#293f2c', padding: 12, displayColors: !isLine } },
        scales: isDoughnut ? {} : {
          x: { grid: { display: false }, border: { display: false }, ticks: { padding: 9 } },
          y: { beginAtZero: true, grid: { color: '#edf0e8' }, border: { display: false, dash: [4, 4] }, ticks: { padding: 9, maxTicksLimit: 5 } },
        },
      },
    });
  }
})();

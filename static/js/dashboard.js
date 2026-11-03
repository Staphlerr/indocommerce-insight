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
  Chart.defaults.font.family = 'Inter, Segoe UI, sans-serif';
  Chart.defaults.color = '#94a0b2';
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
        borderColor: isLine ? '#6264eb' : undefined,
        backgroundColor: isLine ? 'rgba(98,100,235,.09)' : ['#6665ed', '#a5a5f7', '#72c9d2', '#f7b678', '#dce1f2'],
        borderWidth: isLine ? 3 : 0,
        fill: isLine,
        tension: .4,
        pointRadius: isLine ? 3 : 0,
        pointHoverRadius: 5,
        borderRadius: type === 'bar' ? 5 : 0,
        maxBarThickness: 28,
      }] },
      options: {
        responsive: true, maintainAspectRatio: false,
        cutout: isDoughnut ? '73%' : undefined,
        plugins: { legend: { display: isDoughnut, position: 'bottom', labels: { usePointStyle: true, pointStyle: 'circle', boxWidth: 7, padding: 18 } }, tooltip: { backgroundColor: '#1b2841', padding: 12, displayColors: !isLine } },
        scales: isDoughnut ? {} : {
          x: { grid: { display: false }, border: { display: false }, ticks: { padding: 9 } },
          y: { beginAtZero: true, grid: { color: '#f0f2f7' }, border: { display: false, dash: [4, 4] }, ticks: { padding: 9, maxTicksLimit: 5 } },
        },
      },
    });
  }
})();

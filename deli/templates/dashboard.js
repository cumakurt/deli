(() => {
  'use strict';
  const $ = (selector) => document.querySelector(selector);
  const all = (selector) => [...document.querySelectorAll(selector)];
  const { summary, timeline, histogram } = JSON.parse($('#report-data').textContent);
  const stress = Array.isArray(summary.phases);
  const root = document.documentElement;
  const tr = (en, turkish) => (root.lang === 'tr' ? turkish : en);
  const number = (n) => n.toLocaleString(tr('en-US', 'tr-TR'), { maximumFractionDigits: 4 });
  const color = (name) =>
    getComputedStyle(root)
      .getPropertyValue('--' + name)
      .trim();
  function preference(key, value) {
    try {
      if (value === undefined) return localStorage.getItem('deli.' + key);
      localStorage.setItem('deli.' + key, value);
    } catch {
      /* File URLs may have no persistent storage. */
    }
  }
  const requestedLanguage = new URLSearchParams(location.search).get('lang');
  root.lang = ['tr', 'en'].includes(requestedLanguage)
    ? requestedLanguage
    : (preference('lang') || navigator.language).startsWith('tr') ? 'tr' : 'en';
  root.classList.toggle('dark', preference('theme') === 'dark');

  // Each row remains attached to its numeric source, independent of UI rounding.
  const records = stress ? summary.phases : summary.endpoints;
  const rows = all('tbody tr').map((element, i) => ({ element, data: records[i] }));
  const pageSize = 15;
  let page = 0,
    sort = stress ? 'phase' : 'total',
    order = stress ? 1 : -1,
    filtered = [];
  function renderRows(printing = false) {
    const term = $('#search').value.trim().toLowerCase();
    const filter = $('#filter').value;
    filtered = rows.filter(({ data: d }) => {
      const name = stress ? [d.phase, d.users, d.exceeded_reason].join(' ') : d.method + ' ' + d.url;
      const failed = stress ? d.threshold_exceeded || !d.total_requests : d.failed;
      return (
        name.toLowerCase().includes(term) &&
        (!filter || (filter === 'failed' ? failed : filter === 'passed' ? !failed : d.method === filter))
      );
    });
    filtered.sort(
      ({ data: a }, { data: b }) =>
        order * (sort === 'url' ? a.url.localeCompare(b.url) : a[sort] - b[sort]),
    );
    all('th').forEach((th) => {
      if (th.dataset.field === sort)
        th.setAttribute('aria-sort', order > 0 ? 'ascending' : 'descending');
      else th.removeAttribute('aria-sort');
    });
    const start = page * pageSize;
    const view = printing ? filtered : filtered.slice(start, start + pageSize);
    $('tbody').replaceChildren(...view.map((r) => r.element));
    $('#count').textContent = filtered.length;
    $('#no-results').hidden = !!filtered.length;
    $('.pages').hidden = filtered.length <= pageSize;
    $('.pages span').textContent = start + 1 + '–' + (start + view.length) + ' / ' + filtered.length;
    $('#prev').disabled = !page;
    $('#next').disabled = start + pageSize >= filtered.length;
    $('#csv').disabled = $('#table-csv').disabled = !filtered.length;
  }
  $('#search').oninput = $('#filter').onchange = () => {
    page = 0;
    renderRows();
  };
  $('#prev').onclick = () => {
    page--;
    renderRows();
  };
  $('#next').onclick = () => {
    page++;
    renderRows();
  };
  all('th').forEach(
    (th) =>
      (th.querySelector('button').onclick = () => {
        const key = th.dataset.field;
        order = key === sort ? -order : key === 'url' ? 1 : -1;
        sort = key;
        page = 0;
        renderRows();
      }),
  );

  function download(content, type, name) {
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([content], { type }));
    link.download = 'deli-' + name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  $('#json').onclick = () =>
    download(JSON.stringify(summary, null, 2), 'application/json', 'summary.json');
  $('#csv').onclick = $('#table-csv').onclick = () => {
    if (!filtered.length) return;
    const keys = Object.keys(filtered[0].data);
    function cell(value) {
      let text = String(value);
      if (typeof value === 'string' && /^\s*[=+@-]/.test(text)) text = "'" + text;
      return '"' + text.replaceAll('"', '""') + '"';
    }
    const lines = filtered.map(({ data }) => keys.map((k) => cell(data[k])).join(','));
    download(
      '\ufeff' + [keys.join(','), ...lines].join('\r\n'),
      'text/csv;charset=utf-8',
      stress ? 'phases.csv' : 'endpoints.csv',
    );
  };
  $('#print').onclick = () => window.print();
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#export summary')) $('#export').open = false;
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && $('#export').open) {
      $('#export').open = false;
      $('#export summary').focus();
    }
  });

  let baseline = null;
  function compare() {
    $('#comparison').hidden = baseline === null;
    const valid = !!baseline;
    $('#comparison span').textContent = valid
      ? tr('Change vs ', 'Değişim · ') +
        baseline.collection_name +
        ' · ' +
        baseline.scenario +
        (baseline.start_datetime ? ' · ' + baseline.start_datetime : '') +
        (summary.scenario !== baseline.scenario ||
        summary.users !== baseline.users ||
        (!stress && summary.duration_seconds !== baseline.duration_seconds)
          ? tr(' · Different test settings', ' · Test ayarları farklı')
          : '')
      : tr(
          'Choose a matching deli summary JSON with results.',
          'Aynı test türünde sonuç içeren bir deli özet JSON dosyası seçin.',
        );
    all('.delta').forEach((el) => {
      el.hidden = !valid;
      if (!valid) return;
      const key = el.dataset.key,
        before = baseline[key],
        change = summary[key] - before;
      const signed = (n) => (n > 0 ? '+' : '') + number(Number(n.toFixed(4)));
      const diff =
        key === 'error_rate_pct'
          ? signed(change) + tr(' pp', ' puan')
          : key === 'breaking_point_users' && (!before || !summary[key])
            ? '—'
            : before
              ? signed((100 * change) / before) + '%'
              : signed(change);
      el.textContent = diff + ' · ' + tr('previous ', 'önceki ') + number(before);
    });
  }
  if ($('#compare')) {
    $('#compare').onclick = () => $('#baseline').click();
    $('#baseline').onchange = async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      e.target.value = '';
      try {
        const input = JSON.parse(await file.text());
        baseline =
          typeof input.collection_name === 'string' &&
          typeof input.scenario === 'string' &&
          !input.interrupted &&
          input.total_requests > 0 &&
          Array.isArray(input.phases) === stress &&
          all('.delta').every(
            (el) => Number.isFinite(input[el.dataset.key]) && input[el.dataset.key] >= 0,
          )
            ? input
            : false;
      } catch {
        baseline = false;
      }
      compare();
    };
    $('#comparison button').onclick = () => {
      baseline = null;
      compare();
    };
  }

  let metric = 'tps';
  const charts = new Map();
  function draw(el, options) {
    if (!charts.has(el)) charts.set(el, echarts.init(el, null, { renderer: 'svg' }));
    charts.get(el).setOption({ animation: false, ...options }, true);
  }
  const gradient = (c) =>
    new echarts.graphic.LinearGradient(0, 0, 0, 1, [
      { offset: 0, color: c + '55' },
      { offset: 1, color: c + '05' },
    ]);
  function axes(labels) {
    const axisLabel = { color: color('muted'), fontSize: 11, margin: 12, hideOverlap: true };
    return {
      tooltip: {
        trigger: 'axis',
        confine: true,
        renderMode: 'richText',
        backgroundColor: color('card'),
        textStyle: { color: color('text'), fontSize: 12 },
        borderColor: color('line'),
      },
      grid: { left: 2, right: 19, top: 16, bottom: 5, containLabel: true },
      xAxis: {
        type: 'category',
        data: labels,
        boundaryGap: labels.length < 2,
        axisLabel,
        axisLine: { show: false },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'value',
        axisLabel: { ...axisLabel, formatter: number },
        splitNumber: 4,
        splitLine: { lineStyle: { type: 'dashed', color: color('line') } },
      },
    };
  }
  function trend() {
    if (!timeline.length || !window.echarts) {
      $('#trend').textContent = tr('Chart unavailable', 'Grafik için veri yok');
      return;
    }
    const definitions = {
      tps: [['tps', tr('Requests per second', 'Saniyedeki istek sayısı'), 'teal']],
      latency: [
        ['p95', 'P95 (ms)', 'purple'],
        stress ? ['p99', 'P99 (ms)', 'blue'] : ['avg', tr('Average (ms)', 'Ortalama (ms)'), 'blue'],
      ],
      errors: [['errors', tr('Errors (%)', 'Hata (%)'), 'coral']],
    };
    if (stress) definitions.errors.push(['timeouts', tr('Timeouts (%)', 'Zaman aşımı (%)'), 'purple']);
    const fields = definitions[metric];
    $('#legend').replaceChildren();
    const opts = axes(timeline.map((p) => p.x + (stress ? tr(' users', ' kişi') : 's')));
    const ticks = Math.max(3, Math.floor($('#trend').clientWidth / (stress ? 85 : 61)));
    opts.xAxis.axisLabel = { ...opts.xAxis.axisLabel, interval: Math.ceil(timeline.length / ticks) - 1 };
    opts.xAxis.axisLabel.showMaxLabel = true;
    opts.series = fields.map(([key, name, tone], i) => {
      const dot = document.createElement('i');
      dot.className = 'dot ' + tone;
      $('#legend').append(dot, document.createTextNode(name));
      const c = color(tone);
      return {
        type: 'line',
        name,
        color: c,
        data: timeline.map((p) => p[key]),
        sampling: 'lttb',
        symbol: 'circle',
        symbolSize: 7,
        showSymbol: timeline.length <= 15,
        smooth: 0.17,
        lineStyle: { width: 2.6 },
        areaStyle: i ? undefined : { color: gradient(c) },
      };
    });
    draw($('#trend'), opts);
  }
  function visuals() {
    trend();
    if (!window.echarts) return;
    draw($('#ring'), {
      series: [
        {
          type: 'pie',
          silent: true,
          radius: ['77%', '93%'],
          label: { show: false },
          color: summary.total_requests ? [color('teal'), color('coral')] : [color('line')],
          data: summary.total_requests ? [summary.successful_requests, summary.failed_requests] : [1],
        },
      ],
    });
    if (histogram?.length) {
      const options = axes(histogram.map((b) => number(b.ms) + ' ms'));
      options.xAxis.boundaryGap = true;
      options.xAxis.axisLabel = { ...options.xAxis.axisLabel, interval: 'auto' };
      options.series = [
        {
          type: 'bar',
          data: histogram.map((b) => b.count),
          name: tr('Requests', 'İstek'),
          barMaxWidth: 40,
          itemStyle: { color: color('purple'), borderRadius: [4, 4, 0, 0] },
        },
      ];
      draw($('#histogram'), options);
    }
    all('.spark').forEach((el) => {
      if (!el.clientWidth || timeline.length < 2) return;
      const key = el.dataset.series,
        c = getComputedStyle(el).getPropertyValue('--accent').trim();
      let total = 0;
      const data = timeline.map((p, i) =>
        key === 'total' ? (total += stress ? records[i].total_requests : p.tps) : p[key],
      );
      draw(el, {
        grid: { left: 1, right: 1, top: 4, bottom: 2 },
        xAxis: { type: 'category', show: false, boundaryGap: false },
        yAxis: { type: 'value', show: false, scale: true },
        series: [
          {
            type: 'line',
            data,
            color: c,
            sampling: 'lttb',
            silent: true,
            smooth: 0.25,
            symbol: 'none',
            lineStyle: { width: 1.8 },
            areaStyle: { color: gradient(c) },
          },
        ],
      });
    });
  }
  all('[data-metric]').forEach(
    (button) =>
      (button.onclick = () => {
        metric = button.dataset.metric;
        all('[data-metric]').forEach((b) => b.setAttribute('aria-pressed', b === button));
        trend();
      }),
  );
  const texts = all('[data-tr]').map((el) => [el, el.textContent]);
  function translate() {
    texts.forEach(([el, en]) => (el.textContent = tr(en, el.dataset.tr)));
    $('#language span').textContent = root.lang.toUpperCase();
    $('#search').placeholder = stress
      ? tr('Search phases', 'Aşama ara')
      : tr('Search endpoints', 'Uç nokta ara');
    const filter = $('#filter'),
      selected = filter.value;
    filter.replaceChildren(
      new Option(stress ? tr('All phases', 'Tüm aşamalar') : tr('All methods', 'Tüm yöntemler'), ''),
      new Option(tr('Failed only', 'Başarısızlar'), 'failed'),
      new Option(tr('Passed only', 'Başarılılar'), 'passed'),
    );
    if (!stress) Object.keys(summary.methods).forEach((m) => filter.add(new Option(m, m)));
    filter.value = selected;
    renderRows();
    compare();
    visuals();
  }
  $('#language').onclick = () => {
    root.lang = tr('tr', 'en');
    preference('lang', root.lang);
    translate();
  };
  $('#theme').onclick = () => {
    const dark = root.classList.toggle('dark');
    preference('theme', dark ? 'dark' : 'light');
    $('#theme').setAttribute('aria-pressed', dark);
    visuals();
  };
  $('#theme').setAttribute('aria-pressed', root.classList.contains('dark'));
  const links = all('nav a');
  function highlight() {
    const bottom = innerHeight + scrollY >= root.scrollHeight - 2;
    let active = links[0];
    for (const link of links.slice(1))
      if (bottom || $(link.hash).getBoundingClientRect().top <= 125) active = link;
    for (const link of links) {
      if (active === link) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    }
  }
  window.addEventListener('scroll', highlight, { passive: true });
  function resize() {
    charts.forEach((chart, el) => {
      if (el.clientWidth) chart.resize();
    });
    visuals();
    highlight();
  }
  let timer;
  window.addEventListener('resize', () => {
    clearTimeout(timer);
    timer = setTimeout(resize, 100);
  });
  let darkPrint;
  window.addEventListener('beforeprint', () => {
    darkPrint = root.classList.contains('dark');
    root.classList.remove('dark');
    renderRows(true);
    visuals();
    // Chromium can fire beforeprint before applying the landscape page layout.
    const printWidths = { trend: 665, histogram: 475, ring: 195 };
    charts.forEach((chart, el) => {
      if (printWidths[el.id])
        chart.resize({ width: printWidths[el.id], height: el.id === 'ring' ? 195 : 'auto' });
      chart.getZr().flush();
    });
  });
  window.addEventListener('afterprint', () => {
    root.classList.toggle('dark', darkPrint);
    renderRows();
    resize();
  });
  translate();
  highlight();
})();

// Shared by workspace navigation and analytics tabs. Filters refresh in place.
function enterView(target) {
  if (!target?.animate || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  target.animate([
    { opacity: .6, transform: 'translateY(6px)' },
    { opacity: 1, transform: 'translateY(0)' },
  ], { duration: 210, easing: 'cubic-bezier(.16, 1, .3, 1)' });
}

const VashaAnalysis = (() => {
  const number = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 });
  const format = value => value == null ? '—' : number.format(value);
  const dateLabel = value => value.split('-').reverse().join('/');
  const hourLabel = value => String(value).padStart(2, '0') + ':00';
  const weekdays = ['Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy', 'Chủ Nhật'];
  const labels = { delivery: 'Giao hàng', pickup: 'Lấy hàng' };
  const cities = ['Chongqing', 'Hangzhou', 'Jilin', 'Shanghai', 'Yantai'];
  const bucketLabels = Object.fromEntries([
    '0_invalid_or_zero', '1_0_15m', '2_15_30m', '3_30_60m', '4_1_2h',
    '5_2_4h', '6_4_8h', '7_8_24h', '8_over_24h',
  ].map((key, index) => [key, ['Không hợp lệ / 0', '0–15 phút', '15–30 phút', '30–60 phút',
    '1–2 giờ', '2–4 giờ', '4–8 giờ', '8–24 giờ', 'Trên 24 giờ'][index]]));
  let request;
  const filters = new URLSearchParams(location.search);
  const cityOrder = ['Shanghai', 'Yantai', 'Hangzhou', 'Chongqing', 'Jilin'];

  async function read(endpoint, query, signal) {
    const params = new URLSearchParams(Object.entries(query).filter(([, value]) => value !== ''));
    let response;
    try {
      response = await fetch(`/api/logistics/${endpoint}?${params}`, { signal, cache: 'no-store' });
    } catch (error) {
      if (signal.aborted) throw error;
      throw new Error('Không tải được dữ liệu từ FastAPI. Hãy thử lại.');
    }
    if (response.status === 503) throw new Error('Kho Gold chưa sẵn sàng.');
    if (!response.ok) throw new Error('Không tải được dữ liệu từ FastAPI. Hãy thử lại.');
    return response.json();
  }

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function table(headers, rows) {
    if (!rows.length) return element('p', 'Không có dữ liệu trong phạm vi này.', 'analysis-empty');
    const wrap = element('div', null, 'analysis-table');
    const grid = element('table');
    const head = grid.createTHead().insertRow();
    headers.forEach(label => {
      const cell = element('th', label);
      cell.scope = 'col';
      head.append(cell);
    });
    const body = grid.createTBody();
    rows.forEach(values => {
      const row = body.insertRow();
      values.forEach((value, index) => {
        const cell = element(index === 0 ? 'th' : 'td', value);
        if (index === 0) cell.scope = 'row';
        row.append(cell);
      });
    });
    wrap.append(grid);
    return wrap;
  }

  function panel(title, contents, note) {
    const section = element('section', null, 'analysis-panel');
    section.append(element('h2', title));
    if (note) section.append(element('p', note, 'analysis-note'));
    section.append(contents);
    return section;
  }

  function metrics(values) {
    const list = element('dl', null, 'analysis-metrics');
    values.forEach(([label, value]) => {
      const block = element('div');
      block.append(element('dt', label), element('dd', value));
      list.append(block);
    });
    return list;
  }

  function rowsFor(delivery, pickup, key, granularity) {
    const rows = new Map();
    for (const [kind, payload] of [['delivery', delivery], ['pickup', pickup]]) {
      for (const row of payload?.[granularity] ?? []) {
        const id = row[key];
        if (!rows.has(id)) rows.set(id, { id, delivery: 0, pickup: 0 });
        rows.get(id)[kind] = row.task_count;
      }
    }
    return [...rows.values()].sort((a, b) => a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  }

  function trendChart(rows, formatLabel, signal) {
    if (!rows.length) return element('p', 'Không có tác vụ trong phạm vi này.', 'analysis-empty');
    const root = element('div', null, 'analysis-trend');
    const legend = element('ul', null, 'analysis-legend');
    for (const [label, className] of [['Giao hàng', 'delivery'], ['Lấy hàng', 'pickup'], ['Tổng tác vụ', 'total']]) {
      legend.append(element('li', label, className));
    }
    const details = element('output', null, 'analysis-readout');
    const plot = element('div', null, 'analysis-plot');
    const canvas = element('canvas');
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', 'Biểu đồ miền giao hàng và lấy hàng, kèm đường tổng tác vụ');
    plot.append(canvas);
    canvas.tabIndex = 0;
    root.append(legend, details, plot);
    const ctx = canvas.getContext('2d');
    if (!ctx) return root;

    const peak = Math.max(1, ...rows.map(row => row.delivery + row.pickup));
    const step = 10 ** Math.floor(Math.log10(peak / 4));
    const maximum = Math.ceil(peak / (step * 4)) * step * 4;
    let selected = 0;
    let chartWidth = 1;
    let bounds = { left: 52, right: 1 };

    function select(index) {
      selected = index;
      const row = rows[index];
      const date = formatLabel(row.id);
      details.textContent = document.documentElement.lang === 'en'
        ? `${date} · ${format(row.delivery + row.pickup)} tasks · ${format(row.delivery)} deliveries · ${format(row.pickup)} pickups`
        : `${date} · ${format(row.delivery + row.pickup)} tác vụ · ${format(row.delivery)} giao · ${format(row.pickup)} lấy`;
      draw();
    }

    function draw() {
      const unit = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;
      const width = plot.clientWidth / unit;
      const height = plot.clientHeight / unit;
      if (!width || !height) return;
      const scale = (window.devicePixelRatio || 1) * unit;
      if (canvas.width !== Math.round(width * scale) || canvas.height !== Math.round(height * scale)) {
        canvas.width = Math.round(width * scale);
        canvas.height = Math.round(height * scale);
      }
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      ctx.clearRect(0, 0, width, height);
      const left = 54;
      const right = width - 18;
      const top = 12;
      const bottom = height - 32;
      chartWidth = width;
      bounds = { left, right };
      const x = index => left + (right - left) * (rows.length === 1 ? 0.5 : index / (rows.length - 1));
      const y = value => bottom - (bottom - top) * value / maximum;

      const dark = document.documentElement.dataset.theme === 'dark';
      const ink = dark ? '#e4f0eb' : '#193b3a';
      const muted = dark ? '#c4d7cf' : '#46534f';
      ctx.font = '11px system-ui';
      ctx.fillStyle = muted;
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      ctx.lineWidth = 1;
      for (let tick = 0; tick <= 4; tick++) {
        const value = maximum * tick / 4;
        ctx.strokeStyle = dark ? '#37554f' : '#dae6e1';
        ctx.beginPath();
        ctx.moveTo(left, y(value));
        ctx.lineTo(right, y(value));
        ctx.stroke();
        ctx.fillText(format(value), left - 7, y(value));
      }

      const deliveryTotal = row => row.delivery;
      const total = row => row.delivery + row.pickup;
      function area(upper, lower, color) {
        ctx.fillStyle = color;
        ctx.beginPath();
        rows.forEach((row, index) => ctx.lineTo(x(index), y(upper(row))));
        for (let index = rows.length - 1; index >= 0; index--) ctx.lineTo(x(index), y(lower(rows[index])));
        ctx.closePath();
        ctx.fill();
      }
      area(deliveryTotal, () => 0, dark ? '#50bca9' : '#c6e7dd');
      area(total, deliveryTotal, dark ? '#deb45b' : '#f9e7a5');
      ctx.beginPath();
      rows.forEach((row, index) => ctx.lineTo(x(index), y(total(row))));
      ctx.strokeStyle = ink;
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.fillStyle = muted;
      ctx.textBaseline = 'top';
      const count = Math.min(rows.length, Math.max(2, Math.floor((right - left) / 95)));
      for (let tick = 0; tick < count; tick++) {
        const index = count === 1 ? 0 : Math.round(tick * (rows.length - 1) / (count - 1));
        ctx.textAlign = tick === 0 ? 'left' : tick === count - 1 ? 'right' : 'center';
        ctx.fillStyle = dark ? '#edf7f2' : '#172522';
        ctx.fillText(formatLabel(rows[index].id), x(index), bottom + 10);
      }
      const selectedX = x(selected);
      ctx.beginPath();
      ctx.moveTo(selectedX, top);
      ctx.lineTo(selectedX, bottom);
      ctx.strokeStyle = '#347871';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(selectedX, y(total(rows[selected])), 4, 0, 2 * Math.PI);
      ctx.fillStyle = ink;
      ctx.fill();
    }

    canvas.addEventListener('pointermove', event => {
      const offset = (event.clientX - canvas.getBoundingClientRect().left) * chartWidth / canvas.clientWidth;
      const ratio = (offset - bounds.left) / Math.max(1, bounds.right - bounds.left);
      select(Math.min(rows.length - 1, Math.max(0, Math.round(ratio * (rows.length - 1)))));
    });
    canvas.addEventListener('keydown', event => {
      const step = event.key === 'ArrowLeft' ? -1 : event.key === 'ArrowRight' ? 1 : 0;
      if (!step) return;
      event.preventDefault();
      select(Math.min(rows.length - 1, Math.max(0, selected + step)));
    });
    const resize = new ResizeObserver(draw);
    resize.observe(plot);
    window.addEventListener('vasha-analysis-theme', draw, { signal });
    signal.addEventListener('abort', () => resize.disconnect(), { once: true });
    select(0);
    return root;
  }

  const modes = ['delivery', 'pickup'];
  const views = { trends: 'Số tác vụ giao nhận theo ngày', regions: 'So sánh khu vực', operations: 'Chi tiết vận hành', quality: 'Chất lượng dịch vụ' };
  const minutes = value => value == null ? '—' : format(value) + (document.documentElement.lang === 'en' ? ' min' : ' phút');

  function regionRows(data, modeData, city, taskType) {
    const all = !city;
    const rows = all ? [...data.by_city].sort((a, b) =>
      b.task_count - a.task_count || cityOrder.indexOf(a.city) - cityOrder.indexOf(b.city)
    ) : data.top_regions;
    return rows.map(row => {
      const totals = modes.map(mode => all
        ? modeData.by_city.find(item => item.city === row.city && item.task_type === mode)?.task_count
        : row.task_type === mode ? row.task_count : null);
      const total = all ? modeData.overall.reduce((sum, item) => sum + item.task_count, 0)
        : data.by_city.find(item => item.city === city)?.task_count;
      const share = (!all || taskType === 'all') && total ? ` · ${format(row.task_count * 100 / total)}%` : '';
      return {
        label: all ? row.city : `Vùng ${row.region_id} · ${labels[row.task_type]}`,
        tasks: row.task_count,
        cells: [
          totals.map((count, index) => taskType !== 'all' && taskType !== modes[index] ? '—' : format(count)).join(' / '),
          format(row.task_count) + share, '—', '—', minutes(row.avg_duration_min),
        ],
      };
    });
  }

  function regionTable(rows, city) {
    return table([city ? 'Nhóm khu vực' : 'Thành phố', 'Khối lượng giao / lấy', 'Tổng · Tỷ trọng',
      'Nhân viên', 'Tác vụ / nhân viên', 'Xử lý TB'], rows.map(row => [row.label, ...row.cells]));
  }

  function horizontal(rows) {
    if (!rows.length) return element('p', 'Không có dữ liệu.', 'analysis-empty');
    const axisMax = niceMax(Math.max(1, ...rows.map(row => row.tasks)));
    const list = element('ul', null, 'analysis-bars');
    list.tabIndex = 0;
    list.setAttribute('aria-label', 'Số tác vụ theo nhóm');
    for (const row of rows) {
      const item = element('li');
      const fill = element('div', null, 'analysis-bar-fill');
      fill.style.setProperty('--size', `${row.tasks * 100 / axisMax}%`);
      const track = element('div', null, 'analysis-bar-track');
      track.tabIndex = 0;
      track.title = VashaPreferences.translate(row.label)+' · '+format(row.tasks)+(document.documentElement.lang==='en'?' tasks':' tác vụ');
      track.setAttribute('aria-label', track.title);
      track.append(fill, element('span', format(row.tasks), 'analysis-bar-tip'));
      item.append(element('span', row.label), track);
      list.append(item);
    }
    const axis = element('div', null, 'analysis-bar-axis');
    for (let x = 0; x <= 4; x++) axis.append(element('span', format(axisMax * x / 4)));
    const group = element('div', null, 'analysis-horizontal');
    group.append(list, axis, element('p', 'Số tác vụ', 'analysis-axis-caption'));
    return group;
  }

  function niceMax(peak) {
    const step = 10 ** Math.floor(Math.log10(Math.max(1, peak / 4)));
    return Math.ceil(peak / (step * 4)) * step * 4;
  }

  function vertical(trend, mode) {
    const hourly = mode === 'hourly';
    const length = hourly ? 24 : 7;
    const rows = new Map(trend[mode].map(row => [hourly ? row.hour_of_day : row.day_of_week - 1, row.task_count]));
    if (!rows.size) return element('p', 'Không có dữ liệu trong phạm vi này.', 'analysis-empty');
    const maximum = niceMax(Math.max(1, ...rows.values()));
    const outer = element('div', null, 'analysis-vertical');
    const axis = element('div', null, 'analysis-y-axis');
    const bars = element('div', null, 'analysis-columns');
    bars.style.setProperty('--columns', length);
    for (let n = 4; n >= 0; n--) axis.append(element('span', format(maximum * n / 4)));
    for (let i = 0; i < length; i++) {
      const count = rows.get(i) ?? 0;
      const label = hourly ? hourLabel(i) : VashaPreferences.translate(weekdays[i]);
      const column = element('div', null, 'analysis-column');
      const track = element('div', null, 'analysis-column-track');
      const fill = element('div', null, 'analysis-column-fill');
      fill.style.setProperty('--size', `${count * 100 / maximum}%`);
      track.title = label + ' · ' + format(count) + (document.documentElement.lang === 'en' ? ' tasks' : ' tác vụ');
      track.setAttribute('aria-label', track.title);
      track.tabIndex = 0;
      track.append(fill);
      column.append(track, element('span', !hourly ? label : (i % 3 === 0 ? String(i) : '')));
      bars.append(column);
    }
    outer.append(axis, bars);
    return outer;
  }

  function donut(data) {
    const total = data.overall.reduce((sum, item) => sum + item.task_count, 0);
    if (!total) return element('p', 'Không có dữ liệu.', 'analysis-empty');
    const shares = Object.fromEntries(data.overall.map(item => [item.task_type, item.task_count]));
    const root = element('div', null, 'analysis-mix');
    const ring = element('div', null, 'analysis-donut');
    ring.style.setProperty('--delivery-share', `${(shares.delivery ?? 0) * 100 / total}%`);
    const center = element('div');
    center.append(element('strong', format(total)), element('span', 'Tổng tác vụ'));
    ring.append(center);
    const legend = element('ul', null, 'analysis-mix-legend');
    modes.forEach(mode => {
      const count = shares[mode] ?? 0;
      const item = element('li');
      item.append(element('span', labels[mode], mode), element('strong', format(count)), element('span', `${format(count * 100 / total)}%`));
      legend.append(item);
    });
    root.append(ring, legend);
    return root;
  }

  const scopeNote = 'Phạm vi: toàn bộ thời gian trong kho dữ liệu';
  const regionalNote = 'Giao / lấy · Tỷ trọng · Nhân viên · Tải công việc · Thời gian xử lý';
  let page = (Object.hasOwn(views, filters.get('section')) || Object.hasOwn(Spatial.sections, filters.get('section'))) ? filters.get('section') : 'overview';
  const operationFilters = { granularity: 'hourly', courierType: null, limit: '30', sort: 'total_tasks', duration: 'delivery' };
  let container;
  window.addEventListener('vasha-language', () => {
    const main = document.getElementById('va-main');
    if (main?.dataset.view === 'analysis') render(main);
    if (main?.dataset.view === 'map') VashaAnalysis.map(main);
  });

  function setPage(next, anchor = '', activeArea = null) {
    const switching = page !== next && container.querySelector('.vx-tabs');
    if (page !== next) window.scrollTo(0, 0);
    page = next;
    const url = new URL(location.href);
    url.search = filters.toString();
    url.searchParams.set('view', 'analysis');
    if (next === 'overview') url.searchParams.delete('section');
    else url.searchParams.set('section', next);
    url.hash = anchor;
    history.replaceState(null, '', url);
    render(container, anchor, activeArea);
    if (switching) enterView(container.querySelector('.analysis-filters'));
  }

  function jump(text, section, className, anchor = '') {
    const url = new URL(location.href);
    url.search = filters.toString();
    url.searchParams.set('view', 'analysis');
    if (section === 'overview') url.searchParams.delete('section');
    else url.searchParams.set('section', section);
    url.hash = anchor;
    const link = element('a', text, className);
    link.href = url.href;
    link.addEventListener('click', event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      setPage(section, anchor);
    });
    return link;
  }

  function control(label, options, value, change) {
    const field = element('label', label, 'analysis-field');
    const input = element('select');
    options.forEach(([id, text]) => input.add(new Option(text, id)));
    input.value = value;
    input.addEventListener('change', () => change(input.value));
    field.append(input);
    return field;
  }

  let filtersOpen;
  function render(main, anchor = location.hash.slice(1), activeArea = null) {
    container = main;
    request?.abort();
    request = new AbortController();
    const { signal } = request;
    const view = page;
    const overview = view === 'overview';
    const city = cities.includes(filters.get('city')) ? filters.get('city') : '';
    const taskType = modes.includes(filters.get('task_type')) ? filters.get('task_type') : 'all';
    const from = filters.get('date_from') ?? '';
    const to = filters.get('date_to') ?? '';
    const validDates = !from || !to || from <= to;
    const query = { city, task_type: taskType };
    const period = { city, date_from: from, date_to: to };
    const area = activeArea || element('div', null, `analysis-view${overview ? '' : ' analysis-detail-view'}`);
    if (!activeArea) {
      main.replaceChildren(area);
      const modules = element('nav', null, 'vx-tabs sp-modules');
      for (const [id, name] of Object.entries({overview:'Vận hành', ...Spatial.sections})) {
        const item = VashaIcons.add(jump(name, id), id);
        if (id === (Object.hasOwn(Spatial.sections,view) ? view : 'overview')) item.setAttribute('aria-current','page');
        modules.append(item);
      }
      area.append(modules);
      if (Object.hasOwn(Spatial.sections,view)) return Spatial.moduleView(area,view,signal);
      const heading = element('header', null, 'analysis-heading');
      heading.append(element('h1', overview ? 'Phân tích hoạt động giao nhận' : views[view]));
      heading.append(element('p', overview
        ? 'Theo dõi khối lượng tác vụ, tải công việc và thời gian xử lý theo khu vực.'
        : city || 'Tất cả thành phố', 'analysis-note'));
      area.append(heading);
      const tabs = element('nav', null, 'vx-tabs');
      tabs.setAttribute('aria-label', 'Phân tích hoạt động giao nhận');
      for (const [id, title] of Object.entries({overview:'Tổng quan', trends:'Nhu cầu', regions:'Khu vực', operations:'Chi tiết vận hành', quality:'Chất lượng dịch vụ'})) {
        const link = jump(title, id);
        if (id === view) link.setAttribute('aria-current', 'page');
        tabs.append(link);
      }
      area.append(tabs);
      if (typeof VashaInsights !== 'function') {
        const english = document.documentElement.lang === 'en';
        const message = element('p', english ? 'Charts failed to load.' : 'Không tải được thành phần biểu đồ.', 'analysis-status');
        message.setAttribute('role', 'alert');
        const retry = element('button', english ? 'Retry' : 'Thử lại', 'analysis-button');
        retry.type = 'button';
        retry.onclick = () => location.reload();
        area.append(message, retry);
        return;
      }
    }
    const extra = VashaInsights({element, panel, metrics, table, read, signal, city, format, taskType});

    const fieldChoices = [['all', 'Tất cả nghiệp vụ'], ...modes.map(mode => [mode, labels[mode]])];
    const selection = [city, view !== 'quality' && labels[taskType],
      view !== 'regions' && from && '≥ '+dateLabel(from),
      view !== 'regions' && to && '≤ '+dateLabel(to)].filter(Boolean);
    const summaryText = selection.join(' · ') || (document.documentElement.lang === 'en' ? 'All data' : 'Toàn bộ dữ liệu');
    const status = area.querySelector('.analysis-status') || element('p', 'Đang tải dữ liệu…', 'analysis-status');
    status.setAttribute('role', 'status');

    if (!activeArea) {
      const form = element('form', null, 'analysis-filters analysis-panel');
      const grid = element('div', null, 'analysis-filter-grid');
      function field(label, name, value) {
        const wrapper = element('label', label, 'analysis-field');
        const input = element('input');
        input.name = name;
        input.type = name.startsWith('date_') ? 'date' : 'text';
        input.value = value;
        input.addEventListener('change', () => { filters.set(name, input.value); setPage(view, '', area); });
        wrapper.append(input);
        return wrapper;
      }
      function update(key, value) { filters.set(key, value); setPage(view, '', area); }
      const reset = element('button', 'Đặt lại', 'analysis-button');
      reset.type = 'button';
      reset.onclick = () => {
        operationFilters.courierType = null;
        for (const input of grid.querySelectorAll('input')) input.value = '';
        for (const select of grid.querySelectorAll('select')) select.selectedIndex = 0;
        for (const key of ['city', 'task_type', 'date_from', 'date_to']) filters.delete(key);
        setPage(view, '', area);
      };
      grid.append(control('Thành phố', [['', 'Tất cả thành phố'], ...cities.map(value => [value, value])], city, value => update('city', value)));
      if (view !== 'quality') grid.append(control('Nguồn tác vụ', fieldChoices, taskType, value => {
        operationFilters.courierType = null;
        update('task_type', value);
      }));
      if (view !== 'regions') grid.append(field('Từ ngày', 'date_from', from), field('Đến ngày', 'date_to', to));
      form.addEventListener('submit', event => event.preventDefault());
      const toggle = element('button', 'Bộ lọc', 'vx-filter-toggle');
      toggle.type = 'button';
      grid.id = 'analysis-fields';
      toggle.setAttribute('aria-controls', grid.id);
      const summary = element('span', summaryText, 'vx-filter-summary');
      const note = element('p', extra.scope(view), 'analysis-note');
      function expand(open) {
        toggle.setAttribute('aria-expanded', String(open));
        grid.hidden = note.hidden = !open;
        summary.hidden = open;
      }
      toggle.onclick = () => {
        filtersOpen = grid.hidden;
        expand(filtersOpen);
      };
      expand(filtersOpen ?? !matchMedia('(max-width: 760px), (max-height: 540px)').matches);
      form.append(toggle, summary, grid, reset, note);
      area.append(form, status);
    } else {
      if (!overview) area.querySelector('.analysis-heading p').textContent = city || 'Tất cả thành phố';
      area.querySelector('.vx-filter-summary').textContent = summaryText;
      for (const link of area.querySelectorAll('.vx-tabs a')) {
        const url = new URL(link.href);
        for (const key of ['city','task_type','date_from','date_to']) {
          if (filters.get(key)) url.searchParams.set(key,filters.get(key));
          else url.searchParams.delete(key);
        }
        link.href = url.href;
      }
    }
    const content = element('div', null, 'analysis-content');
    // Keep the previous charts in layout until the new selection is ready.
    const previous = area.querySelector(':scope > .analysis-content');
    if (previous) {
      previous.setAttribute('aria-busy', 'true');
      previous.inert = true;
      status.replaceChildren();
      status.classList.remove('vx-loading');
    } else area.append(content);
    function publish() {
      if (previous) previous.replaceWith(content);
    }

    const readModes = () => read('compare-modes', { city }, signal);
    const trend = mode => read('time-trend', { ...period, task_type: mode }, signal);
    const regions = () => read('regions', { ...query, top_regions: city ? '200' : '25' }, signal);
    async function trendBlock() {
      const section = element('section', null, 'analysis-panel analysis-trend-panel');
      const head = element('div', null, 'analysis-panel-head');
      const title = element('h2');
      title.append(overview ? jump(views.trends, 'trends') : document.createTextNode(views.trends));
      head.append(title);
      if (overview) head.append(jump('Nhu cầu', 'trends', 'analysis-button analysis-pill'));
      section.append(head, element('p', 'Giao hàng · Lấy hàng · Tổng tác vụ', 'analysis-note'));
      if (!validDates) {
        section.append(element('p', 'Ngày kết thúc phải từ ngày bắt đầu trở đi.', 'analysis-empty'));
        return { section, points: [] };
      }
      const [delivery, pickup] = await Promise.all([
        taskType !== 'pickup' && trend('delivery'), taskType !== 'delivery' && trend('pickup'),
      ]);
      const points = rowsFor(delivery, pickup, 'event_date', 'daily');
      section.append(trendChart(points, id => dateLabel(id), signal));
      if (points.length) extra.tools(section, points);
      return { section, points };
    }

    async function draw() {
      try {
        if (!previous) status.classList.add('vx-loading');
        let secondary;
        if (overview) {
          const [modeData, courierData, regional, trending] = await Promise.all([
            readModes(), read('couriers', { city, task_type: 'all', limit: '1' }, signal), regions(), trendBlock(),
          ]);
          if (signal.aborted) return;
          const count = mode => modeData.overall.find(row => row.task_type === mode)?.task_count;
          const total = modeData.overall.reduce((sum, row) => sum + row.task_count, 0);
          const indicators = metrics([
            ['Tổng tác vụ', format(total)], ['Giao hàng', format(count('delivery'))],
            ['Lấy hàng', format(count('pickup'))], ['Nhóm nhân viên giao nhận', format(courierData.summary.total_couriers)],
          ]);
          indicators.lastElementChild.append(element('small', 'Theo nhân viên, thành phố và nghiệp vụ'));
          const source = element('div', null, 'analysis-source');
          source.append(element('span', 'Cainiao LaDe · Dữ liệu lịch sử · tối đa 100.000 dòng/file'), element('span', scopeNote));
          const rows = regionRows(regional, modeData, city, taskType);
          const regionalPanel = panel(views.regions, regionTable(city ? rows.slice(0, 5) : rows, city), regionalNote);
          regionalPanel.querySelector('h2').replaceChildren(jump(views.regions, 'regions', 'analysis-text-link'));
          const ops = element('section', null, 'analysis-panel');
          const title = element('h2');
          title.append(jump(views.operations, 'operations', 'analysis-text-link'));
          ops.append(title, element('p', 'Cơ cấu tác vụ · Khối lượng theo giờ · Nhân viên · AOI · Phân bố thời gian xử lý', 'analysis-note'));
          content.append(indicators, source, trending.section, regionalPanel, ops);
          extra.tools(regionalPanel, city ? regional.top_regions.slice(0,5) : regional.by_city);
          secondary = extra.overview(content, modeData);
        } else if (view === 'trends') {
          const { section, points } = await trendBlock();
          if (signal.aborted) return;
          content.append(section);
          if (points.length) secondary = extra.demand(content, points);
          const dailyPanel = panel('Số liệu theo ngày', table(
            ['Khoảng thời gian', 'Tổng tác vụ', 'Giao hàng', 'Lấy hàng'],
            points.map(row => [dateLabel(row.id), format(row.delivery + row.pickup), format(row.delivery), format(row.pickup)]),
          ));
          extra.tools(dailyPanel, points);
          content.append(dailyPanel);
        } else if (view === 'regions') {
          const [regional, modeData] = await Promise.all([regions(), readModes()]);
          if (signal.aborted) return;
          const rows = regionRows(regional, modeData, city, taskType);
          content.append(panel('So sánh khối lượng và tải công việc', regionTable(rows, city), regionalNote));
          if (!city) content.append(panel('Chi tiết khu vực', horizontal(rows)));
          extra.tools(content.firstElementChild,city ? regional.top_regions : regional.by_city);
          extra.regions(content, regional, modeData);
        } else if (view === 'quality') {
          if (!validDates) content.append(element('p', 'Ngày kết thúc phải từ ngày bắt đầu trở đi.'));
          else await extra.quality(content, period);
        } else {
          const state = operationFilters;
          const courierType = state.courierType ?? taskType;
          const [modeData, timeData, staff, duration] = await Promise.all([
            readModes(), validDates && trend(taskType),
            read('couriers', { city, task_type: courierType, limit: state.limit, sort_by: state.sort }, signal),
            read(`${state.duration}-duration`, { city }, signal),
          ]);
          if (signal.aborted) return;
          function update(key, value) { state[key] = value; render(main, '', area); }
          const time = panel('Khối lượng theo giờ', timeData ? vertical(timeData, state.granularity)
            : element('p', 'Khoảng ngày không hợp lệ.'));
          const timeHead = element('div', null, 'analysis-panel-head');
          timeHead.append(time.firstChild);
          const segment = element('div', null, 'analysis-segment');
          segment.setAttribute('role', 'group');
          segment.setAttribute('aria-label', 'Hiển thị khối lượng theo');
          [['hourly', 'Giờ'], ['weekday', 'Thứ']].forEach(([key, name]) => {
            const button = element('button', name);
            button.type = 'button';
            button.setAttribute('aria-pressed', String(state.granularity === key));
            button.onclick = () => update('granularity', key);
            segment.append(button);
          });
          timeHead.append(segment);
          time.prepend(timeHead);
          const staffContent = element('div');
          const staffFilters = element('div', null, 'analysis-local-filters');
          staffFilters.append(control('Nghiệp vụ', fieldChoices, courierType, value => update('courierType', value)),
            control('Số dòng', ['10', '20', '30', '50', '100'].map(value => [value, value]), state.limit, value => update('limit', value)),
            control('Sắp xếp theo', [['total_tasks', 'Tổng tác vụ'], ['tasks_per_active_day', 'Tác vụ/ngày'],
              ['avg_duration_min', 'Thời lượng tăng dần']], state.sort, value => update('sort', value)));
          staffContent.append(staffFilters, element('p', `${format(staff.couriers.length)} / ${format(staff.summary.total_couriers)} nhóm nhân viên`, 'analysis-note'),
            table(['ID shipper', 'Thành phố', 'Nghiệp vụ', 'Tác vụ', 'Ngày hoạt động', 'Tác vụ/ngày', 'Thời lượng TB'],
              staff.couriers.map(row => [String(row.courier_id), row.city, labels[row.task_type], format(row.total_tasks),
                format(row.active_days), format(row.tasks_per_active_day), minutes(row.avg_duration_min)])));
          const distribution = panel('Phân bố thời gian xử lý', horizontal(duration.distribution_buckets.map(row => ({
            label: bucketLabels[row.duration_bucket] ?? row.duration_bucket,
            tasks: row.task_count,
          }))));
          const durationHead = element('div', null, 'analysis-panel-head');
          durationHead.append(distribution.firstChild, control('Nghiệp vụ', fieldChoices.slice(1), state.duration, value => update('duration', value)));
          distribution.prepend(durationHead);
          content.append(panel('Cơ cấu tác vụ', donut(modeData), scopeNote), time,
            panel('Nhóm nhân viên giao nhận', staffContent, scopeNote), distribution);
          extra.tools(content.firstElementChild,modeData.overall);
          if(timeData)extra.tools(time,timeData[state.granularity]);
          extra.tools(staffContent.parentElement,staff.couriers);
          extra.tools(distribution,duration.distribution_buckets);
          secondary = extra.operations(content, staff.couriers, courierType, duration);
        }
        if (previous && secondary) await secondary;
        if (signal.aborted) return;
        publish();
        status.textContent = '';
        status.classList.remove('vx-loading');
        if (anchor) document.getElementById(anchor)?.scrollIntoView();
      } catch (error) {
        if (signal.aborted) return;
        status.classList.remove('vx-loading');
        status.textContent = error.message || 'Không kết nối được với dịch vụ dữ liệu.';
        const retry = element('button', 'Thử lại', 'analysis-button');
        retry.onclick = () => render(main, anchor, area);
        content.replaceChildren(retry);
        publish();
      }
    }
    draw();
  }

  return {
    render(main, { preserveSection = false } = {}) {
      container = main;
      if (preserveSection) render(main);
      else setPage('overview');
    },
    map(main) {
      request?.abort();
      request = new AbortController();
      Spatial.open({main, signal: request.signal, cities, filters, element, control, read, metrics, format});
    },
    close() { request?.abort(); },
  };
})();

// Additional panels share the workspace's filters, request lifetime and formatting.
export function VashaInsights({element: el, panel, metrics, table, signal, city, format: fmt, taskType}) {
  const t = (vi, en) => document.documentElement.lang === 'en' ? en : vi;
  const noData = () => el('p', 'Không có dữ liệu trong phạm vi này.', 'analysis-empty');
  const types = ['delivery', 'pickup'];
  const names = [t('Giao hàng','Delivery'), t('Lấy hàng','Pickup')];
  const slaNames = [t('Lấy sớm','Early'), t('Đúng khung giờ','In window'), t('Lấy trễ','Late')];
  const pct = v => v == null ? '—' : fmt(v)+'%';
  const minutes = t('phút','min');
  const tasks = t('Tác vụ','Tasks');
  const allTime = t('Toàn kỳ','All dates');
  const lightPalette = ['#218879','#e6ac35','#db6556','#6681c3','#9c78bb'];
  const darkPalette = ['#55c9b5','#f0bf5c','#f28c80','#94b9ff','#cca1ef'];
  const scope = view => ({
    overview: t('Ngày và nghiệp vụ lọc số tác vụ theo ngày. So sánh khu vực theo nghiệp vụ. KPI tính toàn kỳ, cả hai nghiệp vụ.',
      'Dates and type filter daily volumes. Regions follow task type. KPIs cover all dates and types.'),
    regions: city ? t('Toàn kỳ · Vùng được phân biệt theo nghiệp vụ. Tỷ trọng tính trên tổng tác vụ của thành phố sau khi lọc.',
      'All dates · Regions are specific to task type. Shares use the filtered city total.') : t('Toàn kỳ · So sánh thành phố dùng cả hai nghiệp vụ. Bộ lọc áp dụng cho bảng, vùng và AOI.',
      'All dates · City comparisons show both types. Filters apply to table, regions and AOI.'),
    trends: t('Ngày nhận tác vụ · Năm tham chiếu 2021. Biểu đồ theo giờ và phân bố thời gian xử lý dùng toàn kỳ.',
      'Acceptance date · Reference year 2021. Hourly volume and handling time distribution use all dates.'),
    quality: t('Chỉ lấy hàng · Ngày nhận tác vụ · Sớm và đúng khung đều được tính là trước hoặc đúng hạn.',
      'Pickup only · Acceptance date · Early and in-window pickups both meet the deadline.'),
    operations: t('Toàn kỳ · Bộ lọc nghiệp vụ áp dụng cho bảng nhân viên và hai biểu đồ Top 10.',
      'All dates · The task type filter applies to the courier table and both Top 10 charts.')
  })[view];

  function tools(section, rows) {
    const bar = el('div', null, 'vx-tools');
    function button(label, action) {
      const b = el('button', label);
      b.type = 'button';
      b.onclick = action;
      bar.append(b);
    }
    function save(url, ext) {
      const a = el('a');
      a.download = (section.querySelector('h2')?.textContent || 'VASHA')+'.'+ext;
      a.href = url;
      a.click();
    }
    if (rows.length) button('CSV', () => {
      const keys = Object.keys(rows[0]);
      const quote = v => '"' + String(v ?? '').replaceAll('"','""') + '"';
      const csv = [keys, ...rows.map(r => keys.map(k => r[k]))].map(row => row.map(quote).join(',')).join('\r\n');
      const url = URL.createObjectURL(new Blob(['\ufeff'+csv], {type:'text/csv;charset=utf-8'}));
      save(url,'csv');
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
    const canvas = section.querySelector('canvas');
    if (canvas) button('PNG', () => {
      const out = el('canvas');
      out.width = canvas.width;
      out.height = canvas.height+64;
      const c = out.getContext('2d');
      const dark = document.documentElement.dataset.theme === 'dark';
      c.fillStyle = dark ? '#203633' : '#fff';
      c.fillRect(0,0,out.width,out.height);
      c.fillStyle = dark ? '#fff' : '#193b3a';
      c.font = 'bold 17px sans-serif';
      c.fillText(section.querySelector('h2')?.textContent || 'VASHA',12,24,out.width-24);
      c.font = '14px sans-serif';
      c.fillText(section.querySelector('.vx-key,.analysis-legend')?.innerText.replace(/\s*\n\s*/g,' • ') || '',12,49,out.width-24);
      c.drawImage(canvas,0,64);
      save(out.toDataURL(),'png');
    });
    if (document.fullscreenEnabled) {
      button('⛶', () => document.fullscreenElement ? document.exitFullscreen() : section.requestFullscreen());
      bar.lastChild.title=t('Toàn màn hình','Full screen');
      bar.lastChild.setAttribute('aria-label',bar.lastChild.title);
    }
    section.append(bar);
  }

  // Series use [category, ...values]. Scatter plots use [label, x, y, size].
  function chart(title, rows, labels, kind='bar', note='', unit='') {
    if (!rows.length || !rows.some(r => r.slice(1).some(Number.isFinite))) return panel(title,noData(),note);
    const box = el('div', null, 'vx-chart');
    const key = el('div', null, 'vx-key');
    const weekday = kind==='weekday';
    const regional = kind==='regional';
    const regionMix = kind==='regionMix';
    const diverging = kind === 'diverging';
    const mixTotal = regionMix ? rows[0].slice(1).reduce((sum,v)=>sum+v,0) : 0;
    const legend = regionMix ? labels.map((label,i)=>label+' · '+pct(100*rows[0][i+1]/mixTotal)) : regional ? names.filter((_,i)=>rows.some(r=>r[2]===types[i])) : diverging ? [t('Tăng','Increase'),t('Giảm','Decrease')] : labels;
    legend.forEach(name => {
      const item = el('span',name);
      key.append(item);
    });
    const canvas = el('canvas');
    if (regional) {
      box.classList.add('vx-regional');
      canvas.style.height = Math.max(15.625,rows.length*1.9)+'rem';
    }
    canvas.tabIndex = 0;
    canvas.setAttribute('aria-label',title);
    const out = el('output');
    if(kind!=='scatter' && !weekday)box.append(key);
    box.append(canvas,out);
    const section = panel(title,box,note);
    const c = canvas.getContext('2d');
    let marks = [];
    let layoutScale = 1;
    const info = (i, detail=false) => {
      if (regionMix) {
        out.textContent = legend[i]+' · '+fmt(rows[0][i+1])+' '+t('tác vụ','tasks');
        return;
      }
      const row = rows[i];
      if (diverging) {
        const [id, delta, {previous,before,current}] = row;
        const change = delta === 0 ? t('Không đổi','No change') :
          (delta>0 ? t('Tăng ','Up ') : t('Giảm ','Down '))+fmt(Math.abs(delta))+t(' tác vụ',' tasks');
        const periodLabel = id => {
          if (id.length === 7) return id.split('-').reverse().join('/');
          const end = new Date(Date.parse(id)+6*86400000).toISOString().slice(0,10);
          const shortDate = date => date.slice(5).split('-').reverse().join('/');
          return shortDate(id)+'–'+shortDate(end);
        };
        out.textContent = periodLabel(previous)+' ('+fmt(before)+') → '+periodLabel(id)+' ('+fmt(current)+') · '+change;
        if (detail && before>0) out.textContent += ' ('+(delta>0?'+':'')+pct(delta/before*100)+')';
        return;
      }
      out.textContent = [row[0], ...labels.map((name,j) => name+' '+fmt(row[j+1])+(row[j+1]==null?'':unit))].join('  ·  ');
    };
    let index = kind==='line' ? rows.findIndex(row=>Number.isFinite(row[1])) : 0;
    info(index);
    let lastPalette;
    function draw() {
      const palette = document.documentElement.dataset.theme === 'dark' ? darkPalette : lightPalette;
      const colors = regional ? legend.map(name=>palette[names.indexOf(name)])
        : regionMix && labels.length>5 ? [...palette,'#479faa','#c777a2','#8c9942','#aa7159','#4275a0','#828995','#ce893f']
        : diverging ? [palette[0],palette[2]] : palette;
      if (palette !== lastPalette) {
        Array.from(key.children).forEach((item, j) => item.style.setProperty('--swatch', colors[j % colors.length]));
        lastPalette = palette;
      }
      layoutScale = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;
      const w = canvas.clientWidth / layoutScale, h = canvas.clientHeight / layoutScale;
      if (!w || !h) return;
      const dpr = (devicePixelRatio || 1) * layoutScale;
      const width = Math.round(w * dpr), height = Math.round(h * dpr);
      if (canvas.width !== width) canvas.width = width;
      if (canvas.height !== height) canvas.height = height;
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.clearRect(0, 0, w, h);
      c.lineWidth = 1;
      c.font = '11px system-ui';
      const ink = getComputedStyle(box).color;
      const n = rows.length;
      marks = [];
      function text(value,x,y,align='center') {
        c.textAlign = align;
        c.fillStyle = ink;
        c.fillText(value,Math.max(align==='center'?c.measureText(value).width/2:0,Math.min(x,w-(align==='center'?c.measureText(value).width/2:0))),y);
      }
      if (regional) {
        const left = Math.max(...rows.map(r=>c.measureText(r[0]).width))+12;
        const max = Math.max(1,...rows.map(r=>r[1]??0));
        const step = h/n;
        rows.forEach(([label,value,type],i)=>{
          const y=(i+.5)*step;
          const width=w-left-75;
          text(label,left-10,y+4,'right');
          c.fillStyle='rgba(132,159,151,.13)';
          c.fillRect(left,y-6,width,12);
          if(Number.isFinite(value)){
            c.fillStyle=palette[types.indexOf(type)];
            c.fillRect(left,y-6,width*value/max,12);
          }
          text(value==null?'—':fmt(value)+unit,w-2,y+4,'right');
          marks.push([0,y,i]);
        });
        return;
      }
      if (kind === 'donut' || regionMix) {
        const total = rows[0].slice(1).reduce((a,b)=>a+b,0);
        let start = -Math.PI/2;
        rows[0].slice(1).forEach((v,j) => {
          const end = start + v/total*2*Math.PI;
          c.beginPath();
          c.arc(w/2,h/2,Math.min(w,h)*.36,start,end);
          c.strokeStyle = colors[j];
          c.lineWidth = 26;
          c.stroke();
          if (regionMix) marks.push(end);
          start = end;
        });
        c.font='bold 19px system-ui';
        text(fmt(total),w/2,h/2+6);
        return;
      }
      const scatter = kind==='scatter';
      const vals = scatter ? rows.map(r=>r[2]) : rows.flatMap(r=>r.slice(1)).filter(Number.isFinite);
      let lo=Math.min(0,...vals), hi=kind==='stack' ? 100 : Math.max(1,...vals);
      let intervals=4;
      if (weekday) {
        const scale=10**Math.floor(Math.log10(hi/intervals));
        hi=Math.ceil(hi/intervals/scale)*scale*intervals;
      }
      if (diverging) {
        // Align ticks to zero without reserving half the chart for a small decline.
        const rough=(hi-lo)/4;
        const scale=10**Math.max(0,Math.floor(Math.log10(rough)));
        const tick=[1,2,3,4,5,6,8,10].find(v=>v*scale>=rough)*scale;
        lo=Math.floor(lo/tick)*tick;
        hi=Math.ceil(hi/tick)*tick;
        intervals=(hi-lo)/tick;
      }
      const xMax = scatter ? Math.max(1,...rows.map(r=>r[1])) : 1;
      const sizeMax = scatter ? Math.max(1,...rows.map(r=>r[3])) : 1;
      const step=(w-80)/n;
      const y=v=>h-32-(v-lo)/(hi-lo)*(h-52);
      for (let j=0;j<=intervals;j++) {
        const v=lo+(hi-lo)*j/intervals;
        c.fillStyle='rgba(132,159,151,.23)';
        c.fillRect(57,y(v),w-72,1);
        text((diverging && v>0?"+":"")+fmt(+v.toFixed(1))+unit,52,y(v)+4,'right');
        if(scatter) text(fmt(+((xMax*j)/4).toFixed(1)),60+(w-85)*j/4,h-9);
      }
      if (scatter) {
        for (const [i,[,a,b,s]] of rows.entries()) {
          const x=60+a/xMax*(w-85);
          c.fillStyle='rgba(24,155,136,.55)';
          c.beginPath(); c.arc(x,y(b),3+10*Math.sqrt(s/sizeMax),0,2*Math.PI); c.fill();
          marks.push([x,y(b),i]);
        }
        return;
      }
      if (diverging) {
        c.fillStyle=ink;
        c.globalAlpha=.55;
        c.fillRect(57,y(0),w-72,1);
        c.globalAlpha=1;
      }
      const x=i=>60+step*(i+.5);
      const stride=weekday?1:Math.max(1,Math.ceil((kind==='hourlyBars'?32:66)/step));
      rows.forEach((r,i)=>{
        if(i%stride===0) {
          const label = diverging ? (r[0].length===7 ? r[0] : r[0].slice(5)).split('-').reverse().join('/') : String(r[0]).slice(0,10);
          text(weekday && step<44 ? label.replace('Thứ ','T') : label,x(i),h-9);
        }
        marks.push([x(i),0,i]);
      });
      if (diverging) {
        const width=Math.min(step*.68,64);
        rows.forEach(([,delta],i)=>{
          c.fillStyle=delta===0 ? ink : colors[delta>0 ? 0 : 1];
          c.fillRect(x(i)-width/2,y(0),width,y(delta)-y(0) || 1);
          if(step>=72) text((delta>0?'+':'')+fmt(delta),x(i),y(delta)+(delta<0?14:-6));
        });
        return;
      }
      if (weekday) {
        const width=Math.min(step*.68,108);
        rows.forEach(([,value],i)=>{
          if(value==null){text('—',x(i),y(0)-6);return;}
          c.fillStyle=colors[0];
          c.beginPath();
          c.roundRect(x(i)-width/2,y(value),width,y(0)-y(value),[6,6,0,0]);
          c.fill();
          if(step>c.measureText(fmt(value)).width+8) text(fmt(value),x(i),y(value)-6);
        });
        return;
      }
      const cumulative=rows.map(()=>0);
      labels.forEach((_,j)=>{
        c.fillStyle=c.strokeStyle=colors[j%colors.length];
        c.lineWidth=2.5;
        c.beginPath();
        let gap=true;
        rows.forEach((row,i)=>{
          const value=row[j+1];
          if(!Number.isFinite(value)){gap=true;return;}
          if (kind==='line') {
            if(gap)c.moveTo(x(i),y(value)); else c.lineTo(x(i),y(value));
            gap=false;
            if(n<=36)c.fillRect(x(i)-2,y(value)-2,4,4);
          } else {
            const stacked=kind==='stack', base=cumulative[i];
            const width=Math.min(step*.74,96)/(stacked?1:labels.length);
            const dx=stacked?0:(j-(labels.length-1)/2)*width;
            c.fillRect(x(i)+dx-width/2,y(base+value),Math.max(1,width-1),y(base)-y(base+value));
            if(stacked)cumulative[i]+=value;
          }
        });
        c.stroke();
      });
    }
    canvas.onpointermove = e => {
      if (!marks.length) return;
      if (regionMix) {
        const angle=Math.atan2(e.offsetY-canvas.clientHeight/2,e.offsetX-canvas.clientWidth/2);
        index=marks.findIndex(end=>end>(angle < -Math.PI/2 ? angle+2*Math.PI : angle));
        if (index<0) index=0;
        info(index);
        return;
      }
      const dist = ([x,y]) => (x-e.offsetX/layoutScale)**2+(y-e.offsetY/layoutScale)**2;
      index=marks.reduce((a,b)=>dist(a)<dist(b)?a:b)[2];
      info(index,true);
    };
    if (diverging) canvas.onpointerleave = canvas.onblur = () => info(index);
    canvas.onkeydown = e => {
      if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
      e.preventDefault();
      index=Math.max(0,Math.min((regionMix ? labels.length : rows.length)-1,index+(e.key==='ArrowRight'?1:-1)));
      info(index,true);
    };
    const resize = new ResizeObserver(draw);
    resize.observe(canvas);
    const theme = new MutationObserver(draw);
    theme.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
    signal.addEventListener('abort',()=>{resize.disconnect();theme.disconnect();},{once:true});
    if (regionMix) {
      tools(section,labels.map((region,i)=>({region,tasks:rows[0][i+1],share_pct:100*rows[0][i+1]/mixTotal})));
      return section;
    }
    tools(section,diverging ? rows.map(([period,delta,meta])=>({period,...meta,delta})) : rows.map(([label,...v])=>Object.fromEntries([['label',label],...labels.map((name,i)=>[name,v[i]])])));
    return section;
  }
  function group(root, ...sections) {
    const row=el('div',null,'vx-pair');
    row.append(...sections);
    root.append(row);
  }
  // Secondary requests can fail independently of the existing dashboard.
  function load(root, fetchData) {
    const slot=el('div',null,'analysis-content');
    root.append(slot);
    async function run(){
      slot.replaceChildren(el('p','Đang tải dữ liệu…','analysis-note'));
      try {
        const result=await fetchData();
        if(!signal.aborted)slot.replaceChildren(...result);
      } catch(err){
        if(signal.aborted)return;
        const retry=el('button','Thử lại','analysis-button');
        retry.onclick=run;
        slot.replaceChildren(el('p',err.message),retry);
      }
    }
    return run();
  }
  const slaValues=o=>slaNames.map((name,i)=>[name,pct([o.early_pct,o.in_window_pct,o.late_pct][i])]);
  function overview(root, modes, {overall:o}){
    return load(root,async()=>{
      const peak=modes.by_hour.reduce((a,b)=> !a || a.delivery_tasks+a.pickup_tasks<b.delivery_tasks+b.pickup_tasks?b:a,null);
      const meanDuration=type=>{
        const value=modes.overall.find(row=>row.task_type===type)?.avg_duration_min;
        return value==null?'—':fmt(value)+' '+minutes;
      };
      const summary=metrics([
        [t('Giờ nhận tác vụ cao điểm','Peak task acceptance hour'),peak?peak.hour_of_day+':00':'—'],
        [t('Thời gian xử lý giao hàng trung bình','Average delivery processing time'),meanDuration('delivery')],
        [t('Thời gian xử lý lấy hàng trung bình','Average pickup processing time'),meanDuration('pickup')],
        [t('Tỷ lệ lấy hàng sớm','Early pickup rate'),pct(o.early_pct)],
        [t('Tỷ lệ lấy hàng đúng khung giờ','Pickup rate within the scheduled window'),pct(o.in_window_pct)],
        [t('Tỷ lệ lấy hàng trễ','Late pickup rate'),pct(o.late_pct)]
      ]);
      summary.classList.add('overview-operations');
      return [panel(t('Hiệu suất vận hành','Operational performance'),summary,
        allTime+' · '+t('Thời gian xử lý tính từ lúc nhận việc đến khi giao hoặc lấy hàng xong. Ba tỷ lệ so sánh thời điểm lấy hàng với khung giờ hẹn.','Processing time runs from task acceptance to delivery or pickup. The three rates compare pickup times with the scheduled window.'))];
    });
  }
  function demand(root,points,d){
    const day=86400000;
    const rows=points.map(r=>[r.id,r.delivery+r.pickup]);
    const dates=new Map(rows);
    const iso=ms=>new Date(ms).toISOString().slice(0,10);
    const moving=rows.map(([id])=>{
      const values=Array.from({length:7},(_,i)=>dates.get(iso(Date.parse(id)-day*i)));
      return [id,values.every(Number.isFinite)?values.reduce((a,b)=>a+b)/7:null];
    });
    function comparePeriods(weekly) {
      const periods=new Map();
      for(const [id,v] of rows) {
        const d=new Date(id);
        const key=weekly?iso(+d-day*((d.getUTCDay()+6)%7)):id.slice(0,7);
        if(!periods.has(key))periods.set(key,{sum:0,count:0});
        const p=periods.get(key);p.sum+=v;p.count++;
      }
      const output=[];
      for(const [id,p] of periods){
        const d=new Date(weekly ? id : id+'-01');
        const previous=weekly?iso(+d-7*day):iso(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()-1,1)).slice(0,7);
        const prev=periods.get(previous);
        const days=weekly?7:new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate();
        const prevDays=weekly?7:new Date(+d-day).getUTCDate();
        if(p.count===days && prev?.count===prevDays) output.push([id,p.sum-prev.sum,{previous,before:prev.sum,current:p.sum}]);
      }
      return output;
    }
    const weekdays=t(['Thứ 2','Thứ 3','Thứ 4','Thứ 5','Thứ 6','Thứ 7','CN'],['Mon','Tue','Wed','Thu','Fri','Sat','Sun']);
    const buckets=weekdays.map(()=>({sum:0,count:0}));
    for (const [date,total] of rows) {
      const bucket=buckets[(new Date(date).getUTCDay()+6)%7];
      if (!bucket || !Number.isFinite(total)) continue;
      bucket.sum+=total;
      bucket.count++;
    }
    const averages=buckets.map(({sum,count},i)=>[weekdays[i],count?Number((sum/count).toFixed(2)):null]);
    root.append(chart(t('Khối lượng giao nhận trung bình theo thứ trong tuần','Average delivery and pickup volume by weekday'),
      averages,[t('Tác vụ/ngày','Tasks/day')],'weekday',t('Đơn vị: tác vụ/ngày · Chỉ tính các ngày có dữ liệu trong phạm vi đã lọc.','Tasks per day · Only dates with data in the selected range are included.')),
      chart(t('Xu hướng giao nhận theo ngày','Daily delivery and pickup trend'),moving,[t('Tác vụ/ngày','Tasks/day')],'line',t('Trung bình trượt 7 ngày · Mỗi điểm tính từ ngày đang xem và 6 ngày trước đó, chỉ hiển thị khi đủ dữ liệu.','7-day moving average · Each point requires the selected day and all six preceding days.')));
    const change = [t('Chênh lệch tác vụ','Task change')];
    group(root,
      chart(t('Biến động số tác vụ theo tuần','Weekly change in task volume'),comparePeriods(true),change,'diverging',
        t('Chênh lệch so với tuần liền trước. Mỗi tuần bắt đầu vào thứ Hai và phải đủ 7 ngày.','Change from the previous week. Both weeks must cover Monday through Sunday.')),
      chart(t('Biến động số tác vụ theo tháng','Monthly change in task volume'),comparePeriods(false),change,'diverging',
        t('Chênh lệch so với tháng liền trước. Chỉ so sánh hai tháng đủ ngày.','Change from the previous month. Both months must be complete.')));
    return load(root,async()=>{
      const byHour=new Map(d.by_hour.map(r=>[r.hour_of_day,r]));
      const hourly=Array.from({length:24},(_,hour)=>{
        const row=byHour.get(hour);
        return [String(hour).padStart(2,'0')+'h',row?.delivery_tasks??null,row?.pickup_tasks??null];
      });
      return [chart(t('Phân bố tác vụ giao nhận theo giờ','Hourly distribution of delivery and pickup tasks'),
        hourly,names,'hourlyBars',allTime+' · '+t('Số tác vụ giao hàng và lấy hàng theo giờ nhận việc','Delivery and pickup counts by task acceptance hour'))];
    });
  }
  function compare(data, key){
    return [...new Set(data.map(r=>r.city))].map(name=>[name,...types.map(type=>data.find(r=>r.city===name && r.task_type===type)?.[key]??null)]);
  }
  function regions(root,data,modes){
    const volumes=compare(modes.by_city,'task_count');
    if(city) {
      const total=data.by_city.find(r=>r.city===city)?.task_count || 0;
      const regions=data.top_regions;
      const label=r=>t('Vùng ','Region ')+(r.region_id??'—')+' · '+names[types.indexOf(r.task_type)];
      const series=key=>regions.map(r=>[label(r),r[key],r.task_type]);
      const share=r=>100*r.task_count/total;
      const countTitle=t('Số tác vụ theo khu vực','Task volume by region')+' · '+city;
      const shareTitle=t('Tỷ trọng tác vụ theo khu vực','Regional task shares')+' · '+city;
      const durationTitle=t('Thời lượng xử lý trung bình theo khu vực','Mean handling time by region')+' · '+city;
      const note=fmt(total)+t(' tác vụ trong phạm vi đã lọc',' tasks in the selection');
      if (!total || !regions.length) {
        root.append(panel(shareTitle,noData()));
      } else if (regions.length===1 && regions[0].task_count===total) {
        const r=regions[0];
        root.append(panel(shareTitle,metrics([[label(r),fmt(total)],[t('Xử lý TB','Mean duration'),fmt(r.avg_duration_min)+' '+minutes]]),
          t('Mẫu sau khi lọc chỉ có một vùng. Chưa có vùng khác để so sánh.','Only one region in this sample. No other region to compare.')));
      } else {
        const missing=total-regions.reduce((sum,r)=>sum+r.task_count,0);
        const shares=regions.map(r=>[label(r),share(r),r.task_type]);
        const mix = regions.length<=12 && missing===0
          ? chart(shareTitle,[[tasks,...regions.map(r=>r.task_count)]],regions.map(label),'regionMix',note)
          : chart(shareTitle,shares,[t('Tỷ trọng','Share')],'regional',note+(missing>0?t(' · Các vùng còn lại ',' · Remaining regions ')+pct(100*missing/total):''),'%');
        group(root,chart(countTitle,series('task_count'),[tasks],'regional',note),mix);
        root.append(chart(durationTitle,series('avg_duration_min'),[minutes],'regional',
          t('Đơn vị phút · Sắp xếp theo số tác vụ giảm dần','Minutes · Ordered by descending task count')));
      }
    } else if(volumes.length){
      group(root,chart(t('Khối lượng giao nhận theo thành phố','Delivery and pickup volume by city'),volumes,names),
        chart(t('Tỷ trọng tác vụ theo thành phố','Share of tasks by city'),[[tasks,...volumes.map(([,a,b])=>(a||0)+(b||0))]],volumes.map(r=>r[0]),'donut',
          volumes.map(([name,a,b])=>name+' '+pct(100*((a||0)+(b||0))/modes.overall.reduce((s,r)=>s+r.task_count,0))).join(' · ')));
      root.append(chart(t('Thời lượng giao nhận theo thành phố','Delivery and pickup duration by city'),compare(modes.by_city,'avg_duration_min'),names,'bar',minutes));
    }
    const aoi=data.by_aoi_type.map(r=>['AOI '+(r.aoi_type??'—'),r.task_count,r.avg_duration_min]);
    group(root,chart(t('Tác vụ theo loại AOI','Tasks by AOI type'),aoi.map(([a,n])=>[a,n]),[tasks]),
      chart(t('Thời lượng theo loại AOI','Duration by AOI type'),aoi.map(([a,,v])=>[a,v]),[minutes]));
  }
  function operations(root,{total,rate}){
    return load(root,async()=>{
      const top=(d,k)=>d.couriers.map(r=>['#'+r.courier_id+' · '+r.city+' · '+names[types.indexOf(r.task_type)],r[k]]);
      const pair=el('div',null,'vx-pair');
      pair.append(chart(t('Top 10 · Tổng tác vụ','Top 10 · Tasks'),top(total,'total_tasks'),[tasks]),
        chart(t('Top 10 · Năng suất','Top 10 · Productivity'),top(rate,'tasks_per_active_day'),[t('Tác vụ/ngày','Tasks/day')]));
      return [pair];
    });
  }
  async function quality(root,{overall:o,by_city:areas,by_hour:hours}){
    if(signal.aborted)return;
    if(!o?.total_pickups){root.append(noData());return;}
    const rates=r=>[r.early_pct,r.in_window_pct,r.late_pct];
    root.append(metrics([...slaValues(o),[t('Trễ TB khi quá hạn','Mean delay when late'),o.avg_lateness_when_late_min==null?'—':fmt(o.avg_lateness_when_late_min)+' '+minutes]]));
    const counts=[o.early_count,o.in_window_count,o.late_count];
    const unknown=o.total_pickups-counts.reduce((s,n)=>s+n,0);
    group(root,chart(t('Cơ cấu lấy hàng','Pickup mix'),[[tasks,...counts,...(unknown>0?[unknown]:[])]],unknown>0?[...slaNames,t('Chưa rõ','Unknown')]:slaNames,'donut',
      t('Trước hoặc đúng hạn','By deadline')+' · '+pct(o.before_deadline_sla_pct)),
      chart(t('SLA theo thành phố','SLA by city'),areas.map(r=>[r.city,...rates(r)]),slaNames,'stack','','%'));
    group(root,...['late_pct','in_window_pct'].map((k,i)=>chart(i?t('Đúng khung theo giờ','In window by hour'):t('Lấy trễ theo giờ','Late pickups by hour'),
      hours.map(r=>[r.hour_of_day+'h',r[k]]),[slaNames[2-i]],'line','','%')));
    const rank=[...areas].sort((a,b)=>b.before_deadline_sla_pct-a.before_deadline_sla_pct);
    const list=panel(t('Xếp hạng theo tỷ lệ trước hoặc đúng hạn','Rank by deadline compliance'),
      table(['#','Thành phố','Lấy hàng',...slaNames,t('Đạt hạn','By deadline')],rank.map((r,i)=>[i+1,r.city,fmt(r.total_pickups),...rates(r).map(pct),pct(r.before_deadline_sla_pct)])));
    tools(list,rank);
    root.append(list);
  }
  return {scope,load,overview,demand,regions,operations,quality,tools};
}

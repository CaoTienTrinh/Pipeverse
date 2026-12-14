// Additional panels share the workspace's filters, request lifetime and formatting.
function VashaInsights({element: el, panel, metrics, table, read, signal, city, format: fmt, taskType}) {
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
    overview: t('Ngày và nghiệp vụ lọc xu hướng. So sánh khu vực theo nghiệp vụ. KPI tính toàn kỳ, cả hai nghiệp vụ.',
      'Dates and type filter the trend. Regions follow task type. KPIs cover all dates and types.'),
    regions: t('Toàn kỳ · So sánh thành phố dùng cả hai nghiệp vụ. Bộ lọc áp dụng cho bảng, vùng và AOI.',
      'All dates · City comparisons show both types. Filters apply to table, regions and AOI.'),
    trends: t('Ngày nhận tác vụ · Năm tham chiếu 2021. So sánh giao và lấy theo giờ dùng toàn kỳ.',
      'Acceptance date · Reference year 2021. Hourly delivery vs pickup uses all dates.'),
    quality: t('Chỉ lấy hàng · Ngày nhận tác vụ · Sớm và đúng khung đều được tính là trước hoặc đúng hạn.',
      'Pickup only · Acceptance date · Early and in-window pickups both meet the deadline.'),
    operations: t('Khoảng ngày chỉ lọc biểu đồ giờ và thứ. Các bảng, biểu đồ khác dùng toàn kỳ.',
      'Dates only affect hourly and weekday volume. Other charts and tables use all dates.')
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
    labels.forEach((name,j) => {
      const item = el('span',name);
      key.append(item);
    });
    const canvas = el('canvas');
    canvas.tabIndex = 0;
    canvas.setAttribute('aria-label',title);
    const out = el('output');
    if(kind!=='scatter')box.append(key);
    box.append(canvas,out);
    const section = panel(title,box,note);
    const c = canvas.getContext('2d');
    let marks = [];
    let layoutScale = 1;
    const info = i => {
      const row = rows[i];
      out.textContent = [row[0], ...labels.map((name,j) => name+' '+fmt(row[j+1])+(row[j+1]==null?'':unit))].join('  ·  ');
    };
    let index = 0;
    info(index);
    let lastPalette;
    function draw() {
      const palette = document.documentElement.dataset.theme === 'dark' ? darkPalette : lightPalette;
      if (palette !== lastPalette) {
        Array.from(key.children).forEach((item, j) => item.style.setProperty('--swatch', palette[j % palette.length]));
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
      if (kind === 'donut') {
        const total = rows[0].slice(1).reduce((a,b)=>a+b,0);
        let start = -Math.PI/2;
        rows[0].slice(1).forEach((v,j) => {
          const end = start + v/total*2*Math.PI;
          c.beginPath();
          c.arc(w/2,h/2,Math.min(w,h)*.36,start,end);
          c.strokeStyle = palette[j];
          c.lineWidth = 26;
          c.stroke();
          start = end;
        });
        c.font='bold 19px system-ui';
        text(fmt(total),w/2,h/2+6);
        return;
      }
      if (kind === 'calendar') {
        const day = d => Date.parse(d+'T00:00:00Z')/86400000;
        const start = day(rows[0][0]);
        const offset = (start+3)%7;
        const weeks = Math.floor((day(rows[n-1][0])-start+offset)/7)+1;
        const size = Math.min((w-28)/weeks,(h-25)/7);
        const max = Math.max(1,...rows.map(r=>r[1]));
        for(let i=0;i<7;i+=2) text(t(['T2','','T4','','T6','','CN'][i],['Mo','','We','','Fr','','Su'][i]),0,24+(i+.6)*size,'left');
        let last = -100;
        rows.forEach(([id,v],i) => {
          const pos=day(id)-start+offset, x=27+Math.floor(pos/7)*size, y=20+pos%7*size;
          if ((i===0 || id.endsWith('-01')) && x-last>30) { text(id.slice(5,7),x,12,'left'); last=x; }
          c.fillStyle='rgba(28,159,133,'+(.12+.88*v/max)+')';
          c.fillRect(x,y,Math.max(1,size-2),Math.max(1,size-2));
          marks.push([x+size/2,y+size/2,i]);
        });
        return;
      }
      const scatter = kind==='scatter';
      const vals = scatter ? rows.map(r=>r[2]) : rows.flatMap(r=>r.slice(1)).filter(Number.isFinite);
      const lo=Math.min(0,...vals), hi=kind==='stack'?100:Math.max(1,...vals);
      const xMax = scatter ? Math.max(1,...rows.map(r=>r[1])) : 1;
      const sizeMax = scatter ? Math.max(1,...rows.map(r=>r[3])) : 1;
      const step=(w-80)/n;
      const y=v=>h-32-(v-lo)/(hi-lo)*(h-52);
      for (let j=0;j<=4;j++) {
        const v=lo+(hi-lo)*j/4;
        c.fillStyle='rgba(132,159,151,.23)';
        c.fillRect(57,y(v),w-72,1);
        text(fmt(+v.toFixed(1))+unit,52,y(v)+4,'right');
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
      const x=i=>60+step*(i+.5);
      const stride=Math.max(1,Math.ceil(66/step));
      rows.forEach((r,i)=>{
        if(i%stride===0) text(String(r[0]).slice(0,10),x(i),h-9);
        marks.push([x(i),0,i]);
      });
      const cumulative=rows.map(()=>0);
      labels.forEach((_,j)=>{
        c.fillStyle=c.strokeStyle=palette[j%palette.length];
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
      const dist = ([x,y]) => (x-e.offsetX/layoutScale)**2+(y-e.offsetY/layoutScale)**2;
      index=marks.reduce((a,b)=>dist(a)<dist(b)?a:b)[2];
      info(index);
    };
    canvas.onkeydown = e => {
      if(!['ArrowLeft','ArrowRight'].includes(e.key))return;
      e.preventDefault();
      index=Math.max(0,Math.min(rows.length-1,index+(e.key==='ArrowRight'?1:-1)));
      info(index);
    };
    const resize = new ResizeObserver(draw);
    resize.observe(canvas);
    const theme = new MutationObserver(draw);
    theme.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
    signal.addEventListener('abort',()=>{resize.disconnect();theme.disconnect();},{once:true});
    tools(section,rows.map(([label,...v])=>Object.fromEntries([['label',label],...labels.map((name,i)=>[name,v[i]])])));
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
    run();
  }
  const slaValues=o=>slaNames.map((name,i)=>[name,pct([o.early_pct,o.in_window_pct,o.late_pct][i])]);
  function overview(root, modes){
    load(root,async()=>{
      const {overall:o}=await read('pickup-sla',{city},signal);
      const peak=modes.by_hour.reduce((a,b)=> !a || a.delivery_tasks+a.pickup_tasks<b.delivery_tasks+b.pickup_tasks?b:a,null);
      const valid=modes.overall.filter(r=>r.avg_duration_min!=null);
      const sum=valid.reduce((s,r)=>s+r.task_count,0);
      const avg=sum?fmt(valid.reduce((s,r)=>s+r.avg_duration_min*r.task_count,0)/sum)+' '+minutes:'—';
      return [panel(t('Vận hành và SLA lấy hàng','Operations & pickup SLA'),metrics([
        [t('Giờ nhận cao điểm','Peak acceptance'),peak?peak.hour_of_day+':00':'—'],
        [t('Xử lý TB ước tính','Est. mean duration'),avg],
        ...slaValues(o).slice(1)
      ]),allTime+' · '+t('Thời lượng theo trọng số tác vụ','Duration weighted by task count'))];
    });
  }
  function demand(root,points){
    const day=86400000;
    const rows=points.map(r=>[r.id,r.delivery+r.pickup]);
    const dates=new Map(rows);
    const iso=ms=>new Date(ms).toISOString().slice(0,10);
    const moving=rows.map(([id])=>{
      const values=Array.from({length:7},(_,i)=>dates.get(iso(Date.parse(id)-day*i)));
      return [id,values.every(Number.isFinite)?values.reduce((a,b)=>a+b)/7:null];
    });
    function growth(weekly) {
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
        if(p.count===days && prev?.count===prevDays && prev.sum)output.push([id,(p.sum/prev.sum-1)*100]);
      }
      return output;
    }
    root.append(chart(t('Lịch mật độ tác vụ','Task calendar'),rows,[tasks],'calendar',t('Đậm hơn khi có nhiều tác vụ · Ô trống là ngày thiếu dữ liệu · Năm tham chiếu 2021','Darker cells mean more tasks · Blank cells have no data · Reference year 2021')),
      chart(t('Trung bình trượt 7 ngày','7-day moving average'),moving,[tasks],'line',t('Chỉ tính khi đủ 7 ngày liên tiếp','Requires 7 consecutive days')));
    const note=t('So với kỳ trước, chỉ tính hai kỳ đủ ngày','Compared with the previous complete period, excluding partial periods');
    group(root,chart(t('Tăng trưởng tuần','Weekly growth'),growth(true),[tasks],'bar',note,'%'),
      chart(t('Tăng trưởng tháng','Monthly growth'),growth(false),[tasks],'bar',note,'%'));
    load(root,async()=>{
      const d=await read('compare-modes',{city},signal);
      return [chart(t('Giao và lấy theo giờ','Hourly delivery and pickup'),d.by_hour.map(r=>[r.hour_of_day+'h',r.delivery_tasks,r.pickup_tasks]),names,'line',allTime)];
    });
  }
  function compare(data, key){
    return [...new Set(data.map(r=>r.city))].map(name=>[name,...types.map(type=>data.find(r=>r.city===name && r.task_type===type)?.[key]??null)]);
  }
  function regions(root,data,modes){
    const volumes=compare(modes.by_city,'task_count');
    if(volumes.length){
      group(root,chart(t('Giao và lấy theo thành phố','Volume by city'),volumes,names),
        chart(t('Tỷ trọng thành phố','City mix'),[[tasks,...volumes.map(([,a,b])=>(a||0)+(b||0))]],volumes.map(r=>r[0]),'donut',
          volumes.map(([name,a,b])=>name+' '+pct(100*((a||0)+(b||0))/modes.overall.reduce((s,r)=>s+r.task_count,0))).join(' · ')));
      root.append(chart(t('Thời lượng theo thành phố','Duration by city'),compare(modes.by_city,'avg_duration_min'),names,'bar',minutes));
    }
    const aoi=data.by_aoi_type.map(r=>['AOI '+(r.aoi_type??'—'),r.task_count,r.avg_duration_min]);
    group(root,chart(t('Tác vụ theo loại AOI','Tasks by AOI type'),aoi.map(([a,n])=>[a,n]),[tasks]),
      chart(t('Thời lượng theo loại AOI','Duration by AOI type'),aoi.map(([a,,v])=>[a,v]),[minutes]));
    root.append(chart(t('Khối lượng và thời lượng AOI','AOI workload and duration'),
      aoi.filter(r=>r[2]!=null).map(([a,n,v])=>[a,n,v,n]),[tasks,minutes,t('Cỡ điểm','Size')],'scatter',t('X: tác vụ · Y: phút · Kích thước theo khối lượng','X: tasks · Y: minutes · Size by volume')));
  }
  function operations(root,staff,type,duration){
    root.append(chart(t('Năng suất và thời lượng','Productivity and duration'),
      staff.filter(r=>r.avg_duration_min!=null && r.tasks_per_active_day!=null).map(r=>[r.city+' #'+r.courier_id+' · '+names[types.indexOf(r.task_type)],r.tasks_per_active_day,r.avg_duration_min,r.total_tasks]),
      [t('Tác vụ/ngày','Tasks/day'),minutes,t('Tổng','Total')],'scatter',t('Các dòng đang chọn · X: tác vụ/ngày · Y: phút · Kích thước theo tổng tác vụ','Selected rows · X: tasks/day · Y: minutes · Size by total tasks')));
    load(root,async()=>{
      const [total,rate,other]=await Promise.all([
        read('couriers',{city,task_type:type,limit:10,sort_by:'total_tasks'},signal),
        read('couriers',{city,task_type:type,limit:10,sort_by:'tasks_per_active_day'},signal),
        read(duration.task_type==='pickup'?'delivery-duration':'pickup-duration',{city},signal)
      ]);
      const top=(d,k)=>d.couriers.map(r=>['#'+r.courier_id+' · '+r.city+' · '+names[types.indexOf(r.task_type)],r[k]]);
      const rows=[duration,other].flatMap(d=>d.by_city.map(r=>({...r,task_type:d.task_type})));
      const fields=['p25','p50','p75','p90','p95'];
      const pair=el('div',null,'vx-pair');
      pair.append(chart(t('Top 10 · Tổng tác vụ','Top 10 · Tasks'),top(total,'total_tasks'),[tasks]),
        chart(t('Top 10 · Năng suất','Top 10 · Productivity'),top(rate,'tasks_per_active_day'),[t('Tác vụ/ngày','Tasks/day')]));
      return [pair,chart(t('Phân vị thời lượng','Duration percentiles'),duration.by_city.map(r=>[r.city,...fields.map(k=>r[k+'_min'])]),fields.map(k=>k.toUpperCase()),'bar',
        names[types.indexOf(duration.task_type)]+' · '+t('Phút · Chỉ tính thời lượng dương đến 24 giờ','Minutes · Positive durations up to 24 h')),
        chart(t('Thời lượng giao và lấy','Delivery and pickup duration'),compare(rows,'mean_min'),names,'bar',minutes),
        chart(t('Thời lượng theo giờ nhận','Duration by acceptance hour'),duration.by_hour.map(r=>[r.hour_of_day+'h',r.avg_duration_min]),[minutes],'line',names[types.indexOf(duration.task_type)]),
        chart(t('Tác vụ trên 24 giờ','Tasks over 24 hours'),types.map((mode,i)=>[names[i],[duration,other].find(d=>d.task_type===mode).distribution_buckets.find(b=>b.duration_bucket==='8_over_24h')?.task_count??0]),[tasks])];
    });
  }
  async function quality(root,period){
    const {overall:o,by_city:areas,by_hour:hours}=await read('pickup-sla',period,signal);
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
  return {scope,overview,demand,regions,operations,quality,tools};
}

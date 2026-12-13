// Orthographic projection of the DE grid on a local east/north plane.
function VashaDensity({main, signal, cities, filters, element: el, control, read, metrics, format: fmt}) {
  const t=(vi,en)=>document.documentElement.lang==='en'?en:vi;
  const params=new URLSearchParams(location.search);
  let city=[params.get('city'),filters.get('city')].find(v=>cities.includes(v)) || 'Jilin';
  let type=[params.get('task_type'),filters.get('task_type')].find(v=>['all','delivery','pickup'].includes(v)) || 'all';
  let three=params.get('mode')!=='2d', duration=false;
  let cells=[], visible=[], step, focus, angle, tilt, zoom, scale, drag, frame, version=0;
  let initialZoom=false;
  let hits=[], centerX=0, centerY=0, base=1;
  const root=el('div',null,'analysis-view vx-map');
  main.replaceChildren(root);
  const head=el('header',null,'analysis-heading');
  head.append(el('h1',t('Bản đồ mật độ','Density map')),el('p',t('Điểm tác vụ LaDe · Dữ liệu mẫu toàn kỳ · Tối đa 100.000 dòng/file','LaDe task locations · All dates · Sample of up to 100,000 rows per file'),'analysis-note'));
  const controls=el('div',null,'analysis-panel vx-controls');
  const status=el('p',null,'analysis-status');
  status.setAttribute('role','status');
  const summary=el('div');
  const layout=el('div',null,'vx-layout');
  const panel=el('section',null,'analysis-panel vx-stage');
  const side=el('aside',null,'analysis-panel vx-side');
  const list=el('div',null,'vx-spots');
  side.append(el('h2',t('10 ô nhiều tác vụ nhất','Top 10 cells')),el('p',t('Chọn một ô để định vị','Select a cell to zoom in'),'analysis-note'),list);
  const plot=el('div',null,'vx-ground');
  const canvas=el('canvas');
  canvas.tabIndex=0;
  canvas.setAttribute('aria-label',t('Lưới mật độ · Dùng các phím mũi tên để di chuyển','Density grid · Use arrow keys to pan'));
  const c=canvas.getContext('2d');
  const tip=el('div',null,'vx-tip');
  tip.hidden=true;
  const legend=el('div',null,'vx-key');
  const toolbar=el('div',null,'vx-tools');
  const title=el('h2');
  const detail=el('output',null,'vx-detail');
  const tools=el('div');
  const modeButtons=el('div',null,'analysis-segment');
  const pitch=el('input');
  const slider=el('input');
  const minLabel=el('label',null,'analysis-field');
  const minText=el('span');
  slider.type=pitch.type='range';
  slider.min='1'; slider.value='1';
  pitch.min='15'; pitch.max='70'; pitch.value='48';
  minLabel.append(minText,slider);
  const pitchLabel=el('label',t('Độ nghiêng','Tilt'),'analysis-field');
  pitchLabel.append(pitch);
  const makeButton=(parent,text,label,fn)=>{
    const b=el('button',text);
    b.type='button';b.title=label;b.setAttribute('aria-label',label);b.onclick=fn;
    parent.append(b);
    return b;
  };
  const flat=makeButton(modeButtons,'2D','2D',()=>mode(false));
  const bars=makeButton(modeButtons,'3D','3D',()=>mode(true));
  controls.append(control('Thành phố',cities.map(v=>[v,v]),city,v=>{city=v;load();}),
    control('Nghiệp vụ',[['all','Tất cả nghiệp vụ'],['delivery','Giao hàng'],['pickup','Lấy hàng']],type,v=>{type=v;load();}),
    control(t('Màu theo','Color by'),[['tasks','Tổng tác vụ'],['time',t('Thời lượng TB','Mean duration')]],'tasks',v=>{duration=v==='time';update();}),
    minLabel,modeButtons);
  makeButton(toolbar,'−',t('Thu nhỏ','Zoom out'),()=>magnify(.78));
  makeButton(toolbar,'+',t('Phóng to','Zoom in'),()=>magnify(1.28));
  makeButton(toolbar,'↶',t('Xoay trái','Rotate left'),()=>{angle-=Math.PI/12;queue();});
  makeButton(toolbar,'↷',t('Xoay phải','Rotate right'),()=>{angle+=Math.PI/12;queue();});
  makeButton(toolbar,t('Vừa khung','Fit'),t('Vừa khung','Fit'),()=>fit());
  toolbar.append(pitchLabel);
  plot.append(canvas,tip);
  panel.append(title,toolbar,plot,legend,detail,el('p',t('Kéo để di chuyển · Cuộn để thu phóng · KPI tính cả các ô ngoài khung nhìn.','Drag to pan · Scroll to zoom · KPIs include cells outside the viewport.'),'analysis-note'),tools);
  layout.append(panel,side);
  root.append(head,controls,summary,status,layout);
  const palette=['#7dc4ba','#32ac99','#158775','#f4ce58','#f69a40','#eb6041'];
  const context=VashaInsights({element:el,signal});
  function syncUrl(){
    const q=new URLSearchParams({view:'map',city,task_type:type,mode:three?'3d':'2d'});
    history.replaceState(null,'','?'+q);
  }
  function mode(value){
    three=value;
    bars.setAttribute('aria-pressed',String(three));
    flat.setAttribute('aria-pressed',String(!three));
    pitchLabel.hidden=!three;
    syncUrl();
    update();
  }
  function describe(r){
    return [r.lat.toFixed(3)+'°, '+r.lng.toFixed(3)+'°',fmt(r.task_count)+t(' tác vụ',' tasks'),
      fmt(r.courier_slots)+t(' lượt nhóm',' group slots'),fmt(r.avg_duration_min)+t(' phút',' min')].join(' · ');
  }
  function update(){
    tip.hidden=true;
    minText.textContent=t('Tối thiểu ','Minimum ')+fmt(+slider.value)+t(' tác vụ',' tasks');
    if(!cells.length)return;
    visible=cells.filter(r=>r.task_count>=+slider.value);
    summary.replaceChildren(metrics([[t('Ô đạt ngưỡng','Matching cells'),fmt(visible.length)],['Tổng tác vụ',fmt(visible.reduce((a,r)=>a+r.task_count,0))],
      [t('Cao nhất / ô','Peak per cell'),fmt(visible[0]?.task_count)],[t('Bước lưới','Grid step'),step+'°']]));
    title.textContent=city+' · '+(three?'3D':'2D');
    const value=r=>duration?r.avg_duration_min:r.task_count;
    const peak=Math.max(1,...visible.map(value).filter(Number.isFinite));
    for(const r of visible) {
      r.color=value(r)==null?'#93a3af':palette[Math.min(5,Math.floor(6*Math.sqrt(value(r)/peak)))];
    }
    legend.replaceChildren();
    palette.forEach((color,i)=>{
      const swatch=el('span','≥ '+fmt(duration?peak*(i/6)**2:Math.ceil(peak*(i/6)**2)));
      swatch.style.setProperty('--swatch',color);legend.append(swatch);
    });
    legend.append(el('small',duration?t('phút · xám = thiếu','min · gray = missing'):t('tác vụ / ô','tasks / cell')));
    list.replaceChildren();
    visible.slice(0,10).forEach((r,i)=>{
      const b=makeButton(list,'',describe(r),()=>{
        locate(r);
        if (window.innerWidth<=960) plot.scrollIntoView({block:'center'});
      });
      b.append(el('b',String(i+1).padStart(2,'0')),el('span',r.lat.toFixed(3)+' · '+r.lng.toFixed(3)),el('strong',fmt(r.task_count)));
    });
    tools.replaceChildren();
    context.tools(panel,visible.map(({city,lat,lng,task_count,courier_slots,avg_duration_min})=>({city,lat,lng,task_count,courier_slots,avg_duration_min})));
    tools.append(panel.lastElementChild);
    fit();
    locate(visible[0]);
  }
  function locate(r){
    autoCenter=false;focus=r;centerX=r.x;centerY=r.y;initialZoom=true;
    detail.textContent=describe(r);
    queue();
  }
  function fit(){
    initialZoom=false;
    autoCenter=true;focus=null;zoom=1;angle=three?-.32:0;
    tilt=three?Number(pitch.value)*Math.PI/180:0;
    detail.textContent=three?t('Chiều cao theo số tác vụ','Height represents task count'):t('Chọn ô để xem chi tiết','Select a cell for details');
    queue();
  }
  function magnify(factor){
    zoom=Math.max(.5,Math.min(160,zoom*factor));queue();
  }
  function queue(){
    if(!frame&&!signal.aborted)frame=requestAnimationFrame(()=>{frame=0;draw();});
  }
  function draw(){
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!visible.length||!w||!h)return;
    const dpr=Math.min(2,devicePixelRatio||1);
    if(canvas.width!==Math.round(w*dpr))canvas.width=Math.round(w*dpr);
    if(canvas.height!==Math.round(h*dpr))canvas.height=Math.round(h*dpr);
    c.setTransform(dpr,0,0,dpr,0,0);
    c.fillStyle='#122f37';c.fillRect(0,0,w,h);
    const ca=Math.cos(angle),sa=Math.sin(angle),ct=Math.cos(tilt),st=Math.sin(tilt);
    const rot=(x,y)=>[ca*x-sa*y,sa*x+ca*y];
    const sorted=visible.map(r=>{
      const [u,v]=rot(r.x,r.y);return {r,u,v};
    }).sort((a,b)=>a.v-b.v);
    const u=sorted.map(p=>p.u),v=sorted.map(p=>p.v);
    const spanX=Math.max(...u)-Math.min(...u)+2,spanY=Math.max(...v)-Math.min(...v)+2;
    const height=st*h*.36;
    base=Math.min(58,(w-38)/spanX,(h-48-height)/(spanY*ct));
    if(initialZoom){
      zoom=Math.max(1,Math.min(160,Math.min(w/35,h/25)/base));
      initialZoom=false;
    }
    scale=base*zoom;
    if(autoCenter){
      const a=(Math.min(...u)+Math.max(...u))/2,b=(Math.min(...v)+Math.max(...v))/2;
      centerX=ca*a+sa*b;centerY=-sa*a+ca*b;
    }
    const [cx,cy]=rot(centerX,centerY);
    const project=(x,y,z=0)=>[w/2+(x-cx)*scale,(h+height)/2+(y-cy)*scale*ct-z];
    const point=(x,y)=>project(...rot(x,y));
    const aspect=Math.cos(cells[0].lat*Math.PI/180);
    const interval=10**Math.ceil(Math.log10(35/scale));
    c.strokeStyle='#86aeb127';c.lineWidth=1;c.beginPath();
    const reach=Math.hypot(w,h)/(scale*ct);
    for(let j=-Math.ceil(reach/interval/aspect);j<=Math.ceil(reach/interval/aspect);j++){
      const x=(Math.round(centerX/interval/aspect)+j)*interval*aspect;
      const y=(Math.round(centerY/interval)+j)*interval;
      c.moveTo(...point(x,centerY-reach));c.lineTo(...point(x,centerY+reach));
      c.moveTo(...point(centerX-reach,y));c.lineTo(...point(centerX+reach,y));
    }
    c.stroke();
    hits=[];
    const corners=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,y])=>rot(x*aspect*.47,y*.47));
    function face(points,color,r){
      const path=new Path2D();
      points.forEach(p=>path.lineTo(...p));path.closePath();
      c.fillStyle=color;c.fill(path);
      if(focus===r){c.strokeStyle='#fff';c.stroke(path);}
      hits.push({path,r});
      return path;
    }
    for(const {u,v,r} of sorted){
      const [x,y]=project(u,v);
      if(x < -scale||x>w+scale||y< -scale||y>h+scale+height)continue;
      const z=height*r.task_count/visible[0].task_count;
      const floor=corners.map(([a,b])=>project(u+a,v+b));
      const top=floor.map(([a,b])=>[a,b-z]);
      if(three)for(let j=0;j<4;j++){
        const k=(j+1)%4;
        if(floor[j][0]<=floor[k][0])continue;
        const path=face([floor[j],floor[k],top[k],top[j]],r.color,r);
        c.fillStyle=j%2?'#022d4059':'#01293030';c.fill(path);
      }
      face(top,r.color,r);
      if(focus===r){c.strokeStyle='white';c.lineWidth=2;c.beginPath();c.arc(x,y-z,9,0,Math.PI*2);c.stroke();}
    }
    c.fillStyle='#daeee9';c.font='12px system-ui';c.textAlign='center';
    c.save();c.translate(w-32,35);c.rotate(Math.atan2(sa,ca*ct));c.fillText('N',0,-11);c.fillText('▲',0,5);c.restore();
    const km=step*111.32, distance=10**Math.floor(Math.log10(95*km/scale));
    c.textAlign='left';c.fillRect(15,h-19,distance*scale/km,2);
    c.fillText('≈ '+(distance<1?fmt(distance*1000)+' m':fmt(distance)+' km'),15,h-25);
  }
  let autoCenter=true;
  function pan(dx,dy){
    autoCenter=false;
    const a=dx/scale,b=dy/scale/Math.cos(tilt);
    centerX-=a*Math.cos(angle)+b*Math.sin(angle);
    centerY+=a*Math.sin(angle)-b*Math.cos(angle);
    queue();
  }
  function hover(e){
    const x=e.offsetX,y=e.offsetY;
    c.save();c.resetTransform();
    let found;
    for(let i=hits.length-1;i>=0;i--){
      if(c.isPointInPath(hits[i].path,x,y)){found=hits[i].r;break;}
    }
    c.restore();
    tip.hidden=!found;
    if(!found)return;
    detail.textContent=tip.textContent=describe(found);
    tip.style.left=Math.max(4,Math.min(canvas.clientWidth-tip.offsetWidth-4,x+12))+'px';
    tip.style.top=Math.max(4,y-tip.offsetHeight-12)+'px';
  }
  canvas.onpointerdown=e=>{
    hover(e);
    drag=[e.clientX,e.clientY];
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=()=>{drag=null;};
  canvas.onpointerleave=()=>{tip.hidden=true;};
  canvas.onpointermove=e=>{
    if(!drag){hover(e);return;}
    tip.hidden=true;
    pan(e.clientX-drag[0],e.clientY-drag[1]);
    drag=[e.clientX,e.clientY];
  };
  canvas.onkeydown=e=>{
    const delta={ArrowUp:[0,30],ArrowDown:[0,-30],ArrowLeft:[30,0],ArrowRight:[-30]}[e.key];
    if(delta){e.preventDefault();pan(...delta);}
  };
  canvas.addEventListener('wheel',e=>{e.preventDefault();magnify(e.deltaY<0?1.15:1/1.15);},{passive:false});
  slider.oninput=update;
  pitch.oninput=()=>{tilt=Number(pitch.value)*Math.PI/180;queue();};
  const resize=new ResizeObserver(queue);
  resize.observe(canvas);
  signal.addEventListener('abort',()=>{resize.disconnect();cancelAnimationFrame(frame);},{once:true});
  let fetchController;
  signal.addEventListener('abort',()=>fetchController?.abort(),{once:true});
  async function load(){
    const token=++version;
    fetchController?.abort();
    fetchController=new AbortController();
    layout.hidden=true;summary.replaceChildren();
    cells=[];visible=[];hits=[];slider.disabled=true;
    minText.textContent=t('Tối thiểu','Minimum');
    status.textContent='Đang tải dữ liệu…';
    syncUrl();
    try{
      const data=await read('spatial-density',{city,task_type:type,min_tasks:1,limit:5000},fetchController.signal);
      if(token!==version||signal.aborted)return;
      step=data.grid_resolution_deg;
      cells=data.cells.filter(r=>Number.isFinite(r.lat)&&Number.isFinite(r.lng)&&r.task_count>0).sort((a,b)=>b.task_count-a.task_count);
      if(!cells.length||!(step>0)){status.textContent='Không có dữ liệu trong phạm vi này.';return;}
      const origin=cells[0], aspect=Math.cos(origin.lat*Math.PI/180);
      for(const r of cells){
        r.x=(r.lng-origin.lng)*aspect/step;
        r.y=(origin.lat-r.lat)/step;
      }
      slider.disabled=false;slider.max=origin.task_count;slider.value=1;
      status.textContent=cells.length===5000?t('Đã đạt giới hạn 5.000 ô.','5,000-cell limit reached.'):'';
      layout.hidden=false;
      mode(three);
    }catch(err){
      if(signal.aborted||token!==version)return;
      status.textContent=err.message+' ';
      makeButton(status,'Thử lại','Thử lại',load).className='analysis-button';
    }
  }
  load();
}

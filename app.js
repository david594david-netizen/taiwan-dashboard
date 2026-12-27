{
const KEYS=['population','elderly','elderly_share','birth_rate','death_rate','natural','births','price_income','burden','income_wan','life','unemployment'];
const FMT={population:['人口數','人',0],elderly:['老人人口數','人',0],elderly_share:['老人比率','%',2],birth_rate:['出生率','‰',2],death_rate:['死亡率','‰',2],natural:['自然增加率','‰',2],births:['當月出生數','人',0],price_income:['房價所得比','倍',2],burden:['房貸負擔率','%',2],income_wan:['每戶年所得','萬元',1],life:['平均壽命','歲',2],unemployment:['失業率','%',1]};
const REF={elderly_share:1,birth_rate:1,death_rate:1,price_income:1,burden:1,life:1,unemployment:1};
const f=(k,v)=>v==null?'—':d3.format(',.'+FMT[k][2]+'f')(v).replace('−','-');

dash.calc('all',{inputs:['population','births','rates','housing','income','life','unemployment'],fn:(population,births,rates,housing,income,life,unemployment)=>{
  const num=v=>v==null||v===''?null:+v,by=a=>new Map(a.map(r=>[r.county,r])),B=by(births),V=by(rates),H=by(housing),I=by(income),L=by(life),U=by(unemployment.filter(r=>r.period===unemployment[unemployment.length-1].period));
  const rows=population.map(p=>{const v=V.get(p.county)||{},h=H.get(p.county)||{},b=num(v.birth_rate),d=num(v.death_rate),inc=num(I.get(p.county)?.income);
    return {county:p.county,population:+p.population,elderly:+p.elderly,elderly_share:+p.elderly_share,birth_rate:b,death_rate:d,natural:b==null||d==null?null:Math.round((b-d)*100)/100,births:num(B.get(p.county)?.births),price_income:num(h.price_income),burden:num(h.burden),income_wan:inc==null?null:Math.round(inc/1000)/10,life:num(L.get(p.county)?.total),unemployment:num(U.get(p.county)?.rate)};});
  for(const k of KEYS)for(const r of rows)r[k+'_rank']=r[k]==null?null:1+rows.filter(o=>o[k]!=null&&o[k]>r[k]).length;
  return rows;}});
dash.calc('corr',{inputs:['all'],title:'指標間的相關係數',description:'各縣市兩兩指標的皮爾森相關係數，缺值的縣市不計。',
fn:(all)=>{const ks=['elderly_share','income_wan','birth_rate','death_rate','price_income','burden','life','unemployment'],out=[];
  for(const x of ks)for(const y of ks){const p=(all||[]).filter(r=>r[x]!=null&&r[y]!=null),n=p.length;if(!n)continue;
    const mx=p.reduce((s,r)=>s+r[x],0)/n,my=p.reduce((s,r)=>s+r[y],0)/n;let a=0,b=0,c=0;
    for(const r of p){a+=(r[x]-mx)*(r[y]-my);b+=(r[x]-mx)**2;c+=(r[y]-my)**2;}
    out.push({pair:x+'~'+y,r:Math.round(a/Math.sqrt(b*c)*100)/100,n});}
  return out;}});

let M='elderly_share',A='南投縣',B='臺北市',S='population',desc=true;
const rows=()=>{const g=dash.data('all');return g.status==='ok'&&g.data?g.data:null;};
const fail=(el,id)=>{el.textContent=dash.data(id).status==='error'?'資料載入失敗，請重新整理。':'—';};
const mark=()=>{};
const redraw=(...n)=>n.forEach(x=>dash.draw(x));
const pick=c=>{if(c===B)B=A;A=c;redraw('map','rank','selA','selB','hA','hB','cmp','scatter');};
const shade=(rs,k)=>{const v=rs.map(r=>r[k]).filter(x=>x!=null),big=k==='population'||k==='elderly'||k==='births';
  const s=(big?d3.scaleSqrt():d3.scaleLinear()).domain(k==='natural'?[d3.max(v),d3.min(v)]:d3.extent(v)).range([12,100]);
  return x=>x==null?'var(--color-border-line)':`color-mix(in srgb, var(--teal) ${s(x).toFixed(0)}%, var(--color-bg))`;};
const tip=(box,el,ev,r,ks)=>{const [x,y]=d3.pointer(ev,box);el.hidden=false;el.replaceChildren();
  const h=document.createElement('b');h.textContent=r.county;el.append(h);
  ks.forEach(k=>{const d=document.createElement('div');d.textContent=`${FMT[k][0]} ${r[k]==null?'無資料':f(k,r[k])+' '+FMT[k][1]}`;el.append(d);});
  const w=el.offsetWidth,hh=el.offsetHeight;el.style.left=Math.max(0,Math.min(box.clientWidth-w,x+14))+'px';el.style.top=Math.max(0,Math.min(box.clientHeight-hh,y+14))+'px';};

const nat=(name,key,fmt)=>dash.draw(name,el=>{const g=dash.data('nation');const r=g.status==='ok'&&g.data.find(d=>d.key===key);el.textContent=r?d3.format(fmt)(+r.value):'—';});
nat('n-pop','population',',');nat('n-es','elderly_share','.2f');nat('n-e','elderly',',');nat('n-b','births',',');nat('n-d','deaths',',');nat('n-pi','price_income','.2f');nat('n-bu','burden','.2f');nat('n-i','income',',');nat('n-life','life','.2f');nat('n-un','unemployment','.1f');

dash.draw('mname',el=>{el.textContent=FMT[M][0];});
const ends=(name,hi)=>dash.draw(name,el=>{const rs=rows();if(!rs){el.textContent='—';return;}
  const w=rs.filter(r=>r[M]!=null).sort((a,b)=>hi?b[M]-a[M]:a[M]-b[M]),v=w[0],tie=w.filter(r=>r[M]===v[M]).length;
  const s=document.createElement('span');mark(s,M,v.county);s.textContent=f(M,v[M]);el.replaceChildren(v.county+(tie>1?`等 ${tie} 縣市 `:' '),s,' '+FMT[M][1]);});
ends('top',true);ends('bottom',false);

dash.draw('map',el=>{const rs=rows();if(!rs){fail(el,'all');return;}
  el.replaceChildren();const W=el.clientWidth||400,k=422/W;
  const by=new Map(rs.map(r=>[r.county,r])),col=shade(rs,M);
  const svg=d3.select(el).append('svg').attr('viewBox','24 0 422 602').attr('role','img').attr('aria-label',`各縣市${FMT[M][0]}地圖，數值同旁邊的排行`);
  const t=document.createElement('div');t.className='tw-tip';t.hidden=true;el.append(t);
  const data=(window.TW_MAP||[]).map(d=>({...d,county:d.n.replace('台','臺')}));
  const sel=d=>d.county===A||d.county===B;
  svg.selectAll('path').data(data.slice().sort((a,b)=>sel(a)-sel(b))).join('path').attr('d',d=>d.d).style('fill',d=>col(by.get(d.county)?.[M]))
    .style('stroke',d=>sel(d)?'var(--color-fg)':null).style('stroke-width',d=>sel(d)?2.2*k:null)
    .on('pointermove',(ev,d)=>by.get(d.county)&&tip(el,t,ev,by.get(d.county),[M])).on('pointerleave',()=>{t.hidden=true;}).on('click',(ev,d)=>pick(d.county));
  const skip=new Set(['臺北市','基隆市','新竹市','嘉義市']);
  svg.selectAll('text').data(data.filter(d=>!skip.has(d.county)||sel(d))).join('text').attr('x',d=>d.c[0]).attr('y',d=>d.c[1]+4*k+(d.county==='新北市'?22:0)).style('font-size',13*k+'px').style('stroke-width',3*k+'px').style('font-weight',d=>sel(d)?700:400).text(d=>d.county.slice(0,-1));
});
dash.draw('legend',el=>{const rs=rows();if(!rs){el.textContent='';return;}
  const v=rs.map(r=>r[M]).filter(x=>x!=null).sort((a,b)=>M==='natural'?b-a:a-b);
  const d=document.createElement('div');d.className='tw-leg';const i=document.createElement('i');i.style.background=`linear-gradient(90deg, color-mix(in srgb, var(--teal) 12%, var(--color-bg)), var(--teal))`;
  const miss=rs.filter(r=>r[M]==null).map(r=>r.county);
  d.append(f(M,v[0]),i,f(M,v[v.length-1])+' '+FMT[M][1]);el.replaceChildren(d);
  if(miss.length){const p=document.createElement('p');p.className='tw-mut';p.textContent='灰色為無資料：'+miss.join('、');el.append(p);}});
dash.draw('rank',el=>{const rs=rows();if(!rs){fail(el,'all');return;}
  const v=rs.slice().sort((a,b)=>(a[M]==null)-(b[M]==null)||b[M]-a[M]),mx=d3.max(v,r=>Math.abs(r[M]??0)),col=shade(rs,M);
  el.replaceChildren(...v.map(r=>{const b=document.createElement('button');b.type='button';b.className='tw-row'+(r.county===A||r.county===B?' on':'');
    const e=document.createElement('em'),n=document.createElement('span'),c=document.createElement('div'),u=document.createElement('u'),s=document.createElement('strong');
    e.textContent=r[M+'_rank']??'';n.textContent=r.county;u.style.width=(r[M]==null?0:Math.abs(r[M])/mx*100)+'%';u.style.background=r.county===A||r.county===B?'var(--color-fg)':'var(--teal)';c.append(u);
    s.textContent=r[M]==null?'無資料':f(M,r[M]);if(r[M]!=null)mark(s,M,r.county);b.append(e,n,c,s);b.onclick=()=>pick(r.county);return b;}));
  const g=dash.data('nation'),q=REF[M]&&g.status==='ok'&&g.data.find(d=>d.key===M);
  if(q){const p=document.createElement('p');p.className='tw-mut';p.style.marginTop='8px';const s=document.createElement('b');s.textContent=f(M,+q.value);p.append('全國 ',s,' '+FMT[M][1]);el.append(p);}});

const chooser=(name,get,set)=>dash.draw(name,el=>{const rs=rows();el.replaceChildren(...(rs||[]).map(r=>r.county).map(c=>new Option(c)));el.value=get();el.onchange=()=>{set(el.value);redraw('map','rank','hA','hB','cmp','scatter');};});
chooser('selA',()=>A,v=>{A=v;});chooser('selB',()=>B,v=>{B=v;});
dash.draw('hA',el=>{el.textContent=A;});dash.draw('hB',el=>{el.textContent=B;});
dash.draw('cmp',el=>{const rs=rows();if(!rs){el.replaceChildren();return;}
  const a=rs.find(r=>r.county===A),b=rs.find(r=>r.county===B);
  el.replaceChildren(...KEYS.map(k=>{const tr=document.createElement('tr'),h=document.createElement('td');h.textContent=`${FMT[k][0]}（${FMT[k][1]}）`;tr.append(h);
    const hi=a[k]!=null&&b[k]!=null?Math.max(a[k],b[k]):null;
    for(const r of [a,b]){const td=document.createElement('td');if(r[k]==null)td.textContent='無資料';else{const s=document.createElement('span'),m=document.createElement('small'),q=document.createElement('span');mark(s,k,r.county);s.textContent=f(k,r[k]);if(r[k]===hi)s.style.fontWeight=700;mark(q,k+'_rank',r.county);q.textContent=r[k+'_rank'];m.append('（',q,'）');td.append(s,m);}tr.append(td);}
    return tr;}));});

const val=(id,d)=>document.querySelectorAll('#'+id)[0]?.value||d;
const XY=()=>[val('pick-x','elderly_share'),val('pick-y','death_rate')];
dash.draw('scatter',el=>{const rs=rows();if(!rs){fail(el,'all');return;}
  el.replaceChildren();const [x,y]=XY(),W=el.clientWidth||400,H=Math.min(460,Math.max(340,W*.55)),m={t:26,r:22,b:44,l:50};
  const v=rs.filter(r=>r[x]!=null&&r[y]!=null),X=d3.scaleLinear().domain(d3.extent(v,r=>r[x])).nice().range([m.l,W-m.r]),Y=d3.scaleLinear().domain(d3.extent(v,r=>r[y])).nice().range([H-m.b,m.t]);
  const svg=d3.select(el).append('svg').attr('width',W).attr('height',H).attr('role','img').attr('aria-label',`${FMT[x][0]}與${FMT[y][0]}的散布圖，每點一個縣市`);
  const ax=(g)=>{g.selectAll('text').style('font-size','13px').style('fill','var(--cds-text-secondary)').style('font-family','inherit');g.select('.domain').style('stroke','var(--cds-chart-axis)');g.selectAll('.tick line').style('stroke','var(--cds-chart-grid)');};
  svg.append('g').attr('transform',`translate(0,${H-m.b})`).call(d3.axisBottom(X).ticks(Math.min(7,W/80)).tickSize(-(H-m.t-m.b)).tickPadding(8)).call(ax);
  svg.append('g').attr('transform',`translate(${m.l},0)`).call(d3.axisLeft(Y).ticks(6).tickSize(-(W-m.l-m.r)).tickPadding(8)).call(ax);
  const lab=(t,a,b,c)=>svg.append('text').attr('x',a).attr('y',b).attr('text-anchor',c).style('font-size','13px').style('fill','var(--color-fg)').text(t);
  lab(`${FMT[y][0]}（${FMT[y][1]}）`,4,14,'start');lab(`${FMT[x][0]}（${FMT[x][1]}）`,W-m.r,H-4,'end');
  const t=document.createElement('div');t.className='tw-tip';t.hidden=true;el.append(t);
  const on=r=>r.county===A||r.county===B,used=[];
  svg.append('g').selectAll('circle').data(v.slice().sort((a,b)=>on(a)-on(b))).join('circle').attr('cx',r=>X(r[x])).attr('cy',r=>Y(r[y])).attr('r',r=>on(r)?8:6).style('fill',r=>on(r)?'var(--color-fg)':'var(--teal)').style('stroke','var(--color-bg)').style('cursor','pointer')
    .on('pointermove',(ev,r)=>tip(el,t,ev,r,x===y?[x]:[x,y])).on('pointerleave',()=>{t.hidden=true;}).on('click',(ev,r)=>pick(r.county));
  for(const r of v.slice().sort((a,b)=>on(b)-on(a))){const px=X(r[x]),py=Y(r[y]),left=px+56>W-m.r,q=[left?px-52:px+8,py-9,left?px-8:px+52,py+9];
    if(used.some(u=>q[0]<u[2]&&q[2]>u[0]&&q[1]<u[3]&&q[3]>u[1])||v.some(o=>o!==r&&X(o[x])>q[0]-6&&X(o[x])<q[2]+4&&Math.abs(Y(o[y])-py)<12))continue;used.push(q);
    lab(r.county,left?px-10:px+10,py+5,left?'end':'start').style('pointer-events','none').style('font-weight',on(r)?700:400);}
});
const corr=(name,k)=>dash.draw(name,el=>{const g=dash.data('corr'),p=XY().join('~'),r=g.status==='ok'&&g.data?.find(d=>d.pair===p);const s=document.createElement('span');if(!r){el.textContent='—';return;}mark(s,k,p,'corr');s.textContent=k==='r'?r.r.toFixed(2):r.n;el.replaceChildren(s);});
corr('r','r');corr('rn','n');

dash.draw('rows',el=>{const rs=rows();if(!rs){el.replaceChildren();return;}
  const ks=KEYS;
  el.replaceChildren(...rs.slice().sort((a,b)=>(a[S]==null)-(b[S]==null)||(desc?b[S]-a[S]:a[S]-b[S])).map(r=>{const tr=document.createElement('tr');tr.dataset.key=r.county;
    const c=document.createElement('td');c.textContent=r.county;tr.append(c);ks.forEach(k=>{const td=document.createElement('td');td.textContent=r[k]==null?'':f(k,r[k]);tr.append(td);});return tr;}));});

const src=id=>{const g=dash.data(id);return g.status==='ok'?g.data:null;};
const put=(el,id,k,w,t)=>{const s=document.createElement('span');s.textContent=t;return s;};
dash.draw('per',el=>{el.textContent=src('updates')?.find(d=>d.key===el.dataset.k)?.period??'—';});
dash.draw('nper',el=>{el.textContent=src('nation')?.find(d=>d.key===el.dataset.k)?.period??'—';});
dash.draw('upd',el=>{const d=src('updates');el.textContent=d?d3.max(d,r=>r.updated):'—';});
const last=()=>src('cpi_month')?.slice().sort((a,b)=>a.month<b.month?1:-1)[0];
const mon=m=>`${m.slice(0,4)} 年 ${+m.slice(5)} 月`;
for(const n of ['c-mon','c-mon2'])dash.draw(n,el=>{const l=last();el.textContent=l?mon(l.month):'—';});
for(const [n,k] of [['c-cpi','cpi'],['c-cpi2','cpi'],['c-eat','eatout']])dash.draw(n,el=>{const l=last();if(!l){el.textContent='—';return;}el.replaceChildren(put(el,'cpi_month',k,'month='+l.month,d3.format('.2f')(+l[k])));});
dash.draw('c-top',el=>{const t=src('cpi_item')?.filter(d=>d.kind==='大類').sort((a,b)=>b.yoy-a.yoy)[0];el.replaceChildren(...(t?[t.item+'，上漲 ',put(el,'cpi_item','yoy','item='+encodeURIComponent(t.item),d3.format('.2f')(+t.yoy)),'%']:['—']));});
const bars=(name,id,lab,keep)=>dash.draw(name,el=>{const g=src(id);if(!g){fail(el,id);return;}
  const v=g.filter(keep).sort((a,b)=>b.yoy-a.yoy),mx=d3.max(v,d=>Math.abs(+d.yoy));
  el.replaceChildren(...v.map(d=>{const r=document.createElement('div'),n=document.createElement('span'),c=document.createElement('div'),u=document.createElement('u'),s=document.createElement('strong');r.className='tw-b';n.textContent=d[lab];u.style.width=Math.abs(+d.yoy)/mx*100+'%';u.style.background=+d.yoy<0?'var(--cds-chart-muted)':'var(--teal)';c.append(u);s.append(put(s,id,'yoy',lab+'='+encodeURIComponent(d[lab]),f('elderly_share',+d.yoy)));r.append(n,c,s);return r;}));});
bars('cgrp','cpi_item','item',d=>d.kind==='大類');bars('citem','cpi_item','item',d=>d.kind==='細項');
dash.draw('cpi',el=>{const g=src('cpi_month');if(!g){fail(el,'cpi_month');return;}
  const ALERT=2,v=g.map(d=>({m:d.month,cpi:+d.cpi,eatout:+d.eatout})).sort((a,b)=>a.m<b.m?-1:1).slice(-24),W=el.clientWidth||400,H=300,m={t:16,r:66,b:32,l:40};
  el.replaceChildren();const X=d3.scalePoint().domain(v.map(d=>d.m)).range([m.l+8,W-m.r]),all=v.flatMap(d=>[d.cpi,d.eatout]),Y=d3.scaleLinear().domain([Math.min(0,d3.min(all)),Math.max(3,d3.max(all))]).nice().range([H-m.b,m.t]);
  const svg=d3.select(el).append('svg').attr('width',W).attr('height',H).attr('role','img').attr('aria-label','各月通膨率與外食費漲幅折線圖');
  const st=s=>s.selectAll('text').style('font-size','13px').style('fill','var(--cds-text-secondary)').style('font-family','inherit');
  const step=Math.ceil(v.length/Math.max(3,Math.floor((W-m.l-m.r)/54)));
  const ax=svg.append('g').attr('transform',`translate(0,${H-m.b})`).call(d3.axisBottom(X).tickValues(v.map(d=>d.m).filter((d,i)=>(v.length-1-i)%step===0)).tickFormat(d=>+d.slice(5)===1?d.slice(0,4)+'/1':+d.slice(5)+' 月').tickSize(0).tickPadding(10));st(ax);ax.select('.domain').style('stroke','var(--cds-chart-axis)');
  const ay=svg.append('g').attr('transform',`translate(${m.l},0)`).call(d3.axisLeft(Y).ticks(5).tickFormat(d=>d+'%').tickSize(-(W-m.l-m.r+8)).tickPadding(6));st(ay);ay.select('.domain').remove();ay.selectAll('line').style('stroke','var(--cds-chart-grid)');
  svg.append('line').attr('x1',m.l).attr('x2',W-m.r+8).attr('y1',Y(ALERT)).attr('y2',Y(ALERT)).style('stroke','var(--cds-chart-reference)').style('stroke-dasharray','5 4');
  svg.append('text').attr('x',m.l+6).attr('y',Y(ALERT)-6).style('font-size','13px').style('fill','var(--cds-text-secondary)').text(`${ALERT}% 警戒線`);
  const S2=[['cpi','通膨率','var(--teal)',3],['eatout','外食費','var(--ochre)',2]],e=v[v.length-1];
  S2.forEach(([k,,c,w])=>{svg.append('path').attr('d',d3.line().x(d=>X(d.m)).y(d=>Y(d[k]))(v)).style('fill','none').style('stroke',c).style('stroke-width',w);svg.append('circle').attr('cx',X(e.m)).attr('cy',Y(e[k])).attr('r',4).style('fill',c);});
  let y0=Y(e.cpi)+4,y1=Y(e.eatout)+4;if(Math.abs(y0-y1)<17){const mid=(y0+y1)/2,s=y0<=y1?1:-1;y0=mid-8.5*s;y1=mid+8.5*s;}
  [[S2[0][1],y0,700],[S2[1][1],y1,400]].forEach(([t,y,w])=>svg.append('text').attr('x',W-m.r+10).attr('y',y).style('font-size','14px').style('font-weight',w).style('fill','var(--color-fg)').text(t));
  const t=document.createElement('div');t.className='tw-tip';t.hidden=true;el.append(t);
  svg.on('pointermove',ev=>{const [x]=d3.pointer(ev,el),d=d3.least(v,q=>Math.abs(X(q.m)-x));t.hidden=false;t.replaceChildren(...[mon(d.m),`通膨率 ${d.cpi.toFixed(2)}%`,`外食費 ${d.eatout.toFixed(2)}%`].map(s=>{const n=document.createElement('div');n.textContent=s;return n;}));t.style.left=Math.max(0,Math.min(el.clientWidth-t.offsetWidth,X(d.m)+12))+'px';t.style.top='30px';}).on('pointerleave',()=>{t.hidden=true;});
});
dash.draw('upds',el=>{const g=src('updates');el.replaceChildren(...(g||[]).map(d=>{const tr=document.createElement('tr');tr.dataset.key=d.item;['item','period','updated','checked','status','freq','source'].forEach(k=>{const td=document.createElement('td');if(k==='source'&&/^https:\/\//.test(d.url||'')){const a=document.createElement('a');a.href=d.url;a.textContent=d.source;td.append(a);}else td.textContent=d[k]??'';tr.append(td);});return tr;}));});

// ---------- 分頁 ----------
const panes=document.querySelectorAll('.tw-pane'),links=document.querySelectorAll('.tw-tabs a');
const show=()=>{const h=location.hash.slice(1),el=document.getElementById(h||'overview'),pane=el?.closest('.tw-pane')||panes[0];
  panes.forEach(p=>{p.hidden=p!==pane;});links.forEach(a=>{const on=a.hash==='#'+pane.id;on?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current');if(on)a.parentNode.scrollLeft=a.offsetLeft-60;});
  dash.all();if(el&&el!==pane)el.scrollIntoView();else if(h&&scrollY>document.querySelector('.tw-tabs').offsetTop)scrollTo(0,document.querySelector('.tw-pane:not([hidden])').offsetTop-52);};
addEventListener('hashchange',show);

// ---------- 兩個地區的選擇，各分頁共用 ----------
let R1='南投縣',R2='全國',TM='birth_rate',CA='惡性腫瘤（癌症）';
const ORDER=()=>['全國',...(src('population')||[]).map(r=>r.county)];
const COL=['var(--teal)','var(--ochre)'];
const region=(name,get,set)=>dash.draw(name,el=>{el.replaceChildren(...ORDER().map(c=>new Option(c)));el.value=get();el.onchange=()=>{set(el.value);dash.all();};});
region('regA',()=>R1,v=>{if(v===R2)R2=R1;R1=v;});region('regB',()=>R2,v=>{if(v===R1)R1=R2;R2=v;});
dash.draw('nameA',el=>{el.textContent=R1;});dash.draw('nameB',el=>{el.textContent=R2;});
const cell=(t,b)=>{const td=document.createElement('td');td.textContent=t;if(b)td.style.fontWeight=700;return td;};
const n0=d3.format(','),nv=v=>v===''||v==null?null:+v;
const none=(el,t='目前沒有這項資料。')=>{const p=document.createElement('p');p.className='tw-mut';p.textContent=t;el.replaceChildren(p);};

// ---------- 折線圖 ----------
// xs：橫軸標籤；series：[{name,color,v:[數值或 null]}]；缺口用虛線連接
const lines=(el,xs,series,{unit='',dp=2,zero=false,label,H=340}={})=>{
  const all=series.flatMap(s=>s.v).filter(v=>v!=null);if(!all.length){none(el);return;}
  el.replaceChildren();const W=el.clientWidth||400,m={t:16,r:14,b:34,l:50};
  const lab=series.map(s=>{const i=s.v.findLastIndex(v=>v!=null);return i<0?null:{s,i,v:s.v[i]};}).filter(Boolean);
  const svg=d3.select(el).append('svg').attr('width',W).attr('height',H).attr('role','img').attr('aria-label',label||'');
  const probe=svg.append('text').style('font-size','14px');m.r=16+d3.max(lab,d=>{probe.text(`${d.s.name} ${d.v.toFixed(dp)}`);return probe.node().getComputedTextLength();});probe.remove();
  const X=d3.scalePoint().domain(d3.range(xs.length)).range([m.l+6,W-m.r]),lo=d3.min(all),hi=d3.max(all),pad=(hi-lo)*.12||1;
  const Y=d3.scaleLinear().domain([zero?Math.min(0,lo):lo-pad,hi+pad]).nice().range([H-m.b,m.t]);
  const st=g=>g.selectAll('text').style('font-size','13px').style('fill','var(--cds-text-secondary)').style('font-family','inherit');
  const step=Math.ceil(xs.length/Math.max(2,Math.floor((W-m.l-m.r)/62)));
  const ax=svg.append('g').attr('transform',`translate(0,${H-m.b})`).call(d3.axisBottom(X).tickValues(d3.range(xs.length).filter(i=>(xs.length-1-i)%step===0)).tickFormat(i=>xs[i]).tickSize(0).tickPadding(10));st(ax);ax.select('.domain').style('stroke','var(--cds-chart-axis)');
  const ay=svg.append('g').attr('transform',`translate(${m.l},0)`).call(d3.axisLeft(Y).ticks(6).tickSize(-(W-m.l-m.r+6)).tickPadding(6));st(ay);ay.select('.domain').remove();ay.selectAll('line').style('stroke','var(--cds-chart-grid)');
  if(Y.domain()[0]<0&&Y.domain()[1]>0)svg.append('line').attr('x1',m.l).attr('x2',W-m.r+6).attr('y1',Y(0)).attr('y2',Y(0)).style('stroke','var(--cds-chart-reference)');
  const L=d3.line().x(d=>X(d[0])).y(d=>Y(d[1]));
  series.forEach(s=>{const pts=s.v.map((v,i)=>[i,v]).filter(d=>d[1]!=null);
    d3.pairs(pts).forEach(([a,b])=>{const gap=b[0]-a[0]>1;svg.append('path').attr('d',L([a,b])).style('fill','none').style('stroke',s.color).style('stroke-width',gap?1.6:2.6).style('stroke-linecap','round').style('stroke-dasharray',gap?'3 5':null);});
    if(pts.length<26)svg.append('g').selectAll('circle').data(pts).join('circle').attr('cx',d=>X(d[0])).attr('cy',d=>Y(d[1])).attr('r',3.2).style('fill',s.color);});
  const ys=lab.map(d=>({...d,y:Y(d.v)+5})).sort((a,b)=>a.y-b.y);for(let i=1;i<ys.length;i++)ys[i].y=Math.max(ys[i].y,ys[i-1].y+18);
  const over=ys.length?ys[ys.length-1].y-(H-m.b):0;if(over>0)ys.forEach(d=>{d.y-=over;});
  ys.forEach(d=>svg.append('text').attr('x',W-m.r+10).attr('y',d.y).style('font-size','14px').style('font-weight',600).style('fill','var(--color-fg)').text(`${d.s.name} ${d.v.toFixed(dp)}`));
  const t=document.createElement('div');t.className='tw-tip';t.hidden=true;el.append(t);
  svg.on('pointermove',ev=>{const [x]=d3.pointer(ev,el),i=d3.least(d3.range(xs.length),k=>Math.abs(X(k)-x));t.hidden=false;
    t.replaceChildren(...[xs[i],...series.map(s=>`${s.name} ${s.v[i]==null?'無資料':s.v[i].toFixed(dp)+unit}`)].map(s=>{const n=document.createElement('div');n.textContent=s;return n;}));
    t.style.left=Math.max(0,Math.min(el.clientWidth-t.offsetWidth,X(i)+12))+'px';t.style.top='24px';}).on('pointerleave',()=>{t.hidden=true;});
};

// ---------- 歷年趨勢 ----------
const TF={population:['人口指數','',1],elderly_share:['老人比率','%',2],birth_rate:['出生率','‰',2],death_rate:['死亡率','‰',2],natural:['自然增加率','‰',2],unemployment:['失業率','%',1],price_income:['房價所得比','倍',2],burden:['房貸負擔率','%',2]};
const trendData=(k,regs)=>{
  if(k==='unemployment'){const g=src('unemployment');if(!g)return null;const xs=[...new Set(g.map(r=>r.period))],m=new Map(g.map(r=>[r.period+r.county,+r.rate]));return {xs,v:regs.map(c=>xs.map(x=>m.get(x+c)??null))};}
  if(k==='price_income'||k==='burden'){const g=src('housing_history');if(!g)return null;const xs=[...new Set(g.map(r=>r.quarter))],m=new Map(g.map(r=>[r.quarter+r.county,nv(r[k])]));return {xs,v:regs.map(c=>xs.map(x=>m.get(x+c)??null))};}
  const g=src('history');if(!g)return null;const xs=[...new Set(g.map(r=>r.year))],m=new Map(g.map(r=>[r.year+r.county,r]));
  const val=(c,x)=>{const r=m.get(x+c);if(!r)return null;if(k==='natural')return r.birth_rate===''||r.death_rate===''?null:+(r.birth_rate-r.death_rate).toFixed(2);if(k==='population'){const b=m.get(xs[0]+c);return r.population===''?null:r.population/b.population*100;}return nv(r[k]);};
  const v=regs.map(c=>xs.map(x=>val(c,x)));
  if(k==='elderly_share'){const p=src('updates')?.find(d=>d.key==='population')?.period.match(/(\d{4})年(\d+)月/),P=src('population'),n=src('nation')?.find(d=>d.key==='elderly_share');
    if(p&&!xs.includes(p[1])&&P){xs.push(`${p[1]}/${p[2]}`);regs.forEach((c,i)=>v[i].push(c==='全國'?+n.value:nv(P.find(r=>r.county===c)?.elderly_share)));}}
  return {xs,v};};
dash.draw('trend',el=>{const d=trendData(TM,[R1,R2]);if(!d){fail(el,'history');return;}
  lines(el,d.xs,[R1,R2].map((c,i)=>({name:c,color:COL[i],v:d.v[i]})),{unit:TF[TM][1],dp:TF[TM][2],H:360,label:`${R1}與${R2}歷年${TF[TM][0]}`});});
dash.draw('trend-text',el=>{const d=trendData(TM,[R1]);if(!d){el.textContent='';return;}
  const v=d.v[0],a=v.findIndex(x=>x!=null),b=v.findLastIndex(x=>x!=null);if(a<0||a===b){el.textContent=`${R1}沒有這項歷年資料。`;return;}
  const f1=x=>x.toFixed(TF[TM][2]),df=v[b]-v[a];
  el.textContent=TM==='population'?`${R1}人口從 ${d.xs[a]} 年到 ${d.xs[b]} 年${df<0?'減少':'增加'} ${Math.abs(df).toFixed(1)}%。`:`${R1}的${TF[TM][0]}從 ${d.xs[a]} 的 ${f1(v[a])}${TF[TM][1]}，變為 ${d.xs[b]} 的 ${f1(v[b])}${TF[TM][1]}。`;});
dash.draw('jobs',el=>{const d=trendData('unemployment',[R1,R2]);if(!d){fail(el,'unemployment');return;}
  lines(el,d.xs,[R1,R2].map((c,i)=>({name:c,color:COL[i],v:d.v[i]})),{unit:'%',dp:1,H:300,label:`${R1}與${R2}歷年失業率`});});

// ---------- 人口老化 ----------
const ages=c=>{const g=src('age');if(!g)return null;const a=d3.range(0,101,5).map(k=>({age:k,m:0,f:0}));
  g.forEach(r=>{if(c==='全國'||r.county===c){const x=a[r.age/5];x.m+=+r.male;x.f+=+r.female;}});return {a,t:d3.sum(a,x=>x.m+x.f)};};
const span=(d,lo,hi)=>d3.sum(d.a,x=>x.age>=lo&&x.age<=hi?x.m+x.f:0);
const NOAGE='年齡資料會在下一次自動更新後顯示。';
dash.draw('pyr',el=>{const p=ages(R1),q=ages(R2);if(!p){none(el,NOAGE);return;}
  el.replaceChildren();const W=Math.min(el.clientWidth||400,820),H=500,mid=W<520?52:66,m={t:26,b:30,l:6,r:6},row=(H-m.t-m.b)/21;
  const mx=d3.max([p,q],d=>d3.max(d.a,x=>Math.max(x.m,x.f)/d.t*100)),hw=(W-mid)/2-m.l,X=d3.scaleLinear().domain([0,mx*1.04]).range([0,hw]);
  const svg=d3.select(el).append('svg').attr('width',W).attr('height',H).style('width',W+'px').attr('role','img').attr('aria-label',`${R1}與${R2}的人口金字塔`),L=(W-mid)/2,Rr=(W+mid)/2;
  const tx=(t,x,y,a,w)=>svg.append('text').attr('x',x).attr('y',y).attr('text-anchor',a).style('font-size','13px').style('font-weight',w||400).style('fill',w?'var(--color-fg)':'var(--cds-text-secondary)').text(t);
  tx('男性',L-4,14,'end',600);tx('女性',Rr+4,14,'start',600);
  X.ticks(W<520?3:4).forEach(v=>{if(!v)return;[[L-X(v)],[Rr+X(v)]].forEach(([x])=>{svg.append('line').attr('x1',x).attr('x2',x).attr('y1',m.t).attr('y2',H-m.b).style('stroke','var(--cds-chart-grid)');tx(v+'%',x,H-10,'middle');});});
  const step=(d,k,s)=>{let z='';d.a.slice().reverse().forEach((x,i)=>{const y=m.t+i*row,v=X(x[k]/d.t*100);z+=`${i?'L':'M'}${s<0?L-v:Rr+v},${y}V${y+row}`;});return z;};
  p.a.forEach(x=>{const y=m.t+(20-x.age/5)*row,old=x.age>=65;[['m',-1],['f',1]].forEach(([k,s])=>{const v=X(x[k]/p.t*100);svg.append('rect').attr('x',s<0?L-v:Rr).attr('y',y+1).attr('width',v).attr('height',row-2).style('fill','var(--teal)').style('opacity',old?1:.5);});
    tx(x.age===100?'100+':`${x.age}–${x.age+4}`,W/2,y+row/2+4.5,'middle');});
  [['m',-1],['f',1]].forEach(([k,s])=>svg.append('path').attr('d',step(q,k,s)).style('fill','none').style('stroke','var(--ochre)').style('stroke-width',2));
  const t=document.createElement('div');t.className='tw-tip';t.hidden=true;el.append(t);
  svg.on('pointermove',ev=>{const [x,y]=d3.pointer(ev,el),i=20-Math.floor((y-m.t)/row);if(i<0||i>20){t.hidden=true;return;}t.hidden=false;
    t.replaceChildren(...[i===20?'100 歲以上':`${i*5}–${i*5+4} 歲`,...[[R1,p],[R2,q]].map(([c,d])=>`${c} 男 ${(d.a[i].m/d.t*100).toFixed(2)}%　女 ${(d.a[i].f/d.t*100).toFixed(2)}%`)].map(s=>{const n=document.createElement('div');n.textContent=s;return n;}));
    t.style.left=Math.max(0,Math.min(el.clientWidth-t.offsetWidth,x+14))+'px';t.style.top=Math.max(0,Math.min(H-t.offsetHeight,y+12))+'px';}).on('pointerleave',()=>{t.hidden=true;});
  const n=document.createElement('p');n.className='tw-mut';n.textContent='深色為 65 歲以上。';el.append(n);});
dash.draw('ages',el=>{const D=[ages(R1),ages(R2)];if(!D[0]){el.replaceChildren();return;}
  const share=(lo,hi)=>d=>{const n=span(d,lo,hi);return [`${(n/d.t*100).toFixed(2)}%`,`${n0(n)} 人`];};
  const R=[['0–14 歲',share(0,10)],['15–64 歲',share(15,60)],['65 歲以上',share(65,100)],['其中 65–74 歲',share(65,70)],['其中 75–84 歲',share(75,80)],['其中 85 歲以上',share(85,100)],['老化指數',d=>(span(d,65,100)/span(d,0,10)*100).toFixed(1)],['扶老比',d=>(span(d,65,100)/span(d,15,60)*100).toFixed(1)]];
  el.replaceChildren(...R.map(([t,fn])=>{const tr=document.createElement('tr');tr.append(cell(t),...D.map(d=>{const v=[].concat(fn(d)),c=cell(v[0]);if(v[1]){const s=document.createElement('small');s.textContent=v[1];s.style.cssText='display:block;color:var(--color-fg-muted)';c.append(s);}return c;}));return tr;}));});
dash.draw('old85',el=>{if(!src('age')){none(el,NOAGE);return;}
  const v=ORDER().map(c=>{const d=ages(c);return {c,v:span(d,85,100)/d.t*100};}).sort((a,b)=>b.v-a.v),mx=v[0].v;
  el.replaceChildren(...v.map(d=>{const r=document.createElement('div'),n=document.createElement('span'),b=document.createElement('div'),u=document.createElement('u'),s=document.createElement('strong');r.className='tw-b';n.textContent=d.c;u.style.width=d.v/mx*100+'%';u.style.background=d.c==='全國'?'var(--ochre)':'var(--teal)';b.append(u);s.textContent=d.v.toFixed(2)+'%';if(d.c==='全國')r.style.fontWeight=700;r.append(n,b,s);return r;}));});

// ---------- 平均壽命 ----------
dash.draw('life-gap',el=>{const g=src('life_history')?.at(-1);el.textContent=g?(g.female-g.male).toFixed(2):'—';});
dash.draw('life-rank',el=>{const g=src('life');if(!g){fail(el,'life');return;}
  const h=src('life_history')?.at(-1),v=g.filter(r=>r.total!=='').map(r=>({c:r.county,t:+r.total,m:+r.male,f:+r.female}));if(h)v.push({c:'全國',t:+h.total,m:+h.male,f:+h.female});v.sort((a,b)=>b.t-a.t);
  const lo=d3.min(v,d=>d.m)-1,hi=d3.max(v,d=>d.f)+1,x=q=>(q-lo)/(hi-lo)*100+'%';
  el.replaceChildren(...v.map(d=>{const r=document.createElement('div');r.className='tw-lf';if(d.c==='全國')r.style.fontWeight=700;const n=document.createElement('span'),a=document.createElement('span'),t=document.createElement('div'),b=document.createElement('span');n.textContent=d.c;a.textContent=d.m.toFixed(1);b.textContent=d.f.toFixed(1);a.style.textAlign='end';
    const u=document.createElement('u'),i=document.createElement('i'),j=document.createElement('i'),s=document.createElement('s');u.style.left=x(d.m);u.style.width=(d.f-d.m)/(hi-lo)*100+'%';i.style.cssText=`left:${x(d.m)};background:var(--teal)`;j.style.cssText=`left:${x(d.f)};background:var(--ochre)`;s.style.left=x(d.t);t.append(u,i,j,s);t.setAttribute('role','img');t.setAttribute('aria-label',`全體 ${d.t} 歲`);r.append(n,a,t,b);return r;}));});
dash.draw('life-trend',el=>{const g=src('life_history');if(!g){fail(el,'life_history');return;}
  lines(el,g.map(r=>r.year),[['女性','var(--ochre)','female'],['全體','var(--color-fg)','total'],['男性','var(--teal)','male']].map(([name,color,k])=>({name,color,v:g.map(r=>+r[k])})),{unit:' 歲',dp:2,H:360,label:'全國歷年平均壽命'});});

// ---------- 主要死因 ----------
dash.calc('cause',{inputs:['causes','history'],fn:(causes,history)=>{const P=new Map(history.filter(r=>r.population!=='').map(r=>[r.year+r.county,+r.population])),D=new Map(),mid=(y,c)=>{const a=P.get(y-1+c),b=P.get(y+c);return a&&b?(a+b)/2:null;};
  causes.forEach(r=>{const m=mid(r.year,r.county);D.set(r.year+r.county+r.cause,{n:+r.deaths,rate:m?r.deaths/m*1e5:null});});
  return {D,years:[...new Set(causes.map(r=>r.year))],names:[...new Set(causes.map(r=>r.cause))]};}});
const CD=()=>{const g=dash.data('cause');return g.status==='ok'?g.data:null;};
dash.draw('cause-rows',el=>{const g=CD();if(!g){el.replaceChildren();return;}
  const y=g.years.at(-1),q=(c,k)=>g.D.get(y+c+k),tot=q(R1,'所有死因');
  const v=g.names.filter(k=>k!=='所有死因').map(k=>({k,a:q(R1,k),b:q(R2,k)})).sort((a,b)=>b.a.n-a.a.n).slice(0,10);
  const rt=x=>x.rate==null?'無資料':d3.format(',.1f')(x.rate);
  el.replaceChildren(...[...v.map((d,i)=>[`${i+1}. ${d.k}`,d.a,d.b]),['所有死因',tot,q(R2,'所有死因')]].map(([t,a,b],i)=>{const tr=document.createElement('tr'),L=i===10;tr.append(cell(t,L),cell(n0(a.n),L),cell((a.n/tot.n*100).toFixed(1)+'%',L),cell(rt(a),L),cell(rt(b),L));return tr;}));});
dash.draw('cause-pick',el=>{const g=CD();el.replaceChildren(...(g?g.names:[]).map(k=>new Option(k)));el.value=CA;el.onchange=()=>{CA=el.value;dash.draw('cause-trend');};});
dash.draw('cause-trend',el=>{const g=CD();if(!g){fail(el,'causes');return;}
  const ys=g.years.filter(y=>g.D.get(y+'全國'+CA).rate!=null);
  lines(el,ys,[R1,R2].map((c,i)=>({name:c,color:COL[i],v:ys.map(y=>g.D.get(y+c+CA)?.rate??null)})),{dp:1,zero:true,H:320,label:`${R1}與${R2}歷年${CA}死亡率`});});

// ---------- 下載 ----------
document.querySelectorAll('.tw-dl button').forEach(b=>b.addEventListener('click',()=>{const k=b.dataset.f,msg=document.getElementById('dl-msg'),d=k==='all'?rows():src(k);
  if(!d?.length){msg.textContent='這份資料目前無法下載。';return;}
  const head={county:'縣市',population:'人口數',elderly:'老人人口數',elderly_share:'老人比率',birth_rate:'粗出生率',death_rate:'粗死亡率',natural:'自然增加率',births:'當月出生數',price_income:'房價所得比',burden:'房貸負擔率',income_wan:'每戶年所得_萬元',life:'平均壽命',unemployment:'失業率',year:'年',period:'期間',rate:'失業率',quarter:'季',age:'年齡組起始歲',male:'男性',female:'女性',total:'全體',cause:'死因',deaths:'死亡人數',month:'月份',cpi:'CPI年增率',eatout:'外食費年增率'};
  const cols=Object.keys(d[0]),nm=c=>c.endsWith('_rank')?head[c.slice(0,-5)].replace('_萬元','')+'_名次':head[c]||c,q=v=>v==null?'':/[",\n]/.test(v)?`"${String(v).replace(/"/g,'""')}"`:v;
  const url=URL.createObjectURL(new Blob(['\ufeff'+[cols.map(nm),...d.map(r=>cols.map(c=>r[c]))].map(r=>r.map(q).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');
  a.href=url;a.download=b.querySelector('b').textContent+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);msg.textContent=`已下載「${b.querySelector('b').textContent}」，共 ${d.length} 列。`;}));
const tchips=document.querySelectorAll('[data-t]'),tdefs=document.querySelectorAll('[data-tdef]');
tchips.forEach(b=>b.addEventListener('click',()=>{TM=b.dataset.t;tchips.forEach(c=>c.setAttribute('aria-pressed',c===b));tdefs.forEach(d=>{d.hidden=d.dataset.tdef!==TM;});redraw('trend','trend-text');}));
show();

dash.start();

const chips=document.querySelectorAll('.tw-chip[data-m]'),defs=document.querySelectorAll('[data-def]'),sorts=document.querySelectorAll('.tw-sort');
chips.forEach(b=>b.addEventListener('click',()=>{M=b.dataset.m;chips.forEach(c=>c.setAttribute('aria-pressed',c===b));defs.forEach(d=>{d.hidden=d.dataset.def!==M;});redraw('mname','per','top','bottom','map','legend','rank');}));
sorts.forEach(b=>b.addEventListener('click',()=>{desc=S===b.dataset.s?!desc:true;S=b.dataset.s;sorts.forEach(c=>c.setAttribute('aria-pressed',c===b));redraw('rows');}));
document.querySelectorAll('#pick-x,#pick-y').forEach(s=>s.addEventListener('change',()=>redraw('scatter','r','rn')));
}

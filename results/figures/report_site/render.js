// 通用实验页渲染（2026-12-20）：读 pages.js 的 window.PAGES，画表格、条形、曲线、森林图、流程、俯视轨迹。
{
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// UI strings in both languages; window.LANG is set by index.html ('zh' default, 'en').
const STR={zh:{good:'✓ 通过',part:'◐ 部分',bad:'✕ 不通过',na:'◇ 无法判读',void:'— 作废/撤回',desc:'· 描述性',dashed:'虚线：',sep:'；',colon:'：',lp:'（',rp:'）',forest:' 森林图',logax:'（对数轴）',frames:' 帧，',
 loading:'加载飞行数据…',play:'▶ 回放',pause:'❚❚ 暂停',ptime:'回放时间',all:'全部轨迹',legSR:'腿成功率',alltraj:' 的全部飞行轨迹',reached:'到达',coll:'碰撞',nocoll:'未碰撞',
 lgRef:'教师一次飞行（参照）',lgEnd:'× 终点',lgOrd:'①–⑥ 目标顺序',lgStart:'▲ 起点',copy:'复制 CSV',copied:'已复制',copyFail:'复制失败',expdir:'实验目录',trap:'死在第一个障碍',yes:'是',no:'否',
 fsum:(h,a,b,c,d,e)=>`${h}：${a} 个目录，${b} 次飞行（计分 ${c}，到达 ${d}/${e} 段）`,
 fnote:'计分 = 0 是仿真器 Q0 故障，自动重飞，不计入成功率（主规则 exclude）。教师复核行（role=ref）不列。来源 <code>results/tables/&lt;实验目录&gt;/exclude/runs.csv</code>，开始时间来自 <code>results/deployment/&lt;实验目录&gt;/&lt;回合&gt;/meta.yaml</code>。',
 rows:n=>`：${n} 行`,src:'来源 ',stop:'。',group:'组',total:'合计',runs:k=>`（${k} 次）`,seedNote:'每格 = 到达段数 / 总段数 = 腿成功率（计分飞行次数），由逐次飞行数据现算。',
 s1:'1　实验目标',s2:'2　实验设计',item:'项',content:'内容',s3:'3　预期',s4:'4　实验数据',time:'测试时间',datanote:'数据说明',s56:'5–6　结果解释',ver:'解释版本',det:'详细版',pub:'对外版',
 s7:'7　在项目中的作用',s8:'8　可优化方向与可研究问题',untested:'未测',ptested:'部分已测',tested:'已测',appx:'附录　逐次 / 逐 run 数据',appxNote:'点击展开；每张表可复制为 CSV。',overview:'总览',
 FH:{episode:'回合',role:'角色',scored:'计分',reached:'到达',n_goals:'目标数',collision:'碰撞',min_clear_m:'最小离墙 m',wall_s:'飞行 s',started:'开始（月-日 时:分）',end_x:'终点 x',end_y:'终点 y',max_r:'离起点最远 m'}},
en:{good:'✓ pass',part:'◐ partial',bad:'✕ fail',na:'◇ unreadable',void:'— void / withdrawn',desc:'· descriptive',dashed:'Dashed: ',sep:'; ',colon:': ',lp:' (',rp:')',forest:' forest plot',logax:' (log axis)',frames:' frames, ',
 loading:'Loading flight data…',play:'▶ Replay',pause:'❚❚ Pause',ptime:'Replay time',all:'All tracks',legSR:'leg SR',alltraj:': all flight tracks',reached:'reached',coll:'collision',nocoll:'no collision',
 lgRef:'one teacher flight (reference)',lgEnd:'× end point',lgOrd:'①–⑥ goal order',lgStart:'▲ start',copy:'Copy CSV',copied:'Copied',copyFail:'Copy failed',expdir:'experiment directory',trap:'died at first obstacle',yes:'yes',no:'no',
 fsum:(h,a,b,c,d,e)=>`${h}: ${a} directories, ${b} flights (${c} scored, ${d}/${e} legs reached)`,
 fnote:'scored = 0 marks a simulator Q0 fault, re-flown automatically and not counted in the success rate (main rule: exclude). Teacher re-check rows (role=ref) are not listed. Source <code>results/tables/&lt;experiment directory&gt;/exclude/runs.csv</code>; start times from <code>results/deployment/&lt;experiment directory&gt;/&lt;episode&gt;/meta.yaml</code>.',
 rows:n=>`: ${n} rows`,src:'Source ',stop:'. ',group:'group',total:'total',runs:k=>` (${k} runs)`,seedNote:'Each cell = legs reached / total legs = leg success rate (number of scored flights), computed from the individual flights. ',
 s1:'1　Goal',s2:'2　Design',item:'Item',content:'Content',s3:'3　Expectation',s4:'4　Data',time:'When',datanote:'Data sources',s56:'5–6　Interpretation',ver:'Interpretation version',det:'Detailed',pub:'Public',
 s7:'7　Role in the project',s8:'8　Open directions and questions',untested:'not tested',ptested:'partly tested',tested:'tested',appx:'Appendix　Per-flight / per-run data',appxNote:'Click to expand; every table can be copied as CSV.',overview:'Overview',
 FH:{episode:'episode',role:'role',scored:'scored',reached:'reached',n_goals:'goals',collision:'collision',min_clear_m:'min. wall clearance m',wall_s:'flight s',started:'start (MM-DD hh:mm)',end_x:'end x',end_y:'end y',max_r:'farthest from start m'}}};
const _t=k=>STR[window.LANG==='en'?'en':'zh'][k];
const VB=new Proxy({},{get:(o,k)=>[{good:'v-good',part:'v-part',bad:'v-bad',na:'v-na',void:'v-na',desc:'v-na'}[k],_t(k)]});
const col=c=>c==='ink'?'var(--ink)':`var(--${c||'ref'})`;
const f=(v,d)=>d===0?Math.round(v).toLocaleString('en-US').replace(/,/g,' '):v.toFixed(d??3);
const FUT={done:'done',part:'done',no:'tag'};

function table(b){return `<div class="scroll"><table class="stack"><thead><tr>${b.head.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${
 b.rows.map(r=>`<tr>${r.map(c=>`<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`}

function bars(b){const m=b.max||1,pc=v=>Math.max(0,Math.min(100,v/m*100));
 return `<div class="rows">${b.rows.map(r=>`<div class="r"><span class="lab">${esc(r.l)}</span><div class="track">
 ${(b.refs||[]).map(x=>`<span class="refl" style="left:${pc(x.v)}%" data-tip="${esc(x.l)}"></span>`).join('')}
 <span class="hb" style="width:${pc(r.v)}%;background:${col(r.c)}" data-tip="${esc(r.l+_t('colon')+f(r.v,b.fmt)+(r.note?_t('lp')+r.note+_t('rp'):''))}"></span>
 ${r.lo!=null?`<span class="wh" style="left:${pc(r.lo)}%;width:${pc(r.hi)-pc(r.lo)}%"></span>`:''}</div>
 <span class="val">${f(r.v,b.fmt)}</span></div>`).join('')}</div>
 ${(b.refs||[]).length?`<p class="small">${_t('dashed')}${b.refs.map(x=>esc(x.l)).join(_t('sep'))}</p>`:''}${b.note?`<p class="small">${esc(b.note)}</p>`:''}`}

function forest(b,el){const[lo,hi]=b.range;const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('role','img');
 svg.setAttribute('aria-label',(b.title||'')+_t('forest'));el.appendChild(svg);
 const draw=()=>{const W=el.clientWidth||600,L=Math.min(190,W*.4),R=16,H=b.rows.length*32+34,x=v=>L+(v-lo)/(hi-lo)*(W-L-R);
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.style.width='100%';svg.style.height=H+'px';
  const ticks=[];for(let t=Math.ceil(lo*10)/10;t<=hi+1e-9;t+=(hi-lo)>0.9?0.2:0.1)ticks.push(+t.toFixed(2));
  svg.innerHTML=ticks.map(v=>`<line x1="${x(v)}" x2="${x(v)}" y1="6" y2="${H-24}" stroke="${v===0?'var(--mute)':'var(--line)'}" stroke-width="${v===0?1.5:1}"/><text x="${x(v)}" y="${H-6}" font-size="12" text-anchor="middle" opacity=".7">${v>0?'+':''}${v}</text>`).join('')
  +b.rows.map((r,i)=>{const y=18+i*32,c=col(r[4]);return `<text x="0" y="${y+4}" font-size="13">${esc(r[0])}</text>
  <line x1="${x(r[2])}" x2="${x(r[3])}" y1="${y}" y2="${y}" stroke="${c}" stroke-width="2.5" stroke-linecap="round"/>
  <circle cx="${x(r[1])}" cy="${y}" r="6" fill="${c}" stroke="var(--bg)" stroke-width="2"/>
  <rect x="${L}" y="${y-13}" width="${W-L-R}" height="26" fill="transparent" data-tip="${esc(`${r[0]}${_t('colon')}${r[1]>0?'+':''}${r[1].toFixed(2)} [${r[2].toFixed(2)}, ${r[3].toFixed(2)}]`)}"/>`}).join('')};
 const ro=new ResizeObserver(draw);ro.observe(el)}

function curve(b,el){const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('role','img');svg.setAttribute('aria-label',b.title);el.appendChild(svg);
 const pts=b.series.flatMap(s=>s.p),xs=pts.map(p=>p[0]),ys=pts.flatMap(p=>[p[1]-(p[2]||0),p[1]+(p[2]||0)]).concat((b.refs||[]).map(r=>r.v));
 const x0=Math.log(Math.min(...xs)*.85),x1=Math.log(Math.max(...xs)*1.15),y0=0,y1=Math.max(...ys)*1.1;
 const draw=()=>{const W=el.clientWidth||600,H=Math.min(340,Math.max(240,W*.5)),L=48,R=14,T=12,B=40,X=v=>L+(Math.log(v)-x0)/(x1-x0)*(W-L-R),Y=v=>T+(1-(v-y0)/(y1-y0))*(H-T-B);
  svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.style.width='100%';svg.style.height=H+'px';
  const yt=[];for(let t=0;t<=y1;t+=y1>1?.25:.1)yt.push(+t.toFixed(2));
  svg.innerHTML=yt.map(t=>`<line x1="${L}" x2="${W-R}" y1="${Y(t)}" y2="${Y(t)}" stroke="var(--line)"/><text x="${L-6}" y="${Y(t)+4}" font-size="12" text-anchor="end" opacity=".7">${t}</text>`).join('')
  +[...new Set(xs)].map(v=>`<text x="${X(v)}" y="${H-B+18}" font-size="12" text-anchor="middle" opacity=".7">${v>=1000?(v/1000).toFixed(v<10000?1:0)+'k':v}</text>`).join('')
  +`<text x="${(L+W-R)/2}" y="${H-4}" font-size="12" text-anchor="middle" opacity=".7">${esc(b.xlab)}${_t('logax')}</text>`
  +(b.refs||[]).map(r=>`<line x1="${L}" x2="${W-R}" y1="${Y(r.v)}" y2="${Y(r.v)}" stroke="${col(r.c)}" stroke-dasharray="5 4" opacity=".7"/><text x="${W-R}" y="${Y(r.v)-5}" font-size="12" text-anchor="end" fill="${col(r.c)}">${esc(r.l)}</text>`).join('')
  +b.series.map(s=>`<polyline points="${s.p.map(p=>X(p[0])+','+Y(p[1])).join(' ')}" fill="none" stroke="${col(s.c)}" stroke-width="2"/>`
   +s.p.map(p=>`<line x1="${X(p[0])}" x2="${X(p[0])}" y1="${Y(p[1]-(p[2]||0))}" y2="${Y(p[1]+(p[2]||0))}" stroke="${col(s.c)}" stroke-width="1.5"/><circle cx="${X(p[0])}" cy="${Y(p[1])}" r="5" fill="${col(s.c)}" stroke="var(--bg)" stroke-width="2" data-tip="${esc(`${s.n}${_t('colon')}${p[0]}${_t('frames')}${p[1].toFixed(3)} ± ${(p[2]||0).toFixed(3)}`)}"/>`).join('')
   +`<text x="${X(s.p.at(-1)[0])+8}" y="${Y(s.p.at(-1)[1])+4}" font-size="12" fill="${col(s.c)}">${esc(s.n)}</text>`).join('')};
 const ro=new ResizeObserver(draw);ro.observe(el)}

function flow(b){return `<div class="flow">${b.steps.map((t,i)=>`<div class="st"><b>${i+1}</b><span>${esc(t)}</span></div>`).join('<div class="arr">→</div>')}</div>`}

const CACHE={};
async function getSet(n){if(!CACHE[n])CACHE[n]=fetch(`data/${n}.json`).then(r=>r.json());return CACHE[n]}
const REF={ea:'teacher',c1:'g1_teacher',c2:'c2_teacher'};
async function traj(b,el){el.innerHTML=`<p class="small">${_t('loading')}</p>`;const D=await getSet(b.set),T=D.tasks[b.task];
 const flat=g=>(D.groups[g]?.cells||[]).flatMap(c=>c.flights.map(f=>({...f,exp:c.exp})));
 const xs=D.boxes.flatMap(q=>[q[0],q[0]+q[2]]),ys=D.boxes.flatMap(q=>[q[1],q[1]+q[3]]);
 const x0=Math.min(...xs)-.5,x1=Math.max(...xs)+.5,y0=Math.min(...ys)-.5,y1=Math.max(...ys)+.5,wide=(x1-x0)/(y1-y0)>2.2,s=wide?(x1-x0)/70:(x1-x0)/40;
 const P=t=>t.map(p=>`${p[0].toFixed(2)},${(-p[1]).toFixed(2)}`).join(' ');
 const ref=flat(REF[b.task])[0];
 const base=D.boxes.map(q=>`<rect x="${q[0]}" y="${-(q[1]+q[3])}" width="${q[2]}" height="${q[3]}" fill="var(--wall)"/>`).join('')
  +(ref?`<polyline points="${P(ref.track)}" fill="none" stroke="var(--ref)" stroke-width="${.09*s*2}" stroke-dasharray="${.3*s*2} ${.2*s*2}"/>`:'')
  +T.goals.map((g,i)=>`<circle cx="${g[0]}" cy="${-g[1]}" r="${.42*s*1.6}" fill="var(--bg)" stroke="currentColor" stroke-width="${.07*s*1.6}"/><text x="${g[0]}" y="${-g[1]+.18*s*1.6}" font-size="${.5*s*1.6}" text-anchor="middle" font-weight="600">${i+1}</text>`).join('')
  +`<path d="M${-.35*s*1.6} ${.35*s*1.6}L0 ${-.45*s*1.6}L${.35*s*1.6} ${.35*s*1.6}z" fill="currentColor"/>`
  +(b.trap?`<circle cx="${b.trap[0]}" cy="${-b.trap[1]}" r="1.3" fill="none" stroke="var(--warn)" stroke-width=".1" stroke-dasharray=".35 .2"/>`:'');
 const vb=`${x0} ${-y1} ${x1-x0} ${y1-y0}`;
 const panels=b.panels.map(([g,t,c])=>{const fl=flat(g),n=fl.reduce((a,f)=>a+f.n,0),sr=n?fl.reduce((a,f)=>a+f.reached,0)/n:NaN;return{g,t,c,fl,sr}});
 el.innerHTML=`<div class="ctrls"><button class="play">${_t('play')}</button><input type="range" class="ts" min="0" max="1" value="1" aria-label="${_t('ptime')}"><span class="small tl2">${_t('all')}</span></div>
 <div class="panels${wide?' one':''}">${panels.map((p,i)=>`<div class="panel"><h4><span>${esc(p.t)}</span><span class="small">${_t('legSR')} ${isNaN(p.sr)?'—':p.sr.toFixed(3)} · n=${p.fl.length}</span></h4>
 <svg viewBox="${vb}" role="img" aria-label="${esc(p.t+_t('alltraj'))}">${base}
 <g class="ln" stroke="${col(p.c)}" fill="none" stroke-width="${.11*s*1.6}" stroke-opacity=".55">${p.fl.map(f=>`<polyline points="${P(f.track)}"/>`).join('')}</g>
 <g class="en">${p.fl.map(f=>{const e=f.track.at(-1),k=.28*s*1.6;return `<path d="M${e[0]-k} ${-e[1]-k}l${2*k} ${2*k}m0 ${-2*k}l${-2*k} ${2*k}" stroke="${col(p.c)}" stroke-width="${.14*s*1.6}"/><circle cx="${e[0]}" cy="${-e[1]}" r="${.6*s*1.6}" fill="transparent" data-tip="${esc(`${f.exp} ${f.ep}｜${_t('reached')} ${f.reached}/${f.n}｜${f.collision?_t('coll'):_t('nocoll')}｜${isNaN(f.wall_s)?'':f.wall_s.toFixed(0)+' s'}`)}"/>`}).join('')}</g>
 <g class="hd" fill="${col(p.c)}"></g></svg></div>`).join('')}</div>
 <div class="legend" style="margin-top:8px"><span><i style="background:var(--ref)"></i>${_t('lgRef')}</span><span>${_t('lgEnd')}</span><span>${_t('lgOrd')}</span><span>${_t('lgStart')}</span></div>
 ${b.cap?`<p class="small">${esc(b.cap)}</p>`:''}`;
 const G=[...el.querySelectorAll('.panel')].map((d,i)=>({ln:[...d.querySelectorAll('.ln polyline')],en:d.querySelector('.en'),hd:d.querySelector('.hd'),fl:panels[i].fl}));
 const TM=Math.max(1,...panels.flatMap(p=>p.fl.map(f=>f.track.length)))*.5,sl=el.querySelector('.ts'),lab=el.querySelector('.tl2'),btn=el.querySelector('.play');sl.max=TM;sl.value=TM;sl.step=.5;
 const render=t=>{const k=Math.floor(t/.5),full=t>=TM;G.forEach(g=>{g.fl.forEach((f,j)=>g.ln[j].setAttribute('points',P(f.track.slice(0,Math.max(1,k+1)))));
  g.en.style.display=full?'':'none';g.hd.innerHTML=full?'':g.fl.map(f=>{const p=f.track[Math.min(k,f.track.length-1)];return `<circle cx="${p[0]}" cy="${-p[1]}" r="${.3*s*1.6}"/>`}).join('')});
  lab.textContent=full?_t('all'):`t = ${t.toFixed(0)} s`};
 let raf=0;const stop=()=>{cancelAnimationFrame(raf);raf=0;btn.textContent=_t('play')};
 sl.oninput=()=>{stop();render(+sl.value)};
 btn.onclick=()=>{if(raf){stop();return}if(matchMedia('(prefers-reduced-motion: reduce)').matches){render(TM);return}
  let t=+sl.value>=TM?0:+sl.value;const t0=performance.now()-t/8*1000;btn.textContent=_t('pause');
  const step=now=>{t=(now-t0)/1000*8;if(t>=TM){render(TM);sl.value=TM;stop();return}render(t);sl.value=t;raf=requestAnimationFrame(step)};raf=requestAnimationFrame(step)}}

function block(b,host){const d=document.createElement('div');if(b.h)d.insertAdjacentHTML('beforeend',`<h3>${esc(b.h)}</h3>`);host.appendChild(d);
 const t=b.type;if(t==='table')d.insertAdjacentHTML('beforeend',table(b));else if(t==='bars')d.insertAdjacentHTML('beforeend',bars(b));
 else if(t==='p')d.insertAdjacentHTML('beforeend',`<p>${esc(b.html)}</p>`);else if(t==='flow')d.insertAdjacentHTML('beforeend',flow(b));
 else if(t==='video')d.insertAdjacentHTML('beforeend',`<figure><video src="${esc(b.src)}" controls muted playsinline preload="metadata"></video><figcaption>${esc(b.cap)}</figcaption></figure>`);
 else{const c=document.createElement('div');d.appendChild(c);if(t==='forest')forest(b,c);else if(t==='curve')curve(b,c);else if(t==='traj')traj(b,c);else if(t==='seeds')seeds(b,c)}}


// —— 附录与逐种子表（数据：data/flights.json、data/appx.json，由 kd_uav/eval/report_site_appx.py 生成）——
const getJ=n=>{if(!CACHE[n])CACHE[n]=fetch(`data/${n}.json`).then(r=>r.json());return CACHE[n]};
const csvOf=(head,rows)=>[head,...rows].map(r=>r.map(c=>{c=c==null?'':String(c);return /[",\n]/.test(c)?`"${c.replace(/"/g,'""')}"`:c}).join(',')).join('\n');
function copyBtn(el,head,rows,name){const b=document.createElement('button');b.textContent=_t('copy');b.className='cp';
 b.onclick=async ev=>{ev.preventDefault();ev.stopPropagation();try{await navigator.clipboard.writeText(csvOf(head,rows));b.textContent=_t('copied')}catch(e){b.textContent=_t('copyFail')}setTimeout(()=>b.textContent=_t('copy'),1500)};
 (el.querySelector('summary')||el).appendChild(b)}
const RE=p=>new RegExp('^('+p.join('|')+')$');
async function flightsAppx(b,host,trap){const F=await getJ('flights'),re=RE(b.flights),es=Object.keys(F.exps).filter(e=>re.test(e));
 const FH=_t('FH'),head=[_t('expdir'),...F.head.map(h=>FH[h]||h)];if(trap)head.push(_t('trap'));
 const rows=es.flatMap(e=>F.exps[e].filter(r=>r[1]==='eval').map(r=>{const o=[e,...r];if(trap)o.push(r[9]==null?'':(Math.hypot(r[9]-trap[0],r[10]-trap[1])<1&&r[11]<3.5?_t('yes'):_t('no')));return o}));
 const sc=rows.filter(r=>r[3]===1);
 const d=document.createElement('details');d.innerHTML=`<summary>${esc(_t('fsum')(b.h,es.length,rows.length,sc.length,sc.reduce((a,r)=>a+r[4],0),sc.reduce((a,r)=>a+r[5],0)))}</summary>
 <p class="small">${_t('fnote')}</p>
 <div class="scroll"><table class="appx"><thead><tr>${head.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr${r[3]?'':' class="un"'}>${r.map(c=>`<td>${c==null?'':esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
 host.appendChild(d);copyBtn(d,head,rows,b.h)}
async function tabAppx(b,host){const A=await getJ('appx'),t=A[b.key];if(!t)return;
 const d=document.createElement('details');const cellTx=c=>window.LANG==='en'?String(c).replace(/（([\d ]+) 步）/,' ($1 steps)'):c;
 d.innerHTML=`<summary>${esc(b.h+_t('rows')(t.rows.length))}</summary><p class="small">${_t('src')}<code>${esc(t.src)}</code>${b.note?_t('stop')+esc(b.note):''}</p>
 <div class="scroll"><table class="appx"><thead><tr>${t.head.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${t.rows.map(r=>`<tr>${r.map(c=>`<td>${esc(cellTx(c))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
 host.appendChild(d);copyBtn(d,t.head,t.rows.map(r=>r.map(cellTx)),b.h)}
async function seeds(b,el){const F=await getJ('flights'),S=b.seeds||[0,1,2,3];
 const cell=e=>{const r=(F.exps[e]||[]).filter(x=>x[1]==='eval'&&x[2]===1);if(!F.exps[e])return null;const a=r.reduce((s,x)=>s+x[3],0),n=r.reduce((s,x)=>s+x[4],0);return{a,n,k:r.length}};
 const rows=b.rows.map(([l,pat,ss])=>{const cs=(ss||S).map(s=>cell(pat.replace('{}',s)));const ok=cs.filter(Boolean),a=ok.reduce((s,c)=>s+c.a,0),n=ok.reduce((s,c)=>s+c.n,0);
  return [l,...S.map(s=>{const i=(ss||S).indexOf(s),c=i<0?null:cs[i];return c?`${c.a}/${c.n} = ${(c.n?c.a/c.n:0).toFixed(2)}${_t('runs')(c.k)}`:'—'}),n?`${a}/${n} = ${(a/n).toFixed(3)}`:'—']});
 el.insertAdjacentHTML('beforeend',table({head:[_t('group'),...S.map(s=>'s'+s),_t('total')],rows}));
 el.insertAdjacentHTML('beforeend',`<p class="small">${_t('seedNote')}${b.note?esc(b.note):''}</p>`)}
window.renderPage=P0=>{const v=document.getElementById('v-gen');
 const P=(window.LANG==='en'&&window.PAGES_EN||[]).find(x=>x.id===P0.id)||P0;
 const L=[...window.PAGES];L.splice(L.findIndex(x=>x.code==='E19'),0,{id:'e18',code:'E18'});
 const i=L.indexOf(P0),prev=L[i-1],next=L[i+1];
 v.innerHTML=`<div class="band"><div class="wrap">
 <p class="small">${esc(P.code)} · ${esc(P.ref)} · ${esc(P.date)} · <span class="badge ${VB[P.v][0]}">${VB[P.v][1]}</span></p>
 <h1>${esc(P.title)}</h1><div class="kf">${P.kf.map(k=>`<div><b>${esc(k[0])}</b><span>${esc(k[1])}</span></div>`).join('')}</div>
 <figure id="g-fig">${P.fig.title?`<figcaption style="margin:0 0 8px">${esc(P.fig.title)}</figcaption>`:''}</figure></div></div>
 <div class="band" style="padding-top:0"><div class="wrap">
 <div class="sec"><h2>${_t('s1')}</h2><p>${esc(P.goal)}</p></div>
 <div class="sec"><h2>${_t('s2')}</h2>${table({head:[_t('item'),_t('content')],rows:P.design})}</div>
 <div class="sec"><h2>${_t('s3')}</h2><p>${esc(P.expect)}</p></div>
 <div class="sec"><h2>${_t('s4')}</h2><h3>${_t('time')}</h3><p>${esc(P.time)}</p><div id="g-data"></div>
 <h3>${_t('datanote')}</h3><ul class="small">${P.src.map(x=>`<li><code>${esc(x)}</code></li>`).join('')}</ul></div>
 <div class="sec"><h2>${_t('s56')}</h2><div class="seg" role="radiogroup" aria-label="${_t('ver')}">
 <input type="radio" name="gver" id="gver-d" value="d" checked><label for="gver-d">${_t('det')}</label><input type="radio" name="gver" id="gver-p" value="p"><label for="gver-p">${_t('pub')}</label></div>
 <div id="g-d"><ul>${P.detail.map(x=>`<li>${x}</li>`).join('')}</ul></div><div id="g-p" hidden>${P.pub.map(x=>`<p>${esc(x)}</p>`).join('')}</div></div>
 <div class="sec"><h2>${_t('s7')}</h2><ul>${P.role.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>
 <div class="sec"><h2>${_t('s8')}</h2><ol>${P.future.map(x=>`<li>${esc(x[0])}${x[1]==='no'?`<span class="tag">${_t('untested')}${x[2]?_t('colon')+esc(x[2]):''}</span>`:` <span class="done">→ ${x[1]==='part'?_t('ptested'):_t('tested')}${x[2]?_t('colon')+esc(x[2]):''}</span>`}</li>`).join('')}</ol></div>
 ${(P.appx||[]).length?`<div class="sec"><h2>${_t('appx')}</h2><p class="small">${_t('appxNote')}</p><div id="g-appx"></div></div>`:""}
 <div class="pager">${prev?`<a href="#${prev.id}">← ${esc(prev.code)}</a>`:'<span></span>'}<a href="#overview">${_t('overview')}</a>${next?`<a href="#${next.id}">${esc(next.code)} →</a>`:'<span></span>'}</div>
 </div></div>`;
 // P.detail 是本文件作者写的 HTML（含 <b>），不来自数据
 block(P.fig,v.querySelector('#g-fig'));const host=v.querySelector('#g-data');P.data.forEach(b=>block(b,host));
 const ah=v.querySelector('#g-appx');(P.appx||[]).forEach(b=>{const w=document.createElement('div');ah.appendChild(w);b.flights?flightsAppx(b,w,b.trap):tabAppx(b,w)});
 v.querySelectorAll('input[name=gver]').forEach(r=>r.addEventListener('change',()=>{v.querySelector('#g-d').hidden=r.value!=='d';v.querySelector('#g-p').hidden=r.value!=='p'}))};
}

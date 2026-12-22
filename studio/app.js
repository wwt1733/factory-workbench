'use strict';
const $ = s => document.querySelector(s);
const OFF = window.WORKBENCH_OFFLINE;
const COLORS = ['#a7d6c4','#c9d4fb','#f7bf8e','#d4e68d','#97cde3'];
const DEPOTS = {GZ:'广州', FS:'佛山', SZ:'深圳'};
const NAMES = {on_time:'准时足量',late:'迟到补齐',partial:'部分签收',missing:'未签收'};
const PROMPTS = ['综合复核', '检查质检风险', '仓库履约', '到期订单缺口'];
const esc = x => String(x).replace(/[&<>"']/g,t=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[t]));
const pct = v => (v*100).toFixed(1)+'%';
const table = (heads,rows) => '<div class="scroll"><table><thead><tr>'+heads.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
const options = (list,v) => list.map(([id,text])=>`<option value="${esc(id)}" ${id==v?'selected':''}>${esc(text)}</option>`).join('');
const cards = rows => '<div class="cards">'+rows.map(([name,num,desc])=>`<div class="card"><div class="label">${name}</div><strong>${num}</strong><p>${desc}</p></div>`).join('')+'</div>';
let schedule,qualityData,variant='optimized',down=12,priority=4,day=32,focusLot,req=0,records=[];
const period = () => '<label>观察日<select id="day">'+options([10,18,25,32,40].map(x=>[x,'第 '+x+' 天']),day)+'</select></label>';
const errored = e=>{$('#message').textContent=e.message || String(e);};
async function api(path,body){
  const r=await fetch('/api/'+path,body?{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}:{});
  if(!r.ok){let data=await r.json();throw Error(typeof data.detail==='string'?data.detail:'输入有误，请核对所选条件');}
  return r.json();
}
function header(index,en,name,desc,controls){
  $('#eyebrow').textContent='0'+index+'   /   '+en;
  $('#title').textContent=name;
  $('#desc').textContent=desc;
  $('#controls').innerHTML=controls;
}
function drawPlan(result){
  const b=result.baseline, o=result.optimized, data=result[variant], orders=result.scenario.orders;
  const max=Math.ceil(Math.max(b.span,o.span,22+down)/5)*5;
  const station={CUT:'下料',CNC:'加工',QA:'质检'};
  const block=(a,b,txt,color,title)=>`<div class="slot ${color?'':'down'}" style="left:${100*a/max}%;width:${100*(b-a)/max}%;${color?'background:'+color:''}" title="${esc(title)}" aria-label="${esc(title)}">${txt}</div>`;
  const chart=Object.entries(station).map(([m,name])=>{
    const slots=data.tasks.filter(t=>t.machine===m).map(t=>block(t.start,t.end,t.order.slice(-2),COLORS[orders.findIndex(i=>i.id===t.order)],t.order+'  '+name+'  '+t.start+'–'+t.end+' 分')).join('');
    return `<div class="lane"><b>${name}</b><div class="track">${slots}${m==='CNC'&&down?block(22,22+down,'修',null,'检修 22–'+(22+down)+' 分'):''}</div></div>`;
  }).join('');
  const legend=orders.map((o,i)=>`<span><i class="dot" style="background:${COLORS[i]}"></i>${o.id}</span>`).join('')+'<span><i class="dot down"></i>设备检修</span>';
  const detail=orders.map(t=>[t.id,t.weight,t.due,`<b class="${data.delay[t.id]?'warn':'ok'}">${data.delay[t.id]||'准时'}</b>`]);
  const diff = b.weighted-o.weighted;
  $('#view').innerHTML=cards([['加权延误',data.weighted+' 分','每单延误分钟数 × 订单权重'],['准时订单',data.on_time+' / '+orders.length,'按末道工序完成时间计算'],['完工耗时',data.span+' 分','从开工到最后一单完工'],['优化前后差值',diff+' 分','原排程与优化排程的加权延误差']])+`
    <div class="grid"><article><div class="row"><h2>工位时间线</h2><div class="switch">
    <button data-mode="baseline" class="${variant==='baseline'?'on':''}">按录入顺序</button>
    <button data-mode="optimized" class="${variant==='optimized'?'on':''}">按交期优化</button></div></div>
    <div class="chart"><div class="axis"><b>分钟</b><div class="ticks">${[0,1,2,3,4,5].map(i=>'<span>'+max*i/5+'</span>').join('')}</div></div>${chart}</div>
    <div class="legend">${legend}</div><details><summary>查看全部 ${data.tasks.length} 道工序</summary>${table(['工单','工序','工位','开始','结束'],data.tasks.map(t=>[t.order,t.step+1,station[t.machine],t.start,t.end]))}</details></article>
    <article><h2>工单交期</h2><p>时间单位为分钟，权重越高越优先。</p>${table(['工单','权重','交期','延误'],detail)}
    <div class="note">${down?'加工工位在第 22 分钟停机，检修 '+down+' 分钟。':'当前没有检修。'}已核对机台冲突与工序先后。</div></article></div>
    <article><div class="row"><h2>两种排法，结果如何？</h2><span class="chip">${result.status==='OPTIMAL'?'求解器已证明最优':'限时可行解'}</span></div>
    <p>加权延误从 ${b.weighted} 变为 ${o.weighted} 分，最后完工时间从 ${b.span} 变为 ${o.span} 分。优化先考虑加权延误，在同等延误下再尽早完工。</p></article>`;
  document.querySelectorAll('[data-mode]').forEach(x=>x.onclick=()=>{variant=x.dataset.mode;drawPlan(result);});
}
async function plan(n){
  header(1,'SCHEDULING','车间排产','调整加工工位的停机时长和急单权重，查看交期变化。',
    '<label>检修时间<select id="down">'+options([0,12,24].map(x=>[x,x+' 分钟']),down)+'</select></label>'+
    '<label>WO-43 权重<select id="weight">'+options([1,4,8].map(x=>[x,x+' 倍']),priority)+'</select></label>');
  $('#down').onchange=e=>{down=+e.target.value;load();};
  $('#weight').onchange=e=>{priority=+e.target.value;load();};
  if(OFF){drawPlan(OFF.plans[down+'-'+priority]);return;}
  if(!schedule)schedule=await api('plans');
  let res=schedule;
  if(down!==12 || priority!==4){
    const sc=structuredClone(schedule.scenario);
    sc.maintenance=down?[{machine:'CNC',start:22,end:22+down}]:[];
    sc.orders[2].weight=priority;
    res=await api('plans',sc);
  }
  if(n===req)drawPlan(res);
}
async function quality(n){
  header(2,'QUALITY','批次质检','随机森林对模拟批次排序。先看漏检与误报的代价，再决定复检范围。','<a class="btn" href="#review">进入人工复核 →</a>');
  qualityData=qualityData||OFF?.quality||await api('quality');
  if(n!==req)return;
  const s=qualityData,t=s.chosen;
  const rows=[s.baseline,t].map((v,i)=>[i?'验证集选定':'默认',pct(v.threshold),v.fp,v.fn,v.cost]);
  const rank=Math.max(.001,...s.importance.map(i=>i.drop));
  const bars=s.importance.map(v=>`<div class="row"><span>${v.name}</span><b>${v.drop.toFixed(4)}</b></div><div class="bar"><div class="fill" style="width:${Math.max(0,v.drop/rank*100)}%"></div></div>`).join('');
  $('#view').innerHTML=cards([['复检线',pct(t.threshold),'用验证集选择，测试集只打分'],['待复检',t.flagged+' / '+s.holdout,'测试集中超过或达到复检线的批次'],['召回率',pct(t.recall),'检出 '+t.tp+' 个，漏检 '+t.fn+' 个'],['精确率',pct(t.precision),'每个预警的命中比例']])+`
    <div class="grid"><div><article><h2>阈值如何影响结果</h2>${table(['策略','阈值','误报','漏检','代价'],rows)}
    <div class="note">本例假设漏检 1 批的代价为误报 1 批的 5 倍。实际使用前需要重新估算。</div></article>
    <article><h2>优先核查的批次</h2><p>选择一行送入复核台。分数仅用于排序。</p>
    ${table(['批次','风险分','尺寸偏差','振动强度','操作'],s.lots.slice(0,6).map(l=>[l.id,pct(l.probability),l.values.offset,l.values.vibration,'<button data-id="'+l.id+'">复核</button>']))}</article></div>
    <article><h2>哪些特征影响预测？</h2><p>打乱一列后，验证集平均精确率的下降值。</p><br>${bars}
    <p>训练、验证、测试按时间切分，数量分别为 ${s.train}、${s.validation}、${s.holdout}。置换结果反映模型依赖程度，不能证明故障原因。</p></article></div>`;
  document.querySelectorAll('[data-id]').forEach(x=>x.onclick=()=>{focusLot=x.dataset.id;location.hash='review';});
}
async function delivery(n){
  header(3,'DELIVERY','交付分析','一张订单只计一次。对比三个模拟仓的到期交付，再下钻到原始单据。',period()+'<a class="btn" id="csv" href="/api/export?day='+day+'">导出当日全量 CSV ↓</a>');
  $('#day').onchange=e=>{day=+e.target.value;load();};
  const d=OFF?OFF.orders[day]:await api('deliveries?day='+day);
  if(n!==req)return;
  if(OFF){$('#csv').href='data:text/csv;charset=utf-8,'+encodeURIComponent('\uFEFF'+OFF.csv[day]);$('#csv').download='otif-'+day+'.csv';}
  const t=d.total;
  $('#view').innerHTML=cards([['准时足量率',t.rate+'%','以订单为分母计算 OTIF'],['到期订单',t.orders,'已剔除取消和未到期订单'],['迟到补齐',t.late,'承诺日之后才全部到货'],['到期时缺口',t.gap+' 件','包含后续已补齐的数量']])+`
    <div class="grid"><article><h2>到期订单分布</h2>${table(['仓库','准时','迟到','部分','未签收','订单数'],Object.entries(d.depots).map(([k,v])=>[DEPOTS[k],v.on_time,v.late,v.partial,v.missing,v.orders]))}
    <p>按观察日取可见的最新事件版本。后续更正不回填到早期快照。</p></article>
    <article><h2 class="cardhead">各仓准时足量率</h2>${Object.entries(d.depots).map(([k,v])=>`<div class="row"><span>${DEPOTS[k]}</span><b>${v.rate}%</b></div><div class="bar"><div class="fill" style="width:${v.rate}%"></div></div>`).join('')}</article></div>
    <article><div class="row"><h2 id="rowcount">订单明细</h2><div class="actions"><select id="depot" aria-label="仓库">${options([['all','全部仓库'],...Object.entries(DEPOTS)])}</select><select id="outcome" aria-label="交付状态">${options([['all','全部状态'],...Object.entries(NAMES)])}</select></div></div><div id="orders"></div></article>`;
  function filter(){
    const a=$('#depot').value,b=$('#outcome').value;
    const found=d.rows.filter(r=>(a==='all'||r.depot===a)&&(b==='all'||r.outcome===b));
    $('#rowcount').textContent='订单明细（'+found.length+'）';
    $('#orders').innerHTML=table(['单号','仓库','承诺日','订购','准时签收','累计签收','到期缺口','状态'],found.map(r=>[r.id,DEPOTS[r.depot],r.promised_day,r.ordered,r.timely,r.received,r.due_gap,NAMES[r.outcome]]));
    $('#orders .scroll').style.maxHeight='355px';
  }
  $('#depot').onchange=filter;$('#outcome').onchange=filter;filter();
}

const statusNames={accepted:'已采纳',rejected:'已退回',pending:'待复核',clarify:'待澄清'};
function showReviews(){
  $('#history').innerHTML=records.length?records.map(x=>`
    <div class="review"><div class="row"><b>${esc(x.query)}</b><span class="chip">${statusNames[x.state]}</span></div>
    <p>${esc(x.text)}</p>
    <div class="trace">${esc(x.engine)} / ${esc(x.trace.join(' → '))}</div>
    ${x.state==='pending'?`<form class="stack" data-id="${x.id}" data-v="${x.version}" style="margin-top:12px"><label>复核意见<input name="note" maxlength="120" required placeholder="例如，先核对检测仪读数"></label>
    <div class="actions"><button type="submit" value="accepted" class="primary">采纳建议</button><button type="submit" value="rejected">退回</button></div></form>`:
    x.note?`<p>复核意见　${esc(x.note)}</p>`:''}</div>`).join(''):'<div class="note">选择批次和问题，运行一次工具流程。</div>';
  document.querySelectorAll('#history form').forEach(form=>form.onsubmit=async event=>{
    event.preventDefault();
    const id=form.dataset.id;
    const d={note:form.elements.note.value.trim(),state:event.submitter?.value||'accepted',version:+form.dataset.v};
    if(!d.note){errored(Error('请填写复核意见'));return;}
    $('#message').textContent='';
    try{
      if(OFF){Object.assign(records.find(x=>x.id===id),d,{version:d.version+1});}
      else{await api('reviews/'+id+'/decision',d);records=await api('reviews');}
      if($('#history'))showReviews();
    }catch(e){if($('#history'))errored(e);}
  });
}
async function review(n){
  header(4,'REVIEW','人工复核','先由工具提供证据，再由人记录判断。不会触发任何设备操作。',period());
  qualityData=qualityData||OFF?.quality||await api('quality');
  if(!OFF)records=await api('reviews');
  if(n!==req)return;
  const lots=OFF?qualityData.lots.slice(0,6):qualityData.lots;
  $('#view').innerHTML=`<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(min(370px,100%),1fr))">
    <article><h2 class="cardhead">选择证据范围</h2><form class="stack" id="reviewform">
    <label>批次<select id="batch">${options(lots.map(x=>[x.id,x.id+'　风险分 '+pct(x.probability)]),focusLot)}</select></label>
    <label>复核问题${OFF?'<select id="query">'+options(PROMPTS.map(p=>[p,p]))+'</select>':'<input id="query" maxlength="180" required value="综合复核" list="suggestions"><datalist id="suggestions">'+PROMPTS.map(p=>'<option value="'+p+'"></option>').join('')+'</datalist>'}</label>
    <button class="primary" type="submit">${OFF?'回放工具结果':'生成复核建议'}</button></form>
    <div class="note">${OFF?'离线回放使用预先计算的结果，复核记录仅保留到刷新页面为止。':'只查询模拟批次与仓库指标。请勿输入私人信息，最近 30 条记录可在此查看。'}</div></article>
    <article><h2>证据与意见</h2><div id="history"></div></article></div>`;
  showReviews();
  let token;
  $('#day').onchange=e=>{day=+e.target.value;token=null;};
  $('#reviewform').oninput=()=>{token=null;};
  $('#reviewform').onsubmit=async e=>{
    e.preventDefault();
    const btn=e.target.querySelector('button');
    btn.disabled=true;$('#message').textContent='';
    const q=$('#query').value.trim();focusLot=$('#batch').value;
    try{
      if(OFF){
        const row=OFF.answers[[focusLot,day,PROMPTS.indexOf(q)].join('-')];
        records.unshift({...row,id:'local'+records.length,version:1});
      } else {
        token=token||crypto.randomUUID();
        await api('reviews',{query:q,lot_id:focusLot,day,token});
        token=null;records=await api('reviews');
      }
      if(n===req)showReviews();
    }catch(err){if(n===req)errored(err);}finally{btn.disabled=false;}
  };
}
async function load(){
  const n=++req, views={plan,delivery,quality,review};
  let key=location.hash.slice(1);
  if(!Object.hasOwn(views,key))key='plan';
  document.querySelectorAll('nav a').forEach(a=>{a.classList.toggle('on',a.hash==='#'+key);if(a.classList.contains('on'))a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  $('#mode').textContent=OFF?'模拟数据 / 离线回放':'模拟数据 / 本地计算';
  $('#message').textContent='';
  $('#view').innerHTML='<p>正在计算…</p>';
  try{await views[key](n);}catch(e){
    if(n===req){errored(e);$('#view').innerHTML='<button id="retry">重新加载</button>';$('#retry').onclick=load;}
  }
}
window.addEventListener('hashchange',load);load();

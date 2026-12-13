let bars=[];
let lastHistory=null;
let lastFund=null;
const avg=(a,i,k)=>i>=k-1?a.slice(i-k+1,i+1).reduce((s,r)=>s+r[4],0)/k:null;

function draw(){
  const c=$('chart'),d=bars.slice(-Number(v('range'))),w=1100,h=420,left=65,right=20,top=20,bottom=310;
  c.setAttribute('viewBox',`0 0 ${w} ${h}`);
  let start=bars.length-d.length;
  let values=d.flatMap((r,j)=>[r[2],r[3],...[5,20,60].map(k=>avg(bars,start+j,k)).filter(x=>x!==null)]);
  let mn=Math.min(...values),mx=Math.max(...values),span=mx-mn||1;
  let y=p=>bottom-(p-mn)/span*(bottom-top),dx=(w-left-right)/d.length,x=i=>left+(i+.5)*dx,vm=Math.max(1,...d.map(r=>r[5]));
  let s='';
  for(let i=0;i<=5;i++){
    let p=mn+span*i/5;
    s+=`<path d="M${left} ${y(p)}H${w-right}" stroke="rgba(212,175,55,0.18)"/><text x="5" y="${y(p)+4}" fill="#c9bfa3" font-size="12">${p.toFixed(2)}</text>`;
  }
  d.forEach((r,i)=>{
    let col=r[4]>=r[1]?'#f87171':'#34d399';
    s+=`<path d="M${x(i)} ${y(r[2])}V${y(r[3])}" stroke="${col}"/><rect x="${x(i)-dx*.32}" y="${Math.min(y(r[1]),y(r[4]))}" width="${dx*.64}" height="${Math.max(1,Math.abs(y(r[1])-y(r[4])))}" fill="${col}"/><rect x="${x(i)-dx*.32}" y="${390-r[5]/vm*65}" width="${dx*.64}" height="${r[5]/vm*65}" fill="${col}" opacity=".65"/>`;
    if(i%Math.ceil(d.length/6)===0)s+=`<text x="${x(i)}" y="410" fill="#c9bfa3" font-size="11">${r[0]}</text>`;
  });
  [5,20,60].forEach((k,j)=>{
    let pts=d.map((r,i)=>[x(i),avg(bars,start+i,k)]).filter(p=>p[1]!==null).map(p=>p[0]+','+y(p[1])).join(' ');
    s+=`<polyline points="${pts}" fill="none" stroke="${['#fbbf24','#c084fc','#60a5fa'][j]}" stroke-width="2"/>`;
  });
  c.innerHTML=s;
}

function setBadge(id,text,type){
  const el=$(id);
  el.textContent=text;
  el.className='badge'+(type?' '+type:'');
}

function renderHorizonAdvice(){
  if(!bars.length)return;
  const i=bars.length-1,p=bars[i][4];
  const ma5=n('ma5'),ma20=n('ma20'),ma60=n('ma60'),lo=n('low'),res=n('res');
  const slope=v('slope'),trend=v('trend'),phase=v('phase'),held=v('holding')==='已持股';
  const intra=lastHistory&&lastHistory.intraday;

  // 1. 當沖建議
  if(intra){
    const aboveVwap=intra.price>=intra.vwap;
    const rangePct=intra.low>0?((intra.high-intra.low)/intra.low*100):0;
    if(aboveVwap&&intra.changePct>0.3){
      setBadge('bDay','偏多順勢','bull');
      $('advDay').textContent=`現價 ${fmt(intra.price)} 站上盤中 VWAP(${fmt(intra.vwap)})，漲幅 ${intra.changePct}%。可於回測 VWAP 不破時短多，跌破 ${fmt(intra.vwap)} 立即停損；日內振幅 ${rangePct.toFixed(1)}%。`;
    }else if(!aboveVwap&&intra.changePct<-0.5){
      setBadge('bDay','偏弱避開','bear');
      $('advDay').textContent=`現價 ${fmt(intra.price)} 跌破 VWAP(${fmt(intra.vwap)})，跌幅 ${intra.changePct}%。不建議逆勢接刀，反彈不過 VWAP 偏空看待。`;
    }else{
      setBadge('bDay','區間震盪','hold');
      $('advDay').textContent=`盤中於 ${fmt(intra.low)} ~ ${fmt(intra.high)} 整理，VWAP ${fmt(intra.vwap)}。建議等待帶量突破高點或跌破低點再順勢操作，未出方向先觀望。`;
    }
  }else{
    const atr5=bars.slice(-5).reduce((s,r)=>s+(r[2]-r[3]),0)/5;
    setBadge('bDay','日線參考','hold');
    $('advDay').textContent=`目前無即時15分K，近5日平均振幅約 ${fmt(atr5)}（${(atr5/p*100).toFixed(1)}%）。若開盤站穩 5T(${fmt(ma5)}) 可短線偏多，跌破昨低 ${fmt(bars[i][3])} 則觀望。`;
  }

  // 2. 一週買賣建議
  const weekBull=p>ma5&&ma5>ma20&&slope!=='向下';
  const weekRev=trend==='底底高（反轉試單）'&&p>=ma5;
  if(weekBull){
    setBadge('bWeek',held?'續抱／逢低加碼':'短線買進','bull');
    $('advWeek').textContent=`站穩 5T(${fmt(ma5)}) 且 5T > 20T(${fmt(ma20)})，短線動能強。建議買進／續抱，短線防守 ${fmt(Math.max(ma5*0.98,lo||ma20))}，目標先看 ${res?fmt(res):'前高延續'}。`;
  }else if(weekRev){
    setBadge('bWeek','小量試單','hold');
    $('advWeek').textContent=`出現「底底高」且收復 5T(${fmt(ma5)})，短線有反彈契機。建議小部位試單，跌破前低 ${fmt(lo)} 嚴格停損。`;
  }else if(p<ma5&&p<ma20){
    setBadge('bWeek',held?'反彈減碼':'觀望不追','bear');
    $('advWeek').textContent=`股價位於 5T(${fmt(ma5)}) 與 20T(${fmt(ma20)}) 之下，一週內偏弱整理，建議空手觀望，已持股者反彈至月線附近評估減碼。`;
  }else{
    setBadge('bWeek','區間觀望','hold');
    $('advWeek').textContent=`5T(${fmt(ma5)}) 與 20T(${fmt(ma20)}) 糾結整理（階段：${phase}），建議待帶量站上壓力或回測守穩後再出手。`;
  }

  // 3. 一個月買賣建議
  const monthBull=slope==='向上'&&p>ma20&&ma20>ma60&&(trend==='頭頭高＋底底高'||trend==='底底高（反轉試單）');
  const monthBear=slope==='向下'&&p<ma20;
  let valNote='';
  if(lastFund&&lastFund.metrics&&lastFund.metrics.eps>0){
    const fair=lastFund.metrics.eps*n('pe2');
    valNote=p<=fair?`（目前低於合理估值 ${fmt(fair)}，具安全邊際）`:`（目前高於合理估值 ${fmt(fair)}，留意追高風險）`;
  }
  if(monthBull){
    setBadge('bMonth',held?'波段續抱':'分批佈局','bull');
    $('advMonth').textContent=`月線向上且呈多頭排列（20T ${fmt(ma20)} > 60T ${fmt(ma60)}），結構呈「${trend}」。適合一個月波段操作，以 20T 或前低 ${fmt(lo)} 為波段防守${valNote}。`;
  }else if(monthBear){
    setBadge('bMonth',held?'保守減碼':'空手避開','bear');
    $('advMonth').textContent=`月線(${fmt(ma20)}) 向下且股價在月線下方，中期趨勢偏空。一個月內建議保守觀望，待月線走平翻揚再考慮${valNote}。`;
  }else{
    setBadge('bMonth','中性整理','hold');
    $('advMonth').textContent=`月線目前${slope}，季線(60T)位於 ${fmt(ma60)}。一個月建議分批低接或等突破 ${res?fmt(res):'整理區間上緣'} 再加碼${valNote}。`;
  }

  // 4. 建議持有時間／何時賣
  if(monthBull){
    setBadge('bHold','波段 2–6 週+','bull');
    $('advHold').textContent=`建議持有【2～6 週以上（中長波段）】。賣出時機：(1) 觸及壓力 ${res?fmt(res):'前高'} 量縮滯漲分批停利；(2) 收盤跌破 20T(${fmt(ma20)}) 且三日站不回，或跌破前低 ${fmt(lo)} 全數出場。`;
  }else if(weekBull||weekRev){
    setBadge('bHold','短線 3–10 日','hold');
    $('advHold').textContent=`建議持有【3～10 個交易日（短線反彈／動能單）】。賣出時機：碰觸 20T(${fmt(ma20)}) 或壓力 ${res?fmt(res):'上緣'} 遇阻即先獲利了結；若跌破 5T(${fmt(ma5)}) 或前低 ${fmt(lo)} 立即停損。`;
  }else{
    setBadge('bHold','暫不建議持有','bear');
    $('advHold').textContent=`目前技術面未轉強，建議【空手等待訊號】。若已持有，建議設定停損價 ${fmt(lo||ma60)}，或趁反彈至 20T(${fmt(ma20)}) 附近分批調節，不建議長期死抱。`;
  }
}

function process(data){
  let a=data.rows;
  if(!Array.isArray(a)||a.length<65||a.some(r=>!Array.isArray(r)||!/^\d{4}-\d{2}-\d{2}$/.test(r[0])||r.slice(1).length!==5||!r.slice(1).every(Number.isFinite)||r.slice(1,5).some(x=>x<=0)||r[5]<0||r[2]<Math.max(r[1],r[4],r[3])||r[3]>Math.min(r[1],r[4])))throw Error('至少需要65筆有效日K資料');
  a=a.slice().sort((x,y)=>x[0].localeCompare(y[0]));
  if(new Set(a.map(r=>r[0])).size!==a.length)throw Error('日期重複');
  bars=a;
  lastHistory=data;
  let i=a.length-1,p=a[i][4],set=(id,val)=>$(id).value=val??'';
  set('date',a[i][0]);set('price',p);set('source',data.source);
  [5,20,60].forEach(k=>set('ma'+k,avg(a,i,k).toFixed(4)));
  let ma5=avg(a,i,5),ma20=avg(a,i,20),ma60=avg(a,i,60);
  let slope=(ma20/avg(a,i-5,20)-1)*100;
  set('slope',slope>.2?'向上':slope<-.2?'向下':'走平');
  set('sector',ma5>ma20&&ma20>ma60?'偏強':ma5<ma20&&ma20<ma60?'偏弱':'中性');

  let hi=[],lo=[];
  for(let j=Math.max(2,i-120);j<=i-2;j++){
    let around=[a[j-2],a[j-1],a[j+1],a[j+2]];
    if(around.every(r=>a[j][2]>r[2]))hi.push(a[j]);
    if(around.every(r=>a[j][3]<r[3]))lo.push(a[j]);
  }
  let H=hi.at(-1),L=lo.at(-1),hh=hi.length>1&&H[2]>hi.at(-2)[2],hl=lo.length>1&&L[3]>lo.at(-2)[3],lh=hi.length>1&&H[2]<hi.at(-2)[2],ll=lo.length>1&&L[3]<lo.at(-2)[3];
  set('trend',hh&&hl?'頭頭高＋底底高':hl?'底底高（反轉試單）':ll?'底底低':lh?'頭頭低':'區間整理');
  set('low',L?.[3]);
  let res=hi.map(r=>r[2]).filter(x=>x>p).sort((x,y)=>x-y)[0];
  set('res',res);

  let j=i;
  for(;j>=Math.max(20,i-10);j--){
    let mean=a.slice(j-20,j).reduce((s,r)=>s+r[5],0)/20;
    if(mean>0&&a[j][5]>=1.5*mean)break;
  }
  let found=j>=Math.max(20,i-10);
  set('vh',found?a[j][2]:null);set('vl',found?a[j][3]:null);set('vc',found&&j<i?a[j+1][4]:null);

  // 自動判定波段階段
  let autoPhase='整理';
  if(found&&j>=i-2&&p>a[j][2]*0.99&&p>ma20)autoPhase='突破';
  else if(hl&&slope==='向上'&&p>=ma20&&p<=ma20*1.04)autoPhase='回測守穩';
  else if(hh&&hl&&p>ma5&&ma5>ma20)autoPhase='續漲';
  else if(hl&&slope==='向下')autoPhase='反轉';
  set('phase',autoPhase);

  set('entry',p);set('stop',L&&L[3]<p?L[3]:Number((p*0.95).toFixed(2)));set('target',res||Number((p*1.12).toFixed(2)));
  draw();analyze();riskcalc();renderHorizonAdvice();

  const namePart=data.shortName&&data.shortName!==data.symbol?`${data.shortName} (${data.symbol})`:data.symbol;
  $('stockTitle').textContent=`${namePart} ｜ 收盤 ${fmt(p)} ${data.currency||''}`;
  $('autoInfo').textContent=`資料日 ${a[i][0]} ｜ ${a.length} 筆日K ｜ 月線5日斜率 ${slope.toFixed(2)}% ｜ 關鍵出量日 ${found?a[j][0]:'近11日無'} ｜ ${data.source}`;
  $('plan').textContent=`結構防守 ${fmt(L?.[3])}；第一壓力／停利觀察 ${fmt(res)}；60T 防守參考 ${fmt(ma60)}。${res?'目標僅為歷史壓力，不保證到達。':'無已確認上方壓力，可依 20T 移動停利。'}`;
}

function applyFundamentals(d){
  lastFund=d;
  const m=d.metrics||{},c=d.chips||{};
  const pct=x=>Number.isFinite(x)?(x*100).toFixed(2)+'%':'未提供';
  const num=x=>Number.isFinite(x)?x.toLocaleString('zh-TW',{maximumFractionDigits:2}):'未提供';
  const big=x=>{
    if(!Number.isFinite(x))return'未提供';
    if(Math.abs(x)>=1e8)return (x/1e8).toFixed(2)+' 億';
    if(Math.abs(x)>=1e4)return (x/1e4).toFixed(0)+' 萬';
    return num(x);
  };

  if(d.name&&d.name!==d.symbol&&lastHistory){
    $('stockTitle').textContent=`${d.name} (${d.symbol}) ｜ 收盤 ${fmt(n('price'))} ${lastHistory.currency||''}`;
  }
  $('finRev').value=pct(m.revenueGrowth);
  $('finEps').value=num(m.eps)+(m.forwardEps?` (預估 ${num(m.forwardEps)})`:'');
  $('finGm').value=pct(m.grossMargins);
  $('finRoe').value=pct(m.roe);
  $('finFcf').value=big(m.freeCashflow);
  $('finPe').value=num(m.trailingPE)+(m.forwardPE?` (Fwd ${num(m.forwardPE)})`:'');
  $('finDebt').value=(Number.isFinite(m.debtToEquity)?`負債比 ${m.debtToEquity.toFixed(1)}%`:'負債未提供')+(Number.isFinite(m.currentRatio)?` / 流動比 ${m.currentRatio.toFixed(2)}`:'');

  // 自動帶入估值 EPS 與 PE 並計算
  const useEps=Number.isFinite(m.forwardEps)&&m.forwardEps>0?m.forwardEps:m.eps;
  if(Number.isFinite(useEps)&&useEps>0){
    $('eps').value=useEps.toFixed(2);
    if(Number.isFinite(m.trailingPE)&&m.trailingPE>8&&m.trailingPE<60){
      $('pe1').value=Math.max(8,Math.round(m.trailingPE*0.8));
      $('pe2').value=Math.round(m.trailingPE);
      $('pe3').value=Math.round(m.trailingPE*1.2);
    }
  }else{
    $('eps').value='';
  }
  valuation();

  // 自動評估十大條件
  const score=(cond)=>cond===true?'符合':cond===false?'不符合':'資料不足';
  $('c0').value=d.industry?'符合':'資料不足';
  $('c1').value=d.sector?'符合':'資料不足';
  $('c2').value=score(Number.isFinite(m.grossMargins)?m.grossMargins>=0.25:null);
  $('c3').value=score(Number.isFinite(m.revenueGrowth)?m.revenueGrowth>0:null);
  $('c4').value=score(Number.isFinite(m.eps)?m.eps>0:null);
  $('c5').value=score(Number.isFinite(m.grossMargins)?m.grossMargins>=0.20:null);
  $('c6').value=score(Number.isFinite(m.currentRatio)?m.currentRatio>=1.0:null);
  $('c7').value=score(Number.isFinite(m.operatingCashflow)?m.operatingCashflow>0:null);
  $('c8').value=score(Number.isFinite(m.freeCashflow)?m.freeCashflow>0:null);
  $('c9').value=score(Number.isFinite(m.trailingPE)?(m.trailingPE>0&&m.trailingPE<=35):null);
  $('fundInfo').textContent=`已自動帶入基本面（來源：${(d.sources||[]).join('、')||'Yahoo/TWSE'}）${m.dividendYield?` ｜ 殖利率 ${(m.dividendYield*100).toFixed(2)}%`:''}${m.targetMeanPrice?` ｜ 法人目標均價 ${fmt(m.targetMeanPrice)}`:''}`;

  // 自動帶入 04 籌碼與產業
  const lines=[];
  if(d.sector||d.industry)lines.push(`【產業分類】${d.sector||'-'} / ${d.industry||'-'}`);
  if(Number.isFinite(c.institutionsPct)||Number.isFinite(c.insidersPct)){
    lines.push(`【持股結構】機構持股：${pct(c.institutionsPct)} ｜ 內部人持股：${pct(c.insidersPct)}`);
  }
  if(Number.isFinite(c.shortPctFloat)||Number.isFinite(c.shortRatio)){
    lines.push(`【空單指標】融券/做空佔流通股：${pct(c.shortPctFloat)} ｜ 回補天數(Days to Cover)：${num(c.shortRatio)}`);
  }
  if(Array.isArray(c.twInstitutional)&&c.twInstitutional.length){
    lines.push('【台股近五日三大法人買賣超（張）】');
    c.twInstitutional.forEach(r=>{
      const f=Math.round(r.foreign/1000),t=Math.round(r.trust/1000),dl=Math.round(r.dealer/1000);
      lines.push(`${r.date}：外資 ${f>=0?'+':''}${f} ｜ 投信 ${t>=0?'+':''}${t} ｜ 自營 ${dl>=0?'+':''}${dl}`);
    });
  }
  $('chips').value=lines.length?lines.join('\n'):'目前無公開法人或籌碼明細資料，可手動補充。';
  $('chipsInfo').textContent=`產業：${d.sector||'未提供'} / ${d.industry||'未提供'} ｜ 來源：${(d.sources||[]).join('、')||'公開資料'}`;
  renderHorizonAdvice();
}

async function loadFundamentals(symbol){
  try{
    $('fundInfo').textContent='自動抓取基本面與籌碼中…';
    let r=await fetch('/api/fundamentals?symbol='+encodeURIComponent(symbol)+'&market='+encodeURIComponent(v('market')));
    let d=await r.json();
    if(r.ok)applyFundamentals(d);
    else $('fundInfo').textContent='基本面部分取得失敗：'+d.error;
  }catch(e){
    $('fundInfo').textContent='基本面取得失敗：'+e.message;
  }
}

async function loadAll(){
  let t=v('ticker').trim().toUpperCase();
  if(!t)return;
  autoDetectMarket(t);
  $('autoInfo').textContent='查詢行情、基本面、籌碼與即時新聞中…';
  $('signal').textContent='分析中…';
  $('chart').innerHTML='';
  $('plan').textContent='';
  bars=[];lastHistory=null;lastFund=null;
  ['date','price','source','ma5','ma20','ma60','low','res','vh','vl','vc','entry','stop','target'].forEach(id=>$(id).value='');
  $('trend').value='未確認';$('slope').value='未確認';$('phase').value='未確認';$('sector').value='未確認';
  $('detail').textContent='';$('riskout').textContent='';
  $('fetch').disabled=true;

  loadNews();
  try{
    let syms=v('market')==='TW'&&!t.includes('.')?[t+'.TW',t+'.TWO']:[t],err;
    for(let symbol of syms){
      try{
        let r=await fetch('/api/history?symbol='+encodeURIComponent(symbol));
        let d=await r.json();
        if(!r.ok)throw Error(d.error);
        process(d);
        loadFundamentals(symbol);
        return;
      }catch(e){err=e;}
    }
    throw err;
  }catch(e){
    $('autoInfo').textContent='行情取得失敗：'+e.message+'。請確認已啟動服務，或匯入 CSV。';
  }finally{
    $('fetch').disabled=false;
  }
}

async function loadHistory(){return loadAll();}

async function importCSV(file){
  try{
    let lines=(await file.text()).trim().split(/\r?\n/);
    let rows=lines.slice(1).map(l=>{let r=l.split(',');return [r[0].trim(),...r.slice(1).map(Number)]});
    process({rows,symbol:v('ticker')||'CSV',source:'使用者匯入 CSV（請確認已收盤及價格基準）',currency:v('market')==='TW'?'TWD':'USD'});
  }catch(e){
    $('autoInfo').textContent='匯入失敗：'+e.message;
  }
}

let newsTimer=null;
async function loadNews(){
  let t=v('ticker').trim().toUpperCase();
  if(!t){$('newsInfo').textContent='請先輸入股票代號';return;}
  $('newsInfo').textContent='抓取最新消息中…';
  $('fetchNews').disabled=true;
  try{
    let r=await fetch('/api/news?symbol='+encodeURIComponent(t)+'&market='+encodeURIComponent(v('market')));
    let d=await r.json();
    if(!r.ok)throw Error(d.error);
    let list=$('newsList');
    list.replaceChildren();
    if(!d.items||!d.items.length){
      $('newsInfo').textContent=`${d.symbol} 目前查無相關最新消息（更新時間：${d.fetchedAt}）`;
      return;
    }
    $('newsInfo').textContent=`${d.symbol} ｜ 共 ${d.items.length} 則最新消息 ｜ 來源：${(d.sources||[]).join('、')} ｜ 更新時間：${d.fetchedAt}`;
    d.items.forEach(it=>{
      let card=document.createElement('div');
      card.style.cssText='padding:10px 0;border-bottom:1px solid rgba(212,175,55,0.22)';
      let a=document.createElement('a');
      a.href=it.link;a.target='_blank';a.rel='noopener noreferrer';a.textContent=it.title;
      a.style.cssText='color:#fde68a;text-decoration:none;font-weight:600;display:block';
      let meta=document.createElement('small');
      meta.textContent=`${it.publisher||it.source} ｜ ${it.publishedAt||'時間未提供'}`;
      card.append(a,meta);list.append(card);
    });
  }catch(e){
    $('newsInfo').textContent='最新消息取得失敗：'+e.message;
  }finally{
    $('fetchNews').disabled=false;
  }
}

function toggleAutoNews(){
  if(newsTimer){clearInterval(newsTimer);newsTimer=null;}
  if($('autoNews').checked){loadNews();newsTimer=setInterval(loadNews,60000);}
}

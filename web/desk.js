'use strict';
// Capture a pristine shell before binding events. Exports replace the entire data block.
const shell = document.documentElement.cloneNode(true);
const $ = id => document.getElementById(id);
const live = Boolean(state.token);
const runs = new Map(state.runs.map(r => [r.id, r]));
let active, selected, index, busy = false, stopRequested = false;
let showSource = false, onlyFailures = false, exercise = null, batch = null;
const statuses = {verified:'Tests passed', rejected:'Patch withheld', unresolved:'Unresolved',
                  clean:'Already passing', partial:'AI unavailable'};
const safe = text => String(text).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const passes = rows => rows.filter(r => r.ok).length;
const score = rows => rows.length ? passes(rows)+' / '+rows.length : 'Not run';
const ms = time => time < 1000 ? time+' ms' : (time/1000).toFixed(2)+' s';
const badge = status => '<span class="badge '+status+'">'+(status==='verified'?'✓  ':'')+statuses[status]+'</span>';
const pair = item => ['compare','models'].includes(item.mode);
const slots = item => pair(item)?(item.sides||['offline','ollama']):[item.mode];
const side = (item, mode) => pair(item) ? item[mode] : item.mode===mode ? item : null;
const current = () => side(runs.get(active), selected);
const nameOf = r => r.mode==='offline' ? 'Offline search' :
  (r.mode==='generate'?'Full function · ':'Rank edits · ')+r.model;

const usingCloud = () => $('provider').value!=='local';
const chosenName = () => usingCloud() ? 'Groq · '+$('provider').value : state.model;
function syncProvider(value,changed=false){
  const cloud=value!=='local';
  for(const id of ['provider','labProvider'])$(id).value=value;
  $('providerBar').classList.toggle('cloud',cloud);
  $('checkGroq').hidden=!cloud;
  $('compareModels').hidden=!cloud || !$('bench').hidden || !$('reviews').hidden;
  $('privacy').textContent=cloud?'Cloud selected · Confirm each AI task before sharing. Holdouts stay local.':
    'Local by default · Select Groq to compare models. Offline search never uses AI.';
  for(const id of ['batchmode','labMethod']){
    $(id).querySelector('[value=models]').hidden=!cloud;
    if(!cloud && $(id).value==='models')$(id).value='generate';
  }
  if(changed && cloud){
    for(const id of ['mode','batchmode','labMethod'])if($(id).value==='offline')$(id).value='generate';
  }
  $('explain').textContent=cloud?'Explain with Groq':'Explain with local AI';
}
function providerFields(mode,scope='',attempts=1){
  if(mode==='offline')return {};
  if(!usingCloud()){
    if(mode==='models'){notify('Choose Groq first to compare it with local Ollama.','error');return null;}
    return {};
  }
  const model=$('provider').value;
  const detail={
    check:'Your key is used to request the model list. No code or tests are sent.',
    explain:'The verified diff and one visible failure will be sent.',
    rewrite:'Source, goal, visible results, previous proposal and your feedback will be sent.',
    suggest:'Source, visible failures, possible edits and your feedback will be sent.'
  }[mode] || 'Source including comments, the goal, visible examples and results, drafts and retry feedback may be sent.';
  const notice=mode==='check'?'':'\nHoldout tests stay local. Remove secrets first. This does not approve any file change.';
  if(!confirm('Contact Groq for '+model+'?\n'+scope+'\n'+detail+
              '\nUp to '+attempts+' cloud request'+(attempts===1?'':'s')+'. Account limits may apply.'+notice))return null;
  return {provider:'groq',cloud_model:model,cloud_consent:true};
}
async function checkGroq(){
  if(!live||busy||!usingCloud())return;
  const fields=providerFields('check','Check API access');
  if(!fields)return;
  setBusy(true,'Checking Groq model access…');
  try{
    const result=await post('/groq-check',fields);
    notify('Key accepted. '+result.model+' is listed on your Groq account.');
  }catch(err){notify(err.message,'error');}
  finally{setBusy(false);}
}

function download(name, content, type='text/plain'){
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([content], {type:type+';charset=utf-8'}));
  link.download = name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href), 1000);
}
function cleanData(key, value){
  return key==='ref' ? undefined : value;
}
function saveReport(){
  const page = shell.cloneNode(true);
  const records = !$('bench').hidden ? benchmarkItems() :
    [runs.get(active), ...[...runs.values()].filter(r=>r.id!==active)];
  if(records.some(item=>item.id==='custom') && !confirm('This report includes your function, comments and test values. Save them in the HTML file?'))return;
  const out = {...state, token:'', runs:records};
  delete out.presets;
  const data = JSON.stringify(out, cleanData).replaceAll('<','\\u003c');
  page.querySelector('#data').textContent = '\nconst state='+data+';\n';
  download('PatchPilot-review.html','<!doctype html>\n'+page.outerHTML,'text/html');
}
function notify(message='', theme=''){
  $('feedback').hidden = !message;
  $('feedback').className = theme;
  $('feedback').textContent = message;
}
function setBusy(value, message=''){
  busy = value;
  document.querySelectorAll('button:not(#stop),select').forEach(el=>el.disabled=value);
  $('feedback').setAttribute('aria-live','polite');
  if(value || $('feedback').className==='busy') notify(message,value?'busy':'');
}
function page(name){
  for(const tab of ['desk','bench','guide','reviews','projects']) $(tab).hidden = tab!==name;
  document.querySelectorAll('nav button').forEach(el=>el.setAttribute('aria-selected',el.dataset.page===name));
  $('save').hidden=!live || name==='reviews' || name==='projects';
  $('providerBar').hidden=!live || name==='guide' || name==='projects';
  $('compareModels').hidden=!usingCloud() || name!=='desk';
  if(name==='bench') renderBenchmark();
  if(name==='projects' && live && !$('projectName').options.length) loadProjects();
  notify();
  window.scrollTo(0,0);
}
function resultStatus(item){
  if(!pair(item)) return item.status;
  const [a,b]=slots(item).map(k=>item[k]);
  if(!a||!b)return 'partial';
  return a.status==='verified' ? b.status : a.status;
}
function renderCases(){
  const keys = live ? [...state.practical,...Object.keys(state.cases).filter(k=>!state.practical.includes(k))] : [...runs.keys()];
  if(live && runs.has('custom')) keys.unshift('custom');
  $('count').textContent=keys.length;
  $('cases').replaceChildren();
  keys.forEach((key,i)=>{
    if(live && key!=='custom' && (key===state.practical[0] || key==='pagination')){
      const heading=document.createElement('div');
      heading.className='caseGroup';
      heading.textContent=key==='pagination'?'Original ten':'Practical Python';
      $('cases').append(heading);
    }
    const button=document.createElement('button');
    const item=runs.get(key);
    const title=key==='custom'?'My function':state.cases[key];
    const status=item?resultStatus(item):'';
    button.className='case';
    button.setAttribute('aria-pressed',key===active);
    button.title=title+(item?' · '+statuses[status]:'');
    button.innerHTML='<small>'+String(i+1).padStart(2,'0')+'</small>'+safe(title)+'<span class="dot '+status+'"></span>';
    button.onclick=()=>{
      if(item){notify(); select(key);}
      else execute(key,'offline');
    };
    $('cases').append(button);
  });
  const chosen=$('cases').querySelector('[aria-pressed=true]');
  if(chosen && $('cases').scrollWidth>$('cases').clientWidth){
    $('cases').scrollLeft=chosen.offsetLeft-$('cases').offsetLeft-8;
  }
}
const paths = [
  'M12 3 2 21h20ZM12 9v5m0 3v.1',
  'M3 12a9 9 0 1 1 3 6M3 5v7h7',
  'M12 2 3 6v6q0 6 9 10 9-4 9-10V6ZM8 12l3 3 5-6',
  'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2'
];
function numbers(items, icons=false){
  return '<div class="numbers">'+items.map(([label,value],i)=>
    '<div class="metric card"><small>'+label+'</small><strong>'+safe(value)+'</strong>'+
    (icons?'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[i]+'"/></svg>':'')+
    '</div>').join('')+'</div>';
}
function summary(item){
  const r=current();
  if(!pair(item)){
    $('summary').innerHTML=numbers([['Initial failures',r.baseline.length-passes(r.baseline)+' / '+r.baseline.length],
      ['Attempts',r.steps.length+' / '+r.limit],['Holdout passed',score(r.holdout)],['Run time',ms(r.ms)]],true);
    return;
  }
  const grid=document.createElement('div');
  grid.className='pairs';
  for(const method of slots(item)){
    const result=item[method];
    const card=document.createElement(result?'button':'div');
    card.className='pair card';
    if(result){
      const rows=result.steps.at(-1)?.results || result.baseline;
      card.setAttribute('aria-pressed',method===selected);
      card.innerHTML='<span class="spread">'+safe(nameOf(result))+badge(result.status)+'</span>'+
        numbers([['Attempts',result.steps.length+' / '+result.limit],['Visible',score(rows)],
                 ['Holdout',score(result.holdout)],['Run time',ms(result.ms)]]);
      card.onclick=()=>{select(active,method); $('summary').querySelector('[aria-pressed=true]').focus({preventScroll:true});};
    }else{
      card.innerHTML=badge('partial')+'<p>'+safe(item.errors?.[method]||item.error)+'</p>';
    }
    grid.append(card);
  }
  const note=document.createElement('div');
  note.className='fine';
  const [a,b]=slots(item).map(k=>item[k]);
  note.textContent=a?.patch && a.patch===b?.patch ?
    'Both methods found the same fix. Select a card to inspect its history.' :
    'Each method starts from the same source and gets the same attempt limit.';
  $('summary').replaceChildren(grid,note);
}
function select(key,method){
  active=key;
  const item=runs.get(active);
  selected=method || (pair(item)?slots(item).filter(k=>item[k]).at(-1):item.mode);
  const r=current();
  $('title').textContent=r.title;
  $('status').innerHTML=badge(r.status);
  $('status').title='Final outcome for the selected method';
  $('eyebrow').textContent=(pair(item)?'Comparison':'Repair review')+'   /   '+(active==='custom'?'My function':nameOf(r));
  $('description').textContent=r.goal || state.descriptions[active] || 'Custom exercise · Bounded Python';
  $('engine').textContent=nameOf(r)+(r.mode==='generate'?'':(' · '+r.candidates+(r.candidates===1?' possible edit':' possible edits')));
  $('writeTip').hidden=!live || r.mode==='generate' || r.status==='clean';
  $('writeHint').textContent=r.source.length>2000?'The model suggests a focused edit. PatchPilot tests the entire function before review.':'Generate a complete function with the selected AI model. Tests and developer approval still apply.';
  $('file').textContent=r.file;
  $('limit').value=r.limit;
  $('mode').value=r.mode==='offline' && usingCloud()?'generate':r.mode;
  $('diagnosis').textContent=r.diagnosis;
  $('explain').hidden=!live || !r.ref;
  $('answer').textContent=r.explanation?(r.explainedBy||'AI note')+' · '+r.explanation:'';
  renderCases();
  summary(item);
  showStep(r.status==='rejected'?r.steps.length+1:r.steps.length);
}

function trace(r){
  const steps=[{name:'Original',rows:r.baseline,source:r.source}];
  r.steps.forEach((s,i)=>steps.push({name:'Attempt '+(i+1),rows:s.results,...s}));
  if(r.holdout.length) steps.push({...steps.at(-1),name:'Holdout',rows:r.holdout});
  return steps;
}
function showStep(i){
  index=i;
  showSource=false;
  onlyFailures=false;
  const views=trace(current());
  $('steps').replaceChildren();
  views.forEach((v,k)=>{
    const button=document.createElement('button');
    const good=!v.error && passes(v.rows)===v.rows.length;
    button.className='step';
    button.setAttribute('aria-pressed',k===i);
    button.innerHTML='<span class="bullet '+(good?'pass':'fail')+'">'+(good?'✓':'×')+'</span><span>'+
      v.name+'<small>'+(v.error?'Not tested':score(v.rows)+' passed')+'</small>'+
      (v.label&&v.name!=='Holdout'?'<small>'+safe(v.label)+'</small>':'')+'</span>';
    button.onclick=()=>{showStep(k); $('steps').children[k].focus({preventScroll:true});};
    $('steps').append(button);
  });
  renderCode();
  renderChecks();
}
function highlight(line){
  const tokens=/("""[^"]*"""|#[^\n]*|\b(?:def|return|if|else|elif|and|or|not|True|False|for|while|in|continue|break|None|is)\b|\b\d+(?:\.\d+)?\b)/g;
  return line.split(tokens).map((part,i)=>i%2===0?safe(part):
    '<span class="'+(/^["#]/.test(part)?'doc':/^\d/.test(part)?'num':'kw')+'">'+safe(part)+'</span>').join('');
}
function renderCode(){
  const r=current(), view=trace(r)[index];
  const diff=view.diff && !showSource;
  $('toggle').hidden=!view.diff;
  $('toggle').textContent=diff?'View source':'View diff';
  const eligible=r.patch && view.diff===r.patch;
  $('startReview').hidden=!live || !eligible || !r.ref;
  $('proposalLabel').textContent=eligible?(live?'Approval required':'Evidence only'):'';
  $('copy').hidden=!!view.diff;
  $('modelReason').hidden=!view.reason && !view.error;
  $('modelReason').textContent=view.error || (view.reason?'AI note (check the diff) · '+view.reason:'');
  $('caption').textContent=view.error?'Draft blocked · Showing original source':view.name+' · '+(diff?'Removed (−) and added (+)':index?'Proposed source':'Original source');
  const lines=diff?view.diff.split('\n').slice(3,-1):view.source.split('\n').slice(0,-1).map(l=>' '+l);
  let oldLine=1,newLine=1;
  $('code').innerHTML=lines.map(line=>{
    const op=line[0], color=op==='+'?'plus':op==='-'?'minus':'';
    const num=op==='-'?oldLine:newLine;
    if(op!=='-') newLine++;
    if(op!=='+') oldLine++;
    const body=line.slice(1);
    return '<span class="'+color+'"><i>'+num+'</i><em>'+op+'</em>'+(color?safe(body):highlight(body))+'</span>';
  }).join('');
  const code=$('code');
  const changes=[...code.children].filter((line,i,lines)=>line.className && !lines[i-1]?.className);
  let position=0;
  function jump(){
    const line=changes[position];
    if(line)code.scrollTop+=line.getBoundingClientRect().top-code.getBoundingClientRect().top-76;
    position=(position+1)%Math.max(1,changes.length);
  }
  $('jump').hidden=!diff || lines.length<16 || !changes.length;
  $('jump').textContent=changes.length>1?'Next change':'Show change';
  $('jump').onclick=jump;
  code.scrollTop=0;
  code.scrollLeft=0;
  if(!$('jump').hidden)jump();
}
function renderChecks(){
  const view=trace(current())[index], rows=view.rows, passed=passes(rows);
  $('checkTitle').textContent=view.name==='Holdout'?'Holdout tests':'Visible tests';
  $('score').textContent=view.error?'Not run':score(rows)+' passed';
  $('score').className=!view.error && passed===rows.length?'pass':'fail';
  $('failed').hidden=passed===rows.length;
  $('failed').setAttribute('aria-pressed',onlyFailures);
  $('failed').textContent=onlyFailures?'Show all':'Failures only';
  if(view.error){
    $('tests').innerHTML='<tr><td colspan="4" class="draftError">'+safe(view.error)+'</td></tr>';
    return;
  }
  $('tests').innerHTML=rows.filter(row=>!onlyFailures||!row.ok).map(row=>
    '<tr class="'+(row.ok?'':'badrow')+'"><td>'+safe(row.call)+'</td><td>'+safe(row.expected)+'</td><td>'+
    safe(row.actual)+'</td><td>'+(row.ok?'<span class="badge pass">✓ Pass</span>':'<span class="badge fail">× Fail</span>')+'</td></tr>').join('');
}

async function post(path,data){
  const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Run-Token':state.token},body:JSON.stringify(data)});
  if(response.status===403)throw Error('Session expired. Reload the page to connect again.');
  const result=await response.json();
  if(!response.ok)throw Error(result.error || 'The request failed.');
  return result;
}
async function execute(id,mode,custom=exercise,editing=false){
  if(busy || !live)return;
  const limit=Number($('limit').value);
  const fields=providerFields(mode,(mode==='models'?'Compare with '+state.model+' · ':'')+(state.cases[id]||'Your custom function'),limit);
  if(!fields)return;
  const method=mode==='offline'?'offline search':mode==='models'?state.model+' and '+chosenName():chosenName();
  setBusy(true,'Checking '+(state.cases[id]||'your function')+' with '+method+'…');
  if(editing)$('labError').textContent='Testing with '+method+'…';
  try{
    const result=await post('/repair',{id,mode,limit,...fields,custom:id==='custom'?custom:undefined});
    if(editing){
      exercise=custom;
      $('lab').close();
      $('new').textContent='Edit my function';
    }
    runs.set(id,result);
    select(id);
    window.scrollTo(0,0);
  }catch(err){
    if(editing)$('labError').textContent=err.message;
    else notify(err.message+' Previous result is still displayed.','error');
  }finally{setBusy(false);}
}
async function explain(){
  const r=current();
  if(!r.ref||busy)return;
  const fields=providerFields('explain',r.title);
  if(!fields)return;
  setBusy(true,'Asking '+chosenName()+' about the verified edit…');
  $('explain').textContent='Asking AI…';
  try{
    const result=await post('/explain',{ref:r.ref,...fields});
    r.explanation=result.text;
    r.explainedBy=result.by||chosenName();
    $('answer').textContent=r.explainedBy+' · '+result.text;
  }catch(err){notify(err.message,'error');}
  finally{setBusy(false);syncProvider($('provider').value);}
}
function benchmarkItems(){
  if(batch)return batch;
  return [...runs.values()].filter(item=>!live || item.id!=='custom');
}
function renderBenchmark(){
  const items=benchmarkItems();
  $('benchintro').textContent=(live?(batch?'Suite results':'Latest example results')+' · '+items.length+' of '+Object.keys(state.cases).length+' examples. ':'Saved results · '+items.length+' examples. ')+
    'Local model · '+state.model+(live?' · Run the suite for a consistent attempt limit.':'');
  const groups=new Map();
  for(const item of items){
    for(const slot of slots(item)){
      const r=side(item,slot);
      const label=r?nameOf(r):(item.mode==='models'?'Full function · ':'Rank edits · ')+(slot==='local'?item.local_model:item.model);
      if(!groups.has(label))groups.set(label,{list:[],missing:0});
      const group=groups.get(label);
      if(r)group.list.push(r);else group.missing++;
    }
  }
  const totals=[];
  for(const [label,{list,missing}] of groups){
    const mode=list[0]?.mode||'generate';
    const good=list.filter(r=>r.status==='verified');
    const n=list.length+missing;
    const first=good.filter(r=>r.steps.length===1).length;
    const duration=list.length?ms(list.reduce((total,r)=>total+r.ms,0)):'Unavailable';
    const bars=[['First try',first],['Verified',good.length]].map(([name,value])=>
      '<div class="barline"><span>'+name+'</span><progress value="'+value+'" max="'+n+
      '" aria-label="'+safe(label)+' '+name+'"></progress><strong>'+value+' / '+n+'</strong></div>');
    totals.push('<div class="card graph '+mode+'"><div class="spread"><h2>'+safe(label)+
      '</h2><small>'+duration+' · '+list.reduce((count,r)=>count+r.steps.length,0)+' attempts</small></div>'+
      bars.join('')+(missing?'<p class="fine">'+missing+' AI runs unavailable. Timing covers completed runs.</p>':'')+'</div>');
  }
  $('totals').innerHTML=totals.join('');
  $('results').replaceChildren();
  for(const item of items){
    const [a,b]=slots(item).map(k=>side(item,k));
    const cell=r=>r?badge(r.status)+'<small>'+safe(nameOf(r))+' · '+r.steps.length+' / '+r.limit+' attempts · '+ms(r.ms)+'</small>':r===null?badge('partial'):'—';
    const match=a?.patch&&b?.patch?(a.patch===b.patch?'Same fix':'Different fixes'):'—';
    const tr=document.createElement('tr');
    tr.innerHTML='<td><strong>'+safe((a||b).title)+'</strong></td><td>'+cell(a)+'</td><td>'+
      cell(b)+'</td><td>'+match+'</td><td><button class="tiny">Inspect →</button></td>';
    tr.querySelector('button').onclick=()=>{runs.set(item.id,item);select(item.id);page('desk');};
    tr.querySelector('button').disabled=busy;
    $('results').append(tr);
  }
}
async function runSuite(){
  if(!live||busy)return;
  const suite=$('suite').value;
  const keys=Object.keys(state.cases).filter(k=>suite==='all'||state.practical.includes(k)===(suite==='practical'));
  const mode=$('batchmode').value, limit=Number($('batchlimit').value);
  const fields=providerFields(mode,'Benchmark · '+keys.length+' built-in examples ('+suite+')',keys.length*limit);
  if(!fields)return;
  stopRequested=false;
  $('stop').hidden=false;
  $('stop').disabled=false;
  $('stop').textContent='Stop after case';
  setBusy(true,'Starting benchmark…');
  const results=[];
  try{
    for(const key of keys){
      notify('Running '+(results.length+1)+' of '+keys.length+' · '+state.cases[key]+'…','busy');
      const item=await post('/repair',{id:key,mode,limit,...fields});
      results.push(item);
      runs.set(key,item);
      batch=results;
      renderBenchmark();
      if(fields.provider && item.error)throw Error(item.error);
      if(stopRequested)break;
    }
    const count=results.filter(item=>item.error).length;
    notify('Completed '+results.length+' of '+keys.length+' examples.'+(count?' AI unavailable on '+count+' examples.':'')+' Save report to keep this run.');
  }catch(err){notify(err.message+' Completed examples are still available.','error');}
  finally{
    $('stop').hidden=true;
    setBusy(false);
    select(active);
    renderBenchmark();
  }
}

document.querySelectorAll('[data-page]').forEach(el=>el.onclick=()=>el.dataset.page==='reviews'?reviewAction('list'):page(el.dataset.page));
for(const id of ['limit','batchlimit']){
  for(let i=1;i<=6;i++) $(id).add(new Option(i+' attempt'+(i===1?'':'s'),i));
  $(id).value=3;
}
$('tools').hidden=$('new').hidden=$('batchtools').hidden=$('save').hidden=!live;
for(const id of ['provider','labProvider']){
  const picker=$(id);
  picker.add(new Option('Local · '+state.model,'local'));
  for(const m of state.cloudModels)picker.add(new Option('Groq · '+m.replace('openai/gpt-oss-','GPT-OSS ').toUpperCase(),m));
  picker.onchange=()=>{syncProvider(picker.value,true);notify();};
}
$('providerBar').hidden=!live;
syncProvider('local');
$('compareModels').onclick=()=>execute(active,'models');
$('checkGroq').onclick=checkGroq;
$('generate').onclick=()=>execute(active,'generate');
$('go').onclick=()=>execute(active,$('mode').value);
$('compare').onclick=()=>execute(active,'compare');
$('toggle').onclick=()=>{showSource=!showSource;renderCode();};
$('failed').onclick=()=>{onlyFailures=!onlyFailures;renderChecks();};
$('explain').onclick=explain;
$('batch').onclick=runSuite;
$('stop').onclick=()=>{stopRequested=true;$('stop').disabled=true;$('stop').textContent='Stopping…';};
$('save').onclick=saveReport;
$('export').onclick=()=>download(active+'.json',JSON.stringify(runs.get(active),cleanData,2),'application/json');
$('copy').onclick=async()=>{
  const view=trace(current())[index];
  try{
    await navigator.clipboard.writeText(view.diff&&!showSource?view.diff:view.source);
    $('copy').textContent='Copied';
    setTimeout(()=>$('copy').textContent='Copy',1400);
  }catch{notify('Clipboard unavailable. Select the code and use Ctrl+C.','error');}
};
function sourceSize(){
  const text=$('source').value;
  const length=Array.from(text.replace(/\n+$/,'')).length+1;
  $('sizeHint').textContent=length.toLocaleString('en-US')+' / 8,000';
  $('source').setCustomValidity(length>8000?'Allow space for the final newline.':'');
}
$('source').oninput=sourceSize;
sourceSize();
for(const key of Object.keys(state.presets||{}))$('preset').add(new Option(state.cases[key],key));
$('loadPreset').onclick=()=>{
  const preset=state.presets?.[$('preset').value];
  if(!preset){$('labError').textContent='Choose an example first.';return;}
  if(!confirm('Replace the current editor contents and both test groups with the selected example?'))return;
  $('source').value=preset.source;
  $('visible').value=preset.checks;
  $('holdout').value=preset.holdout;
  $('goal').value=preset.goal;
  $('source').scrollTop=0;
  $('labError').textContent='';
  sourceSize();
};
$('new').onclick=()=>{$('labError').textContent='';$('lab').showModal();};
$('close').onclick=()=>$('lab').close();
$('lab').oncancel=e=>{if(busy)e.preventDefault();};
$('import').onclick=()=>$('upload').click();
$('upload').onchange=async()=>{
  const file=$('upload').files[0];
  if(!file)return;
  $('upload').value='';
  try{
    if(!file.name.toLowerCase().endsWith('.py')||file.size>32768)throw Error('Choose a UTF-8 .py file up to 32 KiB.');
    const source=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()).replaceAll('\r\n','\n');
    if(Array.from(source.replace(/\n+$/,'')).length>=8000)throw Error('Choose a function up to 8,000 characters including its final newline.');
    $('source').value=source;
    sourceSize();
    $('labError').textContent='';
  }catch(err){$('labError').textContent=err.message;}
};
$('form').onsubmit=e=>{
  e.preventDefault();
  try{
    // Preserve the distinction between an integer and a decimal in the Python test data.
    const custom={source:$('source').value,goal:$('goal').value,checks:$('visible').value,holdout:$('holdout').value};
    JSON.parse(custom.checks);
    JSON.parse(custom.holdout);
    execute('custom',$('labMethod').value,custom,true);
  }catch{$('labError').textContent='Check JSON brackets, commas and lowercase true/false in both test boxes.';}
};
async function health(){
  if(!live){$('health').textContent='Saved report';return;}
  let ready=false;
  try{ready=(await (await fetch('/health')).json()).ready;}catch{}
  $('health').textContent=ready?'Ollama ready':'Ollama offline';
  $('health').className='pill '+(ready?'ready':'missing');
  $('health').title=ready?'Installed in local Ollama':'Local model unavailable. Offline search still works.';
}
select(state.runs[0].id);
health();

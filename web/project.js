// Project results are local to this tab. Only the server holds the complete candidate.
let projectRun=null;
function resetProject(){
  projectRun=null;
  for(const id of ['projectFiles','projectCalls','projectSummary','projectEvidence']) $(id).replaceChildren();
  $('projectReview').hidden=$('projectSearch').hidden=true;
  $('projectCount').textContent=0;
  $('projectStatus').textContent='Ready to scan';
  $('projectMessage').textContent='Run the existing tests to trace failures through the project.';
  $('projectBadge').className='badge waiting';
  $('projectBadge').textContent='Local only';
  $('projectTitle').textContent=$('projectName').value==='parcel_shop'?'Parcel Shop':$('projectName').value||'Project repair';
}
async function loadProjects(){
  if(!live||busy)return;
  setBusy(true,'Listing local project folders…');
  try{
    const old=$('projectName').value;
    const data=await post('/project',{action:'list'});
    $('projectName').replaceChildren(...data.names.map(name=>new Option(name==='parcel_shop'?'Parcel Shop · Demo':name,name)));
    if(data.names.includes(old))$('projectName').value=old;
    resetProject();
  }catch(err){notify(err.message,'error');}
  finally{setBusy(false);}
}
function renderProject(d){
  projectRun=d;
  const changes=new Set(d.edits.map(e=>e.path));
  const rows=d.results||d.visible;
  const ok=d.status==='verified'||d.status==='clean';
  const labels={failing:'Failures reproduced',verified:'Ready for developer review',clean:'All tests passed',
    unresolved:'No passing repair found',blocked:'Verification blocked',rejected:'Change withheld'};
  const stats=[['Python files',d.files.length],['Tests discovered',d.tests],['Visible failures',d.visible.length-passes(d.visible)],
    [d.results?'Now passing':'Held back',d.results?(passes(rows)+passes(d.final))+' / '+d.tests:d.holdouts||0]];
  $('projectSummary').innerHTML=stats.map(([k,v])=>'<div><small>'+k+'</small><strong>'+v+'</strong></div>').join('');
  $('projectCount').textContent=d.files.length;
  $('projectFiles').innerHTML=d.files.map(f=>'<details><summary class="pfile '+(changes.has(f.path)?'pchanged':'')+'"><code>'+
    safe(f.path)+'</code><small>'+(changes.has(f.path)?'Proposed':f.role)+'</small></summary><div class="pmeta">'+
    [...(f.symbols||[]),...(f.imports||[])].map(s=>'<code>'+safe(s)+'</code>').join('')+'</div></details>').join('');
  const edges=Object.entries(d.dependencies).filter(([name,deps])=>deps.length);
  $('projectCalls').innerHTML=edges.map(([name,deps])=>'<div><strong>'+safe(name)+'</strong>'+
    deps.map(x=>'<code>↳ '+safe(x)+'</code>').join('')+'</div>').join('')||'<small>No linked callers found.</small>';
  $('projectStatus').textContent=labels[d.status]||'Project scan';
  $('projectBadge').textContent=d.attempts?d.attempts+' attempts':'Local only';
  $('projectBadge').className='badge '+(ok?'pass':d.status==='failing'?'waiting':'fail');
  const notes=d.reserved==='passing'?' The last passing baseline test was reserved for a separate regression check.':'';
  const hint=d.creates?' The demo stays unchanged. Approval creates a complete working copy including its tests.':'';
  $('projectMessage').textContent=d.message+notes+hint;
  $('projectSearch').hidden=!live || !['failing','unresolved','verified'].includes(d.status);
  $('projectReview').hidden=!live||!d.ref;
  $('projectReview').textContent='Review '+changes.size+' changed file'+(changes.size===1?'':'s')+' →';
  $('projectRepair').textContent=d.status==='verified'?'Search again':'Find fixes';
  const trace=d.visible.filter(r=>!r.ok).map(r=>'<details class="trace"><summary>'+safe(r.call.split('::').at(-1))+
    '</summary><p>'+safe(r.trace.join(' → '))+'</p><p>Expected <code>'+safe(r.expected)+'</code> · Got <code>'+safe(r.actual)+'</code></p></details>').join('');
  const block=(title,subtitle,content)=>'<article class="card"><div class="spread panelhead"><h2>'+title+'</h2><small>'+safe(subtitle)+'</small></div>'+content+'</article>';
  const details=d.edits.map(e=>'<div class="projectEdit"><code>'+safe(e.path)+' · L'+e.line+'</code><span><del>'+safe(e.before.trim())+'</del><ins>'+safe(e.after.trim())+'</ins></span></div>').join('');
  const findings=(d.findings||[]).map(s=>'<p class="panelhead">'+safe(s)+'</p>').join('');
  $('projectEvidence').innerHTML=
    (findings?block('Syntax findings',d.findings.length+' files',findings):'')+
    (details?block('Suggested corrections',d.method,details+
       (d.diff?'<details><summary class="panelhead">Inspect full diff</summary>'+formattedDiff(d.diff)+'</details>':'')):'')+
    (trace?block('Failing call paths','Original project',trace):'')+
    (rows.length?block('Visible tests',score(rows)+' passed',reviewTable(rows,d.results?d.visible:null)):'')+
    (d.final.length?block('Holdout tests',score(d.final)+' passed',reviewTable(d.final)):'');
}
async function runProject(action){
  if(!live||busy)return;
  const name=$('projectName').value;
  const request={action,name};
  if(action==='repair'){
    if(!projectRun||projectRun.project!==name)return;
    request.version=projectRun.version;
    request.mode=$('projectMode').value;
  }
  setBusy(true,action==='scan'?'Mapping functions and running project tests…':'Testing candidate changes against the existing project suite…');
  try{renderProject(await post('/project',request));}
  catch(err){resetProject();notify(err.message,'error');}
  finally{setBusy(false);}
}
$('projectsTab').hidden=!live&&!state.projectDemo;
$('projectActions').hidden=!live;
$('projectName').onchange=resetProject;
$('projectScan').onclick=()=>runProject('scan');
$('projectRefresh').onclick=loadProjects;
$('projectRepair').onclick=()=>runProject('repair');
$('projectReview').onclick=()=>{if(projectRun?.ref)reviewAction('start',{ref:projectRun.ref});};
$('projectMode').options[1].textContent=state.model+' · rank edits';
if(!live&&state.projectDemo){
  page('projects');
  $('projectTitle').textContent='Parcel Shop';
  $('projectInstructions').textContent='Recorded project repair · Read-only results from the bundled checkout tests.';
  renderProject(state.projectDemo);
  $('projectStatus').textContent='Verified in the recorded run';
  $('projectMessage').textContent='The original charged 5,650 cents instead of 4,800. The correction subtracts the member discount and includes the free delivery threshold. The working files remain unchanged.';
}

if(live && location.hash==='#projects') page('projects');

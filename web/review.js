
// Review UI only submits intent. Approval is collected separately on the host desktop.
const reviewStates={
  pending:'Awaiting developer', changes:'Changes requested', blocked:'Tests failed',
  escalated:'External review needed', applied:'Applied locally', rejected:'Rejected',
  needs_rollback:'Recovery required', rolled_back:'Rolled back', failed:'Apply failed', conflict:'Manual recovery needed'
};
let ticket=null;
let reviewer='';
const reviewLabel=s=>'<span class="badge '+(s==='applied'?'pass':s==='pending'?'waiting':
  ['blocked','conflict','failed'].includes(s)?'fail':'partial')+'">'+safe(reviewStates[s]||s)+'</span>';
const when=iso=>safe(new Date(iso).toLocaleString());
function renderQueue(items){
  ticket=null;
  $('reviewTitle').textContent='Reviews';
  $('queue').textContent='Refresh';
  $('reviewContent').innerHTML='<p>Reviews and recovery copies stay on this computer. Every apply and rollback requires a separate desktop decision.</p>'+
    (items.length?'<div class="card table"><table><thead><tr><th>Proposal</th><th>Local file</th><th>Risk</th><th>State</th><th>Updated</th><th></th></tr></thead><tbody>'+
      items.map((r,i)=>'<tr><td>'+safe(r.id)+' · v'+r.revision+'</td><td>'+safe(r.file)+'</td><td>'+safe(r.risk)+'</td><td>'+
        reviewLabel(r.state)+'</td><td>'+when(r.updated)+'</td><td><button class="tiny" data-open="'+i+'">Open →</button></td></tr>').join('')+
      '</tbody></table></div>':'<article class="card extra"><h2>No proposals yet</h2><p>Open a passing edit in Workbench and select Review proposal.</p></article>');
  $('reviewContent').querySelectorAll('[data-open]').forEach(el=>el.onclick=()=>reviewAction('read',{id:items[el.dataset.open].id}));
}
function formattedDiff(diff){
  return '<pre class="changeSet" tabindex="0">'+diff.trimEnd().split('\n').map(line=>{
    const cls=line.startsWith('+')?'add':line.startsWith('-')?'del':'';
    return '<span class="'+cls+'">'+safe(line)+'</span>';
  }).join('')+'</pre>';
}
function reviewTable(rows,baseline){
  if(!rows.length)return '<p>Not run. Visible tests must pass first.</p>';
  return '<div class="table"><table><thead><tr><th>Call</th><th>Expected</th>'+(baseline?'<th>Before</th>':'')+
    '<th>Proposed</th><th>Result</th></tr></thead><tbody>'+rows.map((r,i)=>
    '<tr><td><code>'+safe(r.call)+'</code></td><td>'+safe(r.expected)+'</td>'+
    (baseline?'<td>'+safe(baseline[i].actual)+'</td>':'')+'<td>'+safe(r.actual)+'</td><td>'+
    (r.ok?'Pass':baseline?.[i].ok?'Regression':'Fail')+'</td></tr>').join('')+'</tbody></table></div>';
}
function renderTicket(d){
  ticket=d;
  $('providerBar').hidden=d.kind==='project';
  const e=d.evidence, canEdit=['pending','changes','blocked','escalated'].includes(d.state);
  const apply=d.state==='pending', undo=['applied','needs_rollback'].includes(d.state);
  const decision=apply?'Approve & apply':'Review rollback';
  const multi=d.kind==='project';
  const effect=multi?(d.creates?'Create a complete demo copy with '+d.targets.length+' files':'Update '+d.targets.length+' project file(s)'):d.creates?'Create a new working copy':'Replace the matching workspace file';
  $('reviewTitle').textContent=d.title;
  $('queue').textContent='All reviews';
  const notices={
    pending:'Check the exact change and tests below. Nothing has been applied.',
    changes:'Approval is paused. Submit a new revision and rerun the tests.',
    blocked:'Edit and retest the proposal. A failed test prevents approval.',
    escalated:'Sensitive operations require a separate senior review. PatchPilot cannot apply this revision.',
    rejected:'Closed without applying a change. Run the repair again for a new proposal.',
    applied:'This change was applied locally. Rollback requires a new desktop confirmation.',
    rolled_back:'The previous workspace state was restored.',
    failed:'The operation did not complete. Verify your files before opening a new proposal.',
    needs_rollback:'An interrupted operation could not be verified. Review the recovery copy before rolling back.',
    conflict:'The file changed or the operation could not finish safely. Check your local file and the history. Rerun your current source for a fresh review.'
  };
  $('reviewContent').innerHTML=
    '<div class="spread reviewline"><div class="inline">'+reviewLabel(d.state)+'<strong>'+safe(d.id)+' · Revision '+d.revision+
      '</strong></div><span>'+safe(d.method)+' · '+d.attempts+(d.attempts===1?' initial attempt · ':' initial attempts · ')+safe(d.author)+'</span></div>'+
    '<div class="reviewgrid"><div class="reviewstack"><article class="card reviewbox">'+
    '<h2>What failed?</h2><p>'+safe(d.issue)+'</p><h2>Why it matters</h2><p>'+safe(d.reason)+'</p>'+
    '<h2>Proposed correction</h2><p>'+safe(d.rationale)+'</p></article>'+
    (multi&&d.creates?'<article class="card"><div class="panelhead"><h2>Corrections against the demo</h2></div>'+formattedDiff(d.correction_diff)+'</article>':'')+
    '<article class="card"><div class="spread panelhead"><h2>'+(multi&&d.creates?'Working copy to create':'Exact change')+'</h2><code>'+safe(d.target)+'</code></div>'+
    formattedDiff(d.diff)+'<details class="panelhead"><summary>Full proposed source and file fingerprints</summary>'+
    '<pre class="fullSource">'+safe(d.candidate)+'</pre><p>Original · '+safe(d.original_hash)+'</p><p>Proposed · '+safe(d.new_hash)+'</p></details></article>'+
    '<article class="card"><div class="spread panelhead"><h2>Test evidence</h2><span class="badge '+(e.passed?'pass':'fail')+'">'+
    e.regressions.length+' regressions</span></div><div class="panelhead">Visible · '+score(e.visible)+' passed</div>'+
    reviewTable(e.visible,e.baseline)+'<div class="panelhead">Holdout · '+score(e.final)+'</div>'+reviewTable(e.final,e.original_final)+'</article>'+
    '<article class="card reviewbox"><h2>Decision history</h2>'+d.history.map(h=>
    '<div class="historyentry"><div class="spread"><strong>'+safe(h.event)+'</strong><small>v'+h.revision+' · '+when(h.at)+'</small></div><p>'+
      safe(h.actor)+(h.note?' · '+safe(h.note):'')+'</p>'+
      (h.diff?'<details><summary>View revision '+h.revision+'</summary>'+formattedDiff(h.diff)+'</details>':'')+'</div>').join('')+'</article></div>'+
    '<div class="reviewstack"><article class="card reviewbox"><div class="spread"><h2>Impact</h2><span class="badge partial">'+safe(d.risk)+' risk</span></div>'+
    '<p><strong>'+safe(effect)+'</strong></p><code>'+safe(d.target)+'</code>'+
    (multi?'<p>'+d.changed.length+' source file'+(d.changed.length===1?'':'s')+' corrected. Review every destination. External integrations are untested.</p><ul>'+d.targets.map(p=>'<li><code>'+safe(p)+'</code></li>').join('')+'</ul>':'<p>One file. External callers, integrations and production behavior are untested. Risk is a rule-based estimate.</p>')+
    '<p>A file opened from elsewhere stays untouched. No commit, merge or deployment.</p></article>'+
    '<article class="card reviewbox decision"><h2>Developer decision</h2><p>'+safe(notices[d.state]||d.state)+'</p>'+
    (d.feedback?'<p><strong>Feedback</strong> · '+safe(d.feedback)+'</p>':'')+
    (canEdit||undo?'<label>Reviewer name<input id="actor" maxlength="64" placeholder="Your name" autocomplete="off"></label>':'')+
    (apply||undo?'<label class="ack"><input id="ack" type="checkbox"><span>'+
    (multi?(undo?'I reviewed all destinations and authorize restoring the complete original project state.':'I reviewed every project file, the tests and risks. I authorize this exact set of local changes.'):undo?(d.creates?'I reviewed this revision and want to remove its created file.':'I reviewed this revision and want to restore the saved original.'):
    'I reviewed this exact revision, test results and risks. I authorize this local file change.')+
    '</span></label><button class="primary" id="decide">'+decision+' →</button><p class="fine">Confirm once more in the desktop window. Closing it cancels.</p>':'')+
    (canEdit?'<label>Feedback<textarea id="note" maxlength="1000" rows="3" placeholder="What needs to change?"></textarea></label>'+
    '<div class="inline"><button id="request">Request changes</button><button id="reject">Reject</button></div>'+
    (multi?'<p class="fine">A change request pauses this proposal. Scan the updated project for a fresh review.</p>':(d.state==='changes'?'<button id="rewrite" class="outline">Generate a revised function</button><button id="suggest">Rank an alternative edit</button><p class="fine">Uses the model selected above. Keep private test inputs and sensitive details out of feedback.</p>':'')+
    '<button id="edit">Edit & retest</button>'):'')+
    (!multi&&d.state==='applied'?'<div class="inline"><button id="py">Save .py</button><button id="patch">Download patch</button></div>':'')+
    '<div id="reviewError" role="alert"></div></article></div></div>';
  if($('actor')){
    $('actor').value=reviewer;
    $('actor').oninput=()=>reviewer=$('actor').value.trim();
  }
  if($('decide')) $('decide').onclick=()=>{
    if(!$('ack').checked){$('reviewError').textContent='Review the change and tick the confirmation box first.';return;}
    reviewAction(undo?'rollback':'apply',{reviewed:true,fingerprint:d.fingerprint});
  };
  if(!multi&&d.state==='applied'){
    $('py').onclick=()=>download('approved_'+d.file,d.candidate);
    $('patch').onclick=()=>download(d.file+'.patch',d.diff);
  }
  if(canEdit){
    $('request').onclick=()=>reviewAction('request',{note:$('note').value});
    $('reject').onclick=()=>reviewAction('reject',{note:$('note').value});
    if($('rewrite')) $('rewrite').onclick=()=>reviewAction('rewrite');
    if($('suggest')) $('suggest').onclick=()=>reviewAction('suggest');
    if($('edit'))$('edit').onclick=()=>{
      if(!reviewer){$('reviewError').textContent='Enter your reviewer name first.';$('actor').focus();return;}
      $('revisionText').value=d.candidate;
      $('revisionError').textContent='';
      $('revision').showModal();
    };
  }
}
async function reviewAction(action,fields={}){
  if(busy||!live)return;
  const decision=['apply','rollback'].includes(action);
  const start=['list','read','start'].includes(action);
  if(!start&&!reviewer){
    const msg='Enter your reviewer name before recording a decision.';
    if($('revision').open)$('revisionError').textContent=msg;
    else{$('reviewError').textContent=msg;$('actor').focus();}
    return;
  }
  const payload=start?{action,...fields}:{action,id:ticket.id,tag:ticket.tag,actor:reviewer,...fields};
  if(action==='rewrite'||action==='suggest'){
    const provider=providerFields(action,ticket.title+' · revision '+ticket.revision);
    if(!provider)return;
    Object.assign(payload,provider);
  }
  if(decision)$('ack').checked=false;
  setBusy(true,decision?'Waiting for desktop confirmation. Check the file path and exact change.':'Loading review and checking evidence…');
  if(action==='rewrite')notify('Generating a revised function from your feedback, then rerunning the original tests…','busy');
  if($('revision').open)$('revisionError').textContent='Running tests…';
  try{
    const data=await post('/review',payload);
    if(decision&&data.kind==='project') resetProject();
    if($('revision').open)$('revision').close();
    page('reviews');
    if(action==='list')renderQueue(data.tickets);
    else{
      renderTicket(data);
      if(decision && data.history[0].event.includes('cancelled'))notify('Confirmation cancelled. No file change.');
    }
  }catch(err){
    if($('revision').open)$('revisionError').textContent=err.message;
    else if(!start && $('reviewError'))$('reviewError').textContent=err.message;
    else notify(err.message,'error');
  }finally{setBusy(false);}
}
$('reviewsTab').hidden=!live;
$('startReview').onclick=()=>reviewAction('start',{ref:current().ref});
$('queue').onclick=()=>reviewAction('list');
$('revisionCancel').onclick=()=>$('revision').close();
$('revision').oncancel=e=>{if(busy)e.preventDefault();};
$('revisionSubmit').onclick=()=>reviewAction('revise',{candidate:$('revisionText').value});

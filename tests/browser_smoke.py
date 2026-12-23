"""Optional browser smoke tests. Run python tests/browser_smoke.py PATH_TO_CHROME."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import render
from pilot.engine import repair


def smoke(name, html, checks):
    script = """
<script>
function check(ok, msg){if(!ok)throw new Error(msg);}
function finish(msg){document.body.textContent=msg;}
const wait=()=>new Promise(resolve=>setTimeout(resolve,20));
(async()=>{
 """ + checks + """
 finish('PASS');
})().catch(err=>finish('FAIL '+err.message));
</script>
"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        folder = Path(temp)
        file = folder / "test.html"
        file.write_text(html.replace("</body>", script + "</body>"), encoding="utf-8")
        proc = subprocess.run([sys.argv[1], "--headless", "--dump-dom", "--virtual-time-budget=3000",
                               "--disable-extensions", "--disable-background-networking",
                               "--no-first-run", "--no-default-browser-check", "--window-size=1366,900",
                               "--user-data-dir=" + str(folder/"profile"), file.as_uri()],
                              capture_output=True, timeout=40, check=True)
        dom = proc.stdout.decode("utf-8", errors="replace")
        result = dom.split("<body>")[-1].split("</body>")[0].strip()
        if result != "PASS":
            raise AssertionError(name + " " + result[:180])
        print(name, "PASS")


if __name__ == "__main__":
    with patch("pilot.model.select", return_value=1):
        pair = repair("pagination", "compare")
    cases = [pair, repair("access"), repair("median"), repair("inventory")]
    smoke("saved comparison", render(cases), """
    check($('tools').hidden && $('new').hidden && $('save').hidden,'saved mode');
    check($('steps').children.length===3,'local AI');
    document.querySelector('.pair').click();
    check($('steps').children.length===4,'offline trace');
    $('steps').children[1].click();
    check($('score').textContent==='0 / 6 passed' && $('startReview').hidden,'failed attempt');
    $('steps').children[3].click();
    check($('score').textContent==='3 / 3 passed' && $('startReview').hidden && !$('patch'),'read-only holdout');
    $('toggle').click();
    check(!$('code').querySelector('.minus'),'source view');
    $('cases').children[1].click();
    check($('startReview').hidden && !$('py') && $('diagnosis').textContent.includes('66'),'veto');
    $('failed').click();
    check($('tests').children.length===1,'failure filter');
    $('cases').children[2].click();
    check($('status').textContent.includes('Unresolved'),'unresolved');
    $('cases').children[3].click();
    check($('code').querySelectorAll('.minus').length===2,'paired edit');
    document.querySelector('[data-page=bench]').click();
    check($('results').children.length===4,'benchmark rows');
    $('results').querySelector('button').click();
    check(active==='pagination'&&!$('desk').hidden,'inspector');
    """)
    initial = pair["offline"].copy()
    initial["ref"] = "private-reference"
    initial["source"] += "# </script> test\n"
    smoke("controls and report privacy", render([initial], token="private-token"), """
    const fake=""" + json.dumps(pair) + """;
    let calls=0;
    window.fetch=async (url,req)=>{
      calls++;
      const data=JSON.parse(req.body);
      return {ok:true,json:async()=>url==='/explain'?{text:'Explanation'}:
        data.mode==='compare'?fake:{...fake.offline,id:data.id}};
    };
    check($('code').querySelector('.plus') && !$('tools').hidden,'initial view');
    check(!$('startReview').hidden&&!$('patch')&&!$('py'),'approval gate');
    $('explain').click();await wait();
    check($('answer').textContent.includes('Explanation'),'model note');
    const capture={};
    download=(name,body)=>{capture[name]=body;};
    $('save').click();
    const saved=capture['PatchPilot-review.html'];
    check(!saved.includes('private-token')&&!saved.includes('private-reference'),'no live credentials');
    const doc=new DOMParser().parseFromString(saved,'text/html');
    const data=JSON.parse(doc.querySelector('#data').textContent.trim().slice(12,-1));
    check(data.runs[0].source.includes('script> test')&&!data.token,'escaped report');
    $('compare').click();await wait();
    document.querySelector('.pair').click();
    check(calls===2 && current().mode==='offline','switching must not rerun');
    $('go').click();await wait();
    check(!document.querySelector('.pair'),'single mode');
    $('new').click();check($('lab').open,'editor opens');
    $('visible').value='bad json';$('submit').click();
    check($('labError').textContent.includes('JSON'),'invalid input');
    $('visible').value='[[[18], true]]';$('submit').click();await wait();
    check(active==='custom'&&!$('lab').open,'custom result');
    page('bench');$('batch').click();await wait();
    check($('results').children.length===16&&!busy,'batch');
    """)
    with patch("pilot.model.chat", side_effect=["invalid", json.dumps({
            "source": "def page_count(items, page_size):\n    return (items + page_size - 1) // page_size",
            "reason": "A full page needs no extra page. <b>text</b>"})]):
        generated = repair("pagination", "generate")
    generated["ref"] = "test-generation"
    smoke("full function generation", render([initial], token="dummy"), """
    let sent;
    const example=""" + json.dumps(generated) + """;
    window.fetch=async(url,req)=>{
      sent=JSON.parse(req.body);
      return {ok:true,json:async()=>example};
    };
    $('generate').click();await wait();
    check(sent.mode==='generate' && current().mode==='generate','full function request');
    check(!$('startReview').hidden && !$('py') && !$('patch'),'human review required');
    check(!$('modelReason').querySelector('b') && $('modelReason').textContent.includes('<b>'),'escaped explanation');
    $('steps').children[1].click();
    check($('score').textContent==='Not run' && $('startReview').hidden,'blocked draft');
    page('bench');
    check($('results').textContent.includes('Full function') && $('totals').textContent.includes('Full function'),'generation benchmark');
    page('desk');$('new').click();
    $('goal').value='Respect the cutoff';$('labMethod').value='generate';
    $('visible').value='[[[18], 4.0]]';$('holdout').value='[[[35], 28.0]]';
    $('submit').click();await wait();
    check(sent.custom.goal==='Respect the cutoff' && sent.mode==='generate','custom requirement');
    check(sent.custom.checks.includes('4.0') && sent.custom.holdout.includes('28.0'),'preserve float expectations');
    """)
    report = Path(__file__).resolve().parents[1] / "docs" / "reports" / "Generation-Review.html"
    smoke("recorded full functions", report.read_text(encoding="utf-8"), """
    check(!live && $('new').hidden && $('tools').hidden && $('save').hidden,'read only');
    check(active==='median' && current().mode==='generate','featured case');
    check($('cases').children.length===10,'all recorded cases');
    for(const key of runs.keys()){
      select(key);
      for(let step=0;step<$('steps').children.length;step++){
        $('steps').children[step].click();
        check($('startReview').hidden && !$('py') && !$('patch'),'no review or apply in report');
        check($('code').textContent.includes('def '),'code rendered');
      }
    }
    page('bench');
    check($('results').children.length===10 && $('totals').textContent.includes('Full function'),'suite');
    """)
    smoke("explicit Groq consent and provider comparison", render([initial], token="dummy"), """
    const localResult=""" + json.dumps(generated) + """;
    const remote={...localResult,ref:'test-groq',provider:'groq',model:'Groq · '+state.cloudModels[0]};
    const result={id:'pagination',mode:'models',sides:['local','groq'],local:localResult,groq:remote};
    const posts=[], notices=[];
    let consent=false;
    window.confirm=msg=>{notices.push(msg);return consent;};
    window.fetch=async(path,req)=>{
      const body=JSON.parse(req.body);
      posts.push([path,body]);
      const reply=path==='/groq-check'?{model:state.cloudModels[0]}:path==='/explain'?{text:'Explanation'}:
        body.mode==='models'?result:body.mode==='offline'?localResult:remote;
      return {ok:true,json:async()=>reply};
    };
    check(!usingCloud() && $('compareModels').hidden && $('checkGroq').hidden,'local by default');
    $('provider').value=state.cloudModels[0];$('provider').onchange();
    check(!posts.length && !$('compareModels').hidden,'select without transmitting');
    $('checkGroq').click();$('compareModels').click();$('generate').click();$('explain').click();
    check(!posts.length && notices.length===4 && notices[1].includes('Holdout'),'cancel prevents transmission');
    consent=true;
    $('checkGroq').click();await wait();
    check(posts[0][0]==='/groq-check' && !posts[0][1].custom && !posts[0][1].ref,'key check only');
    $('compareModels').click();await wait();
    check(posts[1][1].mode==='models' && posts[1][1].cloud_consent===true && posts[1][1].provider==='groq','pair request');
    check(current().ref==='test-groq' && !$('startReview').hidden,'Groq proposal');
    document.querySelector('.pair').click();
    check(current().ref===localResult.ref && posts.length===2,'local proposal with separate reference');
    $('explain').click();await wait();
    check(posts.at(-1)[1].ref===localResult.ref && posts.at(-1)[1].provider==='groq','explicit provider explanation');
    let saved='';
    download=(name,text)=>{saved=text;};
    $('save').click();
    check(!saved.includes('test-groq')&&!saved.includes('test-generation')&&!saved.includes('dummy'),'drop both references');
    page('bench');
    check($('totals').children.length===2 && $('totals').textContent.includes('Groq'),'split provider scores');
    $('batchmode').value='models';
    consent=false;$('batch').click();await wait();
    check(notices.at(-1).includes('48 cloud requests') && posts.length===3,'suite consent and budget');
    page('desk');
    $('mode').value='offline';$('go').click();await wait();
    check(!posts.at(-1)[1].cloud_consent && !posts.at(-1)[1].provider,'offline never routes to Groq');
    $('new').click();$('labMethod').value='models';$('submit').click();await wait();
    check($('lab').open && posts.length===4,'custom cancel');
    $('close').click();
    $('provider').value='local';$('provider').onchange();
    check($('batchmode').value!=='models' && $('compareModels').hidden,'back to local');
    """)
    practical = repair("orders")
    practical["ref"] = "disposable-reference"
    smoke("larger function and private editor inputs", render([practical], token="dummy"), """
    check(!$('jump').hidden && $('code').scrollTop>0,'long diff jumps to correction');
    check($('cases').querySelectorAll('button').length===16,'all tasks');
    check($('cases').querySelector('.caseGroup').textContent==='Practical Python','new tasks');
    check(!$('startReview').hidden&&!$('py'),'no direct write');
    $('new').click();
    $('preset').value='orders';
    const original=$('source').value;
    window.confirm=()=>false;$('loadPreset').click();
    check($('source').value===original,'decline overwriting editor');
    window.confirm=()=>true;$('loadPreset').click();
    check($('source').value.length>2000&&$('source').maxLength===8000,'long template');
    check(JSON.parse($('visible').value)[0][1].net_cents===275,'nested values');
    let sent;
    window.fetch=async(url,req)=>{
      sent=JSON.parse(req.body);
      return {ok:true,json:async()=>({...state.runs[0],id:sent.id})};
    };
    $('submit').click();await wait();
    check(sent.custom.source.length>2000 && sent.custom.goal.length>0,'source submitted whole');
    check(sent.mode==='offline' && !sent.cloud_consent,'no cloud access');
    check(active==='custom' && !$('lab').open && !$('startReview').hidden,'test and review');
    let saved='';
    download=(name,html)=>{saved=html;};
    $('save').click();
    check(!saved.includes('disposable-reference')&&!saved.includes('"presets":'),'no hidden editor data or access');
    page('bench');$('suite').value='practical';$('batch').click();await wait();
    check($('results').children.length===6,'focused practical suite');
    $('suite').value='classic';$('batch').click();await wait();
    check($('results').children.length===10,'original suite');
    """)
    from pilot.reviews import Reviews
    with tempfile.TemporaryDirectory() as tmp:
        initial["source"] = pair["offline"]["source"]
        doc = Reviews(tmp).dispatch({"action":"start", "ref":"initial"}, {"initial":(initial,None)})
    smoke("developer review", render([initial], token="local-test"), """
    const reviewData=""" + json.dumps(doc) + """;
    let posts=[];
    window.fetch=async (url,req)=>{
      const data=JSON.parse(req.body);
      posts.push(data);
      return {ok:true,json:async()=>data.action==='list'?{tickets:[reviewData]}:reviewData};
    };
    $('startReview').click();await wait();
    check(posts[0].action==='start' && !$('reviews').hidden,'review route');
    check($('reviewContent').textContent.includes('workspace/pagination.py'),'target');
    check(!$('ack').checked && $('reviewContent').querySelectorAll('tbody tr').length===9,'evidence');
    $('decide').click();check(posts.length===1,'acknowledgement required');
    $('actor').value='Reviewer';$('actor').dispatchEvent(new Event('input'));
    $('ack').checked=true;$('decide').click();await wait();
    check(posts[1].fingerprint===reviewData.fingerprint && posts[1].action==='apply','bound intent');
    check(!$('ack').checked && !$('py'),'no implied approval');
    $('edit').click();check($('revision').open,'editor');$('revisionCancel').click();
    renderTicket({...reviewData,state:'changes',feedback:'Clarify behavior'});
    check(!$('decide'),'no approval during change request');
    $('rewrite').click();await wait();
    check(posts.at(-1).action==='rewrite' && !$('ack').checked,'rewrite requires fresh vote');
    $('queue').click();await wait();
    check($('reviewContent').querySelector('[data-open]'),'local history');
    """)
    from pilot import projects
    with tempfile.TemporaryDirectory() as tmp:
        scan, _ = projects.inspect(Path(tmp), projects.DEMO)
        project, record = projects.inspect(Path(tmp), projects.DEMO, "repair")
        project["ref"] = record["ref"] = "temporary-project-ref"
        review = Reviews(tmp).dispatch({"action":"start", "ref":record["ref"]}, {record["ref"]:(record,None)})
    smoke("project scan, edits, privacy and review", render([initial],token="test"), """
    const scan="""+json.dumps(scan)+""", proposal="""+json.dumps(project)+""", doc="""+json.dumps(review)+""";
    const calls=[];
    window.fetch=async(url,req)=>{
      const input=JSON.parse(req.body);
      calls.push(input);
      const value={list:{names:['parcel_shop']},scan,repair:proposal,start:doc}[input.action];
      return {ok:true,json:async()=>value};
    };
    $('projectsTab').click();await wait();
    check(!$('projects').hidden && $('providerBar').hidden && $('save').hidden,'project privacy');
    $('projectScan').click();await wait();
    check($('projectFiles').querySelectorAll('summary').length===6,'six files');
    check($('projectEvidence').querySelectorAll('.trace').length===3 && $('projectReview').hidden,'original failures');
    $('projectRepair').click();await wait();
    check(calls[2].version===scan.version && calls[2].mode==='offline','snapshot binding');
    check($('projectEvidence').querySelectorAll('ins').length===2,'two lines corrected');
    check($('projectSummary').textContent.includes('8 / 8')&&!$('projectReview').hidden,'passes');
    $('projectReview').click();await wait();
    check(calls.at(-1).ref==='temporary-project-ref' && !$('reviews').hidden,'project review reference');
    check(!$('ack').checked && !$('edit')&&!$('py')&&!$('patch'),'no shortcuts');
    check($('reviewContent').querySelectorAll('.changeSet').length===2,'correction and new files');
    $('decide').click();check(calls.length===4,'browser cannot apply');
    page('desk');
    let saved='';
    download=(name,data)=>saved=data;
    $('save').click();
    check(!saved.includes('temporary-project-ref')&&!saved.includes('test_combined_receipt'),'private project');
    """)
    import html
    demo = render(cases).replace('const state={','const state={"projectDemo":'+json.dumps(
        {k:v for k,v in project.items() if k!="ref"})+',',1)
    smoke("project mobile layout", '<html><body><iframe width="375" height="900" srcdoc="'+html.escape(demo,quote=True)+'"></iframe></body></html>', """
    const frame=document.querySelector('iframe');
    if(!frame.contentDocument.getElementById('projectTitle') || frame.contentDocument.readyState!=='complete'){
      await new Promise(resolve=>frame.addEventListener('load',resolve,{once:true}));
    }
    const w=frame.contentWindow;
    check(!w.document.getElementById('projects').hidden,'demo opens');
    check(w.document.documentElement.scrollWidth<=w.innerWidth,'project layout overflow');
    check(w.document.getElementById('projectReview').hidden,'static report cannot review');
    """)
    body = html.escape(render(cases), quote=True)
    smoke("responsive layout", '<html><body><iframe width="375" height="960" srcdoc="'+body+'"></iframe></body></html>', """
    const frame=document.querySelector('iframe');
    if(!frame.contentDocument.getElementById('title') || frame.contentDocument.readyState!=='complete'){
      await new Promise(resolve=>frame.addEventListener('load',resolve,{once:true}));
    }
    const win=frame.contentWindow;
    check(win.document.getElementById('title').textContent==='Page count','frame rendered');
    for(const id of ['desk','bench','guide']){
      win.page(id);
      check(win.document.documentElement.scrollWidth<=win.innerWidth,'horizontal overflow '+id);
    }
    """)

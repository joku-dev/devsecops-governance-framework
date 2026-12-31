import assert from 'node:assert/strict';
import test from 'node:test';
import { runtimeApi, RuntimeApiError } from '../src/runtime-api.ts';
import { validateNativeManualHistory } from '../src/native-manual-result-types.ts';

// Deliberate transport/DOM fixture; the Python tests execute actual durable
// native assessments and encrypted receipts independently.
const repo = 'repo_'+'a'.repeat(128), other = 'repo_'+'b'.repeat(128), hash='c'.repeat(128);
const ref = () => ({ profile:'axiom-evidence-v1',id:'d'.repeat(32),content_digest:{algorithm:'sha512',value:hash},receipt_digest:hash });
function page() { return { schema_version:1,profile:'axiom-native-manual-result-history-v1',repository_id:repo,
  entries:[{ entry_kind:'recorded_manual',repository_id:repo,intake_job_id:'job_'+'e'.repeat(32),record_reference:ref(),conflict_reference:null,
    recorded_report_at:'2026-12-11T04:00:00Z',source_report_job_id:'job_'+'f'.repeat(32),source_parent_job_id:'job_'+'0'.repeat(32),
    baseline_id:'l1-baseline-v1.1.3',domain:'devsecops',profile:'released-l1',
    controls:Array.from({length:16},(_,i)=>({control_id:'DSCB-L1-REQ-'+String(i+1).padStart(3,'0'),status:i?'not_tested':'fail'})),
    summary:{total_controls:16,pass:0,fail:1,not_tested:15,not_applicable:0,applicable_controls:16,tested_controls:1},
    decision:'findings',requested_enforcement:'report-only',commitments:{semantic_digest:hash,report_result_digest:hash,parent_result_digest:hash,
      evaluation_digest:hash,projection_sha512:hash,result_content_digest:{algorithm:'sha512',value:hash}},source_graph_verification:'recorded_at_intake'}],
  next_cursor:null,scope:'retained_manual_candidates',history_completeness:'not_established',official_latest:false,governance_acceptance:false,blocking_authorized:false,freshness_renewed:false }; }

test('manual history binds all16 statuses, receipt commitments, repository and authority without unknown prose',()=>{
  const value=page(); assert.deepEqual(validateNativeManualHistory(value,repo),value);
  const policyOnly=page(); policyOnly.entries[0].controls.forEach(row=>{row.status='pass';});
  policyOnly.entries[0].summary={total_controls:16,pass:16,fail:0,not_tested:0,not_applicable:0,applicable_controls:16,tested_controls:16};
  assert.equal(validateNativeManualHistory(policyOnly,repo).entries[0].decision,'findings');
  for(const delta of [{repository_id:other},{official_latest:true},{freshness_renewed:true},{entries:[...value.entries,...value.entries]},
    {extra:'private prose'},{next_cursor:'ü'.repeat(2049)},{history_completeness:'complete'}]) assert.throws(()=>validateNativeManualHistory({...value,...delta},repo));
  for(const mutate of [(v:ReturnType<typeof page>)=>{v.entries[0].controls[1]=v.entries[0].controls[0];},
    (v:ReturnType<typeof page>)=>{v.entries[0].summary.fail=2;},(v:ReturnType<typeof page>)=>{v.entries[0].commitments.semantic_digest='bad';},
    (v:ReturnType<typeof page>)=>{v.entries[0].record_reference.content_digest.value='bad';},(v:ReturnType<typeof page>)=>{v.entries[0].decision='no_findings_in_declared_input';}]) {
      const changed=page(); mutate(changed); assert.throws(()=>validateNativeManualHistory(changed,repo));
  }
});

test('manual history transport is same-origin, bounded while streaming and rejects private error bodies',async()=>{
  const original=globalThis.fetch;
  try {
    globalThis.fetch=async(input,init)=>{assert.match(String(input),/native-manual-results\?limit=20&cursor=a%2Bb%2F%3D/);assert.equal(init?.cache,'no-store');assert.equal(init?.credentials,'same-origin');return Response.json(page());};
    assert.equal((await runtimeApi.nativeManualResults(repo,'a+b/=')).entries.length,1);
    for(const response of [new Response('x',{headers:{'Content-Type':'text/html'}}),new Response(' '.repeat(131073),{headers:{'Content-Type':'application/json'}}),
      new Response('{}',{headers:{'Content-Type':'application/json','Content-Length':'3'}}),new Response(new Uint8Array([255]),{headers:{'Content-Type':'application/json'}})]) {
      globalThis.fetch=async()=>response; await assert.rejects(()=>runtimeApi.nativeManualResults(repo));
    }
    globalThis.fetch=async()=>Response.json({detail:{code:'denied',raw_private:'SECRET'}},{status:401});
    await assert.rejects(()=>runtimeApi.nativeManualResults(repo),(error:unknown)=>error instanceof RuntimeApiError && error.status===401 && !error.message.includes('SECRET'));
  } finally {globalThis.fetch=original;}
});

test('actual mounted manual-history panel loads16 rows and drops stale success or401 on repository/session changes',async()=>{
  const {JSDOM}=await import('jsdom'),{createServer}=await import('vite'),{resolve}=await import('node:path');
  const original=globalThis.fetch, saved=new Map<string,PropertyDescriptor|undefined>();
  const dom=new JSDOM('<div id="root"></div>',{url:'https://control.example',pretendToBeVisual:true});
  const define=(name:string,value:unknown)=>{saved.set(name,Object.getOwnPropertyDescriptor(globalThis,name));Object.defineProperty(globalThis,name,{value,configurable:true,writable:true});};
  let vite:Awaited<ReturnType<typeof createServer>>|undefined,root:{render:(node:unknown)=>void;unmount:()=>void}|undefined;
  let act:typeof import('react').act|undefined;
  try {
    for(const key of ['window','document','navigator','HTMLElement','Element','Node','Event','MouseEvent','MutationObserver','getComputedStyle']) define(key,(dom.window as unknown as Record<string,unknown>)[key]);
    define('IS_REACT_ACT_ENVIRONMENT',true);define('requestAnimationFrame',dom.window.requestAnimationFrame.bind(dom.window));define('cancelAnimationFrame',dom.window.cancelAnimationFrame.bind(dom.window));
    define('ResizeObserver',class{observe(){} unobserve(){} disconnect(){}});
    vite=await createServer({root:resolve(import.meta.dirname,'..'),server:{middlewareMode:true,hmr:false},appType:'custom'});
    const React=await import('react');act=React.act;const {createRoot}=await import('react-dom/client');
    const {NativeManualResultView}=await vite.ssrLoadModule('/src/NativeManualResultView.tsx');
    root=createRoot(dom.window.document.getElementById('root'));
    const session={subject:'reader',service_identity:false,csrf:'session',repository_roles:{[repo]:['viewer']}};
    const button=(text:string)=>[...dom.window.document.querySelectorAll('button')].find(v=>v.textContent===text) as HTMLButtonElement|undefined;
    const wait=async(predicate:()=>boolean)=>{for(let i=0;i<100;i++){if(predicate())return;await act!(async()=>{await new Promise(r=>setTimeout(r,10));});}assert.fail('manual panel did not reach expected state');};
    const click=async(text:string)=>{assert.ok(button(text));await act!(async()=>button(text)!.click());};
    globalThis.fetch=async()=>Response.json(page());
    await act(async()=>root!.render(React.createElement(NativeManualResultView,{repository:repo,session})));
    await click('Aufgenommene Bewertungen laden');await wait(()=>dom.window.document.querySelectorAll('tbody tr').length===16);
    assert.match(dom.window.document.body.textContent||'',/DSCB-L1-REQ-016/);
    let unauthorized=0;const scope={isCurrent:()=>true,unauthorized:()=>{unauthorized++;}};
    for(const status of [200,401]){
      let complete:(response:Response)=>void=()=>{};globalThis.fetch=()=>new Promise(resolve=>{complete=resolve;});
      await act(async()=>root!.render(React.createElement(NativeManualResultView,{key:'old-'+status,repository:repo,session,scope})));
      await click('Aufgenommene Bewertungen laden');
      await act(async()=>root!.render(React.createElement(NativeManualResultView,{key:'new-'+status,repository:other,session:{...session,csrf:'replacement'},scope})));
      await act(async()=>{complete(Response.json(status===200?page():{detail:{code:'login_required'}},{status}));await new Promise(r=>setTimeout(r,10));});
      assert.equal(dom.window.document.querySelector('tbody'),null);assert.equal(unauthorized,0);
    }
  } finally {
    if(root&&act)await act(async()=>root!.unmount());await vite?.close();dom.window.close();globalThis.fetch=original;
    for(const[key,descriptor]of saved){if(descriptor)Object.defineProperty(globalThis,key,descriptor);else Reflect.deleteProperty(globalThis,key);}
  }
});

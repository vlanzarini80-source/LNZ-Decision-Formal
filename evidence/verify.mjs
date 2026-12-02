// Node.js 20+, no external packages. Integrity, not independent attestation.
import {createHash,createPublicKey,verify} from 'node:crypto';
import {readFileSync,mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const sha=x=>createHash('sha256').update(x).digest('hex');
function check(a,statement){
 const q=a.request,x=JSON.parse(a.receiptRaw),e=JSON.parse(x.payload);
 const key=createPublicKey(a.publicKey);
 assert.equal(key.asymmetricKeyType,'ed25519');
 assert.match(x.signature,/^[a-f0-9]{128}$/);
 assert(verify(null,Buffer.from(x.payload),key,Buffer.from(x.signature,'hex')),'signature');
 assert.equal(e.worker,sha(key.export({type:'spki',format:'der'})));
 assert.equal(e.protocol,'LNZ-MATHLIB-1');
 assert.equal(q.statement,statement);
 for(const k of ['requestId','context','contextHash','statementHash','proofHash','manifestHash'])assert.equal(e[k],q[k],k);
 assert.equal(sha(q.statement),e.statementHash);
 assert.equal(sha(q.proof),e.proofHash);
 assert.equal(q.context,'base');
 const context='import Mathlib\nopen Finset\nset_option autoImplicit false\n';
 assert.equal(sha(context),e.contextHash);
 assert.equal(a.source,context+'theorem lnz_candidate '+q.statement+' := by\n'+q.proof.slice(3)+'\n#print axioms lnz_candidate\n');
 assert.equal(sha(a.source),e.sourceHash);
 assert.equal(a.sourceHash,e.sourceHash);
 assert.equal(sha(e.log),e.logHash);
 assert.equal(a.log,e.log);
 assert.equal(a.verdict,e.status);
 assert.equal(a.exitCode,e.exitCode);
 assert.equal(e.certified,false);
 if(e.status==='ACCEPTED'){
  assert.equal(e.exitCode,0);
  assert(!/sorry|error:/i.test(e.log));
  const m=[...e.log.matchAll(/'lnz_candidate' depends on axioms: \[([^\]]*)\]/g)];
  const none=e.log.split("'lnz_candidate' does not depend on any axioms").length-1;
  assert.equal(m.length+none,1);
  if(m.length)assert(m[0][1].split(',').every(x=>['propext','Classical.choice','Quot.sound'].includes(x.trim())));
 }else{assert.equal(e.status,'REJECTED');assert.equal(e.exitCode,1);assert(e.log.includes('error:'));}
 return e;
}
const d=JSON.parse(readFileSync(process.argv[2],'utf8'));
assert.equal(d.schema,'LNZ-PUBLIC-EVIDENCE-1');
assert(Array.isArray(d.attempts)&&d.attempts.length>0);
const seen=new Set();
for(const a of d.attempts){
 const e=check(a,d.statement);
 assert(!seen.has(e.requestId));seen.add(e.requestId);
 console.log('PASS',a.revision,e.status,e.sourceHash);
 for(const [name,mutate] of [
 ['source',b=>b.source+='\n'],
 ['proof',b=>b.request.proof+=' '],
 ['statement',b=>b.request.statement+=' '],
 ['log',b=>b.log+=' '],
 ['signature',b=>{const x=JSON.parse(b.receiptRaw);x.signature=(x.signature[0]==='0'?'1':'0')+x.signature.slice(1);b.receiptRaw=JSON.stringify(x)}],
 ['verdict',b=>b.verdict='TAMPERED'],
 ['request',b=>b.request.requestId+='x'],
 ['payload',b=>{const x=JSON.parse(b.receiptRaw);x.payload+=' ';b.receiptRaw=JSON.stringify(x)}]
 ]){const b=structuredClone(a);mutate(b);assert.throws(()=>check(b,d.statement),undefined,name);console.log('NEGATIVE PASS',a.revision,name);}
}
if(process.argv[3]){
 mkdirSync(process.argv[3],{recursive:true});
 for(const a of d.attempts){assert(Number.isSafeInteger(a.revision)&&a.revision>=0);writeFileSync(join(process.argv[3],'Candidate_'+a.revision+'.lean'),a.source,{flag:'wx'});}
}
console.log('INTEGRITY PASS; signer identity, CI provenance, independent Lean reproduction and autonomy NOT ATTESTED');

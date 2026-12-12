import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createEvidenceReader} from './batch-github-reader.mjs';
import {gitBlob} from './batch-store.mjs';
const base='https://api.github.com/repos/Dannymor94/autoLoop',ref='a'.repeat(40),bytes=Buffer.from('fixed source'),sha=gitBlob(bytes);
const data={type:'file',path:'coordinator/cloud-batch.mjs',sha,encoding:'base64',content:bytes.toString('base64')};
const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'content-type':'application/json'}});
function harness(){const calls=[];let mode='ok';const reader=createEvidenceReader({token:'fixture-secret',fetcher:async(url,options)=>{
 calls.push({url,options});
 if(url.startsWith(base+'/contents/'))return json(mode==='hash'?{...data,sha:'f'.repeat(40)}:mode==='encoding'?{...data,content:'?'}:data);
 if(url.startsWith(base+'/git/blobs/'))return json(data);
 if(url.startsWith(base+'/actions/runs/'))return json({fixture:true});
 if(url===base+'/actions/jobs/101/logs')return new Response(null,{status:302,headers:{location:mode==='host'?'https://example.com/log':'https://fixture.blob.core.windows.net/log?sig=fixture'}});
 if(url.startsWith('https://fixture.blob.core.windows.net/'))return new Response('log fixture');
 throw Error('UNEXPECTED');
 }});return {reader,calls,mode:v=>mode=v};}
test('exact file and blob hashes verified',async()=>{const h=harness();assert.deepEqual(await h.reader.file(data.path,ref),{sha,content:'fixed source'});assert.deepEqual(await h.reader.blob(sha),{sha,content:'fixed source'});assert.equal(h.calls.length,2);});
test('invalid file scope or ref rejected before network',async()=>{const h=harness();await assert.rejects(h.reader.file('../secrets',ref),/BAD_FILE_SCOPE/);await assert.rejects(h.reader.file(data.path,'main'),/BAD_FILE_SCOPE/);assert.equal(h.calls.length,0);});
test('bad blob hash and encoding fail closed',async()=>{const h=harness();h.mode('hash');await assert.rejects(h.reader.file(data.path,ref),/BAD_BLOB/);h.mode('encoding');await assert.rejects(h.reader.file(data.path,ref),/BAD_ENCODING/);});
test('exact run and attempt only',async()=>{const h=harness();await h.reader.run(101,1);await h.reader.jobs(101,1);await assert.rejects(h.reader.run(101,2),/BAD_RUN_SCOPE/);assert.deepEqual(h.calls.map(x=>x.url),[base+'/actions/runs/101/attempts/1',base+'/actions/runs/101/attempts/1/jobs?per_page=100']);});
test('log redirect does not forward credentials',async()=>{const h=harness();assert.equal(await h.reader.log(101),'log fixture');assert.equal(h.calls[0].options.headers.Authorization,'Bearer fixture-secret');assert.equal(h.calls[0].options.redirect,'manual');assert.equal(h.calls[1].options.headers,undefined);assert.equal(h.calls[1].options.redirect,'error');});
test('unapproved redirect host stops before download',async()=>{const h=harness();h.mode('host');await assert.rejects(h.reader.log(101),/BAD_LOG_HOST/);assert.equal(h.calls.length,1);});

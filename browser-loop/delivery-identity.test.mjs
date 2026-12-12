import * as api from "./delivery-identity.mjs";
function runTests(api){
 const q={schema:1,epoch:"al514-loop-1",revision:3,rounds:[{round:1,state:"RESULT",claim:{input_commit:"5f3aadafde113928f35ca3f8f7bf88c51c702255",run_id:46966001364,run_attempt:1},result:{sha256:"8cf925f1dce9d93e95f3d67288e388d219ab6e80c0d1314e23cfffc0d7ee32b2"}},{round:2,state:"WAITING"},{round:3,state:"WAITING"}]};
 const preview=api.deliveryIdentity(q),base={preview,snapshot:q,checkedAt:1000,now:2000,stopped:false,enabled:true,routeMatches:true,documentMatches:true,receiptExists:false,error:null};
 let n=0;const check=(ok)=>{if(!ok)throw Error("assertion failed "+n);n++};
 const reject=(over,code)=>{try{api.prepareHandoff({...base,...over});}catch(e){check(e.message===code);return;}throw Error("expected "+code)};
 const p=api.prepareHandoff(base);check(p.state==="PREPARED_NOT_SENT"&&p.text.includes("attempt=1")&&p.text.includes(preview.result_sha256));
 for(const k of Object.keys(preview))reject({preview:{...preview,[k]:null}},"IDENTITY_CHANGED");
 reject({stopped:true},"STOPPED");reject({enabled:false},"STOPPED");reject({routeMatches:false},"ROUTE_CHANGED");reject({documentMatches:false},"ROUTE_CHANGED");reject({receiptExists:true},"RECONCILE_REQUIRED");reject({error:"HTTP_403"},"STALE_OBSERVATION");reject({now:16001},"STALE_OBSERVATION");reject({now:999},"STALE_OBSERVATION");reject({snapshot:{...q,revision:4}},"BAD_ROUND");reject({preview:{...preview,chat:"private"}},"IDENTITY_CHANGED");
 return n;
}
console.log(`AL514 delivery identity: ${runTests(api)} assertions PASS`);

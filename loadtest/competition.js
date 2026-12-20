import http from 'k6/http'
import {sleep,check} from 'k6'
import exec from 'k6/execution'
const base=__ENV.API_BASE||'http://127.0.0.1:8000/api/v1'
const tokens=JSON.parse(open(__ENV.TOKENS||'./tokens.json'))
const files=__ENV.FIXTURES?JSON.parse(open(__ENV.FIXTURES)).map(path=>open(path,'b')):[]
export const options={
 scenarios:{
  polling:{executor:'constant-vus',vus:1000,duration:'10m',exec:'poll'},
  dashboard:{executor:'constant-vus',vus:2,duration:'10m',exec:'admin'},
  ...(files.length?{uploads:{executor:'constant-arrival-rate',rate:30,timeUnit:'1m',duration:'10m',preAllocatedVUs:20,maxVUs:100,exec:'upload'}}:{})
 },
 thresholds:{'http_req_duration{kind:read}':['p(95)<150'],'http_req_duration{kind:write}':['p(95)<400'],'http_req_failed':['rate==0']}
}
function call(method,path,body,token,zip=false){
 const response=http.request(method,base+path,body,{headers:{Authorization:'Bearer '+token,'Content-Type':zip?'application/octet-stream':'application/json'},tags:{kind:method==='GET'?'read':'write'}})
 check(response,{success:r=>r.status<400})
 return response
}
export function poll(){call('GET','/leaderboard',null,tokens.students[(__VU-1)%tokens.students.length]);sleep(5)}
export function admin(){call('GET','/admin/overview',null,tokens.admin);sleep(5)}
export function upload(){
 const i=exec.scenario.iterationInTest, data=files[i%files.length], token=tokens.students[i%tokens.students.length]
 const init=call('POST','/uploads/init',JSON.stringify({size_bytes:data.byteLength}),token).json()
 if(!init.id)return
 for(let n=0;n*init.chunk_size<data.byteLength;n++)
  call('PUT','/uploads/'+init.id+'/chunks/'+n,data.slice(n*init.chunk_size,(n+1)*init.chunk_size),token,true)
 call('POST','/uploads/'+init.id+'/complete','{}',token)
}

const sample={
 history:[
 {name:'resnet_v3.zip',score:91.24,status:'COMPLETED',date:'12 Dec 2026',f1:90.78},
 {name:'resnet_v2.zip',score:null,status:'FAILED_USER_ERROR',date:'11 Dec 2026',error:'The predictor returned an unknown class. Check your label order.'},
 {name:'baseline.zip',score:84.36,status:'COMPLETED',date:'10 Dec 2026',f1:82.61}
 ]
}
const names=['Kabir Shah','Dia Kapoor','Arjun Das','Mira Sinha','Ishaan Mehta','Ananya Rao','Dev Batra','Zoya Patel','Neel Nair','Tara Bose','Aryan Jain','Aditi Singh']
function rankings(state){
 return names.map((name,i)=>{
 const student=i===5
 const best=state.history.filter(h=>h.score!=null).sort((a,b)=>b.score-a.score||b.f1-a.f1)[0]
 return {name,student,score:student?best.score:[97.42,96.84,94.31,93.52,92.91,0,89.93,89.43,88.76,87.54,86.43,83.92][i],f1:student?best.f1:96.17-i*1.31}
 }).sort((a,b)=>b.score-a.score||b.f1-a.f1).map((r,i)=>({...r,rank:i+1}))
}

export function sampleResults(displayName){
 const history=sample.history.map((h,i)=>({...h,id:'sample-'+i,sample:true}))
 const board=rankings(sample).map(r=>({...r,name:r.student?displayName:r.name===displayName?r.name+' (sample)':r.name}))
 return {history,board}
}

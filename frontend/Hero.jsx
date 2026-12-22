import React,{useEffect,useRef} from 'react'

/* Hero moment: a minimal feed-forward network. Signals travel layer to layer, the neurons they
   reach light up and the output settles on one node. Hover a neuron to see its connections,
   click one to fire a signal from it.
*/

const LAYERS=[4,6,6,6,3]
const W=560,H=280,PAD_X=36,PAD_Y=28,HOP=420,EVERY=1600
const SKY=[61,189,247],NAVY8=[30,42,74],NAVY7=[43,58,99],WHITE=[255,255,255]
const mix=(a,b,f)=>a.map((v,i)=>Math.round(v+(b[i]-v)*f))
const rgb=(c,a=1)=>`rgba(${c[0]},${c[1]},${c[2]},${a})`
const ease=t=>t<.5?4*t*t*t:1-(-2*t+2)**3/2

const nodes=LAYERS.map((n,l)=>{
 const x=PAD_X+l*(W-2*PAD_X)/(LAYERS.length-1),gap=Math.min(40,(H-2*PAD_Y)/(Math.max(...LAYERS)-1))
 return Array.from({length:n},(_,i)=>({x,y:H/2+(i-(n-1)/2)*gap}))
})
function rng(seed){return()=>(seed=seed*16807%2147483647)/2147483647}
/* Which neurons a signal reaches: a few per layer, exactly one at the output. */
function pick(seed,fromLayer=0,fromNode){
 const r=rng(seed*9301+17)
 return LAYERS.map((n,l)=>{
  if(l<fromLayer)return[]
  if(l===fromLayer&&fromNode!=null)return[fromNode]
  if(l===LAYERS.length-1)return[Math.floor(r()*n)]
  const k=l===0?2:2+Math.floor(r()*2),s=new Set();while(s.size<k)s.add(Math.floor(r()*n));return[...s]
 })
}

export function Network({caption=true}){
 const ref=useRef(null)
 useEffect(()=>{
  const c=ref.current,ctx=c.getContext('2d')
  const reduced=matchMedia('(prefers-reduced-motion: reduce)')
  const act=LAYERS.map(n=>Array(n).fill(0))
  let waves=[],next=0,count=0,frame=0,last=performance.now(),visible=true,scale=1,hover=null
  function spawn(now,fromLayer=0,fromNode){waves.push({start:now,from:fromLayer,hit:LAYERS.map(()=>false),active:pick(++count,fromLayer,fromNode)})}
  function size(){const dpr=Math.min(2,devicePixelRatio||1);scale=c.clientWidth/W;c.width=Math.round(c.clientWidth*dpr);c.height=Math.round(c.clientWidth*H/W*dpr);ctx.setTransform(dpr*scale,0,0,dpr*scale,0,0);if(reduced.matches)still();else draw(performance.now())}
  function draw(now){
   ctx.clearRect(0,0,W,H)
   /* every connection, quiet */
   ctx.lineWidth=1;ctx.strokeStyle=rgb(NAVY7,.6);ctx.beginPath()
   for(let l=0;l<LAYERS.length-1;l++)for(const a of nodes[l])for(const b of nodes[l+1]){ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y)}
   ctx.stroke()
   /* hovered neuron: its fan in and fan out */
   if(hover){const[l,i]=hover,p=nodes[l][i];ctx.strokeStyle=rgb(SKY,.45);ctx.lineWidth=1.25;ctx.beginPath()
    for(const n of nodes[l-1]||[]){ctx.moveTo(n.x,n.y);ctx.lineTo(p.x,p.y)}for(const n of nodes[l+1]||[]){ctx.moveTo(p.x,p.y);ctx.lineTo(n.x,n.y)}ctx.stroke()}
   /* signals in flight */
   for(const w of waves)for(let l=w.from;l<LAYERS.length-1;l++){
    const f=(now-w.start-(l-w.from)*HOP)/HOP
    if(f<=0||f>=1)continue
    const e=ease(f)
    for(const a of w.active[l])for(const b of w.active[l+1]){
     const A=nodes[l][a],B=nodes[l+1][b],px=A.x+(B.x-A.x)*e,py=A.y+(B.y-A.y)*e
     const g=ctx.createLinearGradient(A.x,A.y,px,py);g.addColorStop(0,rgb(SKY,0));g.addColorStop(1,rgb(SKY,.7))
     ctx.strokeStyle=g;ctx.lineWidth=1.5;ctx.beginPath();ctx.moveTo(A.x,A.y);ctx.lineTo(px,py);ctx.stroke()
     ctx.fillStyle=rgb(WHITE);ctx.beginPath();ctx.arc(px,py,2.2,0,Math.PI*2);ctx.fill()
    }
   }
   /* neurons */
   nodes.forEach((layer,l)=>layer.forEach((p,i)=>{
    const a=act[l][i],out=l===LAYERS.length-1,on=hover&&hover[0]===l&&hover[1]===i
    if(a>.02){ctx.fillStyle=rgb(SKY,.18*a);ctx.beginPath();ctx.arc(p.x,p.y,6+10*a,0,Math.PI*2);ctx.fill()}
    ctx.fillStyle=rgb(out&&a>.5?mix(SKY,WHITE,(a-.5)*2):mix(NAVY8,SKY,Math.max(a,on?.6:0)))
    ctx.strokeStyle=rgb(a>.3||on?SKY:NAVY7);ctx.lineWidth=1.5
    ctx.beginPath();ctx.arc(p.x,p.y,out?7:5.5,0,Math.PI*2);ctx.fill();ctx.stroke()
   }))
  }
  function step(now){
   const dt=Math.min(64,now-last);last=now
   if(now>=next){spawn(now);next=now+EVERY}
   for(const w of waves)for(let l=w.from;l<LAYERS.length;l++)if(!w.hit[l]&&now>=w.start+(l-w.from)*HOP){w.hit[l]=true;for(const i of w.active[l])act[l][i]=1}
   waves=waves.filter(w=>now<w.start+(LAYERS.length-w.from+1)*HOP)
   const k=Math.exp(-dt/(560))
   act.forEach((layer,l)=>layer.forEach((v,i)=>{layer[i]=v*(l===LAYERS.length-1?Math.exp(-dt/900):k)}))
   draw(now)
  }
  function still(){act.forEach(a=>a.fill(0));const s=pick(3);s.forEach((ids,l)=>ids.forEach(i=>act[l][i]=l<3?.9:1));waves=[];draw(0)}
  function tick(now){step(now);frame=requestAnimationFrame(tick)}
  function run(){cancelAnimationFrame(frame);if(reduced.matches){still();return}if(visible&&!document.hidden){last=performance.now();frame=requestAnimationFrame(tick)}}
  function find(e){const r=c.getBoundingClientRect(),x=(e.clientX-r.left)/scale,y=(e.clientY-r.top)/scale;let best=null,d=18*18
   nodes.forEach((layer,l)=>layer.forEach((p,i)=>{const q=(p.x-x)**2+(p.y-y)**2;if(q<d){d=q;best=[l,i]}}));return best}
  const move=e=>{hover=find(e);c.style.cursor=hover?'pointer':'default';if(reduced.matches)draw(0)}
  const leave=()=>{hover=null;if(reduced.matches)draw(0)}
  const click=e=>{const h=find(e);if(!h||reduced.matches)return;act[h[0]][h[1]]=1;spawn(performance.now(),h[0],h[1]);next=performance.now()+EVERY}
  c.addEventListener('pointermove',move);c.addEventListener('pointerleave',leave);c.addEventListener('click',click)
  const ro=new ResizeObserver(size),io=new IntersectionObserver(([e])=>{visible=e.isIntersecting;run()})
  ro.observe(c);io.observe(c);document.addEventListener('visibilitychange',run);reduced.addEventListener('change',run)
  return()=>{ro.disconnect();io.disconnect();cancelAnimationFrame(frame);document.removeEventListener('visibilitychange',run);reduced.removeEventListener('change',run);c.removeEventListener('pointermove',move);c.removeEventListener('pointerleave',leave);c.removeEventListener('click',click)}
 },[])
 return <>
  <canvas ref={ref} className="nn-canvas" role="img" aria-label="A neural network with an input layer, three hidden layers and an output layer. Signals pass from layer to layer and light up the neurons they reach"/>
  {caption&&<div className="nn-layers" aria-hidden="true">{['input','hidden','hidden','hidden','output'].map((s,i)=><span key={i}>{s}</span>)}</div>}
 </>
}

/** The command line that opens every section. */
export function Prompt({children,className=''}){return <p className={'prompt '+className}><b aria-hidden="true">❯</b> {children}</p>}

export function Window({title,children,footer,className=''}){
 return <div className={'term '+className}><div className="term-bar"><i/><i/><i/><span>{title}</span></div><div className="term-body">{children}</div>{footer&&<div className="term-foot">{footer}</div>}</div>
}

export default function HeroTerminal(){
 return <Window title="model — forward pass" className="hero-term" footer={<><span># {LAYERS.join(' → ')}</span><span className="nn-hint">hover or click a neuron</span></>}>
  <p className="cmd"><b>❯</b> logits = model(images)</p>
  <Network/>
 </Window>
}

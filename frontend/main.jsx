import React,{useState,useEffect} from 'react'
import {createRoot} from 'react-dom/client'
import {flushSync} from 'react-dom'
import {Check,Copy,ArrowUpRight,ArrowRight,Download,Menu,X,UploadCloud,ChevronDown,Search,FileArchive,ScanLine,ChartNoAxesColumn,LogOut,LockKeyhole,Phone,Mail,MessageCircle} from 'lucide-react'
import '@fontsource-variable/outfit'
import '@fontsource/pixelify-sans/700.css'
import '@fontsource-variable/jetbrains-mono'
import {login,restore,logout,local,configured,emulator} from './account'
import './style.css'
import HeroTerminal,{Prompt,Window} from './Hero'
import {motion,MotionConfig} from 'framer-motion'
import {Reveal,Stagger,Item,Count,page as pageMotion,SPRING,EASE} from './motion'
import {sampleResults} from './sampleResults'
import {useCompetition,useCompetitionStats,Registration,Updates,Report} from './connected'
import {CliApproval,CliSessions,cliLogin} from './Sdk'
import {clearSessionCache,setUnauthorizedHandler} from './console/api'
import {uploadSubmission,inspectZip} from './console/lib/upload'
import {fmtDateTime,fmtUntil} from './console/lib/format'
import {errorHelp,statusLabel,statusTone} from './console/lib/labels'
const rankings=db=>db.board||[]
/* Owners can hide the leaderboard from students, optionally until a set time. Admins always see it. */
const hiddenBoard=(lb,role)=>!!lb&&!lb.open&&role!=='Admin'
function opensText(lb){
 if(!lb?.opens_at)return 'It will open when the organisers enable it.'
 return `It will be enabled in ${fmtUntil(lb.opens_at)}, on ${fmtDateTime(lb.opens_at)}.`
}
function BoardClosed({lb}){
 return <div className="card board-closed" role="status"><LockKeyhole size={20} strokeWidth={1.5} aria-hidden/><div><h3>The leaderboard is disabled</h3><p>{opensText(lb)} Your own scores are still on My info.</p></div></div>
}

const routes={home:'Home',leaderboard:'Leaderboard',submit:'Submit',about:'Guide',info:'My info',admin:'Admin',signin:'Sign in'}
/* Every page opens with the command that would show it, the system's "speak in the terminal" rule. */
const heads={
 leaderboard:{cmd:'cynaptics leaderboard',title:'Leaderboard',sub:'Best score per student on the public split'},
 submit:{cmd:'cynaptics submit submission.zip',title:'Submit',sub:'Upload one ZIP with your predictor and trained weights'},
 about:{cmd:'cynaptics info',title:'Guide',sub:'Everything you need to train, package and submit a model'},
 info:{cmd:'cynaptics whoami',title:'My info',sub:'Your mentor, scores and submissions'},
 admin:{cmd:'cynaptics console',title:'Admin',sub:''},
}
const go=page=>location.hash=page

function Logo(){return <a href="#home" className="logo"><img src="./cynaptics.jpg" alt="Cynaptics Club IIT Indore" width="948" height="261"/></a>}
function Kit({className='kit'}){return <a className={className} download href="./starter_kit.zip"><Download size={18} strokeWidth={1.5}/>Download starter kit</a>}
function Pixel({children,as:Tag='h1',className=''}){return <Tag className={'pixel '+className}>{children}</Tag>}

const deadlineDate = new Intl.DateTimeFormat('en-IN', {day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata'})
const deadlineTime = new Intl.DateTimeFormat('en-IN', {hour: 'numeric', minute: '2-digit', hour12: true, timeZone: 'Asia/Kolkata'})

function Home({db, showSamplePodium, reload}){
 const {stats, now} = useCompetitionStats()
 const rows = rankings(db)
 const board = showSamplePodium && !rows.length ? sampleResults('You').board : rows
 const closesAt = stats?.end ?? db.competition?.end
 const daysLeft = closesAt > 0 ? Math.max(0, Math.ceil((closesAt * 1000 - now) / 86_400_000)) : null
 const deadlineNote = closesAt > 0
  ? `Closes ${deadlineDate.format(closesAt * 1000)}, ${deadlineTime.format(closesAt * 1000).toLowerCase()} IST`
  : null
 const studentCount = stats?.ranked_students ?? (showSamplePodium ? null : db.board?.length)
 const hours=stats?.hours ?? db.competition?.submission_window_hours ?? db.quota?.hours
 const facts = [
  {label: 'Deadline', id: 'closes_in', value: daysLeft ?? (closesAt === 0 ? 'TBA' : '—'), unit: daysLeft === null ? null : daysLeft === 1 ? 'day' : 'days', description: daysLeft === null ? 'Submission deadline' : daysLeft === 0 ? 'Submissions closed' : 'left to submit', note: deadlineNote},
  {label: 'Submissions', id: 'attempts', value: stats?.limit ?? db.competition?.quota ?? '—', description: hours ? `per student every ${hours === 1 ? 'hour' : hours+' hours'}` : 'per student', note: 'Rolling window'},
  {label: 'ZIP size', id: 'zip_size', value: stats?.max_zip_mb ?? db.competition?.max_zip_mb ?? '—', unit: 'MB', description: 'maximum per submission', note: 'Trained weights included'},
  {label: 'Competing', id: 'students', value: studentCount ?? '—', description: 'students on the leaderboard', note: 'Best score per student counts'},
 ]

 return <>
<section className="hero"><div className="wrap hero-grid">
 <Stagger now gap={.08} delay={.05} className="hero-copy">
  <Item as="p" className="caps">IIT Indore · First-year challenge</Item>
  <h1 className="pixel hero-title"><Item as="span">Cynaptics</Item><Item as="span" className="lit">Inductions</Item></h1>
  <Item as="p" className="lede">Train an image classifier to recognise objects through blur and noise. Compete for a place in the Cynaptics Club at IIT Indore.</Item>
  <Item className="actions"><a className="btn" href="#submit">Submit model <ArrowRight size={18} strokeWidth={1.5}/></a><a className="btn ghost" href="#leaderboard">View leaderboard</a></Item>
  <Item><Kit/></Item>
 </Stagger>
 <motion.div initial={{opacity:0,y:24,scale:.98}} animate={{opacity:1,y:0,scale:1}} transition={{duration:.7,ease:EASE,delay:.25}}><HeroTerminal/></motion.div>
</div>
<div className="wrap facts" role="group" aria-label="Competition stats">
 {facts.map(({label, id, value, unit, description, note}) => (
  <div key={id} className="fact" data-stat={id} data-digits={String(value).length}>
   <div className="fact-heading">
    <span className="caps">{label}</span>
    <span className="mono" aria-hidden="true">{id}</span>
   </div>
   <strong className="pixel lit fact-value">{value}{unit && <small> {unit}</small>}</strong>
   <p>{description}</p>
   {note && <p className="fact-note">{note}</p>}
  </div>
 ))}
</div>
</section>
<section className="band"><div className="wrap">
 <Reveal className="section-head"><div><Prompt>man induction</Prompt><h2>How it works</h2></div></Reveal>
 <Stagger className="steps">{[[ScanLine,'Train your model','Build a classifier locally and test how it handles distorted images.','about'],[FileArchive,'Submit a ZIP','Package your predictor and trained weights for GPU evaluation.','submit'],[ChartNoAxesColumn,'Track your rank','See your best score and compare results on the leaderboard.','leaderboard']].map(([Icon,title,body,url],i)=><Item as="a" key={title} href={'#'+url} className="step">
  <div className="step-top"><span className="pixel step-n">0{i+1}</span><Icon size={18} strokeWidth={1.5}/></div>
  <h3>{title}</h3><p>{body}</p><span className="more">{['Read the guide','Open submit','See rankings'][i]} <ArrowRight size={16} strokeWidth={1.5}/></span></Item>)}</Stagger>
</div></section>
<section className="band"><div className="wrap">
 <Reveal className="section-head"><div><Prompt>cynaptics leaderboard --top 3</Prompt><h2>Leaderboard preview</h2></div><a className="link" href="#leaderboard">Full leaderboard <ArrowRight size={18} strokeWidth={1.5}/></a></Reveal>
 <Reveal delay={.08}>{hiddenBoard(db.competition?.leaderboard??stats?.leaderboard,db.role)?<BoardClosed lb={db.competition?.leaderboard??stats?.leaderboard}/>:<Podium board={board} db={db} showSamplePodium={showSamplePodium}/>}</Reveal>
</div></section>
{db.role==='Student'&&<Updates db={db} reload={reload} home/>}</>}

function Podium({board, db, showSamplePodium}){
 const top = board.slice(0, 3)
 if(!top.length)return <p className="card">{db.role?'No scores yet.':<a href="#signin">Sign in to see rankings →</a>}</p>
 return <Window title={db.competition?.revealed?'leaderboard — private split':'leaderboard — public split'} footer={<><span># accuracy ranks, macro F1 breaks ties</span><span>{showSamplePodium?'sample data':db.competition?.revealed?'Final standings':db.competition?.frozen?'Frozen':'Latest standings'}</span></>}>
  <ol className="podium">{top.map(r=><li key={r.name}><span className="pixel">{r.rank}</span><b>{r.name}</b><dl><div><dt>accuracy</dt><dd><Count value={r.score} decimals={2} suffix="%"/></dd></div><div><dt>macro F1</dt><dd><Count value={r.f1} decimals={2} suffix="%"/></dd></div></dl></li>)}</ol>
 </Window>
}

function Board({db}){
 const [query,set]=useState('')
 const [top,limit]=useState(false)
 const mine=db.role==='Student'
 if(!db.role)return <div className="wrap page"><a className="btn" href="#signin">Sign in to see rankings</a></div>
 const lb=db.competition?.leaderboard
 if(hiddenBoard(lb,db.role))return <div className="wrap page"><BoardClosed lb={lb}/></div>
 const list=rankings(db).slice(0,top?5:undefined).filter(r=>r.name.toLowerCase().includes(query.trim().toLowerCase()))
 return <div className="wrap page">
 <div className="toolbar"><fieldset className="segments"><legend>{db.competition?.revealed?'Final':'Public'} rankings</legend>
 {['All students','Top 5'].map((name,i)=><label key={name}><input type="radio" name="scope" checked={top===!!i} onChange={()=>limit(!!i)}/>{top===!!i&&<motion.span layoutId="segment" className="seg-pill" transition={SPRING}/>}<span className="seg-text">{name}</span></label>)}
 </fieldset><label className="search"><Search size={18} strokeWidth={1.5}/><input aria-label="Search participants" type="search" placeholder={top?'Search top 5':'Find a student'} value={query} onChange={e=>set(e.target.value)}/></label></div>
 {lb&&!lb.open&&<p className="card board-note" role="note">Hidden from students. {opensText(lb)}</p>}
 <p className="count" role="status">{list.length} {list.length===1?'student':'students'} · Best accuracy per student</p>
 <div className="card table"><table><thead><tr><th>Rank</th><th>Participant</th><th className="num">Accuracy</th><th className="num">Macro F1</th></tr></thead><tbody key={String(top)}>{list.map((r,i)=>{const you=r.student&&mine;return <motion.tr key={r.rank} className={you?'you':''} initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} transition={{duration:.3,ease:EASE,delay:Math.min(i,10)*.03}}><td className="rank">{String(r.rank).padStart(2,'0')}</td><td>{r.name}{you&&<span className="tag">You</span>}</td><td className="num strong">{r.score.toFixed(2)}%</td><td className="num">{r.f1.toFixed(2)}%</td></motion.tr>})}</tbody></table>{!list.length&&<p className="empty">No matching students</p>}</div></div>
}

/** The CLI wheel is published next to the portal, so the install line always points at this site. */
const CLI_VERSION='0.1.0'
const CLI_WHEEL=`cynaptics-${CLI_VERSION}-py3-none-any.whl`
const cliInstall=()=>'pip install '+new URL(import.meta.env.BASE_URL+CLI_WHEEL,location.href).href

function Command({limit,text,title='starter_kit — zsh'}){
 const command=text??('python check_submission.py submission'+(limit?' --max-zip-mb '+limit:''))
 const [status,set]=useState('Copy')
 useEffect(()=>{
  if(status==='Copy')return
  const timer=setTimeout(()=>set('Copy'),2500)
  return ()=>clearTimeout(timer)
 },[status])
 async function copy(){
  try{await navigator.clipboard.writeText(command);set('Copied')}
  catch{set('Select text to copy')}
 }
 return <Window title={title}><div className="command"><code><b>❯</b> {command}</code><button onClick={copy} aria-live="polite">{status==='Copied'?<Check size={16} strokeWidth={1.5}/>:<Copy size={16} strokeWidth={1.5}/>}{status}</button></div></Window>
}

const guide=[['task','The challenge'],['package','Prepare your submission'],['check','Run a local check'],['cli','Use the terminal'],['stages','Competition stages'],['faq','Questions']]
function About({db}){
 const {stats}=useCompetitionStats()
 const limit=stats?.max_zip_mb ?? db.competition?.max_zip_mb
 return <div className="wrap page guide">
<nav className="toc" aria-label="On this page"><span className="caps">On this page</span>{guide.map(([id,t])=><a key={id} href={'#about'} onClick={e=>{e.preventDefault();document.getElementById(id)?.scrollIntoView({behavior:'smooth'})}}>{t}</a>)}</nav>
<article>
<Reveal as="section" id="task"><Prompt>cat challenge.md</Prompt><h2>Can your classifier see through noise?</h2>
<p>This is the first-year challenge of the Cynaptics Club at IIT Indore. Train a model to recognise objects even when an image is blurred, compressed or poorly lit.</p>
<aside className="resource"><Kit className="btn"/><p>Includes a sample predictor, 20 practice images and a local checker. The sample classes are for testing the interface.</p></aside></Reveal>
<Reveal as="section" id="package"><Prompt>tree submission</Prompt><h2>Prepare your submission</h2><p>Train on your own machine or in a notebook. Load the trained weights in <code>Predictor(weights_dir, device)</code>. Your <code>predict(images)</code> method receives a batch of RGB images and should return one label per image in order.</p>
<Window title="submission.zip"><pre className="tree">{'submission.zip\n├─ manifest.yaml\n├─ predictor.py\n├─ requirements.txt\n├─ weights/\n└─ src/          '}<i># optional</i></pre></Window></Reveal>
<Reveal as="section" id="check"><Prompt>python check_submission.py</Prompt><h2>Run a local check</h2><p>From the extracted starter kit, run the checker on your own code. Zip the submission folder once it passes.</p><Command limit={limit}/><p className="small">The checker tests the format on your CPU. Your official result comes from the hidden GPU evaluation.</p></Reveal>
<Reveal as="section" id="cli"><Prompt>cynaptics --help</Prompt><h2>Use the terminal</h2><p>Everything on this site also works from a terminal: sign in, get the starter kit and data, submit, follow your job, read reports, announcements and the leaderboard. Same account, quota and scores. Install it with one line (Python 3.10 or newer):</p>
<Command text={cliInstall()} title="install — zsh"/>
<Window title="terminal"><pre className="tree">{'cynaptics login        '}<i># sign in on this site, like the website</i>{'\ncynaptics              '}<i># your dashboard and every command</i>{'\ncynaptics init         '}<i># starter kit in ./cynaptics-starter</i>{'\ncynaptics submit ./cynaptics-starter/submission\ncynaptics whoami       '}<i># rank, best score, quota, mentor</i>{'\ncynaptics leaderboard\ncynaptics --help       '}<i># every command</i></pre></Window>
<p className="small">If <code>cynaptics</code> is not found after installing, run <code>python -m cynaptics</code> instead. Add <code>--json</code> to any command for scripts.</p></Reveal>
<Reveal as="section" id="stages"><Prompt>cat stages.md</Prompt><h2>Competition stages</h2><Stagger as="ol" className="stages">{[['Open submissions','Compare your scores on the public split'],['Leaderboard freeze','Public rankings stop updating'],['Final results','Private scores determine the shortlist for interviews']].map(([t,d],i)=><Item as="li" key={t}><span className="pixel">{i+1}</span><div><b>{t}</b><p>{d}</p></div></Item>)}</Stagger></Reveal>
<Reveal as="section" id="faq"><Prompt>cat questions.md</Prompt><h2>Questions</h2>
{[['How does scoring work?','Accuracy determines rank. Macro F1 breaks ties, followed by the earlier submission. The final ranking uses the hidden private split.'],['What are the limits?','Check Submit for your current quota and ZIP size limit. Only one job can be active at a time.'],['Who can participate?','First-year students at IIT Indore with a verified institute Google account. Submit your own work.']].map(([q,a])=><details key={q}><summary>{q}<ChevronDown size={18} strokeWidth={1.5}/></summary><p>{a}</p></details>)}
<a className="btn" href="#submit">Submit a model <ArrowRight size={18} strokeWidth={1.5}/></a></Reveal>
</article></div>}

function SignIn({onLogin,error}){
 const [busy,set]=useState(false)
 return <div className="signin">
 <motion.div initial={{opacity:0,y:24,scale:.98}} animate={{opacity:1,y:0,scale:1}} transition={{duration:.5,ease:EASE}} className="signin-wrap"><Window title="cynaptics — login" className="signin-term" footer={<><span># institute accounts only</span><span>@iiti.ac.in</span></>}>
 <Prompt>cynaptics login</Prompt>
 <Pixel className="lit signin-title">Sign in</Pixel>
 {cliLogin()&&<p className="hint">Sign in to connect the Cynaptics CLI on this computer. Your terminal continues by itself.</p>}
 <form onSubmit={async e=>{
  e.preventDefault()
  if(busy)return
  const email=new FormData(e.currentTarget).get('email')
  set(true)
  try{await onLogin(email)}finally{set(false)}
 }}>
 {local?<label className="login-email">Institute email
  <input name="email" type="email" autoComplete="email" required placeholder="name@iiti.ac.in" />
 </label>:<p>{emulator?'Firebase emulator · Use a fictional @iiti.ac.in address.':'Use your IIT Indore Google account.'}</p>}
 <button type="submit" className="btn sky" disabled={busy||(!configured&&!local)}>{busy?'Signing in…':local?'Continue':'Continue with Google'}<ArrowRight size={18}/></button>
 </form>
 {!configured&&!local&&<p className="hint warn">Google sign-in is not configured</p>}
 {error&&<p className="hint err" role="alert">{error}</p>}
 </Window></motion.div></div>
}

function Submit({db,reload}){
 const [file,set]=useState(null),[msg,note]=useState(''),[busy,wait]=useState(false)
 const [dragging,drag]=useState(false)
 const remaining=db.quota.remaining
 const active=!!db.job
 async function send(){
 wait(true)
 try{
  if(!file.name.toLowerCase().endsWith('.zip')||file.size>db.competition.max_zip_mb*1048576)throw Error('Select a ZIP within the size limit.')
  const check=await inspectZip(file)
  if(!check.ok)throw Error(check.problems.join(' · '))
  await uploadSubmission(file,p=>note(p.phase==='uploading'?'Uploading '+Math.round(100*p.sent/p.total)+'%':p.message||'Validating ZIP…'))
  reload();go('info')
 }catch(e){note(e.message)}finally{wait(false)}
 }
 const choose=f=>{set(f);note('')}
 const blocked=db.paused?'Submissions are paused':active?'A submission is in progress':!remaining?'Submission limit reached for this rolling window':msg
 return <div className="wrap page submit">
 <Reveal className="submit-main">
 <label className={"drop"+(dragging?" dragging":file?" selected":"")} onDragLeave={()=>drag(false)} onDragOver={e=>{e.preventDefault();drag(true)}} onDrop={e=>{e.preventDefault();drag(false);if(!busy)choose(e.dataTransfer.files[0])}}>
 {file&&!dragging?<FileArchive size={32} strokeWidth={1.5}/>:<UploadCloud size={32} strokeWidth={1.5}/>}<strong aria-live="polite">{dragging?'Release to select your ZIP':file?.name||'Drop your ZIP here or browse'}</strong><span>{file&&!dragging?(file.size/1048576).toFixed(2)+' MB · Click to replace':'ZIP only · '+db.competition.max_zip_mb+' MB maximum'}</span><input type="file" disabled={busy} accept=".zip" onChange={e=>{if(e.target.files[0])choose(e.target.files[0]);e.target.value=''}}/></label>
 {blocked&&<p className="alert" role="alert">{blocked}</p>}
 <div className="actions"><button className="btn" onClick={send} disabled={!remaining||!file||busy||active||db.paused}>{busy?'Processing…':'Submit ZIP'} <ArrowRight size={18} strokeWidth={1.5}/></button>{file&&<button className="btn ghost" disabled={busy} onClick={()=>choose(null)}>Clear file</button>}</div>
 <p className="small">{local?'Local test · ZIP validation and scoring run on the server. Model predictions are simulated.':'Keep this page open until your upload is accepted.'}</p>
 </Reveal>
 <Stagger as="aside" className="submit-side" delay={.1}>
 <Item className="quota"><span className="pixel">{Math.max(0,remaining)}</span><div><b>of {db.quota.limit} {db.quota.limit===1?'attempt':'attempts'} left</b><span>Rolling {db.quota.hours}-hour window · one job at a time</span></div></Item>
 <Item><Window title="submission.zip — required">
  <ul className="needs">{['predictor.py','manifest.yaml','requirements.txt','weights/'].map(f=><li key={f}><em>✓</em>{f}</li>)}<li className="opt"><em>·</em>src/ <i># optional</i></li></ul>
 </Window></Item>
 <Item className="side-links"><Kit/><a className="link" href="#about">Packaging guide <ArrowUpRight size={16} strokeWidth={1.5}/></a></Item>
 </Stagger></div>
}

/** The same words and colours as the admin console and the CLI. */
const toneClass={lime:' ok',coral:' err',amber:' warn',muted:' quiet',cyan:''}
function Status({value}){return <span className={'tag'+toneClass[statusTone(value)]}>{statusLabel(value)}</span>}

function Progress({history}){
 const completed=history.filter(h=>h.score!=null).slice(0,10).reverse()
 const job=history[0]
 if(!job)return <p className="card">No submissions yet.</p>
 const stage=job.status==='QUEUED'?0:job.score!=null?2:/^(FAILED|CANCELLED|INVALIDATED)/.test(job.status)?-1:1
 const best=Math.max(...completed.map(h=>h.score))
 return <div className="info-grid">
 {stage>=0&&job.start&&<section className="card job" aria-live="polite"><div className="card-head"><h3>{job.name}</h3><Status value={job.status}/></div><ol className="pipeline">{['Queued','Running on GPU','Scored'].map((step,i)=><li className={i<=stage?'reached':''} key={step}><span>{i<=stage?'✓':String(i+1)}</span>{step}</li>)}</ol></section>}
 <section className="card trend"><div className="card-head"><h3>Accuracy over time</h3><span className="muted">Last {completed.length} successful submissions</span></div>
 {completed.map((h,i)=><div className={'bar'+(h.score===best?' best':'')} key={i}><span>{h.name}</span><span className="track"><motion.span initial={{scaleX:0}} whileInView={{scaleX:h.score/100}} viewport={{once:true}} transition={{duration:.8,ease:EASE,delay:.1+i*.08}}/></span><strong>{h.score.toFixed(2)}%</strong></div>)}</section></div>
}

/** WhatsApp needs the international number without + or spaces. Ten-digit numbers are Indian mobiles. */
const whatsapp=phone=>{const digits=phone.replace(/\D/g,'');return 'https://wa.me/'+(digits.length===10?'91'+digits:digits)}

function Mentor({mentor}){
 if(!mentor)return <section className="card mentor" aria-labelledby="mentor-title"><h3 id="mentor-title">Your mentor</h3><p className="muted">Mentors are being assigned. Yours will appear here.</p></section>
 return <section className="card mentor" aria-labelledby="mentor-title">
 <div className="card-head"><h3 id="mentor-title">Your mentor</h3><span className="tag">Assigned</span></div>
 <p className="mentor-name">{mentor.name}</p>
 <ul className="mentor-contact">
 {mentor.phone&&<li><Phone size={16} strokeWidth={1.5} aria-hidden/><a className="link" href={'tel:'+mentor.phone.replace(/[^\d+]/g,'')}>{mentor.phone}</a><a className="link" href={whatsapp(mentor.phone)} target="_blank" rel="noopener noreferrer"><MessageCircle size={16} strokeWidth={1.5} aria-hidden/>WhatsApp</a></li>}
 {mentor.email&&<li><Mail size={16} strokeWidth={1.5} aria-hidden/><a className="link" href={'mailto:'+mentor.email}>{mentor.email}</a></li>}
 </ul></section>
}

/** What happened to a submission, in words. Error codes get the same help text everywhere. */
function outcome(h){
 const help=/^[A-Z_]+$/.test(h.error||'')&&errorHelp(h.error)
 return help?help.title+'. '+help.tip:h.error||(h.f1?'Macro F1 '+h.f1+'%':statusLabel(h.status))
}

function Info({db,account,reload}){
 const [approvals,approved]=useState(0)
 const me=rankings(db).find(r=>r.student)||{}
 const lb=db.competition?.leaderboard
 const closed=hiddenBoard(lb,db.role)
 const scores=db.history.filter(h=>h.score!=null&&!h.held).map(h=>h.score)
 const best=me.score??(scores.length?Math.max(...scores):null)
 return <div className="wrap page">
 <CliApproval account={account} onDone={()=>approved(x=>x+1)}/>
 <div className="profile"><div><h2>{account.full_name||account.display_name||account.email}</h2><p className="muted">{[account.email,account.roll_number].filter(Boolean).join(" · ")}</p></div><a className="btn" href="#submit">New submission <ArrowRight size={18} strokeWidth={1.5}/></a></div>
 <Mentor mentor={db.mentor!==undefined?db.mentor:account.mentor}/>
 {db.job&&<p className="job-line" role="status">{statusLabel(db.job.status)}{db.job.status==='QUEUED'?' · '+db.job.ahead+' ahead of you':''}</p>}
 <Stagger now delay={.1} className="stats">{[['Best score',best,2,0,'percent · public split'],['Rank',closed?null:me.rank,0,2,closed?(lb.opens_at?'leaderboard opens in '+fmtUntil(lb.opens_at):'leaderboard disabled'):'of '+rankings(db).length],['Submissions',db.history.length,0,0,'total']].map(([label,n,dec,pad,unit])=><Item key={label}><span className="caps">{label}</span><strong className="pixel">{n==null?"—":<Count value={n} decimals={dec} pad={pad}/>}</strong><span className="unit">{unit}</span></Item>)}</Stagger>
 <Reveal><Progress history={db.history}/></Reveal>
 <Reveal as="section" className="history"><Prompt>cynaptics history</Prompt><h3>Submission history</h3>{db.history.map(h=><details key={h.id}><summary><span className="file">{h.name}</span><Status value={h.status}/><b>{h.score!=null?h.score.toFixed(2)+'%':'—'}</b><ChevronDown size={18} strokeWidth={1.5}/></summary><p>{h.date} · {outcome(h)}</p>{!h.sample&&h.score!=null&&<Report id={h.id}/>}</details>)}</Reveal>
 <Updates db={db} reload={reload}/>
 <CliSessions key={approvals}/></div>
}

function Admin(){
 // `cynaptics login` opened by an organiser: say why instead of leaving the terminal waiting.
 const cli=new URLSearchParams(location.search).get('sdk')
 useEffect(()=>{if(!cli)location.replace('./admin.html#/admin')},[])
 return cli?<div className="wrap page card"><h3>The Cynaptics CLI is for student accounts</h3><p>You are signed in as an organiser. Press Ctrl+C in your terminal. To use the CLI, sign out and sign in with a student account, or <a className="link" href="./admin.html#/admin">open the admin console</a>.</p></div>
  :<p className="wrap page muted" role="status">Opening the admin console…</p>
}

function App(){
 const [revision,refresh]=useState(0)
 const reload=()=>refresh(x=>x+1)
 const [account,setAccount]=useState(undefined),[error,report]=useState('')
 const admin=account?.role==='admin'||account?.role==='super_admin'
 const route=()=>Object.hasOwn(routes,location.hash.slice(1))?location.hash.slice(1):'home'
 const [page,setPage]=useState(route),[open,toggle]=useState(false),[scrolled,setScrolled]=useState(false)
 const needsData=!admin||page==='home'||page==='leaderboard'
 const data=useCompetition(needsData?account:null,page,revision)
 const [samples,setSamples]=useState(()=>sessionStorage.getItem('hide-samples')!=='1')
 const canPreview=local&&account?.uid==='local-student'&&account.display_name&&data?.history?.length===0&&['info','signin','leaderboard','home'].includes(page)
 const db={...data,...(canPreview&&samples?sampleResults(account.display_name):{}),role:account?.role==='student'?'Student':admin?'Admin':''}
 useEffect(()=>{const on=()=>setScrolled(scrollY>8);on();addEventListener('scroll',on,{passive:true});return()=>removeEventListener('scroll',on)},[])
 useEffect(()=>{function handle(){setPage(route());toggle(false);scrollTo({top:0,behavior:'instant'})}window.addEventListener('hashchange',handle);return()=>window.removeEventListener('hashchange',handle)},[])
 /* Header navigation (View Transitions API), Material shared axis X: pages sit side by side in
    menu order and slide left or right. Without the API, or with reduced motion, links work as
    normal with the fade-in. */
 const [vt,setVt]=useState(false)
 function navigate(e,to){
  if(e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return
  if(!document.startViewTransition||matchMedia('(prefers-reduced-motion: reduce)').matches){toggle(false);return}
  e.preventDefault()
  const from=route()
  if(from===to){toggle(false);scrollTo({top:0,behavior:'smooth'});return}
  const root=document.documentElement
  const order=['home','leaderboard','submit','about','info','admin','signin']
  root.classList.add('vt-axis',order.indexOf(to)>order.indexOf(from)?'vt-forward':'vt-back')
  const t=document.startViewTransition(()=>{flushSync(()=>{history.pushState(null,'','#'+to);setVt(true);setPage(to);toggle(false)});scrollTo({top:0,behavior:'instant'})})
  t.finished.finally(()=>{setVt(false);root.classList.remove('vt-axis','vt-forward','vt-back')})
 }


 function failed(e){
  setAccount(null)
  report(e.code==='auth/popup-closed-by-user'?'Sign-in cancelled':e.message?.startsWith('Use a ')?e.message:'Could not sign in. Check your connection and try again.')
 }
 useEffect(()=>{setUnauthorizedHandler(()=>{clearSessionCache();setAccount(null);go('signin')});restore().then(setAccount).catch(failed)},[])
 async function signIn(email){
  report('')
  try{
   const me=await login(email)
   setAccount(me)
   go(me.role!=='student'?'admin':page==='submit'?'submit':'info')
  }catch(e){failed(e)}
 }
 async function signOut(){
  clearSessionCache();setAccount(null);go('home')
  try{await logout()}catch{report('Sign-out failed. Please reload and try again.');go('signin')}
 }
 const restricted=['submit','info','admin','signin'].includes(page)
 const view=!restricted?page:!account?'signin':admin?'admin':page==='submit'?'submit':'info'
 const showSamplePodium = view === 'home' && (!account || (canPreview && samples))
 const Page={home:Home,leaderboard:Board,submit:Submit,about:About,info:Info,admin:Admin,signin:SignIn}[view]
 const head=view==='leaderboard'?{...heads.leaderboard,sub:hiddenBoard(db.competition?.leaderboard,db.role)?'Disabled for now':db.competition?.revealed?'Final rankings · private split':db.competition?.frozen?'Public rankings are frozen':'Best score per student on the public split'}:heads[view]
 const links=['home','leaderboard',...(admin?[]:['submit']),'about',...(admin?['admin']:account?['info']:[])]
 return <MotionConfig reducedMotion="user"><header className={'top'+(scrolled?' scrolled':'')}><div className="wrap top-row"><Logo/>
 <nav className={open?'open':''} aria-label="Main">{links.map(p=><a key={p} aria-current={view===p?'page':undefined} href={'#'+p} onClick={e=>navigate(e,p)}>{routes[p]}{view===p&&<motion.span layoutId="nav-ink" className="nav-ink" transition={SPRING}/>}</a>)}</nav>
 <div className="top-actions">{account?<button className="btn small-btn" onClick={signOut}>Sign out <LogOut size={16} strokeWidth={1.5}/></button>:<a className="btn small-btn" href="#signin" onClick={e=>navigate(e,'signin')}><LockKeyhole size={16} strokeWidth={1.5}/>Sign in</a>}
 <button aria-label="Menu" aria-expanded={open} className="menu" onClick={()=>toggle(!open)}>{open?<X size={20} strokeWidth={1.5}/>:<Menu size={20} strokeWidth={1.5}/>}</button></div></div></header>
 <motion.main key={view} className={'view-'+view} {...pageMotion} initial={vt?false:pageMotion.initial}>{head&&<div className="title"><div className="wrap title-row"><div><Prompt className="on-sky">{head.cmd}</Prompt><Pixel className="lit">{head.title}</Pixel>{head.sub&&<p>{head.sub}</p>}</div>{local&&view!=='about'&&<span className="chip">Local · Simulated inference</span>}</div></div>}
 {canPreview&&<div className="wrap sample-toggle"><span>{samples?'Sample scores and rankings':'Showing your own results'}</span>
  <button className="link" onClick={()=>{sessionStorage.setItem('hide-samples',samples?'1':'0');setSamples(!samples)}}>{samples?'Hide sample data':'Show sample data'}</button></div>}
 {account===undefined&&restricted?<p className="wrap page muted" role="status">Checking your session…</p>:
  account&&!admin&&restricted&&!account.display_name&&!new URLSearchParams(location.search).get('sdk')?<Registration account={account} done={setAccount}/>:
  account&&needsData&&(!data||data.error)?data?.error?<div className="wrap page"><p className="alert" role="alert">{data.error}</p><button className="btn small-btn retry" onClick={reload}>Try again</button></div>:<p className="wrap page muted" role="status">Loading competition…</p>:
  <Page key={page+db.role} db={db} account={account} reload={reload} onLogin={signIn} error={error} showSamplePodium={showSamplePodium}/>}</motion.main>
 <footer className="foot"><div className="wrap foot-row"><div className="foot-brand"><Logo/><p>Cynaptics Club, IIT Indore. This year's inductions run as an open challenge for first-year students.</p></div>
 <nav aria-label="Footer">{['leaderboard','submit','about'].map(p=><a key={p} href={'#'+p}>{routes[p]}</a>)}<Kit/></nav></div>
 <div className="wrap foot-meta"><span>{showSamplePodium?'Induction preview · Sample data':local?'Local test · Simulated inference':'Cynaptics Inductions'}</span><span className="mono">❯ cynaptics {CLI_VERSION}</span></div></footer></MotionConfig>
}
createRoot(document.getElementById('root')).render(<App/>)

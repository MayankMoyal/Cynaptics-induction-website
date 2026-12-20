import React,{useEffect,useRef} from 'react'
import {motion,useInView,animate} from 'framer-motion'

/* One motion language for the portal: one ease, short durations, things rise a few pixels into place.
   MotionConfig reducedMotion="user" in main.jsx turns all of it off for people who ask. */
export const EASE=[.2,0,0,1]
export const SPRING={type:'spring',stiffness:520,damping:32,mass:.7}

const rise={hidden:{opacity:0,y:20},show:{opacity:1,y:0,transition:{duration:.5,ease:EASE}}}

/* Fades and rises into place the first time it scrolls into view. */
export function Reveal({as='div',delay=0,className,children,...rest}){
 const M=motion[as]
 return <M className={className} initial="hidden" whileInView="show" viewport={{once:true,amount:.25}} variants={{hidden:rise.hidden,show:{...rise.show,transition:{...rise.show.transition,delay}}}} {...rest}>{children}</M>
}
/* Children marked <Item> come in one after another. `now` plays on mount instead of on scroll. */
export function Stagger({as='div',gap=.07,delay=0,now=false,className,children,...rest}){
 const M=motion[as]
 const when=now?{animate:'show'}:{whileInView:'show',viewport:{once:true,amount:.2}}
 return <M className={className} initial="hidden" {...when} variants={{hidden:{},show:{transition:{staggerChildren:gap,delayChildren:delay}}}} {...rest}>{children}</M>
}
export function Item({as='div',className,children,...rest}){const M=motion[as];return <M className={className} variants={rise} {...rest}>{children}</M>}

/* Counts up to a number the first time it is visible. */
export function Count({value,decimals=0,pad=0,suffix=''}){
 const ref=useRef(null),seen=useInView(ref,{once:true,amount:.6})
 const current=useRef(0)
 const fmt=v=>v.toFixed(decimals).padStart(pad,'0')+suffix
 useEffect(()=>{
  if(!seen)return
  function render(v){
   current.current=v
   if(ref.current)ref.current.textContent=fmt(v)
  }
  if(matchMedia('(prefers-reduced-motion: reduce)').matches){render(value);return}
  const a=animate(current.current,value,{duration:1.1,ease:EASE,onUpdate:render})
  return()=>a.stop()
 },[seen,value,decimals,pad,suffix])
 return <span ref={ref}>{fmt(0)}</span>
}

/* Page change: the old page lifts out, the new one rises in. */
/* Page change: the new page fades and rises into place, no blank frame in between. */
export const page={
 initial:{opacity:0,y:20},
 animate:{opacity:1,y:0,transition:{duration:.45,ease:EASE}},
}

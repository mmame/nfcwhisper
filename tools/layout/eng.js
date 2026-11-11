// ---- Layout-Hilfe ----
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const C={}, SEG=[], LOG=[];
const R=(v)=>Math.round(v*10)/10;
async function loadComps(){
  const all=await S.getAll();
  for(const c of all){
    if(String(c.getState_ComponentType())==='netflag') continue;
    let key=c.getState_Designator();
    const ps=await S.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
    if(key==="U7" && !ps.some(p=>p.getState_PinNumber()==="1")) key="U7B";
    C[key]={id:c.getState_PrimitiveId(),des:c.getState_Designator()};
    await refresh(key);
  }
}
async function refresh(key){
  const c=C[key]; const ps=await S.getAllPinsByPrimitiveId(c.id); c.pins={};
  for(const p of ps) c.pins[p.getState_PinNumber()]={x:R(p.getState_X()),y:R(p.getState_Y()),rot:((p.getState_Rotation()%360)+360)%360,name:p.getState_PinName()};
  const xs=Object.values(c.pins).map(p=>p.x), ys=Object.values(c.pins).map(p=>p.y);
  c.bb=[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];
  if(c.bb[3]-c.bb[1]<12){ c.bb[1]-=6; c.bb[3]+=6; } if(c.bb[2]-c.bb[0]<12){ c.bb[0]-=6; c.bb[2]+=6; }
}
async function place(key,x,y,rot){ await S.modify(C[key].id,{x,y,rotation:rot}); await refresh(key); }
async function placePin(key,pin,tx,ty,rot){
  await S.modify(C[key].id,{x:300,y:300,rotation:rot}); await refresh(key);
  const p=C[key].pins[pin]; const dx=tx-p.x, dy=ty-p.y;
  await S.modify(C[key].id,{x:300+dx,y:300+dy,rotation:rot}); await refresh(key);
}
const P=(ref)=>{ const [k,n]=ref.split("."); return C[k].pins[n]; };
// ---- Geometrie-Pruefung ----
function onSeg(px,py,s){ const [x1,y1,x2,y2]=[s.x1,s.y1,s.x2,s.y2]; return px>=Math.min(x1,x2)-0.01&&px<=Math.max(x1,x2)+0.01&&py>=Math.min(y1,y2)-0.01&&py<=Math.max(y1,y2)+0.01&&(Math.abs(x1-x2)<0.01?Math.abs(px-x1)<0.01:Math.abs(py-y1)<0.01); }
function segTouch(a,b){
  const ah=Math.abs(a.y1-a.y2)<0.01, bh=Math.abs(b.y1-b.y2)<0.01;
  const ax=[Math.min(a.x1,a.x2),Math.max(a.x1,a.x2)], ay=[Math.min(a.y1,a.y2),Math.max(a.y1,a.y2)];
  const bx=[Math.min(b.x1,b.x2),Math.max(b.x1,b.x2)], by=[Math.min(b.y1,b.y2),Math.max(b.y1,b.y2)];
  return !(ax[1]<bx[0]-0.01||bx[1]<ax[0]-0.01||ay[1]<by[0]-0.01||by[1]<ay[0]-0.01);
}
function segHitsBB(s,bb){ // offenes Innere
  const x0=Math.min(s.x1,s.x2),x1=Math.max(s.x1,s.x2),y0=Math.min(s.y1,s.y2),y1=Math.max(s.y1,s.y2);
  return !(x1<=bb[0]+0.5||x0>=bb[2]-0.5||y1<=bb[1]+0.5||y0>=bb[3]-0.5);
}
function conflict(s,net,ownKeys,pinNets){
  for(const o of SEG){ if(o.net!==net && segTouch(s,o)) return "wire:"+o.net; }
  for(const k of Object.keys(C)){
    if(ownKeys.includes(k)) continue;
    if(segHitsBB(s,C[k].bb)) return "body:"+k;
  }
  for(const k of Object.keys(C)) for(const [n,p] of Object.entries(C[k].pins)){
    if(onSeg(p.x,p.y,s)){ const pn=pinNets[k+"."+n]; if(pn!==net && !ownKeys.includes(k)) return "pin:"+k+"."+n; }
  }
  return null;
}
async function addWire(net,pts,ownKeys,pinNets,force){
  const segs=[]; for(let i=0;i+1<pts.length;i++) segs.push({net,x1:pts[i][0],y1:pts[i][1],x2:pts[i+1][0],y2:pts[i+1][1]});
  if(!force) for(const s of segs){ const c=conflict(s,net,ownKeys,pinNets); if(c){ LOG.push("skip "+net+" "+c); return false; } }
  const flat=[]; for(const p of pts){ flat.push(p[0],p[1]); }
  const w=await W.create(flat,net); if(!w) return false;
  for(const s of segs) SEG.push(s); return true;
}
const dirOf=(rot)=>rot===0?[1,0]:rot===180?[-1,0]:rot===90?[0,1]:[0,-1];
// links: [net, refA, refB, ...]  -- aufeinanderfolgende Pins verbinden (gerade oder L-Form)
async function buildLinks(links,pinNets,covered){
  for(const L of links){
    const net=L[0]; const refs=L.slice(1);
    for(let i=0;i+1<refs.length;i++){
      const a=P(refs[i]), b=P(refs[i+1]); const ka=refs[i].split(".")[0], kb=refs[i+1].split(".")[0];
      let ok=false;
      const own=[ka,kb];
      if(Math.abs(a.x-b.x)<0.01||Math.abs(a.y-b.y)<0.01) ok=await addWire(net,[[a.x,a.y],[b.x,b.y]],own,pinNets);
      if(!ok){
        const m1=[[a.x,a.y],[b.x,a.y],[b.x,b.y]], m2=[[a.x,a.y],[a.x,b.y],[b.x,b.y]];
        ok=await addWire(net,m1,own,pinNets) || await addWire(net,m2,own,pinNets);
      }
      if(ok){ covered.add(refs[i]); covered.add(refs[i+1]); }
    }
  }
}
async function buildStubs(netmap,pinNets,covered){
  const flagRot=(d)=> d[1]===-1?0 : d[1]===1?180 : d[0]===-1?90 : 270;
  for(const key of Object.keys(netmap)){
    if(!C[key]) { LOG.push("fehlt "+key); continue; }
    const groups={};
    for(const [n,net] of Object.entries(netmap[key])){
      const p=C[key].pins[n]; if(!p){ LOG.push("pin fehlt "+key+"."+n); continue; }
      if(covered.has(key+"."+n)) continue;
      (groups[p.rot]=groups[p.rot]||[]).push({n,net,p});
    }
    const small=Object.keys(C[key].pins).length<=2;
    for(const rot of Object.keys(groups)){
      const g=groups[rot]; const vert=(rot==="0"||rot==="180");
      g.sort((a,b)=>vert?a.p.y-b.p.y:a.p.x-b.p.x);
      const allPins=Object.values(C[key].pins).filter(q=>q.rot===Number(rot)).map(q=>vert?q.y:q.x).sort((a,b)=>a-b);
      let minGap=99; for(let i=1;i<allPins.length;i++) minGap=Math.min(minGap,allPins[i]-allPins[i-1]);
      let alt=0, prevN=0;
      for(let i=0;i<g.length;i++){
        const it=g[i]; const d=dirOf(it.p.rot);
        if(it.net==="GND"){
          const len=small?15:12; const x2=it.p.x+d[0]*len, y2=it.p.y+d[1]*len;
          const w=await W.create([it.p.x,it.p.y,x2,y2]); if(w) SEG.push({net:"GND",x1:it.p.x,y1:it.p.y,x2,y2});
          await S.createNetFlag("Ground","GND",x2,y2,flagRot(d),false);
          continue;
        }
        let len=Math.max(20,it.net.length*6+6);
        if(!small && minGap<=15){
          const adj = i>0 && Math.abs((vert?g[i].p.y-g[i-1].p.y:g[i].p.x-g[i-1].p.x))<=15 && g[i-1].net!=="GND";
          if(adj) alt=1-alt; else alt=0;
          if(alt===1) len+=Math.max(30,prevN*6+6);
        }
        prevN=it.net.length;
        const x2=it.p.x+d[0]*len, y2=it.p.y+d[1]*len;
        await addWire(it.net,[[it.p.x,it.p.y],[x2,y2]],[key],pinNets,true);
      }
    }
  }
}
async function doSwaps(list){
  if(!list||!list.length) return;
  const ids=[...new Set(list.map(x=>x[1]))];
  const ex=await eda.lib_Device.getByLcscIds(ids); const M={};
  for(const d of (ex||[])){ if(d) M[d.supplierId||d.lcscId]=d; }
  const all=await S.getAll();
  for(const [des,lc] of list){
    const dev=M[lc]; if(!dev){ LOG.push("swap: Teil fehlt "+lc); continue; }
    const old=all.find(c=>c.getState_Designator()===des); if(old) await S.delete([old.getState_PrimitiveId()]);
    const nc=await S.create({uuid:dev.uuid,libraryUuid:dev.libraryUuid},300,300);
    await S.modify(nc.getState_PrimitiveId(),{designator:des});
  }
}
async function run(spec){
  await eda.dmt_EditorControl.openDocument(spec.uuid); await new Promise(r=>setTimeout(r,2000));
  const ws=await W.getAll(); if(ws.length) await W.delete(ws.map(w=>w.getState_PrimitiveId()));
  { const a0=await S.getAll(); const fl=a0.filter(c=>String(c.getState_ComponentType())==='netflag'); if(fl.length) await S.delete(fl.map(c=>c.getState_PrimitiveId())); }
  if(spec.remove&&spec.remove.length){ const a1=await S.getAll(); const rm=a1.filter(c=>spec.remove.includes(c.getState_Designator())); if(rm.length) await S.delete(rm.map(c=>c.getState_PrimitiveId())); }
  await doSwaps(spec.swap);
  await loadComps();
  for(const st of spec.place){ // [key, x, y, rot]  oder [key, "pin", pin, x, y, rot]
    if(st[1]==="pin") await placePin(st[0],st[2],st[3],st[4],st[5]); else await place(st[0],st[1],st[2],st[3]);
  }
  const pinNets={}; for(const k of Object.keys(spec.netmap)) for(const [n,net] of Object.entries(spec.netmap[k])) pinNets[k+"."+n]=net;
  const covered=new Set();
  await buildLinks(spec.links||[],pinNets,covered);
  for(const r of (spec.raw||[])){ await addWire(r[0],r[1],[],pinNets,true); }
  for(const c of (spec.cover||[])) covered.add(c);
  await buildStubs(spec.netmap,pinNets,covered);
  const out={log:LOG, wires:SEG.length, covered:covered.size};
  try{ const tx=await eda.sch_PrimitiveText.getAll(); if(tx.length) await eda.sch_PrimitiveText.delete(tx.map(t=>t.getState_PrimitiveId())); }catch(e){}
  if(spec.title){ try{ await eda.sch_PrimitiveText.create(spec.title[1],spec.title[2],spec.title[0]); out.title=true; }catch(e){ out.titleErr=String(e).slice(0,80); } }
  for(const t of (spec.texts||[])){ try{ await eda.sch_PrimitiveText.create(t[1],t[2],t[0]); }catch(e){} }
  try{ await eda.sch_Document.save(); }catch(e){}
  return out;
}

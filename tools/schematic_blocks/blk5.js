const lib="0819f05c4eef4c71ace90d822a990e87", o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
// 120 pF suchen
let c120=null;
for(const q of ["0402CG121J500NT","CL05C121JB5NNNC","120pF 0402","0402CG101J500NT"]){
  try{ const r=await eda.lib_Device.search(q,undefined,undefined,undefined,6,1);
    const hit=(r||[]).find(d=>/Capacitance:1[0-5]0pF/i.test(d.description||"")); if(hit){ c120=hit; o.c120=(hit.supplierId||"")+" "+hit.name+" "+(hit.description||"").slice(0,40); break; } }catch(e){}
}
const want=["C1567","C1555","C32949","C17168","C388592","C434808"];
const ex=await eda.lib_Device.getByLcscIds(want);
const L={}; for(const d of (ex||[])){ if(d) L[d.supplierId||d.lcscId]=d; }
o.found=Object.keys(L);
if(!c120) return {...o,error:"120pF nicht gefunden"};
const U={c47:L["C1567"].uuid,c22:L["C1555"].uuid,c10:L["C32949"].uuid,r0:L["C17168"].uuid,sch:L["C388592"].uuid,ufl:L["C434808"].uuid,
 c120:c120.uuid,r10k:"ffb8c4ed7d7244bc918e37313d4ca373",pin:"9c73a9d7f6ef44d080bb2f650bec9fd9"};
const lb=(k)=>(k==="c120"?(c120.libraryUuid||lib):lib);
const X0=2200,Y0=1000;
const pl=[["AE1",U.pin,0,0],["AE2",U.pin,0,-100],["C43",U.c47,150,0],["C44",U.c10,250,0],["R22",U.r10k,350,0],
 ["J3",U.ufl,500,0],["R23",U.r0,650,0],["C45",U.c22,150,-200],["D3",U.sch,300,-200],["D4",U.sch,400,-200],["D5",U.sch,500,-200],["D6",U.sch,600,-200],
 ["C46",U.c120,150,-300],["R24",U.r10k,300,-300]];
const ids={};
for(const [des,uuid,dx,dy] of pl){
  const k=Object.keys(U).find(x=>U[x]===uuid);
  const c=await S.create({uuid,libraryUuid:(k==="c120"?(c120.libraryUuid||lib):lib)},X0+dx,Y0+dy);
  ids[des]=c.getState_PrimitiveId(); await S.modify(ids[des],{designator:des});
}
const map={
 AE1:{"1":"ANT_P"}, AE2:{"1":"GND"},
 C43:{"1":"ANT_P","2":"GND"}, C44:{"1":"ANT_P","2":"GND"}, R22:{"1":"ANT_P","2":"GND"},
 R23:{"1":"UFL_SIG","2":"ANT_P"},
 C45:{"1":"ANT_P","2":"DET_A"},
 C46:{"1":"DET_OUT","2":"GND"}, R24:{"1":"DET_OUT","2":"GND"},
};
const dio={D3:{A:"GND",K:"DET_A"},D4:{A:"DET_A",K:"DET_OUT"},D5:{A:"GND",K:"DET_OUT"},D6:{A:"DET_OUT",K:"+3V3"}};
let n=0; const errs=[]; o.pins={};
for(const des of Object.keys(ids)){
  const pins=await S.getAllPinsByPrimitiveId(ids[des]);
  if(des==="J3"||des==="D3") o.pins[des]=pins.map(p=>p.getState_PinNumber()+":"+p.getState_PinName()+"@"+p.getState_X()+","+p.getState_Y()+"/"+p.getState_Rotation()).join(" ");
  for(const p of pins){
    let net=null;
    if(dio[des]){ const nm=(p.getState_PinName()||"").toUpperCase(); net = nm.startsWith("A")?dio[des].A:(nm.startsWith("K")||nm.startsWith("C")?dio[des].K:null); }
    else if(map[des]) net=map[des][p.getState_PinNumber()];
    if(!net) continue;
    const x=p.getState_X(), y=p.getState_Y(), r=((p.getState_Rotation()%360)+360)%360;
    let x2=x,y2=y; if(r===180) x2=x-20; else if(r===0) x2=x+20; else if(r===90) y2=y+20; else y2=y-20;
    try{ const w=await W.create([x,y,x2,y2],net); if(w) n++; else errs.push(des+p.getState_PinNumber()); }catch(e){ errs.push(des+p.getState_PinNumber()+":"+String(e).slice(0,50)); }
  }
}
o.wires=n; o.errs=errs;
return o;

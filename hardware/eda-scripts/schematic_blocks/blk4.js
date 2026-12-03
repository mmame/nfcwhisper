const lib="0819f05c4eef4c71ace90d822a990e87", o={};
const S=eda.sch_PrimitiveComponent, W=eda.sch_PrimitiveWire;
const want=["C1523","C15850","C22859","C25744"];
const ex=await eda.lib_Device.getByLcscIds(want);
const L={}; for(const d of (ex||[])){ if(d) L[d.supplierId||d.lcscId]=d; }
o.found=Object.keys(L);
for(const k of want){ if(L[k]){ try{ const f=await eda.lib_Device.get(L[k].uuid,L[k].libraryUuid); o["n_"+k]=f.name+" | "+(f.description||"").slice(0,70);}catch(e){} } }
const U={adc:"db65d5d1d22d44598d34875a54eea9e6",opa:"b9f07555b8ac4ab5a8fac959525bdd86",
 c100:"2eaf9ba597d94b93917d2b625402739a",c1u:"115c3169541a48b3ba9c88523dfbcdee",
 c1n:L["C1523"]&&L["C1523"].uuid,c10u:L["C15850"]&&L["C15850"].uuid,r10:L["C22859"]&&L["C22859"].uuid,r10k:"ffb8c4ed7d7244bc918e37313d4ca373"};
if(!U.c1n||!U.c10u||!U.r10) return {...o,error:"Teil fehlt",U};
const X0=1200, Y0=1000;
const pl=[["U6",U.adc,0,0],["U7",U.opa,500,0],
 ["R16",U.r10k,500,-200],["R17",U.r10k,600,-200],["R18",U.r10k,700,-200],["R19",U.r10k,800,-200],["R20",U.r10k,900,-200],["R21",U.r10,1000,-200],
 ["C30",U.c1n,500,-300]];
const capList=[["C31",U.c100],["C32",U.c100],["C33",U.c10u],["C34",U.c100],["C35",U.c1u],["C36",U.c100],["C37",U.c100],["C38",U.c100],["C39",U.c10u],["C40",U.c100],["C41",U.c100],["C42",U.c100]];
capList.forEach(([d,u],i)=>pl.push([d,u,i*100,-400]));
const ids={};
for(const [des,uuid,dx,dy] of pl){
  const c=await S.create({uuid,libraryUuid:lib},X0+dx,Y0+dy);
  ids[des]=c.getState_PrimitiveId(); await S.modify(ids[des],{designator:des});
}
// zweite Einheit des Doppel-OPV
try{
  const cb=await S.create({uuid:U.opa,libraryUuid:lib},X0+500,Y0-600,"COS2353SR-SOP8.2");
  if(cb){ ids.U7B=cb.getState_PrimitiveId(); try{ await S.modify(ids.U7B,{designator:"U7"}); }catch(e){o.modB=String(e).slice(0,80);} }
  o.unitB=!!cb;
}catch(e){ o.unitBErr=String(e).slice(0,150); }
o.pins={};
for(const des of ["U7","U7B"]){ if(!ids[des]) continue;
  const pins=await S.getAllPinsByPrimitiveId(ids[des]);
  o.pins[des]=pins.map(p=>p.getState_PinNumber()+":"+p.getState_PinName()+"@"+p.getState_X()+","+p.getState_Y()+"/"+p.getState_Rotation()).join(" ");
}
o.ids=Object.keys(ids);
globalThis.__blk4=ids;
return o;

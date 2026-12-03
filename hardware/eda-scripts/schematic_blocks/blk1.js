const lib="0819f05c4eef4c71ace90d822a990e87", o={};
const S=eda.sch_PrimitiveComponent;
// Aufraeumen: Test-Regler und Test-Drahte
const wires=await eda.sch_PrimitiveWire.getAll();
if(wires.length) await eda.sch_PrimitiveWire.delete(wires.map(w=>w.getState_PrimitiveId()));
const all=await S.getAll();
const keep=["f91196f59f73403c919ee651e7c77b82","88b1c95c0db24581afa4abe322d74d5d","28cf7094ac534da8bf471f29ebd34b3c","db65d5d1d22d44598d34875a54eea9e6","b9f07555b8ac4ab5a8fac959525bdd86"];
const del=[];
for(const c of all){ const u=c.getState_Component?.()?.uuid; if(!keep.includes(u)) del.push(c.getState_PrimitiveId()); }
if(del.length) await S.delete(del);
o.deleted=del.length;
// Block 1: Strom/USB, Ursprung links oben bei (-1500, 1500)
const X0=-1500,Y0=1500;
const parts=[
 ["USB1","d54101cc7b974bbba68a8a53af055c80",0,0],
 ["D1","0659e7cf45674523865270d958242d20",300,0],
 ["R1","3614094eae9e47dbbbde1f877b2c30ef",300,-150],
 ["R2","3614094eae9e47dbbbde1f877b2c30ef",300,-250],
 ["R3","3bf6f236add6445fbdc63ff29bb51d0e",500,0],
 ["R4","3bf6f236add6445fbdc63ff29bb51d0e",500,-100],
 ["F1","?F1",0,-350],
 ["L1","?L1",150,-350],
 ["U1","c9e8f680e30a4d3cbde4cfbe9622845b",650,-350],
 ["U2","8cfa8475d72e4d2ea1a6d86445cce901",950,-350],
 ["C1","508c6d58b15440aaa060c987c88750dc",350,-450],
 ["C2","508c6d58b15440aaa060c987c88750dc",800,-450],
 ["C3","508c6d58b15440aaa060c987c88750dc",1100,-450],
 ["C4","2eaf9ba597d94b93917d2b625402739a",500,-450],
 ["C5","2eaf9ba597d94b93917d2b625402739a",900,-450],
 ["C6","2eaf9ba597d94b93917d2b625402739a",1200,-450],
];
// F1 (PTC C720075) und L1 (Ferrit C14709) per LCSC-ID aufloesen
const ex=await eda.lib_Device.getByLcscIds(["C720075","C14709"]);
const byL={}; for(const d of ex){ if(d) byL[d.supplierId||d.lcscId]=d.uuid; }
o.ex=byL;
const ids={};
for(const [des,uuid0,dx,dy] of parts){
  let uuid=uuid0;
  if(uuid==="?F1") uuid=byL["C720075"];
  if(uuid==="?L1") uuid=byL["C14709"];
  const c=await S.create({uuid,libraryUuid:lib},X0+dx,Y0+dy);
  const id=c.getState_PrimitiveId(); ids[des]=id;
  try{ await S.modify(id,{designator:des}); }catch(e){ o.modErr=String(e).slice(0,120); }
}
o.pins={};
for(const des of Object.keys(ids)){
  const pins=await S.getAllPinsByPrimitiveId(ids[des]);
  o.pins[des]=pins.map(p=>p.getState_PinNumber()+":"+p.getState_PinName()+"@"+p.getState_X()+","+p.getState_Y()+"/"+p.getState_Rotation()).join(" ");
}
return o;

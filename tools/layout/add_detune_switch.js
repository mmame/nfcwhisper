// ADDITIVE schematic change: a switched detuning capacitor on the antenna (page 6, RF_Load) and its control line on the FPGA (page 3).
// Run with run_on_gateway.ps1. It only creates parts, wires, net flags and one text; it deletes nothing and does not touch the PCB.
// (Do not use eng.js run() on a finished page: it deletes all wires of the page first.)
//   ANT_P -- C76 6.8 pF (created as 10 pF C32949, changed in place to C1576 afterwards) -- DET_D -- Q3 (2N7002) -- DET_S -- Q4 (2N7002) -- GND      back to back, like the load modulator Q1/Q2
//   DETUNE_SW (FPGA pin 127) -- R55 22 ohm -- DET_G (gates of Q3 and Q4);  R56 100 k DET_G -> GND (off while the FPGA is unconfigured);  R57 1 M DET_S -> GND (bias of the floating source node)
const g = (o, n) => { const f = o['getState_' + n]; return f ? f.call(o) : undefined; };
const S = eda.sch_PrimitiveComponent, W = eda.sch_PrimitiveWire;
const R1 = v => Math.round(v * 10) / 10;
const dirOf = rot => rot === 0 ? [1, 0] : rot === 180 ? [-1, 0] : rot === 90 ? [0, 1] : [0, -1];
const flagRot = d => d[1] === -1 ? 0 : d[1] === 1 ? 180 : d[0] === -1 ? 90 : 270;
const out = { log: [] };
async function snap() {
  const comps = {}; for (const c of await S.getAll()) comps[g(c, 'PrimitiveId')] = [g(c, 'Designator'), R1(g(c, 'X')), R1(g(c, 'Y')), g(c, 'Rotation'), String(g(c, 'ComponentType'))];
  const wires = {}; for (const w of await W.getAll()) wires[g(w, 'PrimitiveId')] = [g(w, 'Net'), JSON.stringify(g(w, 'Line'))];
  return { comps, wires };
}
function diff(a, b) { const added = [], changed = [], removed = []; for (const k of Object.keys(b)) { if (!(k in a)) added.push(k); else if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) changed.push(k); } for (const k of Object.keys(a)) if (!(k in b)) removed.push(k); return { added, changed, removed }; }

// ---------------------------------------------------------------- page 6
await eda.dmt_EditorControl.openDocument('0fac03f40b932da8'); await new Promise(r => setTimeout(r, 2000));
const before6 = await snap();
const used = new Set(Object.values(before6.comps).map(c => c[0]));
const plan = [  // [designator, LCSC part, x, y, rotation, {pin: net}]
  ['C76', 'C32949', 880, 400, 0, { '1': 'ANT_P', '2': 'DET_D' }],
  ['Q3', 'C8545', 1060, 400, 0, { '1': 'DET_G', '2': 'DET_S', '3': 'DET_D' }],
  ['Q4', 'C8545', 1280, 400, 0, { '1': 'DET_G', '2': 'DET_S', '3': 'GND' }],
  ['R55', 'C25092', 1000, 250, 0, { '1': 'DETUNE_SW', '2': 'DET_G' }],
  ['R56', 'C25741', 1160, 250, 0, { '1': 'DET_G', '2': 'GND' }],
  ['R57', 'C26083', 1280, 250, 0, { '1': 'DET_S', '2': 'GND' }],
];
for (const p of plan) if (used.has(p[0])) { out.error = 'designator ' + p[0] + ' already exists on this page'; return JSON.stringify(out); }
const devs = await eda.lib_Device.getByLcscIds([...new Set(plan.map(p => p[1]))]);
const M = {}; for (const d of (devs || [])) if (d) M[d.supplierId || d.lcscId] = d;
for (const p of plan) if (!M[p[1]]) { out.error = 'part missing ' + p[1]; return JSON.stringify(out); }
for (const [des, lc, x, y, rot, nets] of plan) {
  const nc = await S.create({ uuid: M[lc].uuid, libraryUuid: M[lc].libraryUuid }, 300, 300);
  const id = g(nc, 'PrimitiveId');
  await S.modify(id, { designator: des });
  // place: the pin coordinates after a move are needed for the stubs
  await S.modify(id, { x, y, rotation: rot });
  const pins = {};
  for (const pp of await S.getAllPinsByPrimitiveId(id)) pins[g(pp, 'PinNumber')] = { x: R1(g(pp, 'X')), y: R1(g(pp, 'Y')), rot: ((g(pp, 'Rotation') % 360) + 360) % 360 };
  const small = Object.keys(pins).length <= 2;
  for (const [n, net] of Object.entries(nets)) {
    const pin = pins[n]; if (!pin) { out.log.push('pin missing ' + des + '.' + n); continue; }
    const d = dirOf(pin.rot);
    if (net === 'GND') {
      const len = small ? 15 : 12, x2 = pin.x + d[0] * len, y2 = pin.y + d[1] * len;
      await W.create([pin.x, pin.y, x2, y2]); await S.createNetFlag('Ground', 'GND', x2, y2, flagRot(d), false);
    } else {
      const len = Math.max(20, net.length * 6 + 6);
      await W.create([pin.x, pin.y, pin.x + d[0] * len, pin.y + d[1] * len], net);
    }
  }
  out.log.push('placed ' + des + ' id ' + id + ' pins ' + JSON.stringify(pins));
}
try { await eda.sch_PrimitiveText.create(860, 150, 'Detune switch (NFCwhisper): C76 10 pF with Q3/Q4 back to back, DETUNE_SW (FPGA pin 127) high = switched in (about +7 pF, emulation tuning), low or FPGA unconfigured = off (sniffing tuning). R55 gate series, R56 gate pull-down, R57 source bias. See docs/card-emulation.md'); } catch (e) { out.textErr = String(e && e.message); }
const after6 = await snap();
out.page6 = { comps: diff(before6.comps, after6.comps), wiresAdded: diff(before6.wires, after6.wires).added.length, wiresChanged: diff(before6.wires, after6.wires).changed.length, wiresRemoved: diff(before6.wires, after6.wires).removed.length };
try { await eda.sch_Document.save(); } catch (e) {}

// ---------------------------------------------------------------- page 3: the control line at FPGA pin 127
await eda.dmt_EditorControl.openDocument('fc4fb038085acaa6'); await new Promise(r => setTimeout(r, 2000));
const before3 = await snap();
const u5 = (await S.getAll()).find(c => g(c, 'Designator') === 'U5');
let p127 = null;
for (const pp of await S.getAllPinsByPrimitiveId(g(u5, 'PrimitiveId'))) if (g(pp, 'PinNumber') === '127') p127 = { x: R1(g(pp, 'X')), y: R1(g(pp, 'Y')), rot: g(pp, 'Rotation') };
out.pin127 = p127;
if (!p127) { out.error3 = 'pin 127 not found'; return JSON.stringify(out); }
for (const w of Object.values(before3.wires)) { if (w[0] === 'DETUNE_SW') { out.error3 = 'DETUNE_SW already on page 3'; return JSON.stringify(out); } }
const d3 = dirOf(((p127.rot % 360) + 360) % 360);
await W.create([p127.x, p127.y, p127.x + d3[0] * 66, p127.y + d3[1] * 66], 'DETUNE_SW');
const after3 = await snap();
out.page3 = { comps: diff(before3.comps, after3.comps), wiresAdded: diff(before3.wires, after3.wires).added.length, wiresChanged: diff(before3.wires, after3.wires).changed.length, wiresRemoved: diff(before3.wires, after3.wires).removed.length };
try { await eda.sch_Document.save(); } catch (e) {}
return JSON.stringify(out);

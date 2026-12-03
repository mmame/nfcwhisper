// ADDITIVE schematic change: the gain select lines of the 74HC4052 (GAIN_A, GAIN_B, driven by RP2040 GPIO0/1) are also connected to two FPGA pins, so that the FPGA can read them
// (adapt thresholds to the gain, later possibly drive them: gain per phase). Run with run_on_gateway.ps1. Creates parts, wires and net names only; deletes nothing; does not touch the PCB.
//   FPGA pin 49 (IO) -- GAIN_A_F -- R58 1k -- GAIN_A      FPGA pin 50 (IO) -- GAIN_B_F -- R59 1k -- GAIN_B
// (first created on pins 137 / 138, then moved to 49 / 50 by deleting the two wire stubs and creating them at the new pins)
// R58 / R59 (page 4_adc_analog) limit the current if the FPGA ever drives while the RP2040 drives the other way. The nets are connected by name across the pages (like DETUNE_SW).
const g = (o, n) => { const f = o['getState_' + n]; return f ? f.call(o) : undefined; };
const S = eda.sch_PrimitiveComponent, W = eda.sch_PrimitiveWire;
const R1 = v => Math.round(v * 10) / 10;
const dirOf = rot => rot === 0 ? [1, 0] : rot === 180 ? [-1, 0] : rot === 90 ? [0, 1] : [0, -1];
const out = { log: [] };
async function snap() {
  const comps = {}; for (const c of await S.getAll()) comps[g(c, 'PrimitiveId')] = [g(c, 'Designator'), R1(g(c, 'X')), R1(g(c, 'Y')), g(c, 'Rotation')];
  const wires = {}; for (const w of await W.getAll()) wires[g(w, 'PrimitiveId')] = [g(w, 'Net'), JSON.stringify(g(w, 'Line'))];
  return { comps, wires };
}
function diff(a, b) { const added = [], changed = [], removed = []; for (const k of Object.keys(b)) { if (!(k in a)) added.push(k); else if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) changed.push(k); } for (const k of Object.keys(a)) if (!(k in b)) removed.push(k); return { added, changed, removed }; }

// ---------------------------------------------------------------- page 4: the two series resistors
await eda.dmt_EditorControl.openDocument('45e217d279662014'); await new Promise(r => setTimeout(r, 2000));
const before4 = await snap();
const used = new Set(Object.values(before4.comps).map(c => c[0]));
const plan = [['R58', 700, 770, { '1': 'GAIN_A_F', '2': 'GAIN_A' }], ['R59', 860, 770, { '1': 'GAIN_B_F', '2': 'GAIN_B' }]];
for (const p of plan) if (used.has(p[0])) { out.error = p[0] + ' already exists on this page'; return JSON.stringify(out); }
const devs = await eda.lib_Device.getByLcscIds(['C11702']);
const dev = (devs || []).find(d => d && (d.supplierId || d.lcscId) === 'C11702'); if (!dev) { out.error = 'part C11702 missing'; return JSON.stringify(out); }
for (const [des, x, y, nets] of plan) {
  const nc = await S.create({ uuid: dev.uuid, libraryUuid: dev.libraryUuid }, 300, 300);
  const id = g(nc, 'PrimitiveId');
  await S.modify(id, { designator: des });
  await S.modify(id, { x, y, rotation: 0 });
  const pins = {};
  for (const pp of await S.getAllPinsByPrimitiveId(id)) pins[g(pp, 'PinNumber')] = { x: R1(g(pp, 'X')), y: R1(g(pp, 'Y')), rot: ((g(pp, 'Rotation') % 360) + 360) % 360 };
  for (const [n, net] of Object.entries(nets)) {
    const pin = pins[n]; if (!pin) { out.log.push('pin missing ' + des + '.' + n); continue; }
    const d = dirOf(pin.rot), len = Math.max(20, net.length * 6 + 6);
    await W.create([pin.x, pin.y, pin.x + d[0] * len, pin.y + d[1] * len], net);
  }
  out.log.push('placed ' + des + ' id ' + id + ' pins ' + JSON.stringify(pins));
}
const after4 = await snap();
out.page4 = { comps: diff(before4.comps, after4.comps), wiresAdded: diff(before4.wires, after4.wires).added.length, wiresChanged: diff(before4.wires, after4.wires).changed.length, wiresRemoved: diff(before4.wires, after4.wires).removed.length };
try { await eda.sch_Document.save(); } catch (e) {}

// ---------------------------------------------------------------- page 3: the two FPGA pins
await eda.dmt_EditorControl.openDocument('fc4fb038085acaa6'); await new Promise(r => setTimeout(r, 2000));
const before3 = await snap();
for (const w of Object.values(before3.wires)) if (w[0] === 'GAIN_A_F' || w[0] === 'GAIN_B_F') { out.error3 = 'already on page 3'; return JSON.stringify(out); }
const u5 = (await S.getAll()).find(c => g(c, 'Designator') === 'U5');
const pn = {};
for (const pp of await S.getAllPinsByPrimitiveId(g(u5, 'PrimitiveId'))) { const n = String(g(pp, 'PinNumber')); if (n === '49' || n === '50') pn[n] = { x: R1(g(pp, 'X')), y: R1(g(pp, 'Y')), rot: ((g(pp, 'Rotation') % 360) + 360) % 360 }; }
out.pins = pn;
if (!pn['49'] || !pn['50']) { out.error3 = 'pin 49/50 not found'; return JSON.stringify(out); }
for (const [n, net] of [['49', 'GAIN_A_F'], ['50', 'GAIN_B_F']]) { const p = pn[n], d = dirOf(p.rot); await W.create([p.x, p.y, p.x + d[0] * 40, p.y + d[1] * 40], net); }
const after3 = await snap();
out.page3 = { comps: diff(before3.comps, after3.comps), wiresAdded: diff(before3.wires, after3.wires).added.length, wiresChanged: diff(before3.wires, after3.wires).changed.length, wiresRemoved: diff(before3.wires, after3.wires).removed.length };
try { await eda.sch_Document.save(); } catch (e) {}
return JSON.stringify(out);

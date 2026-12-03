import json, math, random, sys, copy
SP = sys.argv[1]
seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
random.seed(seed)
data = json.load(open(SP + '/pgeo.json', encoding='utf-8-sig'))['result']
C = {c['d']: c for c in data}
# --- Relativgeometrie (Offsets relativ zum Ursprung bei Rotation rot0)
for c in C.values():
    c['rel'] = [(p[0], p[1], p[2]-c['x'], p[3]-c['y'], p[5], p[6], p[7]) for p in c['pads']]

def pose_pads(c, X, Y, R):
    th = math.radians(R - c['rot']); co, si = math.cos(th), math.sin(th)
    swap = (round((R - c['rot'])) % 180) == 90
    out = []
    for num, net, dx, dy, w, h, hole in c['rel']:
        x = X + dx*co - dy*si; y = Y + dx*si + dy*co
        if swap: w, h = h, w
        out.append((num, net, x, y, w, h))
    return out

MARG = {'U': 1.0, 'J': 1.2, 'S': 1.4, 'Y': 0.8, 'X': 0.8, 'D': 0.6, 'L': 0.7, 'F': 0.7, 'C': 0.55, 'R': 0.55, 'A': 0.5}
def bbox(c, X, Y, R):
    pads = pose_pads(c, X, Y, R)
    x0 = min(p[2]-max(p[4], 0.3)/2 for p in pads); x1 = max(p[2]+max(p[4], 0.3)/2 for p in pads)
    y0 = min(p[3]-max(p[5], 0.3)/2 for p in pads); y1 = max(p[3]+max(p[5], 0.3)/2 for p in pads)
    m = MARG.get(c['d'][0], 0.3)
    # Gehaeuse-Aufmass fuer grosse Bauteile
    if c['d'] == 'U3': m = 1.6
    if c['d'] == 'U5': m = 1.6
    if c['d'] == 'U6': m = 1.8
    return (x0-m, y0-m, x1+m, y1+m)

# --- feste Bauteile / Hindernisse
FIXED = {'AE1': (88.0, 28.0, 0), 'AE2': (88.0, 25.0, 0)}
USB_POSE = (168.1, 27.0, 90)        # Spitze an der rechten Kante (Annahme: Spitze bei y_rel ~ -3.3)
FIXED['USB1'] = USB_POSE
obstacles = [
    (-5, -5, 90.5, 60),                 # Spulenzone (inkl. AE-Bereich separat)
    (163.4, 22.0, 175, 32.0),           # USB-Gehaeuse
    (166.0, -1, 175, 5.0), (166.0, 49.0, 175, 56),   # Ecken rechts
    (-5, -5, 175, 1.6), (-5, 52.6, 175, 60),         # Rand oben/unten
    (169.6, -5, 175, 60),                            # Rand rechts
]
# AE-Pads duerfen im Obstacle liegen (fest); ihre bbox wird separat geprueft
free = [k for k in C if k not in FIXED]

# --- Attraktionen (Abblock-Kondensatoren etc.)
ATT = []
def att(cap, tgt, pins, w=3.0):
    ATT.append((cap, tgt, pins, w))
for cap, pin in [('C9','49'),('C10','42'),('C11','33'),('C12','22'),('C13','10'),('C14','1'),('C15','50'),('C16','23'),('C17','48'),('C18','43'),('C19','44'),('C20','45')]: att(cap,'U3',[pin])
att('C21','U4',['8'])
for cap, pin in [('C22','1'),('C23','25'),('C24','36'),('C25','12'),('C26','37'),('C28','12')]: att(cap,'U5',[pin])
att('L2','U5',['12']); att('C27','Y1',['4'])
for cap, pin in [('C31','28'),('C33','28'),('C32','2'),('C34','26'),('C35','26'),('C36','22'),('C37','24'),('C38','22'),('C39','22')]: att(cap,'U6',[pin])
att('C42','U7',['8']); att('C41','U7',['6']); att('R17','U7',['5']); att('R16','U7',['5']); att('C40','U7',['5'],2)
att('R21','U6',['27'],4); att('R10','U5',['47'],3)
att('C1','U1',['3']); att('C4','U1',['3']); att('C2','U1',['4']); att('C5','U1',['4']); att('C3','U2',['4']); att('C6','U2',['4'])
att('F1','USB1',['A4B9'],2); att('D1','USB1',['A6'],3)
att('R1','USB1',['A5'],2); att('R2','USB1',['B5'],2)

ANCHOR = {'U3': (156,41,5.0), 'U5': (134,38,5.0), 'U6': (121,17,12.0), 'U7': (108,22,12.0), 'U1': (158,14,3.0), 'U2': (148,12,3.0), 'U4': (154,29.5,2.0), 'Y1': (144,46,1.5), 'J2': (122,49,1.0), 'J3': (95,12,2.0), 'SW2': (165,47,1.5), 'J1': (145,50,1.0)}
W_NET = {'GND': 0.0, '+3V3': 0.05, '+1V2': 0.1, '+1V1': 0.3, '+1V2_F': 0.3, 'VBUS': 0.2, 'VBUS_RAW': 0.3, 'VMID': 0.6}
for n in ('ANT_P','DET_A','DET_OUT','ADC_AIN','OPA_INP','OPA_INN','OPA_OUT','VMID_D','UFL_SIG','OSC_OUT','CLK_13M56','ADC_CLK'): W_NET[n] = 2.0
for n in ['XIN','XOUT','XTAL_B']: W_NET[n] = 2.5

# Netze
nets = {}
for d, c in C.items():
    for num, net, *_ in c['rel']:
        if net: nets.setdefault(net, []).append((d, num))
nets = {n: p for n, p in nets.items() if len(p) >= 2}
comp_nets = {}
for n, pl in nets.items():
    for d, num in pl: comp_nets.setdefault(d, set()).add(n)

pose = {}
for k, (x, y, r) in FIXED.items(): pose[k] = [x, y, r]
# Startpositionen: verteilt in der Elektronikzone
# Startrotationen der grossen ICs (aus der Pad-Analyse): U3 180, U5 270, U6 180
START_ROT = {'U3': 180, 'U5': 270, 'U6': 180, 'USB1': 90}
def near_anchor(k):
    cands = []
    for n in comp_nets.get(k, ()):
        if W_NET.get(n, 1.0) <= 0.1 or n not in nets: continue
        for d, num in nets[n]:
            if d in ANCHOR and d != k: cands.append(d)
    return cands
for k in free:
    if k in ANCHOR:
        pose[k] = [ANCHOR[k][0], ANCHOR[k][1], START_ROT.get(k, random.choice([0, 90, 180, 270]))]
for k in free:
    if k in ANCHOR: continue
    cd = near_anchor(k)
    if cd:
        a = ANCHOR[random.choice(cd)]; bx, by = a[0], a[1]
    else:
        bx, by = 130, 28
    pose[k] = [min(max(bx+random.gauss(0, 6), 92), 168), min(max(by+random.gauss(0, 6), 3), 51), random.choice([0, 90]) if k[0] in 'CRDLF' else random.choice([0, 90, 180, 270])]
ROTS = {k: ([0, 90, 180, 270] if k[0] in 'UJSYXLDF' or k in ('U1','U2') else [0, 90, 180, 270]) for k in free}

cache = {}
def geom(k):
    X, Y, R = pose[k]
    key = (k, round(X, 3), round(Y, 3), R)
    g = cache.get(key)
    if g is None:
        pads = pose_pads(C[k], X, Y, R)
        g = (bbox(C[k], X, Y, R), {p[0]: (p[2], p[3]) for p in pads}, pads)
        if len(cache) > 400000: cache.clear()
        cache[key] = g
    return g

def pin_xy(k, num): return geom(k)[1][num]

def ov(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0]); h = min(a[3], b[3]) - max(a[1], b[1])
    return w*h if (w > 0 and h > 0) else 0.0

fixed_bb = {k: geom(k)[0] for k in FIXED}
AE_zone = (84.0, 20.0, 90.5, 33.0)   # Platz rund um die AE-Pads fuer Zuleitungen freihalten

def comp_cost(k):
    """Kosten, die durch Bauteil k beeinflusst werden (Netze zaehlen mit gleichem Gewicht)"""
    bb = geom(k)[0]; cst = 0.0
    # Hindernisse + Nachbarn
    for ob in obstacles:
        cst += 1500*ov(bb, ob)
    for j, b2 in fixed_bb.items():
        if j != k: cst += 1500*ov(bb, b2)
    cst += 1500*ov(bb, AE_zone)
    for j in free:
        if j != k: cst += 1500*ov(bb, geom(j)[0])
    # Netze (HPWL)
    for n in comp_nets.get(k, ()):
        w = W_NET.get(n, 1.0)
        if w == 0: continue
        xs = []; ys = []
        for d, num in nets[n]:
            x, y = pin_xy(d, num); xs.append(x); ys.append(y)
        cst += w*((max(xs)-min(xs)) + (max(ys)-min(ys)))
    if k in ANCHOR:
        ax, ay, aw = ANCHOR[k]; cst += aw*math.hypot(pose[k][0]-ax, pose[k][1]-ay)
    # Attraktionen
    for cap, tgt, pins, wt in ATT:
        if cap == k or tgt == k:
            cx = [p for p in C[cap]['rel'] if p[1] and p[1] != 'GND']
            if not cx: continue
            x1, y1 = pin_xy(cap, cx[0][0]) if cx[0][0] in geom(cap)[1] else (0, 0)
            for pn in pins:
                if pn in geom(tgt)[1]:
                    x2, y2 = pin_xy(tgt, pn); cst += wt*math.hypot(x1-x2, y1-y2)
    return cst

def total():
    t = 0.0
    seen = set()
    for k in free: t += comp_cost(k)
    return t

T0, T1 = 4.0, 0.05
N = int(sys.argv[3]) if len(sys.argv) > 3 else 150000
cur = total(); best = cur; bestpose = copy.deepcopy(pose)
for it in range(N):
    frac = it/N; T = T0*(T1/T0)**frac
    k = random.choice(free); old = list(pose[k])
    r = random.random()
    sig = max(0.4, 14*(1-frac)**2)
    if r < 0.12:
        pose[k][2] = random.choice(ROTS[k])
    elif r < 0.17:  # Sprung in die Naehe eines Netzpartners
        n = random.choice(list(comp_nets.get(k, [None]) or [None]))
        if n and n in nets and W_NET.get(n, 1) > 0:
            d, num = random.choice(nets[n])
            if d != k:
                px, py = pin_xy(d, num); pose[k][0] = px+random.gauss(0, 2.5); pose[k][1] = py+random.gauss(0, 2.5)
    else:
        pose[k][0] += random.gauss(0, sig); pose[k][1] += random.gauss(0, sig)
    pose[k][0] = min(max(pose[k][0], 91), 169); pose[k][1] = min(max(pose[k][1], 2), 52)
    # Delta berechnen: Kosten aller betroffenen Bauteile (k + Netznachbarn)
    after = comp_cost(k)
    pose_backup = list(pose[k]); pose[k] = old
    before = comp_cost(k)
    pose[k] = pose_backup
    dlt = after-before
    if dlt <= 0 or random.random() < math.exp(-dlt/T):
        cur += dlt
        if cur < best: best = cur; bestpose = copy.deepcopy(pose)
    else:
        pose[k] = old
    if it % 20000 == 0: print(it, round(cur, 1), round(best, 1), file=sys.stderr)
pose = bestpose
# Auswertung
ovs = 0.0
for k in free:
    for j in free:
        if k < j: ovs += ov(geom(k)[0], geom(j)[0])
hp = 0.0
for n, pl in nets.items():
    if W_NET.get(n, 1) == 0: continue
    xs = []; ys = []
    for d, num in pl:
        x, y = pin_xy(d, num); xs.append(x); ys.append(y)
    hp += (max(xs)-min(xs))+(max(ys)-min(ys))
print('best', round(best, 1), 'overlap', round(ovs, 3), 'hpwl', round(hp, 0), file=sys.stderr)
json.dump({k: [round(v[0], 3), round(v[1], 3), v[2]] for k, v in pose.items()}, open(SP + '/place_out_%d.json' % seed, 'w'))
# Diagnose
ob_ov = {}
for k in free:
    bb = geom(k)[0]
    t = sum(ov(bb, ob) for ob in obstacles) + sum(ov(bb, b2) for b2 in fixed_bb.values()) + ov(bb, AE_zone)
    if t > 0: ob_ov[k] = round(t, 2)
print('Hindernis-Ueberlappung:', ob_ov, file=sys.stderr)
at = 0
for cap, tgt, pins, wt in ATT:
    cx = [p for p in C[cap]['rel'] if p[1] and p[1] != 'GND']
    x1, y1 = pin_xy(cap, cx[0][0])
    for pn in pins:
        x2, y2 = pin_xy(tgt, pn); at += wt*math.hypot(x1-x2, y1-y2)
print('Attraktion', round(at, 1), file=sys.stderr)
print('SCORE', round(hp+at+1000*ovs, 1), 'hpwl', round(hp), 'att', round(at), 'ov', round(ovs, 3), file=sys.stderr)

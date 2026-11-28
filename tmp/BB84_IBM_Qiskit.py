"""Q-Sentinel BB84: ideal single photons, Pauli collective attack and demo KME.
Run: python BB84_IBM_Qiskit.py --qiskit
Optional real QPU: --hardware (uses saved IBM account; consumes quota).
Without flags runs all NumPy/SciPy tests. No production keys or finite-key claim.
"""
import argparse, csv, json, math, secrets, base64, hashlib, threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.stats import beta as beta_dist
from scipy.linalg import null_space

I=np.eye(2,dtype=complex)
X=np.array([[0,1],[1,0]],complex)
Y=np.array([[0,-1j],[1j,0]],complex)
Z=np.diag([1,-1]).astype(complex)
HAD=np.array([[1,1],[1,-1]],complex)/np.sqrt(2)
PAULI=[I,X,Y,Z]
BASE={'Z':I,'X':HAD}
FEC=1.16
Q_ABORT=.08

def H(p):
    p=np.asarray(p,float); p=p[p>1e-15]; return float(-np.sum(p*np.log2(p)))
def h(q): return H([q,1-q])
def entropy(rho):
    ev=np.linalg.eigvalsh((rho+rho.conj().T)/2)
    if ev.min()<-1e-9: raise ValueError('Nonphysical state')
    return H(np.clip(ev,0,None))
def probabilities(qx,qz,t):
    p=np.array([1-qx-qz+t,qz-t,t,qx-t])
    if p.min()<-1e-10: raise ValueError('Invalid Pauli probabilities')
    return np.maximum(p,0)
def isometry(p):
    # Bob is least significant qubit q0; environment indices are q2q1.
    return np.vstack([np.sqrt(v)*P for v,P in zip(p,PAULI)])
def joint(p,bit,basis): return isometry(p)@BASE[basis][:,bit]
def reduced_eve(v):
    a=np.asarray(v).reshape(4,2); return a@a.conj().T
def holevo(states):
    return entropy(sum(states)/len(states))-np.mean([entropy(s) for s in states])
def chi_matrix(p): return holevo([reduced_eve(joint(p,b,'Z')) for b in (0,1)])
def chi_ref(p): return H(p)-h(p[1]+p[2])
def optimize_eve(qx,qz):
    lo=max(0.,qx+qz-1); hi=min(qx,qz)
    ref=qx*qz
    if hi-lo<1e-12: t=lo
    else:
        opt=minimize_scalar(lambda t:-chi_matrix(probabilities(qx,qz,t)),bounds=(lo,hi),method='bounded',options={'xatol':1e-13})
        t=max([lo,hi,opt.x],key=lambda v:chi_matrix(probabilities(qx,qz,v)))
    p=probabilities(qx,qz,t); chi=chi_matrix(p)
    assert np.isclose(chi,h(qx),atol=1e-8)
    return dict(qx=qx,qz=qz,t=t,t_exact=ref,holevo=float(chi),holevo_exact=h(qx),secret_fraction=1-FEC*h(qz)-chi,probabilities=p.tolist())

def upper(k,n,delta):
    if n<=0 or k==n: return 1.
    return float(beta_dist.ppf(1-delta,k+1,n-k))
def evaluate(kz,nz,kx,nx,delta):
    uz,ux=upper(kz,nz,delta),upper(kx,nx,delta)
    rate=1-FEC*h(min(uz,.5))-h(min(ux,.5))
    return dict(upper_z=uz,upper_x=ux,rate=max(0.,rate) if max(uz,ux)<=Q_ABORT else 0.,passed=bool(rate>0 and max(uz,ux)<=Q_ABORT))
def controller(seed=42,blocks=48,n=200000):
    # Within each block: stationary iid; never combine blocks or consult ground truth.
    rng=np.random.default_rng(seed); rows=[]; delta=.01/(blocks*2*2)
    for i in range(blocks):
        T=float(10**(-(5+3*(1+np.sin(2*np.pi*i/blocks)))/10))
        click=.2*T # ideal detected single photons; dark counts excluded from security model
        qx=.11 if 12<=i<17 else (.075 if 30<=i<34 else .015)
        qz=.10 if 12<=i<17 else (.075 if 30<=i<34 else .015)
        # First 25%, then 75% of block as independent possible test increments.
        ns=[]; ks=[]
        for size in (n//4,n//2):
            nz,nx,_=rng.multinomial(size,[click/4,click/4,1-click/2])
            ns.append((nz,nx));ks.append((rng.binomial(nz,qz),rng.binomial(nx,qx)))
        basic=evaluate(ks[0][0],ns[0][0],ks[0][1],ns[0][1],delta)
        full=evaluate(ks[0][0]+ks[1][0],ns[0][0]+ns[1][0],ks[0][1]+ks[1][1],ns[0][1]+ns[1][1],delta)
        # Accept early only on conservative test. If not, acquire remaining pilot budget.
        extra=not basic['passed']; a=full if extra else basic; pilots=3*n//4 if extra else n//4
        true_rate=1-FEC*h(qz)-h(qx)
        unsafe=bool(a['passed'] and (true_rate<=0 or max(qx,qz)>Q_ABORT))
        rows.append(dict(block=i,T=T,qx_true=qx,qz_true=qz,pilots=pilots,action='PASS' if a['passed'] else 'HOLD',upper_x=a['upper_x'],upper_z=a['upper_z'],adaptive_rate=a['rate'],fixed_rate=full['rate'],adaptive_budget=a['rate']*(n-pilots)*click/4,fixed_budget=full['rate']*(n-3*n//4)*click/4,unsafe_accept=unsafe,coverage=bool(a['upper_x']>=qx and a['upper_z']>=qz)))
    return rows

# Reconciliation and KME are independent of external quantum SDK.
HAM=np.array([[(j>>i)&1 for j in range(1,8)] for i in range(3)],dtype=np.uint8)
def toeplitz_hash(bits,seed,m):
    bits=np.asarray(bits,dtype=np.uint8); seed=np.asarray(seed,dtype=np.uint8)
    assert len(seed)==len(bits)+m-1
    return np.array([np.dot(bits,seed[j:j+len(bits)][::-1])%2 for j in range(m)],dtype=np.uint8)
def reconcile(a,b,rng,max_passes=4):
    b=b.copy(); leak=0; n=len(a); history=[]
    for j in range(max_passes):
        perm=rng.permutation(n); blocks=perm.reshape(-1,7)
        public=(a[blocks]@HAM.T)%2; local=(b[blocks]@HAM.T)%2; leak+=public.size
        syndrome=((public^local)@np.array([1,2,4])); bad=np.flatnonzero(syndrome)
        b[blocks[bad,syndrome[bad]-1]]^=1
        seed=rng.integers(0,2,n+63,dtype=np.uint8); leak+=64
        equal=np.array_equal(toeplitz_hash(a,seed,64),toeplitz_hash(b,seed,64))
        history.append(dict(pass_number=j+1,syndrome_corrections=len(bad),verification_pass=bool(equal)))
        if equal: return b,leak,history,True
    return b,leak,history,False

def key_demo(seed=2026,stress=False):
    rng=np.random.default_rng(seed); qx=qz=.12 if stress else .002
    ntest=30000; nz=rng.binomial(ntest,qz); nx=rng.binomial(ntest,qx)
    ev=evaluate(nz,ntest,nx,ntest,.001/2)
    result=dict(mode='DEMO_ONLY',production_ready=False,qx=qx,qz=qz,**ev,accepted=False)
    if not ev['passed']: return result,None
    n=28000; a=rng.integers(0,2,n,dtype=np.uint8)
    b=a^(rng.random(n)<qz).astype(np.uint8)
    bc,leak,history,ok=reconcile(a,b,rng)
    budget=int(n*(1-h(min(ev['upper_x'],.5)))-leak-128)
    result.update(raw_bits=n,initial_ber=float(np.mean(a!=b)),public_leak_bits=int(leak),history=history,verification=bool(ok),residual_errors=int(np.sum(a!=bc)),asymptotic_budget_bits=budget)
    if not ok or budget<256: return result,None
    seed_pa=rng.integers(0,2,n+255,dtype=np.uint8)
    ka=toeplitz_hash(a,seed_pa,256); kb=toeplitz_hash(bc,seed_pa,256)
    if not np.array_equal(ka,kb): return result,None
    key=np.packbits(ka).tobytes(); result.update(accepted=True,key_bits=256,fingerprint_sha256=hashlib.sha256(key).hexdigest())
    return result,key

def start_kme(key, port=0):
    if key is None: raise ValueError('No accepted demo key')
    token_a,token_b=secrets.token_urlsafe(24),secrets.token_urlsafe(24); kid=secrets.token_hex(16); state={'a':False,'b':False}
    lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_GET(self):
            auth=self.headers.get('Authorization',''); status=403; data={'error':'denied'}
            with lock:
                if self.path=='/api/v1/keys/bob/enc_keys' and auth=='Bearer '+token_a and not state['a']:
                    state['a']=True; status=200; data={'keys':[{'key_ID':kid,'key':base64.b64encode(key).decode()}]}
                elif self.path=='/api/v1/keys/alice/dec_keys?key_ID='+kid and auth=='Bearer '+token_b and state['a'] and not state['b']:
                    state['b']=True; status=200; data={'keys':[{'key_ID':kid,'key':base64.b64encode(key).decode()}]}
            payload=json.dumps(data).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(payload))); self.end_headers(); self.wfile.write(payload)
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler); th=threading.Thread(target=server.serve_forever,daemon=True); th.start(); base=f'http://127.0.0.1:{server.server_port}'
    return server,th,base,token_a,token_b

def kme_test(key):
    if key is None: return {'status':'no_key','production_ready':False}
    server,th,base,token_a,token_b=start_kme(key)
    def get(path,token):
        with urlopen(Request(base+path,headers={'Authorization':'Bearer '+token}),timeout=5) as r:return json.load(r)
    try:
        try: get('/api/v1/keys/bob/enc_keys','invalid-token'); invalid_denied=False
        except HTTPError as e: invalid_denied=e.code==403
        aa=get('/api/v1/keys/bob/enc_keys',token_a)['keys'][0]
        path='/api/v1/keys/alice/dec_keys?key_ID='+aa['key_ID']; bb=get(path,token_b)['keys'][0]
        try: get(path,token_b); replay=False
        except HTTPError as e: replay=e.code==403
        return dict(status='passed',matching_keys=aa==bb,second_retrieval_denied=replay,invalid_token_denied=invalid_denied,production_ready=False,transport='loopback HTTP demo')
    finally: server.shutdown(); server.server_close(); th.join()

def write_csv(path,rows):
    keys=list(dict.fromkeys(k for r in rows for k in r));
    with open(path,'w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def save_json(path,obj): Path(path).write_text(json.dumps(obj,indent=2,default=lambda x:x.item()),encoding='utf-8')

# Quantum circuit: extend the physical 8x2 isometry to an 8x8 unitary.
# Input ancillas |00>; Bob q0, Eve q1/q2; no measurement of Eve before trace.
def qiskit_circuit(p,bit,basis,measure=False):
    from qiskit import QuantumCircuit
    V=isometry(p); U=np.column_stack([V,null_space(V.conj().T)])
    assert np.allclose(U.conj().T@U,np.eye(8))
    qc=QuantumCircuit(3,1) if measure else QuantumCircuit(3)
    if bit: qc.x(0)
    if basis=='X': qc.h(0)
    qc.unitary(U,[0,1,2],label='Eve Pauli isometry')
    if measure:
        if basis=='X': qc.h(0)
        qc.measure(0,0)
    return qc

def qiskit_benchmark(p):
    from qiskit import transpile
    from qiskit.quantum_info import Statevector
    states=[]; rows=[]
    for basis in ('Z','X'):
        for bit in (0,1):
            qc=qiskit_circuit(p,bit,basis)
            v=Statevector.from_instruction(qc).data; ref=joint(p,bit,basis)
            fid=float(abs(np.vdot(ref,v))**2)
            assert fid>1-1e-9
            if basis=='Z': states.append(reduced_eve(v))
            mat=v.reshape(4,2); p_error=float(np.sum(abs(mat@BASE[basis][:,1-bit].conj())**2))
            tq=transpile(qc,basis_gates=['u','cx'],optimization_level=1)
            rows.append(dict(basis=basis,bit=bit,fidelity=fid,qber=p_error,depth=tq.depth(),cx=tq.count_ops().get('cx',0),status='ok'))
    value=holevo(states); assert np.isclose(value,chi_ref(p),atol=1e-9)
    return dict(backend='Qiskit Statevector',holevo=float(value),reference=chi_ref(p)),rows

def ibm_hardware(p,shots,backend_name=None):
    from qiskit_ibm_runtime import QiskitRuntimeService
    try: from qiskit_ibm_runtime.executor_sampler import Sampler
    except ImportError: from qiskit_ibm_runtime import SamplerV2 as Sampler
    from qiskit.transpiler import generate_preset_pass_manager
    service=QiskitRuntimeService()
    backend=service.backend(backend_name) if backend_name else service.least_busy(operational=True,simulator=False,min_num_qubits=3)
    labels=[(b,k) for b in ('Z','X') for k in (0,1)]
    circuits=[qiskit_circuit(p,k,b,True) for b,k in labels]
    pm=generate_preset_pass_manager(backend=backend,optimization_level=1)
    isa=pm.run(circuits)
    job=Sampler(mode=backend).run(isa,shots=shots)
    print('IBM job ID:',job.job_id(),flush=True)
    rows=[]
    for (b,k),pub,qc in zip(labels,job.result(),isa):
        counts=pub.data.c.get_counts(); total=sum(counts.values()); err=counts.get(str(1-k),0)/total
        rows.append(dict(backend=backend.name,job_id=job.job_id(),basis=b,bit=k,shots=total,qber=err,qber_ideal=float(p[2]+(p[1] if b=='Z' else p[3])),depth=qc.depth(),counts=json.dumps(counts)))
    return rows

def run(out,qiskit=False,hardware=False,shots=2048,backend_name=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    opt=optimize_eve(.08,.08); p=np.array(opt['probabilities'])
    for qx,qz in [(0,0),(.02,.03),(.08,.08),(.15,.10)]: optimize_eve(qx,qz)
    save_json(out/'eve_optimum.json',opt)
    sweep=[]
    for t in np.linspace(0,.08,161):
        pp=probabilities(.08,.08,t); sweep.append(dict(t=t,holevo=chi_matrix(pp),reference=chi_ref(pp)))
    write_csv(out/'eve_sweep.csv',sweep)
    rr=controller(); write_csv(out/'controller.csv',rr)
    validation=[]
    for seed in range(42,47):
        rows=rr if seed==42 else controller(seed)
        validation.append(dict(seed=seed,blocks=len(rows),unsafe_accepts=sum(r['unsafe_accept'] for r in rows),coverage_failures=sum(not r['coverage'] for r in rows),pilot_savings=1-sum(r['pilots'] for r in rows)/(len(rows)*150000),adaptive_budget=sum(r['adaptive_budget'] for r in rows),fixed_budget=sum(r['fixed_budget'] for r in rows)))
    write_csv(out/'validation.csv',validation)
    demo,key=key_demo(); bad,_=key_demo(stress=True); assert demo['accepted'] and not bad['accepted']
    kme=kme_test(key); assert kme['matching_keys'] and kme['second_retrieval_denied'] and kme['invalid_token_denied']
    save_json(out/'key_demo.json',demo); save_json(out/'key_abort.json',bad); save_json(out/'kme.json',kme)
    external={'qiskit':'not requested','hardware':'not requested'}
    if qiskit or hardware:
        try:
            bench,rows=qiskit_benchmark(p); write_csv(out/'qiskit.csv',rows); external['qiskit']=bench
        except Exception as e: external['qiskit']={'status':'error','message':str(e)}
    if hardware:
        try:
            rows=ibm_hardware(p,shots,backend_name); write_csv(out/'ibm_hardware.csv',rows); external['hardware']='executed; Bob QBER only'
        except Exception as e: external['hardware']={'status':'error','message':str(e)}
    save_json(out/'external.json',external)
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(7,4)); ax.plot([r['t'] for r in sweep],[r['holevo'] for r in sweep]);ax.axvline(opt['t_exact'],ls='--',label='Analytic maximum');ax.set(xlabel='Pauli Y probability',ylabel='Holevo (bits)',title='BB84 worst compatible Pauli attack');ax.legend();fig.tight_layout();fig.savefig(out/'eve.png',dpi=160);plt.close(fig)
    fig,ax=plt.subplots(2,1,sharex=True,figsize=(9,6));ax[0].plot([r['T'] for r in rr],label='Transmittance');ax[0].plot([r['qx_true'] for r in rr],label='True Qx (evaluation only)');ax[0].legend();ax[1].plot([r['adaptive_rate'] for r in rr],label='Adaptive');ax[1].plot([r['fixed_rate'] for r in rr],label='Fixed');ax[1].legend();ax[1].set(xlabel='Block',ylabel='Model secret fraction');fig.tight_layout();fig.savefig(out/'controller.png',dpi=160);plt.close(fig)
    summary=dict(protocol='BB84, ideal single-photon, Pauli collective attack',eve=opt,validation=validation,key=demo,kme=kme,external=external,production_ready=False)
    save_json(out/'summary.json',summary);print(json.dumps(summary,indent=2,default=lambda x:x.item()));return summary

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',default='results_bb84');ap.add_argument('--qiskit',action='store_true');ap.add_argument('--hardware',action='store_true',help='Submit real QPU job using saved IBM credentials');ap.add_argument('--shots',type=int,default=2048);ap.add_argument('--backend');ap.add_argument('--serve-demo',action='store_true');args=ap.parse_args()
    if args.serve_demo:
        result,key=key_demo(); server,th,base,ta,tb=start_kme(key,port=8765);print(json.dumps(dict(url=base,alice_token=ta,bob_token=tb,mode='DEMO_ONLY'),indent=2),flush=True)
        try: th.join()
        except KeyboardInterrupt: server.shutdown();server.server_close()
    else: run(args.out,args.qiskit,args.hardware,args.shots,args.backend)

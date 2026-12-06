import numpy as np, scipy.io.wavfile as W, scipy.signal as S, json
from PIL import Image
res={}
for n in ['r1','r2']:
    sr,x=W.read(n+'_st.wav'); x=x.astype(float)/32768; L,R=x[:,0],x[:,1]
    mid=(L+R)/2; side=(L-R)/2
    hop=int(sr*0.01); win=int(sr*0.03)
    def rms(s): 
        f=np.lib.stride_tricks.sliding_window_view(s,win)[::hop]; return np.sqrt((f**2).mean(1)+1e-12)
    em,es=20*np.log10(rms(mid)),20*np.log10(rms(side))
    # speech activity: mid energy above side by >6 dB and above -40
    act=(em>-38)&(em-es>6)
    # pauses
    runs=[];cur=act[0];l=0
    for a in act:
        if a==cur: l+=1
        else: runs.append((cur,l)); cur=a;l=1
    runs.append((cur,l))
    pausen=[l/100 for a,l in runs if not a and l>=8]
    # F0 on mid, voiced frames with autocorrelation (16k)
    sr2,y=W.read(n+'.wav'); y=y.astype(float)/32768
    f0=[]; fl=int(sr2*0.04); hp=int(sr2*0.01)
    b,a=S.butter(4,[70,900],btype='band',fs=sr2); yf=S.filtfilt(b,a,y)
    for i in range(0,len(yf)-fl,hp):
        s=yf[i:i+fl]
        if np.sqrt((s**2).mean())<0.02: continue
        c=np.correlate(s,s,'full')[fl-1:]; c/=c[0]+1e-9
        lo,hi=int(sr2/450),int(sr2/70); k=lo+np.argmax(c[lo:hi])
        if c[k]>0.55: f0.append(sr2/k)
    f0=np.array(f0)
    # side onset tempo
    env=np.maximum(0,np.diff(rms(side)));ac=np.correlate(env-env.mean(),env-env.mean(),'full')[len(env)-1:]
    lags=np.arange(len(ac))/100; m=(lags>0.3)&(lags<1.5); bpm=60/lags[m][np.argmax(ac[m])]
    res[n]=dict(sprechanteil=round(float(act.mean()),3),pausen_anzahl=len(pausen),pause_median_s=round(float(np.median(pausen)),2) if pausen else None,
      pause_max_s=round(max(pausen),2) if pausen else None,
      f0_median=round(float(np.median(f0)),1),f0_p10=round(float(np.percentile(f0,10)),1),f0_p90=round(float(np.percentile(f0,90)),1),
      f0_halbtoene_spanne=round(float(12*np.log2(np.percentile(f0,90)/np.percentile(f0,10))),1),
      side_pegel_db=round(float(np.median(es)),1),mid_pegel_db=round(float(np.median(em)),1),side_tempo_bpm=round(float(bpm),1))
    # spectrograms 0-30s
    for nm,s in [('mid',mid),('side',side)]:
        f,t,Z=S.spectrogram(s[:sr*30],sr,nperseg=2048,noverlap=1536)
        Z=10*np.log10(Z[:400]+1e-12); Z=np.clip((Z+110)/80,0,1)
        im=Image.fromarray((255*Z[::-1]).astype(np.uint8)).resize((1500,400)); im.save(f'spek_{n}_{nm}.png')
    print(n,res[n])
json.dump(res,open('ton.json','w'),indent=1)

import cv2, numpy as np, json, sys
def analyse(p):
    cap=cv2.VideoCapture(p); fps=cap.get(5); prev=None; prevh=None; d=[]; flows=[]; i=0
    while True:
        ok,f=cap.read()
        if not ok: break
        s=cv2.resize(f,(144,256)); g=cv2.cvtColor(s,cv2.COLOR_BGR2GRAY)
        h=cv2.calcHist([cv2.cvtColor(s,cv2.COLOR_BGR2HSV)],[0,1],None,[16,16],[0,180,0,256]); cv2.normalize(h,h)
        if prev is not None:
            hd=cv2.compareHist(prevh,h,cv2.HISTCMP_BHATTACHARYYA)
            px=float(np.mean(np.abs(g.astype(int)-prev.astype(int))))
            fl=cv2.calcOpticalFlowFarneback(prev,g,None,0.5,3,15,3,5,1.2,0)
            fx,fy=fl[...,0],fl[...,1]
            yy,xx=np.mgrid[0:256,0:144]; rx=xx-72; ry=yy-128
            div=float(np.mean(fx*rx+fy*ry)/np.mean(rx*rx+ry*ry))  # zoom
            d.append((i,hd,px)); flows.append((float(np.median(fx)),float(np.median(fy)),div,float(np.mean(np.hypot(fx,fy)))))
        else:
            d.append((i,0,0)); flows.append((0,0,0,0))
        prev,prevh=g,h; i+=1
    return fps,d,flows
out={}
for n in ['r1','r2']:
    fps,d,fl=analyse(n+'.mp4')
    hd=np.array([x[1] for x in d]); px=np.array([x[2] for x in d])
    cuts=[0]
    for i in range(1,len(hd)):
        if (hd[i]>0.35 or (px[i]>28 and hd[i]>0.2)) and i-cuts[-1]>=4: cuts.append(i)
    shots=[]
    b=cuts+[len(hd)]
    for a,e in zip(b[:-1],b[1:]):
        f=np.array(fl[a+1:e]) if e-a>2 else np.zeros((1,4))
        shots.append(dict(start=a,ende=e,dauer=round((e-a)/fps,2),pan_x=round(float(f[:,0].sum())/144,3),pan_y=round(float(f[:,1].sum())/256,3),zoom=round(float(f[:,2].sum()),3),bewegung=round(float(f[:,3].mean()),3)))
    out[n]=dict(fps=fps,frames=len(hd),schnitte=len(cuts)-1,shots=shots)
    dur=[s['dauer'] for s in shots]
    print(n,len(hd)/fps,'s shots',len(shots),'mean',round(np.mean(dur),2),'median',np.median(dur),'min',min(dur),'max',max(dur))
json.dump(out,open('schnitte.json','w'),indent=1)

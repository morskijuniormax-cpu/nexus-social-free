import cv2, numpy as np, subprocess, json, sys, os, tempfile
from concurrent.futures import ThreadPoolExecutor
def maske(f,n):
    b,g,r=[f[...,i].astype(int) for i in range(3)]
    if n=='r1': m=(r>225)&(g>225)&(b>225)
    else: m=(r>200)&(g>200)&(b<110)
    return m.astype(np.uint8)
def lese(args):
    n,i,f=args
    m=maske(f,n); H=m.shape[0]
    rows=m[int(H*.3):int(H*.88)].sum(1); 
    if rows.max()<15: return (i,'',None)
    c=int(np.argmax(np.convolve(rows,np.ones(30),'same')))+int(H*.3)
    y0,y1=max(0,c-30),min(H,c+30)
    crop=255-cv2.dilate(m[y0:y1],np.ones((2,2)))*255
    crop=cv2.resize(crop,None,fx=2,fy=2,interpolation=cv2.INTER_NEAREST)
    p=f'/tmp/o_{n}_{i}.png'; cv2.imwrite(p,crop)
    t=subprocess.run(['tesseract',p,'-','--psm','7','-l','deu+eng' if n=='r2' else 'deu'],capture_output=True,text=True).stdout.strip()
    os.remove(p); return (i,t,round(c/H,3))
langs=subprocess.run(['tesseract','--list-langs'],capture_output=True,text=True).stdout
print(langs)
out={}
for n in ['r1','r2']:
    cap=cv2.VideoCapture(n+'.mp4'); fr=[];i=0
    while True:
        ok,f=cap.read()
        if not ok: break
        if i%3==0: fr.append((n,i,f))
        i+=1
    with ThreadPoolExecutor(8) as ex: r=list(ex.map(lese,fr))
    out[n]=r; print(n,len(r))
json.dump(out,open('ocr.json','w'))

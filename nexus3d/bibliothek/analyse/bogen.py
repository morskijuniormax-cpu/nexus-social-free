import cv2, json, numpy as np
from PIL import Image, ImageDraw
S=json.load(open('schnitte.json'))
for n in ['r1','r2']:
    cap=cv2.VideoCapture(n+'.mp4'); shots=S[n]['shots']; fps=S[n]['fps']
    tiles=[]
    for k,s in enumerate(shots):
        row=[]
        for fr in [s['start']+1, (s['start']+s['ende'])//2, max(s['start']+1,s['ende']-2)]:
            cap.set(1,fr); ok,f=cap.read()
            im=Image.fromarray(cv2.cvtColor(f,cv2.COLOR_BGR2RGB)).resize((216,384)); row.append(im)
        t=Image.new('RGB',(216*3+4,384+22),'white'); [t.paste(r,(i*218,22)) for i,r in enumerate(row)]
        ImageDraw.Draw(t).text((4,4),f"{n} #{k} t={s['start']/fps:.1f}s d={s['dauer']}s pan={s['pan_x']},{s['pan_y']} zoom={s['zoom']}",fill='black')
        tiles.append(t)
    for b in range(0,len(tiles),8):
        g=tiles[b:b+8]; W=Image.new('RGB',(2*(652+6),4*(406+6)),'gray')
        for i,t in enumerate(g): W.paste(t,((i%2)*(658),(i//2)*412))
        W.save(f'bogen_{n}_{b//8:02d}.jpg',quality=80)

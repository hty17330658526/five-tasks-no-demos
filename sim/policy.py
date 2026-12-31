from cmath import phase,rect
from math import atan2,cos,sin,sqrt,pi
import numpy as n

# XY uses complex coordinates. L is the axial reach for a side grasp.
def arm(B,c,z,a=0,L=0):
 x,y,h,u=B
 v=c-complex(x,y)
 r=sqrt(abs(v)**2-.0014165**2)
 f=phase(v/(r+.0014165j))
 w=r+(z-h-.123)*1j+(0 if L else .22603j)-L
 d=abs(w)
 # Project forearm on the shoulder-wrist line, choose the high elbow.
 t=(d*d+.251714**2-.285031**2)/(2*d)
 b=complex(t,-sqrt(max(0,.251714**2-t*t)))
 i=3.04064-phase((d-b)*w)
 k=.174718-phase(b*w)
 return phase(rect(1,f-u)),i,k-i,0,.087246+(0 if L else pi/2)-k,a if L else phase(rect(1,f-a))

class Policy:
 def __init__(s,task,B,g):
  s.B,s.g,s.t=B,g,task[0]
  s.home=n.tile([0,1.28,-1.32,0,.78,0],(2,1))
  s.Y=s.home.copy()
  s.V=s.Y*0
  s.out=n.full((2,7),.035)
  s.kp=n.array([13,12,11,10,24,30])
  s.kd=n.array([.29,.365,.19,.028,.12,.04])
  s.ff=n.array([.0625,.0625,.0625,.125,.15,.15])
  s.i=0
  s.phase='ready'
  s.path=s.script()

 def step(s,q,v,p,M):
  s.p,s.R=p,M
  next(s.path,None)
  e=s.Y-q[:16].reshape(2,8)[:,:6]
  h=s.V-v[:16].reshape(2,8)[:,:6]
  s.out[:,:6]=s.Y+e*s.kp+h*s.kd+s.V*s.ff
  return s.out.ravel()

 def glide(s,j,y,N,f=.035,tag='move'):
  s.phase=tag
  s.out[j,6]=f
  a=s.Y[j].copy()
  d=y-a
  # Half-cosine with analytic velocity at 500 Hz.
  for t in range(1,N+1):
   w=pi*t/N
   s.Y[j]=a+d*(.5-.5*cos(w))
   s.V[j]=d*(250*pi/N*sin(w))
   yield

 def script(s):
  if s.t=='r':
   X,Y,Z=s.g[0]
   center=complex(X,Y)
   def pair(r,h=0):
    return [arm(m,c+(.004 if j==0 else .014)+(2*j-1)*h,Z,-r*j,.22603) for j,m in enumerate(s.B)]
   J=slice(None)
   c=complex(*s.p[0,:2])
   steps=[(420,.075,0,.035,'align'),(245,0,0,.035,'approach'),
          (175,0,0,0,'hold'),(230,0,0,0,'shift'),
          (720,0,1.612,0,'turn'),(220,0,1.612,0,'seat'),
          (200,0,1.612,.035,'open'),(260,.09,1.612,.035,'back')]
   for N,h,r,f,tag in steps:
    # Clear the stand before turning, finish centering afterwards.
    if tag=='shift':
     e=center-c
     c+=e*min(.6,.0033/max(1e-7,abs(e)))
    if tag=='seat':c=center
    yield from s.glide(J,pair(r,h),N,f,tag)
   yield from s.glide(J,s.home,400)
  else:
   letters=s.t=='j'
   pen=s.t=='m'
   while s.i<len(s.g):
    i=s.i
    a=atan2(s.R[i,3],s.R[i,0])
    p=s.p[i].copy()
    c=complex(*p[:2])
    j=int(c.real>0)
    B=s.B[j]
    X,Y,Z,*v=s.g[i]
    C=complex(X,Y)
    if letters:
     x,y,t=v
     b=complex(x,y)
     o=complex(*B[:2])
     # Choose one of the two symmetric pinch angles for both ends.
     t+=pi*round((phase(c-o)+phase(C-o)-a-2*t)/(2*pi))
     C+=b
     c+=b*rect(1,a)
     a+=t
     L,r=0,t
    else:
     c+=rect(.025*pen,a)
     Z+=.025*pen
     L,r=(.2186 if pen else .2195),0
    width=.010 if letters else .016 if pen else .011
    def pick(z):return arm(B,c,z,a)
    def put(z):return arm(B,C,Z+z,r,L) if L else arm(B,C,z,r)
    def go(*args):return s.glide(j,*args)
    yield from go(pick(.105),460,width,'approach')
    if letters and n.linalg.norm(s.p[i]-p)>.003:
     yield from go(s.home[j],400,.035,'recover')
     continue
    yield from go(pick(.0016),240,width)
    yield from go(pick(.0016),250,0,'pinch')
    yield from go(pick(.136),300,0,'up')
    yield from go(put(.099 if letters else .128),535,0,'carry')
    if not pen and not letters:
     yield from go(put(.032),300,0,'guide')
     yield from go(put(.032),70,0,'level')
     # Reobserve the held earbud and cancel lateral drift.
     C+=C-complex(*s.p[i,:2])
     yield from go(put(.017),135,0,'insert')
    yield from go(put(.003),245,0,'down')
    yield from go(put(.003),220,width,'open')
    yield from go(put(.114),240,width)
    yield from go(s.home[j],400)
    s.i+=1
    if letters:
     # Include previously placed letters in the recovery check.
     s.i=next((k for k,g in enumerate(s.g)
       if n.linalg.norm(s.p[k]-g[:3])>.005 or s.R[k,0]<.998),len(s.g))
  s.phase='done'

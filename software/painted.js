// Kosika Software, the painted look: semi-realistic bodies with real
// proportions, lit like a film still (a hard rim from the sun or the moon,
// cool shadows, warm or cold glows as key lights), then painted over with
// brush strokes, haze, light rays and bloom.
//
// The body is drawn from smooth shapes (round cones blended into each other)
// on the same 13-part skeleton the shot animates, by ray marching on the GPU.
// The world comes from the shot's props: a floor becomes a stone roof or
// rampart, a skyline becomes far fort walls in haze, stars make it night,
// a lantern, spark or orb becomes a glowing light.
//
//   const painter = KosikaPainted(gl)
//   painter.draw({P, cam, t, W, H, props, face, costume, rings})
//
// P is the pose: part name -> {r: 3x3 rotation (row major), t: position}.
// Used by software/player.html (look "painted") and software/look_epic.html.
(function(){
const D=Math.PI/180;
const V={add:(a,b)=>[a[0]+b[0],a[1]+b[1],a[2]+b[2]],sub:(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]],mul:(a,s)=>[a[0]*s,a[1]*s,a[2]*s],dot:(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],cross:(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],norm:a=>{const l=Math.hypot(a[0],a[1],a[2])||1;return [a[0]/l,a[1]/l,a[2]/l]},len:a=>Math.hypot(a[0],a[1],a[2])};
function ap(m,p){return [m.r[0]*p[0]+m.r[1]*p[1]+m.r[2]*p[2]+m.t[0],m.r[3]*p[0]+m.r[4]*p[1]+m.r[5]*p[2]+m.t[1],m.r[6]*p[0]+m.r[7]*p[1]+m.r[8]*p[2]+m.t[2]]}
const N_SH=150, N_HR=24, N_GL=4;
// Materials: 1 skin, 2 red cloth, 3 trousers, 4 gold, 5 hair, 6 jacket,
// 8 shoes, 9 glow (a light you can see), 10 stone.

// [material, a, b, ra, rb, tight]: one round cone of the body.
function shapes(P,t,costume,scarf){
  const S=[],c=(m,a,b,ra,rb,k=0)=>S.push([m,a,b,ra,rb,k]);
  const R=P.root,C=P.chest,war=costume==='warrior',top=war?1:6;
  c(top,ap(C,[0,-0.06,0]),ap(C,[0,0.2,0]),war?0.1:0.108,war?0.118:0.122);
  c(top,ap(C,[-0.085,0.3,0.0]),ap(C,[0.085,0.3,0.0]),war?0.112:0.1,war?0.112:0.1);
  for(const sx of [-1,1]){
    if(war)c(1,ap(C,[0.055*sx,0.29,0.055]),ap(C,[0.085*sx,0.27,0.06]),0.062,0.055);  // chest muscle
    c(top,ap(C,[0.19*sx,0.39,0]),ap(C,[0.205*sx,0.33,0]),war?0.064:0.056,war?0.058:0.052);       // shoulder
    c(top,ap(C,[0.09*sx,0.37,-0.02]),ap(C,[0.03*sx,0.46,-0.01]),0.045,0.035);          // the slope to the neck
    c(top,ap(C,[0.1*sx,0.2,-0.04]),ap(C,[0.08*sx,0.05,-0.02]),0.07,0.06);              // the back's wide muscle
  }
  if(war)for(let i=0;i<3;i++)for(const sx of [-1,1])c(1,ap(C,[0.03*sx,0.17-i*0.065,0.088]),ap(C,[0.032*sx,0.15-i*0.065,0.09]),0.03,0.028);
  c(1,ap(C,[0,0.4,-0.005]),ap(C,[0,0.53,0.005]),0.058,0.05);                        // neck
  c(3,ap(R,[-0.08,-0.01,0]),ap(R,[0.08,-0.01,0]),war?0.105:0.09,war?0.105:0.09);    // hips
  if(!war){
    // the jacket: a hem over the hips, a standing collar, a seam down the front
    c(6,ap(R,[0,0.1,0]),ap(R,[0,-0.26,0.01]),0.15,0.18);  // a long coat (kurta)
    for(let i=0;i<10;i++){const a0=(i/10-0.5)*2.5,a1=((i+1)/10-0.5)*2.5;c(6,ap(C,[Math.sin(a0)*0.07,0.46,Math.cos(a0)*0.06-0.01]),ap(C,[Math.sin(a1)*0.07,0.46,Math.cos(a1)*0.06-0.01]),0.018,0.018,1)}
  }
  for(const s of ['l','r']){
    const A=P['arm_'+s],F=P['fore_'+s],T=P['thigh_'+s],N=P['shin_'+s],Ft=P['foot_'+s],side=s==='l'?1:-1;
    if(war){
      c(1,ap(A,[0,-0.02,0]),ap(A,[0,-0.29,0]),0.055,0.042);
      c(1,ap(A,[0,-0.08,0.02]),ap(A,[0,-0.21,0.022]),0.045,0.04);
      c(1,ap(A,[0,-0.07,-0.02]),ap(A,[0,-0.2,-0.02]),0.044,0.036);
      c(1,ap(F,[0,0,0]),ap(F,[0,-0.235,0]),0.046,0.032);
      c(4,ap(A,[0,-0.085,0]),ap(A,[0,-0.105,0]),0.06,0.06,1);
      c(4,ap(F,[0,-0.2,0]),ap(F,[0,-0.225,0]),0.036,0.035,1);
    }else{
      c(6,ap(A,[0,-0.02,0]),ap(A,[0,-0.29,0]),0.06,0.05);                             // sleeve
      c(6,ap(F,[0,0,0]),ap(F,[0,-0.2,0]),0.05,0.042);
      c(6,ap(F,[0,-0.19,0]),ap(F,[0,-0.215,0]),0.046,0.046,1);                         // cuff
      c(1,ap(F,[0,-0.2,0]),ap(F,[0,-0.24,0]),0.03,0.03);                               // wrist
    }
    // the hand: a palm, four fingers and a thumb, loosely curled
    const fist=0.45;
    c(1,ap(F,[0,-0.245,0]),ap(F,[0,-0.3,0.008]),0.029,0.026);
    for(let i=0;i<4;i++){const x=(i-1.5)*0.014*side,len=[0.046,0.052,0.049,0.04][i];
      const k1=ap(F,[x,-0.312,0.01]),k2=ap(F,[x,-0.312-len*(1-0.55*fist),0.01+len*0.75*fist]),k3=ap(F,[x*0.9,-0.312-len*(1-0.9*fist)-0.006,0.01+len*(1.05*fist)+0.004]);
      c(1,k1,k2,0.0085,0.0075,1);c(1,k2,k3,0.0075,0.0062,1)}
    c(1,ap(F,[0.024*side,-0.255,0.014]),ap(F,[0.03*side,-0.292,0.04]),0.0095,0.0075,1);
    // legs: loose trousers gathered at the ankle (warrior), or straight with shoes
    c(3,ap(T,[0,0.01,0]),ap(T,[0,-0.44,0]),war?0.098:0.085,war?0.07:0.062);
    c(3,ap(N,[0,0,0]),ap(N,[0,-0.36,0]),war?0.072:0.06,war?0.06:0.05);
    if(war){
      c(3,ap(N,[0,-0.36,0]),ap(N,[0,-0.42,0]),0.055,0.045);
      c(1,ap(Ft,[0,-0.01,-0.03]),ap(Ft,[0,-0.035,0.13]),0.04,0.033);
      c(4,ap(N,[0,-0.405,0]),ap(N,[0,-0.42,0]),0.05,0.05,1);
    }else{
      c(3,ap(N,[0,-0.34,0]),ap(N,[0,-0.42,0]),0.05,0.047);
      c(8,ap(Ft,[0,-0.0,-0.04]),ap(Ft,[0,-0.03,0.14]),0.052,0.04);
    }
  }
  if(war){
    // a red cloth across the chest from the left shoulder, streaming behind
    const band=[[0.15,0.44,0.03],[0.08,0.34,0.115],[0.0,0.22,0.122],[-0.07,0.1,0.11],[-0.13,0.0,0.085]];
    for(let i=1;i<band.length;i++)c(2,ap(C,band[i-1]),ap(C,band[i]),0.036,0.036,1);
    let prev=ap(C,[0.16,0.44,-0.04]);c(2,ap(C,band[0]),prev,0.036,0.036,1);
    for(let i=1;i<=7;i++){const f=i/7;const q=V.add(ap(C,[0.16,0.44,-0.04]),[0.07*f+Math.sin(t*4-i*0.8)*0.04*f,-0.05*i*0.6+Math.sin(t*3-i*0.7)*0.035*f,-0.11*i]);c(2,prev,q,0.04+0.01*f,0.04+0.01*(i+1)/7,1);prev=q}
    for(let i=0;i<12;i++){const a0=i/12*2*Math.PI,a1=(i+1)/12*2*Math.PI;c(2,ap(R,[Math.sin(a0)*0.115,0.09,Math.cos(a0)*0.095]),ap(R,[Math.sin(a1)*0.115,0.09,Math.cos(a1)*0.095]),0.034,0.034,1)}
    for(let i=0;i<12;i++){const a0=i/12*2*Math.PI,a1=(i+1)/12*2*Math.PI;c(4,ap(R,[Math.sin(a0)*0.12,0.045,Math.cos(a0)*0.1]),ap(R,[Math.sin(a1)*0.12,0.045,Math.cos(a1)*0.1]),0.013,0.013,1)}
    for(let i=0;i<=14;i++){const a=(i/14-0.5)*2.6;const q=ap(C,[Math.sin(a)*0.085,0.43-0.07*Math.cos(a*0.6),Math.cos(a)*0.075+0.02]);c(4,q,q,0.0095,0.0095,1)}
  }
  if(scarf){
    // a scarf: wound round the neck, the ends trailing behind in the wind
    const rot={r:C.r,t:[0,0,0]},base=ap(C,[0,0.47,-0.07]);
    for(let i=0;i<10;i++){const a0=i/10*2*Math.PI,a1=(i+1)/10*2*Math.PI;c(2,ap(C,[Math.sin(a0)*0.075,0.465,Math.cos(a0)*0.07]),ap(C,[Math.sin(a1)*0.075,0.465,Math.cos(a1)*0.07]),0.03,0.03,1)}
    let prev=base;const go=scarf.go,wind=0.35+0.65*go;
    for(let i=1;i<=9;i++){const f=i/9;
      const back=[Math.sin(t*5.2-i*0.9)*0.06*f*wind+0.04*f,-(0.42-0.26*go)*f+Math.sin(t*3.1-i*0.7)*0.025*f*wind,-(0.1+0.36*go)*f];
      const q=V.add(base,ap(rot,back));q[1]=Math.max(q[1],0.03);c(2,prev,q,0.03,0.028,1);prev=q}
  }
  return S;
}
// hair in the head's frame: long and swept back (warrior), short and tousled
function hair(costume){const S=[],add=(a,b,r1,r2)=>S.push([a,b,r1,r2]);
  if(costume==='warrior'){
    for(const [x,y,z,ex,ey,ez,r] of [[0,.24,-.02,0,.2,-.19,.05],[.05,.22,-.04,.09,.12,-.2,.045],[-.05,.22,-.04,-.09,.12,-.2,.045],[0,.17,-.09,.02,-.02,-.2,.05],[.06,.15,-.08,.11,-.04,-.17,.042],[-.06,.15,-.08,-.11,-.04,-.17,.042],[0,.1,-.1,-.03,-.1,-.24,.04],[.04,.08,-.1,.07,-.12,-.2,.036],[-.04,.08,-.1,-.07,-.12,-.2,.036],[.08,.17,0,.12,.06,-.08,.035],[-.08,.17,0,-.12,.06,-.08,.035],[.03,.25,.05,.07,.2,-.04,.035],[-.03,.25,.05,-.07,.2,-.04,.035]]) add([x,y,z],[ex,ey,ez],r,.006);
    add([.07,.2,.06],[.095,.1,.07],.016,.003);add([-.065,.21,.065],[-.09,.12,.08],.014,.003);
  }else{
    // short hair: locks fall forward over the brow and stick out a little at the back
    for(const [x,y,z,ex,ey,ez,r] of [[0,.25,.02,.02,.21,.11,.04],[.05,.24,.03,.07,.19,.1,.032],[-.05,.24,.03,-.06,.2,.1,.032],[.02,.26,-.03,.03,.25,-.12,.04],[-.06,.22,-.05,-.1,.17,-.1,.03],[.06,.22,-.05,.1,.16,-.1,.03],[0,.19,-.1,.01,.1,-.13,.035],[.08,.2,.02,.1,.13,.02,.025],[-.08,.2,.02,-.1,.13,.02,.025]]) add([x,y,z],[ex,ey,ez],r,.008);
  }
  return S}

const VS=`#version 300 es
in vec2 p; out vec2 uv; void main(){uv=p*.5+.5;gl_Position=vec4(p,0,1);}`;
const FS1=`#version 300 es
precision highp float;
in vec2 uv;
layout(location=0) out vec4 col;
layout(location=1) out vec4 info;
uniform vec2 res; uniform vec3 eye; uniform mat3 cam; uniform float fov; uniform float time;
uniform vec3 sa[${N_SH}]; uniform vec3 sb[${N_SH}]; uniform vec4 sr[${N_SH}]; uniform int ns;
uniform mat3 hR; uniform vec3 hC; uniform vec4 faceU; uniform float war;
uniform vec3 ha[${N_HR}]; uniform vec3 hb[${N_HR}]; uniform vec2 hr[${N_HR}]; uniform int nh;
uniform vec4 glowP[${N_GL}]; uniform vec3 glowC[${N_GL}]; uniform int ng;
uniform vec3 bodyC; uniform float bodyR; uniform float hasBody;
uniform float epic; uniform float zn; uniform float zf; uniform sampler2D smT; uniform mat4 lightVP; uniform float useSM;
uniform vec3 sunDir; uniform float night; uniform vec4 ground; uniform float rings; uniform float skyline; uniform float rocks; uniform vec4 moon;
float h1(float n){return fract(sin(n*127.1+311.7)*43758.5453);}
float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<6;i++){s+=a*noise(p);p=p*2.03+vec2(1.7,9.2);a*=.5;}return s;}
float n3(vec3 p){return noise(p.xy+p.z*vec2(37.1,17.3));}
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
float rcone(vec3 p,vec3 a,vec3 b,float r1,float r2){
  vec3 ba=b-a;float l2=dot(ba,ba);if(l2<1e-8)return length(p-a)-r1;float rr=r1-r2,a2=l2-rr*rr,il2=1./l2;vec3 pa=p-a;float y=dot(pa,ba),z=y-l2;vec3 xv=pa*l2-ba*y;float x2=dot(xv,xv),y2=y*y*l2,z2=z*z*l2;float k=sign(rr)*rr*rr*x2;
  if(sign(z)*a2*z2>k)return sqrt(x2+z2)*il2-r2; if(sign(y)*a2*y2<k)return sqrt(x2+y2)*il2-r1; return (sqrt(x2*a2*il2)+y*rr)*il2-r1;}
float sdBox(vec3 p,vec3 b){vec3 q=abs(p)-b;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.);}
float ell(vec3 p,vec3 r){float k0=length(p/r),k1=length(p/(r*r));return k0*(k0-1.)/k1;}
// a real head: skull, brow, cheekbones, jaw and chin, nose, ears, lips
vec2 head(vec3 q){
  float skull=ell(q-vec3(0,.15,-.012),vec3(.086,.103,.1));
  float jaw=rcone(q,vec3(0,.11,0.),vec3(0,.025,.06),.078,mix(.026,.03,war));
  float d=smin(skull,jaw,.045);
  vec3 e=vec3(abs(q.x),q.y,q.z);
  d=smin(d,rcone(e,vec3(.0,.152,.083),vec3(.045,.152,.078),.014,.011),.02);
  d=smin(d,ell(e-vec3(.048,.1,.06),vec3(.028,.02,.024)),.025);
  d=smin(d,rcone(q,vec3(0,.142,.092),vec3(0,.093,.112),.008,.013),.012);
  d=smin(d,ell(e-vec3(.009,.091,.103),vec3(.009,.007,.008)),.008);
  d=smin(d,ell(q-vec3(0,.058+.004*faceU.x,.093),vec3(.021,.008,.01)),.01);
  d=smin(d,ell(e-vec3(.085,.12,-.008),vec3(.012,.026,.017)),.008);
  d=max(d,-ell(e-vec3(.036,.127,.098),vec3(.02,.012,.014)));
  // an open mouth is a dark hollow
  // a closed mouth has a fuller lower lip; an open one a dark hollow
  d=smin(d,ell(q-vec3(0,.046,.09),vec3(.017,.007,.009)),.008);
  if(faceU.z>.05)d=max(d,-ell(q-vec3(0,.052,.1),vec3(.016,.012*faceU.z,.02)));
  vec2 m=vec2(d,1.);
  float cap=ell(q-vec3(0,.16,-.02),vec3(.095,.11,.112));
  float cut=min(ell(q-vec3(0,.05,.13),vec3(.105,.135,.11)),sdBox(q-vec3(0,.04,.1),vec3(.12,.06,.1)));
  float hair=max(cap,-cut);
  for(int i=0;i<${N_HR};i++){if(i>=nh)break;hair=smin(hair,rcone(q,ha[i],hb[i],hr[i].x,hr[i].y),.025);}
  if(hair<m.x)m=vec2(hair,5.);
  return m;
}
vec2 figure(vec3 p){
  float best[11];for(int k=0;k<11;k++)best[k]=1e9;
  for(int i=0;i<${N_SH};i++){if(i>=ns)break;int mt=int(sr[i].z);float d=rcone(p,sa[i],sb[i],sr[i].x,sr[i].y);best[mt]=smin(best[mt],d,sr[i].w>.5?.004:.035);}
  vec2 m=vec2(1e9,0);
  for(int k=1;k<11;k++)if(best[k]<m.x)m=vec2(best[k],float(k));
  vec2 hd=head(transpose(hR)*(p-hC));if(hd.x<m.x)m=hd;
  return m;
}
// the floor: stone slabs (a roof or a rampart top) with a low wall round them
float stones(vec3 p){
  if(ground.w<.5)return 1e9;
  vec3 q=p-vec3(ground.x,0.,ground.y);
  float top=sdBox(q-vec3(0,-.25,0),vec3(ground.z,.25,ground.z));
  vec3 a=abs(q);float g=ground.z;
  float rim=min(sdBox(vec3(a.x-(g-.15),q.y-.2,q.z),vec3(.15,.2,g)),sdBox(vec3(q.x,q.y-.2,a.z-(g-.15)),vec3(g,.2,.15)));
  float d=min(top,rim);
  return d+.004*n3(p*14.);
}
vec2 map(vec3 p){
  vec2 m=vec2(1e9,0);
  if(hasBody>.5){float near=length(p-bodyC)-bodyR;m=near<.05?figure(p):vec2(near,0.);}
  for(int i=0;i<${N_GL};i++){if(i>=ng)break;float o=length(p-glowP[i].xyz)-glowP[i].w;if(o<m.x)m=vec2(o,9.+float(i)*.01);}
  float st=stones(p); if(st<m.x)m=vec2(st,10.);
  return m;
}
vec3 nrm(vec3 p){vec2 e=vec2(.0007,0);return normalize(vec3(map(p+e.xyy).x-map(p-e.xyy).x,map(p+e.yxy).x-map(p-e.yxy).x,map(p+e.yyx).x-map(p-e.yyx).x));}
// the sky: dusk (deep blue above, a blazing low sun, dark clouds lit from
// below) or night (indigo, stars, the moon, a glow of the city below)
vec3 sky(vec3 rd){
  float y=rd.y;vec3 c;
  float sd=max(dot(rd,sunDir),0.);
  vec2 cp=rd.xz/(abs(rd.y)+.22)*vec2(.9,1.6);
  float cl=fbm(cp*1.1+vec2(3.,time*.01)),cl2=fbm(cp*2.6+vec2(9.,1.));
  float m=smoothstep(.5,.7,cl*.8+cl2*.3)*smoothstep(-.02,.1,y);
  if(night<.5){
    c=mix(vec3(1.,.62,.26),vec3(.78,.32,.2),smoothstep(-.05,.14,y));
    c=mix(c,vec3(.22,.16,.26),smoothstep(.1,.42,y));
    c=mix(c,vec3(.05,.08,.13),smoothstep(.4,.9,y));
    c+=vec3(1.,.6,.25)*pow(sd,6.)*.7+vec3(1.,.9,.7)*pow(sd,120.)*1.6;
    vec3 cc=mix(vec3(.1,.08,.12),vec3(1.,.55,.28),pow(sd,3.)*.9+.25*smoothstep(.6,.8,cl2)*(1.-smoothstep(.1,.5,y)));
    c=mix(c,cc,m*.9);
  }else{
    c=mix(vec3(.16,.12,.26),vec3(.05,.06,.14),smoothstep(-.05,.3,y));
    c=mix(c,vec3(.015,.02,.05),smoothstep(.3,.9,y));
    c+=vec3(.35,.18,.3)*exp(-max(y,0.)*9.)*.5;                     // the city's glow on the haze
    vec2 sg=floor(vec2(atan(rd.x,-rd.z),asin(clamp(y,-1.,1.)))*260.);
    float st=step(.9975,h2(sg))*smoothstep(.05,.3,y);
    c+=vec3(.9,.92,1.)*st*(.5+.5*sin(time*2.+h2(sg+3.)*30.));
    c=mix(c,mix(vec3(.04,.04,.09),vec3(.3,.32,.45),smoothstep(.55,.8,cl2)*.5),m*.75);
    if(moon.w>0.){float md=acos(clamp(dot(rd,moon.xyz),-1.,1.));
      c=mix(c,vec3(1.,.96,.86)*(.85+.15*fbm(rd.xy*90.)),smoothstep(moon.w,moon.w*.92,md));
      c+=vec3(.5,.55,.7)*exp(-max(md-moon.w,0.)*14.)*.35;}
  }
  return c;
}
// far fort walls and towers in haze, floating rock (dusk, only with o.rocks) or a city of
// lit windows (night)
vec3 farland(vec3 ro,vec3 rd,vec3 c){
  if(skyline<.5)return c;
  for(int k=0;k<3;k++){
    float Dk=k==0?25.:(k==1?60.:140.);
    float hl=length(rd.xz);float s=Dk/max(hl,1e-3);vec3 p=ro+rd*s;
    float x=atan(rd.x,-rd.z)*Dk;p.x=x;
    float hgt=(k==0?2.2:(k==1?6.:12.))*(.5+.5*fbm(vec2(x*.05+float(k)*7.,1.)))-1.5;
    float cren=k<2?step(.5,fract(x*(k==0?1.2:.5)))*(k==0?.35:.8)*step(.25,h1(floor(x*.3)+float(k))):0.;
    float tw=floor(x/(k==0?5.:9.));
    float tower=step(.7,h1(tw+float(k)*5.))*(k==0?2.5:5.)*(.6+.8*h1(tw+3.));
    float top=hgt+cren+tower;
    if(p.y<top&&s>0.){
      float fade=float(k)/2.;
      vec3 rock;
      if(night<.5){rock=mix(vec3(.1,.08,.12),vec3(.45,.28,.25),fade);
        rock+=vec3(.5,.25,.08)*smoothstep(.8,.97,fract(x*.18))*(1.-fade);}
      else{rock=mix(vec3(.03,.03,.07),vec3(.12,.1,.2),fade);
        vec2 w=vec2(x*1.6,p.y*2.2)/(1.+float(k));float lit=step(.82,h2(floor(w)))*step(.3,fract(w.x))*step(.3,fract(w.y));
        rock+=vec3(1.,.72,.38)*lit*(1.-fade*.7);}
      rock*=.85+.25*fbm(p.xy*vec2(.7,1.5));
      return mix(rock,c,.45+fade*.35);
    }
  }
  if(night<.5&&rocks>.5)for(int k=0;k<3;k++){
    vec3 cen=vec3(k==0?-9.:(k==1?7.:-3.),k==0?6.:(k==1?9.:12.),k==0?-30.:(k==1?-45.:-70.));
    float s=(ro.z-cen.z)/max(-rd.z,1e-3);vec3 p=ro+rd*s;
    vec2 d=(p.xy-cen.xy)/vec2(k==0?2.4:(k==1?3.:2.),1.);
    float shape=d.y>0.?length(vec2(d.x,d.y*2.5)):length(vec2(d.x,d.y*.55))+.12*fbm(p.xy*2.);
    if(shape<1.&&s>0.&&rd.z<0.){vec3 rock=mix(vec3(.12,.1,.14),vec3(.9,.5,.25),smoothstep(.2,.5,d.y)*.7);return mix(rock,c,.4);}
  }
  return c;
}
// light from the glows (orb, lantern, spark): strong close up, a painted edge
float skinT=0.;
vec3 glowLight(vec3 p,vec3 n,vec3 base,out float oc){
  vec3 c=vec3(0);oc=0.;
  for(int i=0;i<${N_GL};i++){if(i>=ng)break;vec3 Lo=glowP[i].xyz-p;float d=length(Lo);Lo/=d;
    float k=max(dot(n,Lo),0.)/(1.+d*d*3.);oc=max(oc,k);
    float soft=smoothstep(0.,.45,k)*.75+k*.9;vec3 lc=mix(glowC[i],vec3(dot(glowC[i],vec3(.33))),min(skinT*.22,.6))*(1.-.18*min(skinT,1.));
    c+=base*lc*soft*1.6+lc*.1*smoothstep(.3,.6,k);}
  return c;
}
float aoBake=-1.;vec3 baseOv=vec3(-1);uniform float beardP;
// the sculpted figure's shadow, from the shadow map (1 lit, 0 in shadow)
float smShadow(vec3 p){vec4 q=lightVP*vec4(p,1.);vec3 s=q.xyz/q.w*.5+.5;if(s.x<0.||s.x>1.||s.y<0.||s.y>1.||s.z>1.)return 1.;
  float l=0.;for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){float d=texture(smT,s.xy+vec2(i,j)/1024.).r;l+=s.z-.002>d?0.:1.;}return l/9.;}
vec3 shade(vec3 p,vec3 n,vec3 rd,float mat){
  vec3 base;vec3 hq=transpose(hR)*(p-hC);
  if(mat<1.5)base=war>.5?vec3(.62,.38,.26):vec3(.7,.46,.34);
  else if(mat<2.5)base=war>.5?vec3(.55,.08,.12):vec3(.72,.12,.16);
  else if(mat<3.5){base=war>.5?vec3(.16,.14,.2):vec3(.12,.13,.2);float fold=noise(vec2(atan(p.x-bodyC.x,p.z-bodyC.z)*7.,p.y*3.));base*=.7+.6*fold;}
  else if(mat<4.5)base=vec3(.95,.7,.25);
  else if(mat<5.5)base=vec3(.08,.05,.06);
  else if(mat<6.5){base=vec3(.07,.22,.27);float fold=noise(vec2(atan(p.x-bodyC.x,p.z-bodyC.z)*5.,p.y*4.));base*=.8+.4*fold;}
  else base=vec3(.1,.08,.08);
  if(baseOv.x>=0.){float fold=mat>2.5&&mat<3.5?.7+.6*noise(vec2(atan(p.x-bodyC.x,p.z-bodyC.z)*7.,p.y*3.)):1.;base=baseOv*fold;}
  if(mat<1.5&&length(hq)<.2&&war>.5&&beardP>0.){
    float beard=.75*smoothstep(.07,.06,hq.y)*smoothstep(.02,.05,hq.z)*(1.-smoothstep(.07,.098,abs(hq.x))*step(.06,hq.y));
    float strand=noise(vec2(hq.x*400.,hq.y*90.));
    base=mix(base,vec3(.09,.05,.05)*(.8+.4*strand),beard*smoothstep(.1,.4,strand+.3));
    base=mix(base,vec3(.08,.05,.05)*(.8+.4*strand),smoothstep(.006,.002,abs(hq.y-.069+.012*pow(abs(hq.x)/.032,2.)))*smoothstep(.034,.026,abs(hq.x))*step(.06,hq.z)*smoothstep(.1,.5,strand+.25));
  }
  vec3 Lf=normalize(vec3(.4,.35,1.));
  float wrap=max(dot(n,Lf)*.5+.5,0.);
  float ao=aoBake>=0.?aoBake:clamp(.45+map(p+n*.06).x*9.,0.,1.);
  vec3 shadowC=night>.5?vec3(.05,.07,.16):vec3(.07,.1,.16), litC=night>.5?vec3(.2,.24,.4):vec3(.45,.32,.34);
  vec3 c=base*mix(shadowC,litC,smoothstep(.2,1.,wrap))*ao;
  if(epic>.5){
    // the sculpted look: a film key light from the front side with a soft
    // terminator, light bleeding warm under the skin at that edge, a cool
    // bounce from the sky below the chin, and a sheen at grazing angles
    vec3 Lk=normalize(vec3(.55,.5,.75));float kd=dot(n,Lk);
    vec3 keyC=night>.5?vec3(.35,.42,.7):vec3(1.,.66,.42);
    c+=base*keyC*smoothstep(-.05,.45,kd)*(night>.5?.55:.85)*ao;
    if(mat<1.5){c+=base*vec3(.9,.25,.12)*smoothstep(-.25,.05,kd)*smoothstep(.35,.0,kd)*.35*ao;
      c+=vec3(1.,.75,.6)*pow(max(dot(n,normalize(Lk-rd)),0.),40.)*.18*ao;}
    c+=base*(night>.5?vec3(.1,.12,.25):vec3(.12,.12,.2))*max(-n.y,0.)*.6;
  }
  skinT=mat<1.5?(epic>.5?2.2:1.):0.;float oc;c+=glowLight(p,n,base,oc);skinT=0.;
  // the sun or the moon behind: a rim of light round every edge facing it
  float rim=pow(1.-max(dot(n,-rd),0.),2.)*max(dot(n,sunDir)+.35,0.);
  vec3 rimC=night>.5?vec3(.55,.68,1.):vec3(1.,.55,.22);
  c+=rimC*(epic>.5?smoothstep(.04,.6,rim)*.9:smoothstep(.12,.38,rim))*(night>.5?.8:1.5)*(mat>3.5&&mat<4.5?1.4:1.);
  if(mat>3.5&&mat<4.5){vec3 h=normalize(Lf-rd);c+=vec3(1.,.85,.5)*pow(max(dot(n,h),0.),30.)*.8;}
  if(mat<1.5){c+=vec3(.35,.18,.12)*pow(max(dot(n,normalize(Lf-rd)),0.),18.)*.25;}
  if(mat>4.5&&mat<5.5){float an=atan(hq.x,hq.z);float strand=abs(fract(an*26.+hq.y*10.+n3(hq*60.)*1.4)-.5);float clump=n3(hq*18.);c*=.6+.5*smoothstep(.0,.35,strand)*(.6+.6*clump);c+=vec3(.35,.25,.2)*pow(max(dot(n,normalize(normalize(vec3(.4,.35,1.))-rd)),0.),24.)*.25*clump;c=mix(c,c*.45,smoothstep(.0,.3,oc));}
  return c;
}
// the face: eyes with lids that blink and squint, brows that lift, a mouth
// whose corners rise with a smile
vec3 face(vec3 q,vec3 c){
  if(q.z<.04)return c;
  float sm=faceU.x,br=faceU.y,op=faceU.z,bl=faceU.w;
  vec3 e=vec3(abs(q.x),q.y,q.z);
  float openK=(1.-clamp(bl,0.,1.))*(1.+.35*max(br,0.))*(1.-.45*max(sm,0.));
  vec2 ey=vec2(e.x-.036,q.y-.127)/vec2(.0175,.0095*max(openK,.05));
  float lid=ey.y-(.62-.5*ey.x*ey.x);
  float inEye=step(length(ey),1.)*step(lid,0.)*step(-.9,ey.y)*step(.12,openK);
  vec3 eyeC=vec3(.85,.8,.78);
  vec2 ic=ey-vec2(-.15,.0);
  float ir=length(ic/vec2(.52,1.15));eyeC=mix(eyeC,mix(vec3(.22,.1,.05),vec3(.62,.38,.16),smoothstep(.7,-.7,ic.y)),smoothstep(1.,.9,ir));eyeC=mix(eyeC,vec3(.08,.04,.03),smoothstep(.82,1.,ir)*step(ir,1.));
  eyeC=mix(eyeC,vec3(.03,.02,.02),step(length(ic/vec2(.2,.45)),1.));
  eyeC+=vec3(1.,.97,.9)*smoothstep(.16,.1,length((ic-vec2(-.18,.38))*vec2(1.,.8)))*1.1;
  eyeC*=mix(.55,1.,smoothstep(.35,-.3,ey.y));
  c=mix(c,eyeC,inEye);
  // the lid line (a closed eye is just this line, curved down)
  float ly=openK<.12?(q.y-.125+.004*(1.-pow((e.x-.036)/.017,2.))):0.;
  c=mix(c,vec3(.12,.05,.04),openK<.12?step(abs(ly),.0012)*step(abs(e.x-.036),.018):smoothstep(.26,.12,abs(lid))*step(length(ey),1.15)*step(-.2,ey.y));
  // the lower lid: a faint warm line
  c=mix(c,c*vec3(.7,.5,.45),openK<.12?0.:step(abs(length(ey)-1.02),.07)*step(ey.y,-.35));
  // brows: thick and low, lifted by surprise, pulled down by anger
  vec2 b=vec2(e.x-.037,q.y-.147-.006*br-(br<0.?.004*br*(1.-(e.x-.012)/.05):0.));
  float brow=step(abs(b.y-.1*b.x),.0042-.0018*abs(b.x)/.024)*step(abs(b.x),.026);
  c=mix(c,war>.5?vec3(.07,.04,.04):vec3(.1,.06,.05),brow*.95);
  c=mix(c,c*vec3(.62,.48,.55),smoothstep(.028,.012,length(vec2(e.x-.035,(q.y-.13)*1.3)))*.6*(1.-inEye));
  // the mouth line, its corners lifted by a smile
  float my=.058+.001*abs(q.x)/.02+sm*.006*pow(abs(q.x)/.02,2.);
  float mo=clamp(op,0.,1.);
  c=mix(c,vec3(.25,.08,.07),step(abs(q.y-my-.004*mo),.0012+.001*mo)*step(abs(q.x),.019+.004*max(sm,0.))*step(.08,q.z)*(1.-step(.15,mo)));
  c=mix(c,c*vec3(1.05,.72,.68),smoothstep(.007,.0,abs(q.y-.05+.008*mo))*smoothstep(.016,.01,abs(q.x))*step(.08,q.z)*.5);
  return c;
}
void main(){
  vec2 p=(uv*2.-1.)*vec2(res.x/res.y,1.);
  vec3 rd=normalize(cam*vec3(p*tan(fov*.5),-1.));
  vec3 ro=eye;
  float t=.05,mat=0.;vec2 h;
  for(int i=0;i<220;i++){vec3 q=ro+rd*t;h=map(q);if(abs(h.x)<.0003*t){mat=h.y;break;}t+=h.x*.85;if(t>60.){mat=0.;break;}}
  vec3 c;vec3 n=vec3(0);float depth=t;
  if(mat==0.){c=farland(ro,rd,sky(rd));depth=100.;}
  else{
    vec3 q=ro+rd*t;n=nrm(q);
    if(mat<8.5){c=shade(q,n,rd,mat);if(mat<1.5){vec3 hq=transpose(hR)*(q-hC);if(length(hq-vec3(0,.11,0))<.16)c=face(hq,c);}}
    else if(mat<9.5){int gi=int((mat-9.)*100.+.5);vec3 gc=glowC[0];for(int i=0;i<${N_GL};i++)if(i==gi)gc=glowC[i];
      c=mix(gc*1.1+vec3(.12),gc*.7,pow(1.-max(dot(n,-rd),0.),1.2))*1.3;c+=gc*smoothstep(.5,.8,fbm(normalize(q).xy*6.+time))*.3;}
    else{
      vec3 base=vec3(.55,.38,.36)*(.75+.4*fbm(q.xz*3.+q.y*2.));
      vec2 b=q.xz*1.4;
      base*=1.-.35*smoothstep(.05,0.,min(abs(fract(b.x)-.5),abs(fract(b.y+step(.5,fract(b.x*.5))*.5)-.5)));
      float wrap=max(dot(n,normalize(vec3(.4,.6,1.)))*.5+.5,0.);
      c=base*(night>.5?mix(vec3(.03,.04,.09),vec3(.18,.2,.32),wrap*wrap):mix(vec3(.08,.08,.13),vec3(.6,.38,.3),wrap*wrap));
      float oc;c+=glowLight(q,n,base*1.2,oc);
      // the figure's shadow from the sun or the moon
      float sh=1.,s=.03;vec3 sdl=normalize(sunDir+vec3(0,.25,0));if(useSM>.5){sh=smShadow(q);s=9.;}for(int k=0;k<28;k++){if(s>3.)break;{float d=map(q+sdl*s).x;if(d<.002){sh=0.;break;}sh=min(sh,10.*d/s);s+=max(d,.02);if(s>3.)break;}}
      c*=mix(.55,1.,sh);
      c=mix(c,night>.5?vec3(.1,.08,.18):vec3(.8,.42,.25),smoothstep(2.,14.,t)*.6);
    }
  }
  // the energy rings: thin ribbons of cyan fire round the body
  if(rings>.01)for(int k=0;k<3;k++){
    float y0=bodyC.y-.25+float(k)*.26;
    float s=(y0-ro.y)/rd.y;
    if(s>0.&&(mat==0.||s<t)){
      vec3 q=ro+rd*s;vec2 d=q.xz-bodyC.xz;float r=length(d);float an=atan(d.y,d.x);
      float wob=(.3+.45*rings)+.07*sin(an*3.+time*2.+float(k)*2.)+.05*fbm(vec2(an*4.,time+float(k)));
      float dr=abs(r-wob-.04*sin(an*5.+float(k)));
      float core=exp(-dr*dr*9000.),glow=exp(-dr*dr*300.);
      float flick=.35+.65*smoothstep(.25,.6,fbm(vec2(an*5.-time*3.,float(k)*5.)));
      float fade=smoothstep(-3.14,3.14,mod(an+time+float(k)*2.1,6.283)-3.14);
      vec3 ec=mix(vec3(.1,.95,.8),vec3(.35,.75,1.),.5+.5*sin(an*2.));
      c+=(ec*glow*.35+vec3(.85,1.,1.)*core*1.2)*flick*fade*rings;
    }
  }
  col=vec4(c,1.);
  info=vec4(n.xy*.5+.5,depth/100.,mat/16.);
  float zv=mat==0.?zf:max(t*dot(rd,-cam[2]),zn);
  gl_FragDepth=mat==0.?1.:((zf+zn)/(zf-zn)-2.*zf*zn/((zf-zn)*zv))*.5+.5;
}`;
const FS2=`#version 300 es
precision highp float;
in vec2 uv; out vec4 o;
uniform sampler2D colT,infoT; uniform vec2 res; uniform vec3 sunS; uniform float night; uniform float time;
uniform vec2 dof; uniform float embers; uniform float grain; uniform float brush;
uniform vec3 glowS[${N_GL}]; uniform vec3 glowC[${N_GL}]; uniform int ng;
float h2(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h2(i),h2(i+vec2(1,0)),f.x),mix(h2(i+vec2(0,1)),h2(i+vec2(1,1)),f.x),f.y);}
// a painterly filter (Kuwahara): each pixel takes the calmest of four
// neighbourhoods, so flat areas become brush-like patches and edges stay sharp
vec3 paint(vec2 uv,float r){
  vec2 px=1./res;vec3 mean[4];float var[4];
  for(int k=0;k<4;k++){vec3 s=vec3(0),s2=vec3(0);float n=0.;
    vec2 dir=vec2(k==0||k==2?-1.:1.,k<2?-1.:1.);
    for(int i=0;i<=3;i++)for(int j=0;j<=3;j++){vec2 o2=vec2(float(i),float(j))*dir*r/3.;vec3 c=texture(colT,uv+o2*px).rgb;s+=c;s2+=c*c;n+=1.;}
    mean[k]=s/n;vec3 v=s2/n-mean[k]*mean[k];var[k]=v.r+v.g+v.b;}
  vec3 best=mean[0];float bv=var[0];for(int k=1;k<4;k++)if(var[k]<bv){bv=var[k];best=mean[k];}
  return best;
}
void main(){
  vec2 px=1./res;float sc=res.y/720.;
  vec4 i0=texture(infoT,uv);float d0=i0.z*100.;float mt=i0.w*16.;
  // brush size: bigger in the background, smaller on skin (faces, hands)
  float r=(d0>20.?4.5:(mt>.5&&mt<1.5?1.6:2.6))*sc*brush;
  vec3 c=paint(uv+vec2(noise(uv*res*.05/sc)-.5,noise(uv*res*.05/sc+7.)-.5)*px*1.5*sc,r);
  // a soft, broken contour where depth or material changes
  float edge=0.;
  for(int k=0;k<6;k++){float a=float(k)*1.047;vec4 j=texture(infoT,uv+vec2(cos(a),sin(a))*px*1.6*sc);float dj=j.z*100.;
    if(abs(dj-d0)/max(min(dj,d0),.1)>.08&&min(dj,d0)<20.)edge+=1.;if(abs(j.w-i0.w)>.01&&min(dj,d0)<20.)edge+=.5;}
  edge=clamp(edge/3.,0.,1.)*(.55+.45*noise(uv*res*.3/sc));
  c=mix(c,c*(night>.5?vec3(.2,.2,.35):vec3(.35,.2,.3)),edge*.7);
  // depth of field: whatever is far from the focus goes soft, like a long lens
  if(dof.y>0.){float coc=min(dof.y*abs(1.-dof.x/max(d0,.05))/max(dof.x,.3)*40.,9.)*sc;
    if(coc>.8){vec3 bl=vec3(0);float wsum=0.;
      for(int k=0;k<24;k++){float fk=float(k)+.5;float rr=sqrt(fk/24.)*coc;float an=fk*2.39996;
        vec2 o2=uv+vec2(cos(an),sin(an))*rr*px;vec4 jj=texture(infoT,o2);float w=jj.z*100.>dof.x*.7?1.:.15;bl+=texture(colT,o2).rgb*w;wsum+=w;}
      c=mix(c,bl/wsum,smoothstep(.8,3.,coc));}}
  // light rays from the sun (or the moon), through the gaps round the figure
  if(sunS.z>0.){vec2 dv=(sunS.xy-uv)/40.;vec2 sp=uv;float rays=0.;
    for(int k=0;k<40;k++){sp+=dv;float dk=texture(infoT,sp).z;rays+=step(.99,dk)*(1.-float(k)/40.);}
    float near=exp(-length((uv-sunS.xy)*vec2(res.x/res.y,1.))*2.2);
    c+=(night>.5?vec3(.5,.6,.9)*.4:vec3(1.,.62,.3))*rays/40.*.5*near;}
  // every glow blooms, with sparks drifting round it
  for(int i=0;i<${N_GL};i++){if(i>=ng)break;vec2 a=(uv-glowS[i].xy)*vec2(res.x/res.y,1.);float da=length(a),R=glowS[i].z;
    c+=glowC[i]*(.6*exp(-da*da/(R*R*.12))+.25*exp(-da/(R*1.2)));
    for(int k=0;k<14;k++){float fk=float(k)+float(i)*20.;float an=fk*2.4+time*.7,rr=R*(.8+2.2*h2(vec2(fk,3.)));vec2 e=glowS[i].xy+vec2(cos(an),sin(an)*1.6)*rr*vec2(res.y/res.x,1.)+vec2(0.,fract(h2(vec2(fk,5.))+time*.1)*R*1.5);vec2 de=(uv-e)*vec2(res.x/res.y,1.)*res.y;c+=glowC[i]*.8*exp(-dot(de,de)/(2.2*sc*sc));}}
  // dust in the air
  float dust=step(.9985,h2(floor(uv*res/(2.*sc))))*.5;c+=(night>.5?vec3(.6,.7,1.):vec3(1.,.85,.6))*dust*smoothstep(.3,1.,uv.y);
  // embers: hot sparks rising and drifting through the frame, near ones big and soft
  if(embers>0.)for(int k=0;k<3;k++){float fk=float(k);float N=7.+fk*6.;
    vec2 a=uv*vec2(res.x/res.y,1.)*N;a.y-=time*(.35+.25*fk)*N*.12;a.x+=sin(a.y*.4+fk*3.+time*.6)*.6;
    vec2 cell=floor(a),f=fract(a)-.5;float hh=h2(cell+fk*17.);
    if(hh>.82){vec2 e=vec2(h2(cell+3.)-.5,h2(cell+5.)-.5)*.6;vec2 de=(f-e)*vec2(1.,.55);
      float sz=(.05-.012*fk)*(.6+.8*h2(cell+9.));float fl=.55+.45*sin(time*(6.+hh*9.)+hh*40.);
      float g=exp(-dot(de,de)/(sz*sz));c+=mix(vec3(1.,.42,.1),vec3(1.,.8,.45),g)*g*fl*embers*(1.2-.3*fk);}}
  // grade: warm highlights, violet or blue shadows, a touch of film
  float lum=dot(c,vec3(.3,.55,.15));
  c=mix(c,c*(night>.5?vec3(.75,.8,1.1):vec3(.85,.75,1.))+(night>.5?vec3(.0,.01,.04):vec3(.03,.0,.06)),1.-smoothstep(.0,.45,lum));
  c=c/(1.+c*.18);
  vec2 v=uv-.5;c*=1.-dot(v,v)*.7;
  // film grain: clumped, stronger in the shadows
  float gr=h2(floor(uv*res/(1.3*sc))+fract(time*24.)*vec2(37.,91.))+h2(floor(uv*res/(2.6*sc))+fract(time*24.)*vec2(13.,57.));
  c+=(gr-1.)*grain*(.06-.035*clamp(lum,0.,1.));
  o=vec4(c,1.);
}`;

// Sculpted figures (software/sculpt.js) are meshes: skinned on the GPU,
// lit by the very same shade() and face() as the ray-marched body.
const MVS=`#version 300 es
in vec3 aP; in vec3 aN; in float aAO; in float aM; in vec2 aB; in float aW; in vec3 aC;
uniform vec4 bones[48]; uniform mat4 VP;
out vec3 vP; out vec3 vN; out float vAO; out float vMat; out vec2 uv; out vec3 vCol;
vec3 xf(int b,vec3 p,float w){vec4 q=vec4(p,w);return vec3(dot(bones[b*3],q),dot(bones[b*3+1],q),dot(bones[b*3+2],q));}
void main(){int b0=int(aB.x+.5),b1=int(aB.y+.5);
  vP=xf(b0,aP,1.)*aW+xf(b1,aP,1.)*(1.-aW);vN=xf(b0,aN,0.)*aW+xf(b1,aN,0.)*(1.-aW);
  vAO=aAO;vMat=aM;vCol=aC;uv=vec2(0);gl_Position=VP*vec4(vP,1.);}`;
const MFS=FS1.slice(0,FS1.lastIndexOf('void main(){'))+`
in vec3 vP; in vec3 vN; in float vAO; in float vMat; in vec3 vCol;
void main(){
  baseOv=vCol;
  vec3 n=normalize(vN),rd=normalize(vP-eye);
  float mat=floor(vMat+.5);aoBake=vAO;
  vec3 c=shade(vP,n,rd,mat);
  if(mat<1.5){vec3 hq=transpose(hR)*(vP-hC);if(length(hq-vec3(0,.11,0))<.16)c=face(hq,c);}
  // the body shades itself from the low sun: its own arms and cloth cast shadow
  c*=mix(.82,1.,smShadow(vP+n*.012));
  col=vec4(c,1.);
  info=vec4(n.xy*.5+.5,length(vP-eye)/100.,mat/16.);
}`;
const SFS=`#version 300 es
precision highp float; out vec4 o; void main(){o=vec4(1);}`;
function persp(fov,asp,n,f){const k=1/Math.tan(fov/2);return [k/asp,0,0,0,0,k,0,0,0,0,(f+n)/(n-f),-1,0,0,2*f*n/(n-f),0]}
function ortho(h,n,f){return [1/h,0,0,0,0,1/h,0,0,0,0,-2/(f-n),0,0,0,-(f+n)/(f-n),1]}
function view(r,u,f,e){return [r[0],u[0],-f[0],0,r[1],u[1],-f[1],0,r[2],u[2],-f[2],0,-V.dot(r,e),-V.dot(u,e),V.dot(f,e),1]}
function mm(a,b){const o=new Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+r]*b[c*4+k];o[c*4+r]=s}return o}

window.KosikaPainted=function(gl){
  // Float targets keep depth and light precise. Without EXT_color_buffer_float
  // (some phones and older GPUs) it falls back to 8-bit targets: coarser
  // contours, but the frame still draws.
  let float=!!gl.getExtension('EXT_color_buffer_float');
  function sh(src,type){const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(s));return s}
  function prog(fs){const p=gl.createProgram();gl.attachShader(p,sh(VS,gl.VERTEX_SHADER));gl.attachShader(p,sh(fs,gl.FRAGMENT_SHADER));gl.bindAttribLocation(p,0,'p');gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));return p}
  const P1=prog(FS1),P2=prog(FS2);
  let PM=null,PS=null,smFb=null,smT=null;const meshes=new WeakMap();
  function mprog(vs,fs){const p=gl.createProgram();gl.attachShader(p,sh(vs,gl.VERTEX_SHADER));gl.attachShader(p,sh(fs,gl.FRAGMENT_SHADER));
    ['aP','aN','aAO','aM','aB','aW','aC'].forEach((n,i)=>gl.bindAttribLocation(p,i,n));gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));return p}
  function meshOf(body){let m=meshes.get(body);if(m)return m;
    const vao=gl.createVertexArray();gl.bindVertexArray(vao);
    [[body.pos,3],[body.nrm,3],[body.ao,1],[body.mat,1],[body.bone,2],[body.wgt,1],[body.col,3]].forEach(([a,n],i)=>{const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,a,gl.STATIC_DRAW);gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,0,0)});
    const ib=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ib);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,body.index,gl.STATIC_DRAW);
    gl.bindVertexArray(null);m={vao,count:body.count,type:body.index instanceof Uint32Array?gl.UNSIGNED_INT:gl.UNSIGNED_SHORT};meshes.set(body,m);return m}
  function shadowTarget(){if(smFb)return;smT=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,smT);gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,1024,1024,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
    for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.NEAREST],[gl.TEXTURE_MAG_FILTER,gl.NEAREST],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]])gl.texParameteri(gl.TEXTURE_2D,k,v);
    smFb=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,smFb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,smT,0);gl.drawBuffers([gl.NONE]);gl.readBuffer(gl.NONE);gl.bindFramebuffer(gl.FRAMEBUFFER,null)}
  const vao=gl.createVertexArray();gl.bindVertexArray(vao);
  const buf=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buf);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);gl.bindVertexArray(null);
  let fb=null,cT,iT,dT,W=0,H=0;
  function tex(w,h){const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);if(float)gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA16F,w,h,0,gl.RGBA,gl.HALF_FLOAT,null);else gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]])gl.texParameteri(gl.TEXTURE_2D,k,v);return t}
  function targets(w,h){if(w===W&&h===H)return;if(fb){gl.deleteFramebuffer(fb);gl.deleteTexture(cT);gl.deleteTexture(iT);gl.deleteTexture(dT)}W=w;H=h;cT=tex(w,h);iT=tex(w,h);dT=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,dT);gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,w,h,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.NEAREST);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.NEAREST);fb=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,cT,0);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT1,gl.TEXTURE_2D,iT,0);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,dT,0);gl.drawBuffers([gl.COLOR_ATTACHMENT0,gl.COLOR_ATTACHMENT1]);
    const ok=gl.checkFramebufferStatus(gl.FRAMEBUFFER)===gl.FRAMEBUFFER_COMPLETE;gl.bindFramebuffer(gl.FRAMEBUFFER,null);
    if(!ok){if(float){float=false;W=H=0;return targets(w,h)}throw new Error('this GPU cannot draw the painted look')}}
  // o: {P, scale (render inside at this fraction of W x H; the brush pass fills the screen), cam:{eye,look,fov,roll}, t, W, H, props, glows:[{at,r,color}], face:[smile,brow,open,blink], costume, rings, scarf:{go}}
  function draw(o){
    const ow=o.W,oh=o.H,sc=o.scale||1,w=Math.max(16,Math.round(ow*sc)),h=Math.max(16,Math.round(oh*sc)),P=o.P,t=o.t,cam=o.cam,costume=o.costume||'jacket',props=o.props||[];
    targets(w,h);
    const sculpt=o.sculpt&&P&&P.root&&window.KosikaSculpt?o.sculpt:null;
    const S=P&&P.root&&!sculpt?shapes(P,t,costume,o.scarf):[],HR=hair(costume);
    const f=V.norm(V.sub(cam.look,cam.eye)),r0=V.norm(V.cross(f,[0,1,0])),u0=V.cross(r0,f),roll=(cam.roll||0)*D,cr=Math.cos(roll),sr=Math.sin(roll);
    const r=V.add(V.mul(r0,cr),V.mul(u0,sr)),u=V.add(V.mul(u0,cr),V.mul(r0,-sr));
    const has=k=>props.find(p=>p.kind===k);
    const night=has('stars')||has('moon')?1:0;
    const floor=has('floor'),moon=has('moon');
    // the sun (or the moon) sits low behind the scene, as seen from the first camera
    let sunDir=V.norm([-.32,.13,-1]);
    if(moon) sunDir=V.norm(V.sub(moon.at,cam.eye));
    const glows=(o.glows||[]).slice(0,N_GL);
    const ZN=0.05,ZF=200;let lightVP=null,mesh=null,bones=null;
    if(sculpt){if(!PM){PM=mprog(MVS,MFS);PS=mprog(MVS,SFS)}mesh=meshOf(sculpt);bones=window.KosikaSculpt.skin(sculpt,P);shadowTarget();
      const L=V.norm(V.add(sunDir,[0,0.25,0])),cen=ap(P.chest,[0,0.05,0]),lz=L,lx=V.norm(V.cross([0,1,0],lz)),ly=V.cross(lz,lx);
      lightVP=mm(ortho(1.3,0.1,12),view(lx,ly,V.mul(lz,-1),V.add(cen,V.mul(L,6))));
      gl.bindFramebuffer(gl.FRAMEBUFFER,smFb);gl.viewport(0,0,1024,1024);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LESS);gl.depthMask(true);gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.useProgram(PS);gl.uniform4fv(gl.getUniformLocation(PS,'bones'),bones);gl.uniformMatrix4fv(gl.getUniformLocation(PS,'VP'),false,lightVP);
      gl.bindVertexArray(mesh.vao);gl.drawElements(gl.TRIANGLES,mesh.count,mesh.type,0);gl.bindVertexArray(null)}
    gl.bindFramebuffer(gl.FRAMEBUFFER,fb);gl.viewport(0,0,w,h);gl.useProgram(P1);gl.bindVertexArray(vao);
    gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.ALWAYS);gl.depthMask(true);gl.disable(gl.BLEND);
    const U=n=>gl.getUniformLocation(P1,n);
    gl.uniform2f(U('res'),w,h);gl.uniform3fv(U('eye'),cam.eye);gl.uniformMatrix3fv(U('cam'),false,[...r,...u,...V.mul(f,-1)]);gl.uniform1f(U('fov'),cam.fov*D);gl.uniform1f(U('time'),t);
    const A=[],B=[],R=[];for(const s of S){A.push(...s[1]);B.push(...s[2]);R.push(s[3],s[4],s[0],s[5])}
    if(S.length){gl.uniform3fv(U('sa'),A);gl.uniform3fv(U('sb'),B);gl.uniform4fv(U('sr'),R)}gl.uniform1i(U('ns'),S.length);
    const hasBody=!!(P&&P.head);gl.uniform1f(U('hasBody'),hasBody&&!sculpt?1:0);
    if(hasBody){const m=P.head.r;gl.uniformMatrix3fv(U('hR'),false,[m[0],m[3],m[6],m[1],m[4],m[7],m[2],m[5],m[8]]);gl.uniform3fv(U('hC'),ap(P.head,[0,0,0]));
      // a sphere round the whole body, so rays far from it skip the body's shapes
      const cen=ap(P.chest,[0,0.05,0]);let rad=0;for(const s of S)for(const q of [s[1],s[2]])rad=Math.max(rad,V.len(V.sub(q,cen))+Math.max(s[3],s[4]));
      rad=Math.max(rad,V.len(V.sub(ap(P.head,[0,0.3,0]),cen))+0.12);
      gl.uniform3fv(U('bodyC'),cen);gl.uniform1f(U('bodyR'),rad+0.05)}
    else{gl.uniformMatrix3fv(U('hR'),false,[1,0,0,0,1,0,0,0,1]);gl.uniform3fv(U('hC'),[0,-50,0]);gl.uniform3fv(U('bodyC'),[0,-50,0]);gl.uniform1f(U('bodyR'),0.1)}
    const fc=o.face||[0,0,0,0];gl.uniform4f(U('faceU'),fc[0],fc[1],fc[2],fc[3]);gl.uniform1f(U('war'),costume==='warrior'?1:0);
    const HA=[],HB=[],HRr=[];for(const s of HR){HA.push(...s[0]);HB.push(...s[1]);HRr.push(s[2],s[3])}
    gl.uniform3fv(U('ha'),HA);gl.uniform3fv(U('hb'),HB);gl.uniform2fv(U('hr'),HRr);gl.uniform1i(U('nh'),HR.length);
    const GP=[],GC=[];for(const g of glows){GP.push(...g.at,g.r);GC.push(...g.color)}
    for(let i=glows.length;i<N_GL;i++){GP.push(0,-50,0,0);GC.push(0,0,0)}
    gl.uniform4fv(U('glowP'),GP);gl.uniform3fv(U('glowC'),GC);gl.uniform1i(U('ng'),glows.length);
    gl.uniform3fv(U('sunDir'),sunDir);gl.uniform1f(U('night'),night);
    gl.uniform4f(U('ground'),floor?floor.at[0]:0,floor?floor.at[2]:0,floor?floor.size/2:0,floor?1:0);
    gl.uniform1f(U('rings'),o.rings===true?1:(+o.rings||0));gl.uniform1f(U('skyline'),has('skyline')||o.skyline?1:0);gl.uniform1f(U('rocks'),o.rocks?1:0);
    gl.uniform4f(U('moon'),sunDir[0],sunDir[1],sunDir[2],moon?Math.atan2(moon.size,V.len(V.sub(moon.at,cam.eye))):0);
    gl.uniform1f(U('epic'),sculpt?1:0);gl.uniform1f(U('beardP'),sculpt?(sculpt.look&&sculpt.look.facial_hair!=='none'?1:0):1);gl.uniform1f(U('zn'),ZN);gl.uniform1f(U('zf'),ZF);gl.uniform1f(U('useSM'),sculpt?1:0);gl.uniformMatrix4fv(U('lightVP'),false,lightVP||[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]);
    if(sculpt){gl.activeTexture(gl.TEXTURE2);gl.bindTexture(gl.TEXTURE_2D,smT);gl.activeTexture(gl.TEXTURE0)}gl.uniform1i(U('smT'),2);
    gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
    // the sculpted figure, lit like the rest, hidden where the world is in front
    if(sculpt){gl.depthFunc(gl.LESS);gl.useProgram(PM);
      const UM=n=>gl.getUniformLocation(PM,n);
      // copy every uniform the lighting needs from the world pass
      const n=gl.getProgramParameter(P1,gl.ACTIVE_UNIFORMS);
      for(let i=0;i<n;i++){const info=gl.getActiveUniform(P1,i),loc1=gl.getUniformLocation(P1,info.name),locM=UM(info.name);if(!locM)continue;
        const v=gl.getUniform(P1,loc1),ty=info.type;
        if(ty===gl.FLOAT)gl.uniform1f(locM,v);else if(ty===gl.FLOAT_VEC2)gl.uniform2fv(locM,v);else if(ty===gl.FLOAT_VEC3)gl.uniform3fv(locM,v);else if(ty===gl.FLOAT_VEC4)gl.uniform4fv(locM,v);
        else if(ty===gl.INT||ty===gl.SAMPLER_2D)gl.uniform1i(locM,v);else if(ty===gl.FLOAT_MAT3)gl.uniformMatrix3fv(locM,false,v);else if(ty===gl.FLOAT_MAT4)gl.uniformMatrix4fv(locM,false,v);
        if(info.size>1){const base=info.name.replace(/\[0\]$/,'');for(let k=1;k<info.size;k++){const l1=gl.getUniformLocation(P1,base+'['+k+']'),lm=UM(base+'['+k+']');if(!lm)continue;const vk=gl.getUniform(P1,l1);
          if(ty===gl.FLOAT_VEC3)gl.uniform3fv(lm,vk);else if(ty===gl.FLOAT_VEC4)gl.uniform4fv(lm,vk);else if(ty===gl.FLOAT_VEC2)gl.uniform2fv(lm,vk);}}}
      gl.uniform4fv(UM('bones'),bones);
      gl.uniformMatrix4fv(UM('VP'),false,mm(persp(cam.fov*D,w/h,ZN,ZF),view(r,u,f,cam.eye)));
      gl.activeTexture(gl.TEXTURE2);gl.bindTexture(gl.TEXTURE_2D,smT);gl.activeTexture(gl.TEXTURE0);
      gl.bindVertexArray(mesh.vao);gl.drawElements(gl.TRIANGLES,mesh.count,mesh.type,0);gl.bindVertexArray(vao)}
    gl.disable(gl.DEPTH_TEST);
    // to the screen: the painterly pass
    const toS=(pt)=>{const rel=V.sub(pt,cam.eye),z=V.dot(rel,f),k=1/Math.tan(cam.fov*D/2);return [(V.dot(rel,r)/z*k)/(w/h)*.5+.5,(V.dot(rel,u)/z*k)*.5+.5,z]};
    const sunP=toS(V.add(cam.eye,V.mul(sunDir,50)));
    gl.bindFramebuffer(gl.FRAMEBUFFER,o.target||null);gl.viewport(0,0,ow,oh);gl.useProgram(P2);
    const U2=n=>gl.getUniformLocation(P2,n);
    gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,cT);gl.uniform1i(U2('colT'),0);
    gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,iT);gl.uniform1i(U2('infoT'),1);
    gl.uniform2f(U2('res'),w,h);
    {const fd=o.focus!=null?o.focus:(hasBody?V.len(V.sub(ap(P.head,[0,0.11,0]),cam.eye)):5);gl.uniform2f(U2('dof'),fd,o.dof===false?0:(o.dof!=null?+o.dof:0.12));
     gl.uniform1f(U2('embers'),o.embers!=null?+o.embers:(night?0.25:0.7));gl.uniform1f(U2('grain'),o.grain!=null?+o.grain:1);gl.uniform1f(U2('brush'),o.brush!=null?+o.brush:(sculpt?0.55:1));}gl.uniform3f(U2('sunS'),sunP[0],sunP[1],sunP[2]>0?1:0);gl.uniform1f(U2('night'),night);gl.uniform1f(U2('time'),t);
    const GS=[],GC2=[];let ngv=0;for(const g of glows){const s=toS(g.at);if(s[2]<=0.05)continue;GS.push(s[0],s[1],Math.min(0.25,g.r/s[2]/Math.tan(cam.fov*D/2)*1.6));GC2.push(...g.color);ngv++}
    for(let i=ngv;i<N_GL;i++){GS.push(0,0,0);GC2.push(0,0,0)}
    gl.uniform3fv(U2('glowS'),GS);gl.uniform3fv(U2('glowC'),GC2);gl.uniform1i(U2('ng'),ngv);
    gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
    gl.bindVertexArray(null);gl.activeTexture(gl.TEXTURE0);
  }
  return {draw};
};
window.KosikaPainted.shapes=shapes;window.KosikaPainted.hair=hair;
})();

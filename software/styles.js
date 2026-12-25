// Kosika's film styles: the renderer that paints a grey shot in a style from
// std/anime_styles.kos (baked to software/styles_data.js). WebGL2, no libraries.
//
// It works the way a drawn frame is made, in layers:
//   1. a shadow map from the style's main light
//   2. the scene laid down flat: colour, facing and depth, no light yet
//   3. the painting: two tones cut hard, ink in the deep shadow, a rim, print marks,
//      a brushed world, a sky of its own, and contours that swell and thin
//   4. the sword's trail, drawn along the arc the blade really swept
//   5. the lens: glow, colour out of register away from the focus, grain, dark corners
// Everything a style can change comes in as numbers and colours; the skies and the
// four trails are the only things drawn by name.
window.KosikaStyles=function(gl,locs){
  if(!gl.getExtension('EXT_color_buffer_float')) throw new Error('this GPU cannot draw to float textures');
  const hex=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255);
  const SHADOW=2048;
  function shader(src,type){const s=gl.createShader(type);gl.shaderSource(s,'#version 300 es\nprecision highp float; precision highp int;\n'+src);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(s));return s}
  function program(vs,fs,at){const p=gl.createProgram();gl.attachShader(p,shader(vs,gl.VERTEX_SHADER));gl.attachShader(p,shader(fs,gl.FRAGMENT_SHADER));
    for(const [n,l] of Object.entries(at||{})) if(l>=0) gl.bindAttribLocation(p,l,n);
    gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(p));
    const u={},n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);for(let i=0;i<n;i++){const a=gl.getActiveUniform(p,i),k=a.name.replace(/\[0\]$/,'');u[k]=gl.getUniformLocation(p,a.name)}
    return {p,u}}
  const NOISE=`
float h1(vec2 p){p=fract(p*vec2(.1031,.1030));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x);}
float h3(vec3 p){p=fract(p*.1031);p+=dot(p,p.zyx+31.32);return fract((p.x+p.y)*p.z);}
float vn(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h1(i),h1(i+vec2(1,0)),f.x),mix(h1(i+vec2(0,1)),h1(i+vec2(1,1)),f.x),f.y);}
float vn3(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  return mix(mix(mix(h3(i),h3(i+vec3(1,0,0)),f.x),mix(h3(i+vec3(0,1,0)),h3(i+vec3(1,1,0)),f.x),f.y),mix(mix(h3(i+vec3(0,0,1)),h3(i+vec3(1,0,1)),f.x),mix(h3(i+vec3(0,1,1)),h3(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm3(vec3 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*vn3(p);p=p.zxy*2.03+7.7;a*=.5;}return s/.9375;}
float fbm(vec2 p){float s=0.,a=.5;for(int i=0;i<4;i++){s+=a*vn(p);p=mat2(1.6,1.2,-1.2,1.6)*p+7.7;a*=.5;}return s/.9375;}
`;
  // kinds: 0 a figure, 1 its skin, 2 the floor, 3 a far building, 5 flat colour, 8 leaves, 9 a mountain, 10 wood, 11 a set piece, 12 the city
  const G_FS=`in vec3 vN; in vec3 vC; in vec3 vW; in float vK; uniform vec3 eye; uniform float id; uniform float boil;
layout(location=0) out vec4 oA; layout(location=1) out vec4 oN; layout(location=2) out vec4 oP;${NOISE}
void main(){vec3 n=normalize(vN),E=normalize(eye-vW);
  if(vK>7.5&&vK<8.5){ // leaves: clumps turn the light, and the edge of the crown breaks up into them
    vec3 q=vW*5.; float a=vn3(q),b=vn3(q+19.),c=vn3(q+41.);
    if(dot(n,E)<.62*vn3(vW*7.+3.)) discard;
    n=normalize(n+1.5*(vec3(a,b,c)-.5));}
  if(dot(n,E)<0.&&vK<1.5) n=-n;
  oA=vec4(vC,vK/32.); oN=vec4(n,id+(vK>12.5&&vK<13.5?.25:0.)); oP=vec4(vW,length(eye-vW));}`;
  const SOLID_VS=`in vec3 pos; in vec3 nrm; in vec3 col; in float kind; uniform mat4 vp; uniform float lift; uniform vec3 blow; out vec3 vN; out vec3 vC; out vec3 vW; out float vK;
void main(){vN=nrm;vC=col;vW=pos+vec3(0.,lift,0.);vK=kind;
  if(kind>12.9&&kind<13.5){ // leaves and grass give to the wind: a gust that crosses the ground, and a quick shiver on top
    float s=(kind-13.)*2.,g=length(blow.xy),t=blow.z,w=sin(dot(pos.xz,vec2(.55,.38))-t*(1.1+.12*g))*.5+.5; vW.xz+=blow.xy*s*(.018+.050*w)+s*(.03+.012*g)*vec2(sin(t*3.7+pos.x*5.+pos.y*3.),cos(t*3.1+pos.z*5.)); vK=13.;}
  gl_Position=vp*vec4(vW,1.);}`;
  const SKIN_VS=`in vec3 pos; in vec3 nrm; in float mat; in vec2 bone; in float wgt; in vec2 loose; in vec3 cloth; uniform vec4 bones[111]; uniform vec3 sway[8]; uniform vec3 matC[11]; uniform mat4 vp; uniform vec3 headAt; uniform vec4 shape[3]; uniform vec4 drape; uniform vec2 rack; uniform vec4 hip; uniform vec4 thighs;
out vec3 vN; out vec3 vC; out vec3 vW; out float vK; out vec2 vU; out vec3 vO; out vec3 vR; flat out int vG;
// where on the common head a place on this one came from: unshape in software/figure.js
float ramp(float a,float b,float v){float t=clamp((v-a)/(b-a),0.,1.);return t*t*(3.-2.*t);}
float hill(float v,float w){return exp(-v*v/(w*w));}
vec3 unshape(vec3 q){vec4 a=shape[0],b=shape[1],c=shape[2];float x=q.x,y=q.y,z=q.z,ex=abs(x),low=ramp(-.018,.014,y),fr=ramp(0.,.05,z);
  return vec3(x/(1.+a.z*ramp(-.018,.030,y)+a.w*low*(1.-ramp(.040,.095,y))+b.x*hill(y-.100,.022)*ramp(.02,.05,ex)+b.y*hill(y-.160,.022)+fr*(b.w*hill(y-.0865,.011)*hill(x,.016)+c.z*hill(y-.0615,.012)*hill(x,.024)))
      -sign(x)*c.y*hill(y-.118,.020)*hill(ex-.034,.022)*ramp(0.,.02,ex)*fr,
    y+a.x*low*(1.-ramp(.030,.112,y))-a.y*ramp(.130,.200,y)-c.w*(y-.0615)*hill(y-.0615,.012)*hill(x,.022)*fr,
    z-b.z*low*(1.-ramp(.030,.060,y))*fr-c.x*hill(y-.090,.014)*hill(x,.012)*ramp(.06,.10,z));}
vec3 xf(int b,vec4 q){return vec3(dot(bones[b*3],q),dot(bones[b*3+1],q),dot(bones[b*3+2],q));}
// Long hair lies on the shoulders instead of going through them. drape is where the chest sits at rest and how far out the
// shoulders reach (0: nothing to lie on); rack is the chest's bone and how thick the clothes are. A whole lock goes to the
// front or to the back, by where its root is on the turned head, and a lock right over the shoulder's ridge to neither.
void lie(inout vec3 w,vec3 root){int b=int(rack.x+.5)*3;vec4 r0=bones[b],r1=bones[b+1],r2=bones[b+2];vec3 T=vec3(r0.w,r1.w,r2.w),u=w-T,v=root-T,q=vec3(r0.x*u.x+r1.x*u.y+r2.x*u.z,r0.y*u.x+r1.y*u.y+r2.y*u.z,r0.z*u.x+r1.z*u.y+r2.z*u.z)-drape.xyz;
  float ex=abs(q.x)/drape.w,top=.520+rack.y-.075*smoothstep(.10,.62,ex)-.10*smoothstep(.62,1.,ex),in_=smoothstep(-.050,.085,top-q.y);if(in_<=0.||ex>=1.)return;
  float far=clamp((r0.z*v.x+r1.z*v.y+r2.z*v.z-drape.z+.012)/.022,-1.,1.),side=far<0.?-1.:1.,z=(q.z+.012)*side,
    D=((side>0.?.104:.122)*mix(1.,.62,smoothstep(.15,.70,ex))*pow(1.-pow(ex,3.),.4)+rack.y+.006)*in_,k=.018,h=max(k-abs(z-D),0.)/k,push=(max(z,D)+h*h*k*.25-z)*abs(far);
  vec3 d=vec3(0.,0.,side*push);w+=vec3(dot(r0.xyz,d),dot(r1.xyz,d),dot(r2.xyz,d));}
// A skirt rides over a bent leg. hip is where the left leg hangs from at rest and how thick what it wears is (0: no legs
// to ride on), thighs its bone, the right one's and the hips'. Cloth found inside the leg goes out to its surface, on the side it hung on at rest,
// and, while the leg is nearly straight, never further out than it hung there.
void ride(inout vec3 w,float x){int b=int((x>0.?thighs.x:thighs.y)+.5)*3;vec4 r0=bones[b],r1=bones[b+1],r2=bones[b+2];vec3 h=vec3(hip.x*x,hip.yz)+vec3(.009*x,0.,.006),u=w-vec3(r0.w,r1.w,r2.w);
  vec3 q=vec3(r0.x*u.x+r1.x*u.y+r2.x*u.z,r0.y*u.x+r1.y*u.y+r2.y*u.z,r0.z*u.x+r1.z*u.y+r2.z*u.z)-h,o=pos-h,wide=vec3(1.17,1.,1.),n=normalize(wide*vec3(pos.x-h.x*.55,0.,o.z)+1e-5);
  float y=min(q.y,0.),r=mix(.099,.060,smoothstep(.08,.42,-y))-.016*smoothstep(-.07,.03,q.y)+hip.w+.005+.006*dot(nrm,n),was=length(wide*(o-vec3(0.,min(o.y,0.),0.)));vec3 e=wide*(q-vec3(0.,y,0.)); // a leg is deeper than it is wide
int g=int(thighs.z+.5)*3;
  r=mix(min(r,was),r,smoothstep(.03,.22,1.-r0.y*bones[g].y-r1.y*bones[g+1].y-r2.y*bones[g+2].y));
  float l=dot(e,e);if(l>=r*r)return;float k=dot(e,n);vec3 d=n*(sqrt(max(k*k-l+r*r,0.))-k)/wide;w+=vec3(dot(r0.xyz,d),dot(r1.xyz,d),dot(r2.xyz,d));}
void main(){int a=int(bone.x+.5),c=int(bone.y+.5);vW=mix(xf(c,vec4(pos,1.)),xf(a,vec4(pos,1.)),wgt);
  vN=normalize(mix(xf(c,vec4(nrm,0.)),xf(a,vec4(nrm,0.)),wgt));int m=int(mat+.5);vC=matC[m];vK=m==1?1.:m==5?.25:0.; // skin is marked, so a face is never lost in ink; hair, for its shine
  // hair, sash and skirt swing: near the root with the spring's middle, near the tip with its end; the chin drops with the jaw
  int k=int(loose.x+.5);float s=loose.y;vec3 d=s*mix(sway[k*2],sway[k*2+1],s);if(k==2)d*=mix(.25,1.,smoothstep(-.5,.3,dot(vN,normalize(d+1e-5)))); // a skirt is not pushed into the leg
  vW+=d;if(k==2&&hip.w>0.){float x=pos.x<0.?-1.:1.;ride(vW,x);if(abs(pos.x)<.12)ride(vW,-x);}
  if(thighs.w<0.&&int(cloth.z+.5)==13)vW-=normalize(vN)*.024*smoothstep(.02,.12,pos.y-hip.y-thighs.w); // trousers under a long kurta or coat lie flat
  if(m==5&&drape.w>0.&&loose.x<.5)lie(vW,xf(a,vec4(pos.x,drape.y+.62,pos.z,1.)));vO=pos;if(dot(shape[0],shape[0])+dot(shape[1],shape[1])+dot(shape[2],shape[2])>0.&&pos.y>headAt.y-.03&&abs(pos.x-headAt.x)<.16)vO=headAt+.98*unshape((pos-headAt)/.98);vR=nrm;vU=cloth.xy;vG=int(floor(cloth.z+.5));
  gl_Position=vp*vec4(vW,1.);}`;
  // Skin and hair are painted where they lie on the figure at rest, so the paint moves with it. Distances are in
  // metres, on the head from its joint and on the trunk from the chest's, as software/figure.js builds them.
  // look: [a woman, how much muscle, how full a beard, hair combed up into a knot]
  const LIVING=`uniform vec3 headAt,chestAt; uniform vec4 look,feel; // feel: joy, anger, grief, fright
float spot(vec2 d,vec2 r){d/=r;return exp(-dot(d,d));}
float stroke(vec2 p,vec2 a,vec2 b,float w){vec2 d=b-a;float t=clamp(dot(p-a,d)/dot(d,d),0.,1.);float l=length(p-a-d*t)/(w*(.35+1.3*t*(1.-t)*2.));return exp(-l*l);} // a brush line, thin at its ends
// how a place on the skin stands: x its light (above 0 it stands out, below it falls in), y how red the blood makes it, z lips
vec3 formAt(vec3 p,vec3 r){float her=look.x,mus=look.y;vec3 h=(p-headAt)/.98;float ex=abs(h.x),up=0.,red=0.,lips=0.;
  float head=smoothstep(.0,.03,h.y)*step(ex,.10);
  if(head>0.){float fr=smoothstep(.0,.035,h.z);vec2 e=vec2(ex,h.y);
    up-=.62*spot(e-vec2(.032,.1290),vec2(.021,.0085))*(1.-.35*her);up-=.60*spot(e-vec2(.0125,.1235),vec2(.0055,.011)); // the hollow under the brow, deepest by the nose
    up-=.30*spot(e-vec2(.034,.1010),vec2(.017,.0045))*(1.-.4*her);                                                   // under the eye
    up-=.62*stroke(e,vec2(.0100,.1180),vec2(.0118,.0870),.0040);up-=.75*stroke(e,vec2(.0120,.0925),vec2(.0145,.0805),.0028); // the side of the nose, and the crease round its wing
    up-=.85*spot(e-vec2(.0,.0770),vec2(.0115,.0030));                                                                // under its tip
    up+=.80*stroke(e,vec2(.0,.1230),vec2(.0,.0930),.0042);up+=.70*spot(e-vec2(.0,.0880),vec2(.0055,.0042));            // along its bridge
    up+=.42*spot(e-vec2(.047,.1010),vec2(.0135,.0060));                                                              // the cheekbone, and the hollow below it
    up-=(.19-.13*her)*stroke(e,vec2(.070,.0930),vec2(.040,.0640),.0115);up-=.15*(1.-her*.7)*stroke(e,vec2(.0175,.0820),vec2(.0265,.0640),.0030);
    up+=.26*spot(e-vec2(.0,.1640),vec2(.030,.013));up-=.34*spot(e-vec2(.068,.1500),vec2(.010,.022));                  // brow and temple
    up+=.22*spot(e-vec2(.0,.0365),vec2(.011,.0065));up-=.50*spot(e-vec2(.0,.0480),vec2(.0110,.0028));                 // chin
    up-=.30*stroke(e,vec2(.0,.0760),vec2(.0,.0680),.0020);
    red+=.62*spot(e-vec2(.044,.0930),vec2(.018,.011))+.50*spot(e-vec2(.0,.0890),vec2(.011,.008));                     // cheeks and nose
    float joy=feel.x,ang=feel.y,sad=feel.z,fr8=feel.w;
    up+=.55*joy*spot(e-vec2(.043,.0925),vec2(.015,.0085));up-=.75*(1.-.75*her)*joy*stroke(e,vec2(.0185,.0860),vec2(.0315,.0610),.0030);red+=.40*joy*spot(e-vec2(.044,.0920),vec2(.018,.011)); // a smile bunches the cheek and folds the skin round it
    up-=.95*ang*stroke(e,vec2(.0052,.1310),vec2(.0046,.1450),.0026);up-=.55*ang*spot(e-vec2(.021,.1315),vec2(.017,.0060));up+=.40*ang*spot(e-vec2(.0,.1400),vec2(.0030,.007));up-=.60*ang*stroke(e,vec2(.0130,.0900),vec2(.0255,.0690),.0030);red+=.35*ang*spot(e-vec2(.020,.0980),vec2(.026,.016)); // anger knots the brow and draws the nose up
    up-=.50*sad*stroke(e,vec2(.0040,.1555),vec2(.0250,.1590),.0022);up-=.40*sad*spot(e-vec2(.0300,.1045),vec2(.017,.0042));red+=.65*sad*(spot(e-vec2(.034,.1065),vec2(.020,.0075))+spot(e-vec2(.0,.0880),vec2(.010,.008))); // grief creases the forehead and reddens the eyes and nose
    up-=.42*fr8*(stroke(e,vec2(.0,.1590),vec2(.036,.1580),.0020)+stroke(e,vec2(.0,.1670),vec2(.031,.1665),.0020));red*=1.-.75*fr8; // fright lifts the forehead into lines and drains the cheeks
    float bow=.0060-.0016*exp(-ex*ex*40000.),wide=smoothstep(.0215,.0120,ex);
    lips=wide*smoothstep(-.0012,.0008,.0615+bow*wide*(.75+.35*her)-h.y)*smoothstep(-.0012,.0008,h.y-(.0615-.0082*wide*(.85+.25*her)));up+=.40*lips*spot(e-vec2(.004,.0565),vec2(.0075,.0022));up-=.25*lips*step(.0615,h.y);
    up*=fr*(up<0.?1.-.45*her:1.);red*=fr*(1.-.35*her);lips*=fr*mix(.30,.38,her);
    up*=head;}
  vec3 q=p-chestAt;float bx=abs(q.x);vec2 b=vec2(bx,q.y);float trunk=step(bx,.24)*smoothstep(.50,.47,q.y+step(.045,bx)*.02);float f=smoothstep(-.1,.35,r.z)*trunk,k=smoothstep(.1,-.35,r.z)*trunk,m=mus*(1.-her);
  if(f>0.){float t=0.;
    t-=.42*stroke(b,vec2(.0,.372),vec2(.0,.235),0.0105)*m;t-=.80*m*max(stroke(b,vec2(.012,.243),vec2(.090,.232),0.0131),stroke(b,vec2(.080,.232),vec2(.158,.292),0.0140)); // the chest, and the line under it
    t+=.45*spot(b-vec2(.078,.312),vec2(.050,.032))*m;t+=.30*spot(b-vec2(.070,.268),vec2(.040,.014))*m;
    t+=.60*stroke(b,vec2(.020,.449),vec2(.168,.446),0.0088);t-=.45*stroke(b,vec2(.024,.434),vec2(.150,.424),0.0131);t-=.62*spot(b-vec2(.0,.442),vec2(.012,.013)); // collarbones and the pit of the throat
    t-=.55*stroke(b,vec2(.050,.500),vec2(.014,.455),0.0096);t+=.30*stroke(b,vec2(.040,.505),vec2(.006,.462),0.0088);                                             // the cords of the neck
    t-=.42*stroke(b,vec2(.0,.225),vec2(.0,-.060),0.0096)*m;                                                                                                     // the belly: a line down it, and three across
    for(int i=0;i<3;i++){float y=.187-float(i)*.056;t-=.42*stroke(b,vec2(.006,y),vec2(.056,y+.004),0.0091)*m;t+=.36*spot(b-vec2(.031,y+.027),vec2(.019,.015))*m;}
    t-=.70*stroke(b,vec2(.066,.215),vec2(.060,.010),0.0149)*m;t-=.50*stroke(b,vec2(.125,.110),vec2(.070,-.040),0.0140)*m;
    for(int i=0;i<4;i++){float y=.236-float(i)*.034;t-=.40*stroke(b,vec2(.098,y-.016),vec2(.142,y+.012),0.0091)*m;}                                             // the ribs
    up+=t*f;}
  if(k>0.){float t=0.;t-=.75*stroke(b,vec2(.0,.420),vec2(.0,-.040),0.0131);t-=.60*stroke(b,vec2(.046,.385),vec2(.060,.275),0.0140)*m;t-=.70*stroke(b,vec2(.060,.268),vec2(.128,.300),0.0140)*m;t+=.36*spot(b-vec2(.088,.325),vec2(.034,.034))*m;
    t-=.55*stroke(b,vec2(.150,.270),vec2(.066,.040),0.0175)*m;t+=.26*stroke(b,vec2(.034,.260),vec2(.032,.020),0.0245)*m;up+=t*k;}
  vec2 a=vec2(bx-.235,q.y-.42);a=vec2(a.x*.787+a.y*.616,-a.x*.616+a.y*.787);float az=q.z; // down a bare arm: a.y runs from the shoulder to the wrist
  float arm=smoothstep(-.020,-.060,a.y)*smoothstep(.17,.21,bx);if(arm>0.){vec2 s=vec2(az,a.y);float out_=smoothstep(-.02,.02,a.x),t=0.;
    t-=.62*out_*max(stroke(s,vec2(-.040,-.070),vec2(.0,-.150),0.0149),stroke(s,vec2(.046,-.062),vec2(.0,-.150),0.0149));t+=.36*spot(s-vec2(.004,-.062),vec2(.028,.036))*out_; // the cap of the shoulder ends in a point
    t-=.50*stroke(s,vec2(.004,-.150),vec2(.006,-.275),0.0123);t+=.36*spot(s-vec2(.032,-.195),vec2(.016,.046));t+=.26*spot(s-vec2(-.032,-.185),vec2(.015,.050));
    t-=.50*spot(s-vec2(.030,-.300),vec2(.026,.0075));t-=.42*stroke(s,vec2(.020,-.325),vec2(-.004,-.470),0.0123);t+=.28*spot(s-vec2(.018,-.375),vec2(.016,.044));up+=t*arm*(.35+.65*m);}
  return vec3(up,clamp(red,0.,1.),lips);}
// hair runs from the crown, or up into the knot: how far round that point a strand lies, and how far along
vec2 strandAt(vec3 h){vec3 ax=look.w>.5?normalize(vec3(0.,.099,-.050)):normalize(vec3(0.,1.,-.18)),e1=vec3(1.,0.,0.),e2=cross(ax,e1),d=h-vec3(0.,.163,-.014);return vec2(atan(dot(d,e1),dot(d,e2)),dot(d,ax));}
`;
  // a figure: its cloth is cut, folded and trimmed here, from where each point lies on its garment
  const CLOTH_FS=`in vec3 vN; in vec3 vC; in vec3 vW; in float vK; in vec2 vU; in vec3 vO; in vec3 vR; flat in int vG; uniform vec3 eye; uniform float id; uniform vec3 matC[11];
layout(location=0) out vec4 oA; layout(location=1) out vec4 oN; layout(location=2) out vec4 oP;${NOISE}${LIVING}
float px; // the size of a pixel on the cloth, in metres
float on(float d){return 1.-smoothstep(-px*.6,px*.6,d);} // inside a shape, from its signed distance
float rule(float v,float at,float w){return on(abs(v-at)-w);}
// a border: two rules with a row of figures between them; v runs from 0 at the edge to w
float border(vec2 q,float w){float a=max(rule(q.y,w*.10,w*.045),rule(q.y,w*.90,w*.045));float c=w*.86;vec2 k=vec2((fract(q.x/c)-.5)*c,q.y-w*.5);
  float far=smoothstep(.10,.22,px/w);float fig;
  if(id<1.5){float d=abs(k.x)+abs(k.y)-w*.27;fig=max(on(abs(d)-w*.035),on(abs(k.x)+abs(k.y)-w*.11));fig=max(fig,on(length(vec2(abs(k.x)-c*.5,k.y))-w*.06));} // lozenges and seeds
  else{float t=abs(k.x)*1.5+k.y;fig=on(max(t-w*.22,-k.y-w*.24));} // a row of teeth
  return max(a*(1.-far*.5),mix(fig,.35*step(abs(k.y),w*.3),far));}
// how high the cloth stands at a point: pleats, drag folds and creases
float folds(vec2 u){float n=vn(u*vec2(16.,7.)+float(vG)*9.);
  if(vG==1) return .0052*sin(u.x*92.+n*3.4)*smoothstep(.26,.05,u.y);
  if(vG==3){float e=exp(-pow(u.y/.055,2.)),h=exp(-pow((u.y-.24)/.05,2.));return .0034*sin(u.y*210.+sin(u.x*30.)*1.6+n*4.)*e+.0022*sin(u.y*120.+u.x*70.+n*4.)*h;}
  if(vG==2||vG==7){float y=vG==2?vW.y*0.+u.x:.4-u.y;float w=vG==2?smoothstep(.20,.42,u.x):smoothstep(.40,.62,y);return .0032*sin(u.y*(vG==2?60.:0.)+u.x*(vG==2?95.:70.)+n*4.5)*w;}
  if(vG==4){float e=exp(-pow((u.y-.02)/.07,2.));return .0032*sin(u.y*150.+u.x*40.+n*4.)*e;}
  if(vG==10) return .0026*sin(u.x*785.);
  if(vG==11||vG==17||vG==19||vG==22){float side=smoothstep(.05,.15,abs(u.x));return .0050*side*sin((u.y*46.+abs(u.x)*60.)+n*4.)*smoothstep(.46,.30,u.y)+.0030*sin(u.y*120.+u.x*36.*sign(u.x)+n*5.)*smoothstep(.13,.02,u.y);}
  if(vG==12||vG==20){float e=exp(-pow(u.y/.075,2.)),h=exp(-pow((u.y-.27)/.06,2.));return .0042*sin(u.y*150.+sin(u.x*34.)*1.5+n*4.)*e+.0028*sin(u.y*95.+u.x*60.+n*4.)*h;}
  if(vG==13){float e=exp(-pow((u.y-.44)/.075,2.)),f=exp(-pow((u.y-.06)/.09,2.)),k=exp(-pow((u.y-.90)/.07,2.));return .0040*sin(u.y*120.+u.x*34.+n*4.)*e+.0042*sin(u.y*135.+sin(u.x*26.)*1.8+n*4.)*f+.0040*sin(u.y*70.-u.x*60.+n*3.)*k;}
  if(vG==16) return .0075*sin(u.x*74.+n*3.2)*smoothstep(.42,.04,u.y);
  if(vG==24){float k=fract(u.x/.0405);return .0060*(k<.86?k/.86:(1.-k)/.14)*smoothstep(.34,.10,u.y);}
  if(vG==18) return .0030*sin(u.y*260.)*.5+.0030*sin(u.x*180.+n*5.);
  if(vG==5) return .0022*sin(u.x*170.+n*3.);
  return 0.;}
// Folds as an artist draws them: shapes laid on the cloth, so they are there in the shade too. One family of them runs side by side:
// ph counts across them, along goes from -1 to 1 down their length. Each has its own place, length and weight, and tapers to a point
// at both ends; x is its dark side, with one crisp edge, y the light that catches the ridge beside it.
vec2 creases(float ph,float along,float seed,float few){float i=floor(ph),f=fract(ph)-.5,r=h1(vec2(i,seed)),q=h1(vec2(i+7.,seed+3.));if(r<few)return vec2(0.);
  float a=(along-(q-.5)*.7)/(.45+.55*r),w=.30*max(1.-a*a,0.)*(.45+.55*q),aa=clamp(fwidth(ph)*.8,.01,.4);f+=(q-.5)*.25;
  return vec2(smoothstep(-aa,aa,w-abs(f))*step(.001,w),smoothstep(-aa,aa,w*.42-abs(f-w*1.38))*step(.001,w));}
vec2 drawnFolds(vec2 u){float ax=abs(u.x),sd=vO.x<0.?11.:0.,wv=(vn(u*vec2(19.,13.)+float(vG)*5.)-.5);vec2 m=vec2(0.);
  bool body=vG==2||vG==7||vG==11||vG==17||vG==19||vG==22,arm=vG==3||vG==12||vG==20;
  if(vG==1||vG==16)m=creases(u.x/.047+wv*.8,(u.y-.09)/.35,3.+sd,.25); // a skirt hangs from the waist in long folds, widest at the hem
  else if(arm){float n=u.x+wv*.02;
    m=creases((u.y+.30*abs(n-.02))/.024+wv*.6,n/.075,5.,.18)*(1.-smoothstep(.045,.075,abs(u.y)));            // the crook of the arm
    m=max(m,creases((u.x+.42*u.y)/.040+wv*.7,(u.y-.150)/.105,9.,.35)*smoothstep(.055,.085,u.y));               // the pull from the shoulder down
    m=max(m,creases((u.x-.55*u.y)/.038+wv*.7,(u.y+.145)/.075,13.,.40)*smoothstep(-.055,-.085,u.y));}
  else if(vG==13){
    m=creases((u.y-.44+.28*ax)/.030+wv*.6,u.x/.10,5.+sd,.15)*(1.-smoothstep(.055,.090,abs(u.y-.44)));          // behind and over the knee
    m=max(m,creases((u.y+.20*u.x)/.026+wv*.6,u.x/.11,17.,.12)*(1.-smoothstep(.085,.120,u.y)));                 // cloth that stands on the shoe
    m=max(m,creases((u.x+.30*(u.y-.65))/.050+wv*.7,(u.y-.66)/.14,21.,.42)*smoothstep(.54,.58,u.y)*smoothstep(.84,.78,u.y));
    m=max(m,creases((u.x*sign(u.x+.001)*.9+(u.y-.90)*.8)/.034+wv*.6,(u.y-.86)/.08,25.+sd,.3)*smoothstep(.78,.82,u.y));}
  else if(vG==4){m=creases((u.y+.02+.30*ax)/.028+wv*.6,u.x/.10,5.+sd,.15)*(1.-smoothstep(.05,.08,abs(u.y+.02)));
    m=max(m,creases((u.x+.32*(u.y-.20))/.044+wv*.7,(u.y-.22)/.13,21.+sd,.42)*smoothstep(.09,.13,u.y));}
  else if(body){vec3 q=vO-chestAt;float bx=abs(q.x);vec2 v=vec2(bx-.165,q.y-.335);float r=length(v),a=atan(-v.x,-v.y); // a fan from the armpit across the chest and the ribs
    m=creases(a*3.6+wv*.9,(r-.095)/.085,7.+sd+(q.z<0.?5.:0.),.30)*smoothstep(.02,.045,r)*step(v.x,.02)*step(-.1,a)*step(a,2.1);
    float h=q.y-.035;m=max(m,creases((h+.34*bx*sign(q.x))/.030+wv*.9,(bx-.085)/.080,15.+sd,.30)*(1.-smoothstep(.055,.085,abs(h)))*smoothstep(.0,.02,bx));} // cloth that gathers at the waist
  return m;}
// Modern cloth (software/wardrobe.js): its seams, stitches, ribs, pockets and soles. wear: [outside, legs, trainers]
uniform vec3 wear;
float stitch(float along,float d){return rule(d,0.,.0011)*mix(step(fract(along/.0075),.62),.5,smoothstep(.0012,.0035,px));}
vec3 worn(vec3 c,vec2 u){vec3 dark=c*.52,pale=mix(c,vec3(1.),.30);float s=0.,t=0.,ax=abs(u.x);
  if(vG==10){float r=sin(u.x*785.)*.5+.5;return mix(c*.66,c*.94,mix(r,.5,smoothstep(.0012,.004,px)));}
  if(vG==11){
    if(wear.x<1.5){float e=mix(.041,.052,smoothstep(.05,.34,u.y))+.018*smoothstep(.33,.45,u.y);s=0.;float zip=step(.5,fract(u.y/.0060));c=mix(c,mix(matC[4]*.45,matC[4],mix(zip,.6,smoothstep(.001,.003,px))),on(abs(ax-e-.002)-.0042)*step(u.y,.45));t=rule(ax,e+.016,.0009)*step(u.y,.45); // the zip's teeth
      vec2 q=vec2(ax-.112,u.y-.035);float w=dot(q,normalize(vec2(.80,.34))),l=dot(q,normalize(vec2(-.34,.80)));s=on(max(abs(w)-.0036,abs(l)-.058));t=max(t,on(max(abs(abs(w)-.0085)-.0008,abs(l)-.063)));} // a slanted pocket
    else if(wear.x<2.5){float e=max(ax-.118+max(0.,u.y-.085)*.55,max(u.y-.165,.012-u.y));s=on(abs(e)-.0016);t=on(abs(e+.0065)-.0008);} // the pouch in front
    else if(wear.x<3.5){t=max(t,rule(ax,.0850-.02*u.y,.0010)*step(u.y,.27));for(int i=0;i<3;i++){float r=length(vec2(u.x-.088,u.y-.215+float(i)*.092));c=mix(c,vec3(.10,.07,.06),on(r-.0105));c=mix(c,vec3(.34,.26,.20),on(abs(r-.0075)-.0013));}}
    else if(wear.x<4.5){float v=u.y;if(v>.20&&ax<.030){float b=border(vec2(v,ax-.006),.022)*step(.006,ax);c=mix(c,matC[4],b);s=rule(u.x,0.,.0010);float k=mod(v,.045)-.022;c=mix(c,matC[4],on(length(vec2(u.x,k))-.0052));}
      s=max(s,rule(v,.198,.0014)*step(ax,.030));}
    else if(wear.x>5.5){for(int i=0;i<2;i++){float r=length(vec2(u.x-.006,u.y-.128+float(i)*.082));c=mix(c,matC[4],on(r-.0085));c=mix(c,matC[4]*.5,on(abs(r-.0060)-.0009));} // a blazer: two buttons, a breast pocket, flap pockets
      vec2 q=vec2(u.x-.083,u.y-.285);s=on(max(abs(q.x)-.026,abs(q.y)-.0045));t=on(abs(max(abs(q.x)-.0265,abs(q.y+.026)-.031))-.0006);
      vec2 m=vec2(u.x-.083,u.y-.252);float sh=max(abs(m.x)-.0125,max(m.y-.013,-m.y-.016+abs(m.x)*.75));c=mix(c,matC[4],on(sh));c=mix(c,matC[2],on(sh+.0032)*(1.-on(abs(m.x)-.0011))*(1.-on(abs(m.y-.002)-.0011))); // a crest
      vec2 f=vec2(ax-.098,u.y+.012);s=max(s,on(abs(max(abs(f.x)-.034,abs(f.y)-.015))-.0010)*step(f.y,.2));s=max(s,rule(u.x,.0,.0012)*step(u.y,.128));
      float ly=(u.y-.150)/.300,lx=.016+.098*ly-.012*sin(ly*3.1416);if(ly>0.&&ly<1.){float d=ax-lx;c=mix(c,mix(c,vec3(1.),.09),step(d,0.));t=max(t,on(abs(d)-.0010));s=max(s,on(abs(d-.0032)-.0016));t=max(t,on(max(abs(u.y-.372-(ax-.088)*.55)-.0010,abs(ax-.092)-.014))*step(d,.0));}}
    else s=rule(u.y,.105,.0016);} // a dress is seamed at the waist
  if(vG==17){s=wear.x<4.5?rule(u.y,.375-.10*ax,.0013):rule(u.x,0.,.0012);if((wear.x>2.5&&wear.x<3.5)||wear.x>5.5)s=max(s,rule(u.x,0.,.0013)*step(u.y,.375));}
  if(vG==20)t=rule(u.y,.156,.0010);
  if(vG==19&&wear.z>3.5){s=rule(ax,.0135,.0010);float k=mod(u.y,.062)-.031;c=mix(c,c*.62,on(abs(length(vec2(u.x,k))-.0045)-.0010));} // a buttoned front
  if(vG==19&&fract(floor(wear.z*.5+.01)*.5)>.25&&ax<.062){float d=abs(u.y-(.452-.092*(1.-pow(u.x/.062,2.))))/sqrt(1.+pow(47.9*u.x,2.));c=mix(c,matC[4]*(.72+.45*step(.4,fract((u.x+sign(u.x)*(u.y-.36)*.7)/.0085))),on(d-.0030));s=on(abs(d-.0036)-.0008);} // a chain
  if(vG==13){float hem=u.y-.048;
    if(wear.y>.5&&wear.y<1.5){vec3 thread=vec3(.80,.47,.16);float w=vn(u*vec2(26.,9.)+3.);
      c=mix(c,mix(c,vec3(.62,.72,.84),.42),smoothstep(.45,.85,w)*(exp(-pow((u.y-.62)/.16,2.))+.55*exp(-pow((u.y-.42)/.07,2.)))*step(ax,.11)); // worn pale on the thigh and the knee
      float tw=sin((u.x+u.y)*2600.);c*=1.+.07*tw*(1.-smoothstep(.0004,.0012,px));
      if(hem<.036)c=mix(c,mix(c,vec3(.66,.74,.84),.55),1.);s=on(abs(hem-.037)-.0014);
      t=max(stitch(u.y,ax-.1175),stitch(u.y,ax-.1235));t=max(t,stitch(u.x,hem-.006));
      c=mix(c,thread,t);t=0.;}
    else{t=0.;s=max(rule(ax,.1178,.0011),wear.y<2.5?0.:wear.y>3.5?0.:rule(ax,.0,.0012)*.6);}}
  if(vG==14&&fract(wear.z*.5)>.25){float v=u.y-.004-(u.x-.02)*.10;s=max(on(abs(u.x-.098-.30*(u.y-.02))-.0014),on(abs(u.x+.028-.3*u.y)-.0014)); // toe cap and heel
    float a=abs(fract((u.x-.55*u.y)/.030)-.5)*.030;float band=on(max(abs(v)-.017,abs(u.x-.030)-.040));c=mix(c,matC[2],band*on(a-.0062));}
  if(vG==15){s=rule(u.y,.0165,.0011);c=mix(c,c*.80,step(u.y,.0055));}
  if(vG==16){t=rule(u.y,.020,.0010);if(wear.x>3.5&&wear.x<4.5){c=mix(c,matC[4],border(vec2(u.x,u.y-.004),.030)*step(.004,u.y)*step(u.y,.036));t=0.;}}
  if(vG==23){float b=fract((u.y+u.x*.8)/.052);c=mix(c,mix(c,vec3(1.),.70),on((abs(b-.5)-.10)*.052));s=rule(u.y,.440,.0011);}
  if(vG==24){float k=fract(u.x/.0405);c=mix(c,c*.58,smoothstep(.80,.97,k)*(1.-smoothstep(.985,1.,k)*.4));t=rule(u.y,.018,.0010);}
  if(vG==18){float b=fract(u.y/.060);c=mix(c,mix(c,vec3(1.),.62),step(.68,b)*step(b,.82));}
  return mix(mix(c,dark,s*.85),pale,t*.55);}
void main(){vec3 n=normalize(vN),E=normalize(eye-vW),c=vC;if(dot(n,E)<0.&&vK<1.5) n=-n;
  float trim=0.;vec2 u=vU;px=max(length(fwidth(u))*.7,1e-5);
  if(vG>0){
    float near=1.-smoothstep(.0035,.010,px);
    if(near>0.){vec3 dx=dFdx(vW),dy=dFdy(vW),r1=cross(dy,n),r2=cross(n,dx);float det=dot(dx,r1),h=folds(u),hx=folds(u+dFdx(u))-h,hy=folds(u+dFdy(u))-h;
      vec3 g=(hx*r1+hy*r2)*sign(det)/max(abs(det),1e-12);float l=length(g);g*=min(l,.85)/max(l,1e-6);n=normalize(n-g*near);}
    vec3 gold=matC[4],sash=matC[2];float m=0.;
    float sewn=0.;if(vG>=10){vec3 c0=c;c=worn(c,u);sewn=length(c-c0);}
    if(vG==1){trim=step(u.y,.052);c=mix(c,mix(c,sash,.85),on(u.y-.046));m=border(vec2(u.x,u.y),.046);}
    else if(vG==2){if(u.y>.008&&u.y<.044&&u.x<.52)trim=1.,m=border(vec2(u.x,u.y-.008),.034);}
    else if(vG==3){float v=u.y-.150;if(v>-.004&&v<.040)trim=1.;if(v>0.&&v<.036){c=mix(c,sash,.85);m=border(vec2(u.x,v),.036);}}
    else if(vG==4){m=max(rule(u.x,.094,.0035),rule(u.x,.080,.0020));}
    else if(vG==5){float v=u.y+.055;m=v<.09?max(rule(v,.030,.0045),max(rule(v,.046,.0022),rule(v,.014,.0022))):0.;}
    else if(vG==6){float v=u.y;if(v>.012&&v<.040)m=border(vec2(u.x,v-.012),.028);m=max(m,rule(abs(u.x),.0,.0024)*step(.045,v)*step(v,.20));}
    else if(vG==7){vec2 q=u;float r=length(q),a=atan(q.x,q.y); // the crest on the back: an eight-petalled wheel
      float p=.040+.020*abs(cos(a*4.));m=max(rule(r,.074,.0032),on(abs(r-p)-.0026));m=max(m,on(r-.013));m=max(m,on(length(vec2((fract(a/6.28318*16.)-.5)*r*.3927,r-.086))-.0042));}
    float fold=0.,fd=1.-smoothstep(.0030,.0075,px);if(fd>0.){vec2 k=drawnFolds(u)*fd;fold=max(k.x,k.y);c=mix(c,c*vec3(.60,.58,.70),k.x*.80);c=mix(c,c*1.30+vec3(.034),k.y*.80);}
    c=mix(c,gold,m);trim=m>.02||trim>.5||fold>.02||sewn>.05?1.:0.;}
  float fine=length(fwidth(vO));vec3 h=(vO-headAt)/.98; // how much of the figure one pixel covers: far off, only the broad forms are left
  if(vK>.9&&fine<.012){float see=1.-smoothstep(.004,.012,fine);vec3 r=normalize(vR),F=formAt(vO,r);if(vG<0)F=vec3(vU,0.); // an ear brings its own light and dark
    vec3 dx=dFdx(vW),dy=dFdy(vW),r1=cross(dy,n),r2=cross(n,dx);float det=dot(dx,r1),hx=vG<0?0.:formAt(vO+dFdx(vO),r).x-F.x,hy=vG<0?0.:formAt(vO+dFdy(vO),r).x-F.x,deep_=h.y>.02&&abs(h.x)<.1?.0018:.0050;
    vec3 g=deep_*(hx*r1+hy*r2)*sign(det)/max(abs(det),1e-12);float l=length(g);g*=min(l,.55)/max(l,1e-6);n=normalize(n-g*see);
    float aw=max(fwidth(F.x)*.8,.012),dip=.26*smoothstep(.22-aw,.22+aw,-F.x)+.30*smoothstep(.52-aw,.52+aw,-F.x),bump=.42*smoothstep(.27-aw,.27+aw,F.x); // laid on in flat steps with clean edges, over a little of the soft form
    float flat_=h.y>.02?.72:.0,tone=F.x<0.?mix(F.x,-dip,flat_):mix(F.x,bump,flat_);c*=1.+see*(tone<0.?tone*vec3(.30,.50,.52):tone*vec3(.22,.19,.14));c=mix(c,c*vec3(1.12,.80,.76),F.y*see*.55);c=mix(c,mix(c,vec3(.60,.17,.17),.42),F.z*see);
    if(look.z>0.&&h.y>.02&&h.z>-.02&&h.y<.115){ // the beard thins out into the cheek, a stroke at a time
      float ex=abs(h.x),line=max(.048+.78*max(0.,.060-h.z),.0735-2.4*max(0.,ex-.0235)),up=h.y-line;vec2 st=strandAt(h);
      float hair=vn(vec2(st.x*95.,h.y*70.+st.x*20.))+.25*vn(vec2(st.x*230.,h.y*50.));float edge=smoothstep(.0,.03,h.z+.02);
      c=mix(c,mix(c,matC[5],.72),see*edge*smoothstep(0.,.10,hair*1.02-up/.0125-.18)*step(-.004,up)*look.z*(1.-F.z));c=mix(c,mix(c,matC[5],.22),see*edge*look.z*smoothstep(.020,.0,up)*(1.-F.z));}
  } else if(vK>.2&&vK<.3&&vU.x>.9){ // a blade of hair: dark where it leaves the head, its own tone, and a few finer hairs along it
    float v=vU.y,tone=vU.x-1.,see=1.-smoothstep(.002,.007,fine);c*=mix(.70,1.05,smoothstep(.0,.42,v))*(.78+.55*tone);c=mix(c,c*1.35+vec3(.045,.030,.024),smoothstep(.55,1.,v)*.5);
    vec3 a=normalize(vR);float g=vn(vec2(atan(a.x,a.z)*26.+tone*61.,v*2.+tone*9.));c*=1.+see*(g-.5)*.55;
  } else if(vK>.2&&vK<.3&&fine<.009){float see=1.-smoothstep(.0025,.009,fine);vec2 st=strandAt(h);float w=st.x*(h.y<.09&&h.z>.02?1.7:1.);
    float a=vn(vec2(w*34.,st.y*9.)),b=vn(vec2(w*92.+3.,st.y*16.)),v=a*.6+b*.4;c*=1.+see*(v-.5)*.9;c=mix(c,c*1.7+vec3(.075,.050,.038),see*smoothstep(.60,.78,v)*.85);
    vec3 side=normalize(cross(n,dFdx(vW)*.7+dFdy(vW)+1e-6));n=normalize(n+side*(b-.5)*.30*see);}
  oA=vec4(c,vK/32.); oN=vec4(n,id+trim*.25); /* a quarter over marks a trim: woven colour, so it is not inked round */ oP=vec4(vW,length(eye-vW));}`;
  const gSolid=program(SOLID_VS,G_FS,locs.solid), gSkin=program(SKIN_VS,CLOTH_FS,locs.skinned);
  const NO_SWAY=new Float32Array(24),NO_SHAPE=new Float32Array(12);
  const DEPTH_FS='void main(){}';
  const dSolid=program(SOLID_VS,DEPTH_FS,locs.solid), dSkin=program(SKIN_VS,DEPTH_FS,locs.skinned);
  // the drawn features of a face, as ink ribbons laid into the flat colour
  const gLine=program(`in vec2 corner; in vec3 a; in vec3 b; in float w; uniform mat4 vp; uniform vec2 res; uniform vec3 eye; out float vPx; out float vHalf;
void main(){vec4 pa=vp*vec4(a+normalize(eye-a)*.012,1.),pb=vp*vec4(b+normalize(eye-b)*.012,1.);
  if(pa.w<.05||pb.w<.05){gl_Position=vec4(2.,2.,2.,1.);return;}
  vec2 sa=pa.xy/pa.w*res,sb=pb.xy/pb.w*res,d=sb-sa;float l=length(d);vec2 dir=l>1e-4?d/l:vec2(1.,0.);
  vec4 p=mix(pa,pb,corner.x);float wd=w*clamp(1.9/pa.w,.22,1.5);vec2 off=vec2(-dir.y,dir.x)*corner.y*wd*.5+dir*(corner.x*2.-1.)*wd*.35;p.xy+=off/res*p.w;gl_Position=p;}`,
  `uniform vec3 ink; layout(location=0) out vec4 oA; layout(location=1) out vec4 oN; layout(location=2) out vec4 oP; void main(){oA=vec4(ink,5./32.);oN=vec4(0);oP=vec4(0);}`,{corner:0,a:1,b:2,w:3});
  const FULL='in vec2 corner; out vec2 uv; void main(){uv=corner;gl_Position=vec4(corner*2.-1.,0.,1.);}';
  const paint=program(FULL,`in vec2 uv; out vec4 o; ${NOISE}
uniform sampler2D gA,gN,gP; uniform highp sampler2DShadow sm; uniform mat4 lvp; uniform vec2 res; uniform float px; // px: pixels here for one pixel of a 1280-wide frame
uniform vec3 eye,cr,cu,cf; uniform vec2 tanf; uniform vec3 L; uniform float time,boil; uniform int kindOf; uniform float city,lift; uniform vec4 sun; // direction, size; city: whether the shot stands in one, and how far it has risen
uniform float wetRoof; uniform vec4 fireA,fireB; uniform vec3 set,sky0,sky1,sky2,sunC,ground,hill0,hill1,hill2,leafC,ink,shade,edgeC,paper,accent;
uniform float cut,deep,rim,gloss,line,taper,dots,hatch,off,brush,haze; uniform vec3 hit; uniform vec4 plate; // plate: with its last number 1, plain colour behind the figures instead of a sky; hit: an impact frame's centre on screen, and whether there is one
float dotsAt(vec2 p,float k,float cell,float ang){vec2 g=mat2(cos(ang),sin(ang),-sin(ang),cos(ang))*p/cell;float r=.66*sqrt(clamp(k,0.,1.));float d=length(fract(g)-.5),aa=1./cell;return 1.-smoothstep(r-aa,r+aa,d);}
float lum(vec3 c){return dot(c,vec3(.3,.59,.11));}
// thrown paint: blots of every size, each with its small satellites
float blots(vec2 q,float n,float seed){float m=0.;for(int i=0;i<3;i++){float z=n*pow(2.1,float(i));vec2 g=q*z,id=floor(g);float r=h1(id+seed+float(i)*31.);if(r<.72)continue;vec2 c=.5+.28*(vec2(h1(id+3.+seed),h1(id+8.+seed))-.5);vec2 v=fract(g)-c;float rad=(.10+.20*h1(id+5.))*(.8+.45*vn(vec2(atan(v.y,v.x)*2.2+r*9.,r*50.)));m=max(m,1.-smoothstep(rad-.012*z/n,rad,length(v)));}return m;}
// the open country past the floor: fields and long shadows, that thin into the light at the horizon
vec3 plainAt(vec3 d){vec3 c=mix(ground,sky2,.30+.65*exp(d.y*16.)*(.4+.6*haze)); if(city>.5)return c;
  float far=max(eye.y,.2)/max(-d.y,.0008),fade=smoothstep(5.,16.,far)*(1.-smoothstep(120.,420.,far)); vec2 w=eye.xz+d.xz*far;
  float a=fbm(w*.060+3.),b=fbm(w*.16+a*2.); c=mix(c,mix(c*mix(shade,vec3(1.),.55),leafC,.22),smoothstep(.50,.525,a)*.42*fade); c=mix(c,c*mix(shade,vec3(1.),.45),smoothstep(.60,.62,b)*.38*fade); c=mix(c,mix(c,sunC,.55),smoothstep(.36,.345,b)*.45*fade); return c;}
vec3 skyAt(vec3 d,vec2 p){
  float el=asin(clamp(d.y,-1.,1.)),az=atan(d.x,d.z);
  // the angle has to jump by a full turn somewhere: keep that behind the camera, or it draws a line down the sky
  float ca=atan(cf.x,cf.z); if(ca<-2.356)ca+=6.2831853; az=ca+mod(az-ca+3.14159265,6.2831853)-3.14159265; vec2 s=vec2(az,el);
  vec3 c=mix(mix(sky2,sky1,smoothstep(0.,.3,el)),sky0,smoothstep(.2,.95,el));
  float sd=sun.w>0.?acos(clamp(dot(d,sun.xyz),-1.,1.)):9.; vec2 q=p/px;
  if(kindOf==0){ // Agni: long swirls of cloud in flat bands, each with its brushed edge
    vec2 w=s*vec2(3.2,10.); float a=fbm(w*.8+vec2(time*.03,0.)); w+=2.2*vec2(a,fbm(w*.7+5.)); float f=fbm(w*.75);
    float k=smoothstep(.02,.16,el)*(1.-smoothstep(.75,1.2,el));
    c=mix(c,sunC*.72+sky2*.28,exp(-sd*sd*7.)*.75);
    vec3 lo=mix(c,sky0,.42),hi=mix(c,paper,.36);
    c=mix(c,lo,smoothstep(.52,.535,f)*k*.85); c=mix(c,hi,smoothstep(.62,.63,f)*k*.8);
    float e=fwidth(f)*1.4; c=mix(c,ink,(1.-smoothstep(e*.5,e*1.4,abs(f-.62)))*.5*k*vn(w*2.));
    c=mix(c,sunC,1.-smoothstep(sun.w-.003,sun.w,sd)); c=mix(c,sunC,(1.-smoothstep(.002,.004,abs(sd-sun.w*1.35)))*.55);
  } else if(kindOf==1){ // Chhaya: a cold moon behind torn cloud
    float f=fbm(s*vec2(2.4,6.)+vec2(time*.02,3.)); c=mix(c,sky0,smoothstep(.42,.6,f)*.75*smoothstep(-.02,.2,el));
    c+=sunC*.42*exp(-sd*4.5); float m=1.-smoothstep(sun.w*2.6-.003,sun.w*2.6,sd); c=mix(c,sunC*(.9+.1*vn(s*40.)),m*(1.-.75*smoothstep(.5,.56,f)));
  } else if(kindOf==2){ // Vira: a sunburst, and heaped white cloud on the horizon
    vec3 sx=normalize(cross(vec3(0,1,0),sun.w>0.?sun.xyz:cf)); vec3 sc=sun.w>0.?sun.xyz:normalize(cf+vec3(0,.2,0)); vec3 sy=cross(sc,sx);
    float an=atan(dot(d,sy),dot(d,sx)); float ray=smoothstep(-.06,.06,sin(an*13.+time*.25)); c=mix(c,mix(c,sunC,.34),ray*(1.-smoothstep(.2,1.5,acos(clamp(dot(d,sc),-1.,1.)))));
    c=mix(c,sunC,1.-smoothstep(sun.w*1.3-.004,sun.w*1.3,sd)); c+=sunC*.35*exp(-sd*6.);
    vec3 cd=vec3(normalize(d.xz+1e-5)*5.,el*11.); float top=.10+.20*pow(vn3(vec3(cd.xy*.46,1.)),1.5),b=el-top-.07*fbm3(cd)+.05; float cl=1.-smoothstep(0.,.006,b);
    float li=fbm3(cd+vec3(.35,.35,-.45)); c=mix(c,mix(mix(sky1,paper,.72),paper,smoothstep(.45,.47,li+el*.6)),cl*smoothstep(-.01,.0,el));
  } else if(kindOf==4){ // Sandhya: heaped cloud lit from the low sun, soft inside, gold on the edge, and shafts of light
    vec2 w=s*vec2(2.2,4.2)+vec2(time*.012,0.); float f=fbm(w+.7*fbm(w*1.7+3.)),g=fbm(w+vec2(-.10,.13)+.7*fbm((w+vec2(-.10,.13))*1.7+3.)); float k=smoothstep(.0,.12,el);
    c=mix(c,sunC,exp(-sd*sd*3.2)*.65); float cl=smoothstep(.46,.60,f)*k; vec3 body=mix(shade*.75+sky1*.28,sky1*.75+sunC*.25,clamp((f-g)*4.+.45,0.,1.)); c=mix(c,body,cl*.92); c=mix(c,sunC,smoothstep(.44,.49,f)*(1.-smoothstep(.49,.55,f))*k*.8*exp(-sd*.9));
    c=mix(c,sunC,1.-smoothstep(sun.w-.004,sun.w+.006,sd)); if(sun.w>0.){vec3 sx=normalize(cross(vec3(0,1,0),sun.xyz)),sy=cross(sun.xyz,sx);float an=atan(dot(d,sy),dot(d,sx));c+=sunC*.20*smoothstep(.45,.75,vn(vec2(an*7.+time*.05,2.)))*exp(-sd*1.3);}
  } else if(kindOf==5){ // Nagari: washes of warm colour let run into wet paper, with cloud drawn over them in loops of coloured line
    vec3 w=vec3(normalize(d.xz+1e-5)*1.9,el*3.4)+vec3(0.,0.,time*.010); float a=fbm3(w*1.1+2.),f=fbm3(w+1.1*vec3(a,fbm3(w*1.3+7.),a)); float g=exp(-sd*sd*1.5);
    c=mix(c,paper,.80*g); c=mix(c,mix(sky1,hill2,.35),smoothstep(.50,.53,f)*.42*(1.-.7*g)); c=mix(c,paper,smoothstep(.40,.36,f)*.55); c=mix(c,mix(sky0,hill1,.25),smoothstep(.60,.63,f)*.38*(1.-g));
    float e=fwidth(f)*1.3,ln=1.-smoothstep(e*.4,e*1.3,min(abs(f-.515),min(abs(f-.615),abs(f-.385)))); c=mix(c,mix(hill1,hill2,.4),ln*.55*smoothstep(.25,.6,vn3(w*5.)));
    c=mix(c,mix(sunC,vec3(1.),.4),1.-smoothstep(sun.w-.003,sun.w+.003,sd));
  } else { // Rangoli: slabs of colour at an angle, dots swelling toward the horizon
    float b=s.x*1.3+s.y*1.5,i=floor(b*2.2),r=h1(vec2(i,3.)); float lift=(r-.5)*.34; c=mix(mix(sky2,sky1,smoothstep(.0,.26,el+lift*.6)),sky0,smoothstep(.22,.8,el+lift));
    c=mix(c,sky2,dotsAt(q,clamp(.75-el*1.7-lift,0.,1.),9.,.4)*.9*step(0.,el)); c=mix(c,sky0*.8,dotsAt(q+3.,smoothstep(.35,1.,el)*.6,7.,1.1));
    float m=1.-smoothstep(sun.w*1.6-.003,sun.w*1.6,sd); c=mix(c,mix(sunC,sky1,dotsAt(q,smoothstep(.1,-.12,dot(d-sun.xyz,cu))*.55,7.,.2)),m);
    c=mix(c,hill1,blots(s*1.1,1.9,1.)*smoothstep(.45,.55,fbm(s*2.))*step(0.,el)); c=mix(c,sky0,blots(s*1.1+4.,2.3,7.)*smoothstep(.45,.55,fbm(s*2.+5.))*step(0.,el)); c=mix(c,paper,blots(s*1.1+9.,3.6,3.)*smoothstep(.5,.55,fbm(s*2.+8.))*step(0.,el));
    vec2 w=mat2(.94,.34,-.34,.94)*q; c=mix(c,paper,step(.93,vn(vec2(w.x*.006,floor(w.y/3.))))*step(0.,el)*.8);
  }
  // ranges on the skyline, the far one paler, so the set stands in a wide country
  if(city>.5){for(int i=0;i<3;i++){float fi=float(i),nn=160.-fi*36.,x=(az/6.2831853+.5)*nn+fi*.37,id=mod(floor(x),nn),fr=abs(fract(x)-.5),r=h1(vec2(id,fi*7.+1.)),r2=h1(vec2(id,fi*7.+4.));
    float t=(.035+.05*fi*-.35+.13*pow(r,2.2)+.10*vn3(vec3(normalize(d.xz+1e-5)*2.2,fi*5.)))*(fr<.18+.14*r2?1.:fr<.40?.80:.55); if(r2>.7)t+=.012*(1.-smoothstep(0.,.03,fr))*2.;
    if(el<t){vec3 m=mix(mix(hill1,hill2,.75-.3*fi),sky2,mix(.35,.86-.13*fi,haze)); vec2 gq=vec2(fract(x)*7.,el*260.); m=mix(m,m*mix(hill1,vec3(1.),.45),step(.6,fract(gq.y))*step(.5,fract(gq.x))*.5*step(0.,el)); m=mix(m,sky2,.7*exp(-max(el,0.)*30.));
      c=mix(m,mix(ink,m,.62),(1.-smoothstep(.0006,.0018,t-el))*.7);}}}
  else { // four ranges, each cut into lit and shaded faces, with mist lying between them; snow on the far one, trees on the near one
    float toSun=sun.w>0.?sign(sin(atan(sun.x,sun.z)-az)):1.;
    for(int i=0;i<4;i++){float fi=float(i),z=i==0?3.4:i==1?6.5:i==2?10.5:15.,r=0.,a=.5;vec2 v=vec2(az*z+fi*9.,fi*3.);for(int k=0;k<4;k++){r+=a*(1.-abs(2.*vn(v)-1.));v=v*2.07+3.;a*=.5;}
      float t=i==0?.075+.200*pow(r,1.25):i==1?.030+.150*pow(r,1.35):i==2?.012+.095*pow(r,1.4):.050*pow(r,1.45);
      if(i==3){float tr=az*230.,id=floor(tr),w=abs(fract(tr)-.5)*2.;t+=(.004+.010*h1(vec2(id,2.))*smoothstep(.35,.6,vn(vec2(az*22.,4.))+.15))*(1.-w*w);}
      if(el<t&&d.y>-.002){float dp=(t-el)*z,x=az*z*2.6+dp*.85,n0=vn(vec2(x,dp*.8+fi*5.))*.7+vn(vec2(x*2.3,dp*2.+fi*5.))*.3,n1=vn(vec2(x+.22,dp*.8+fi*5.))*.7+vn(vec2(x*2.3+.5,dp*2.+fi*5.))*.3;
        float face=(n0-n1)*toSun+.015,lit=smoothstep(-.008,.008,face),far=1.-fi/3.; vec3 b=mix(mix(hill0,hill1,.65),hill2,far*far*.9+.08*far);
        if(i==3)b=mix(b,leafC*.8,.45),lit*=step(.5,vn(vec2(az*160.,el*300.)));
        vec3 m=mix(b*mix(shade,vec3(1.),.35+.35*far),mix(b,sunC,.26),lit); m=mix(m,mix(m,ink,.30),smoothstep(.035,.055,abs(face))*(1.-lit)*.6*brush);
        if(i==0){float sn=smoothstep(.0,.010,el-.118-(n0-.5)*.085);m=mix(m,mix(mix(paper,sky1,.45),mix(paper,sunC,.18),lit),sn*.9);}
        m=mix(m,sky2,haze*(i==0?.52:i==1?.36:i==2?.20:.06)); if(dots>0.)m=mix(m,sky1,dotsAt(q,.5*exp(-el*14.),6.,.3));
        c=mix(m,mix(ink,m,.30+.45*far),(1.-smoothstep(.0008,.0024,t-el))*(i==3?.35:.7));if(i==3)c=mix(c,sky2,haze*.8*exp(-max(el,0.)*95.));}
      if(i<3&&d.y>-.002){float foot=i==0?.105:i==1?.062:.030,wisp=fbm(vec2(az*9.+fi*4.+time*.02,el*46.)); c=mix(c,mix(sky2,sunC,.12),haze*.92*(1.-smoothstep(foot*.35,foot*1.5,el+(wisp-.5)*foot*1.5)));}}}
  if(kindOf==1){ // ink on the wind: long black ribbons that stream across the sky and tear at their ends
    vec2 w=q/720.*vec2(1.,-1.); w+=.16*vec2(fbm(w*2.2+time*.10),fbm(w*2.2+9.-time*.08)); float v=w.y*5.+w.x*1.6+1.1*fbm(w*vec2(1.6,2.6)+vec2(-time*.35,0.)); float rb=abs(fract(v)-.5)*2.,th=.80+.16*vn(vec2(w.x*6.-time*1.4,floor(v)*7.)),tear=vn(vec2(w.x*34.-time*5.,v*16.));
    float on=smoothstep(.45,.62,fbm(w*1.5+vec2(-time*.2,4.))),m=smoothstep(th,th+.02,rb-.10*tear)*on; float ed=smoothstep(th-.05,th,rb-.10*tear)*on; c=mix(c,accent*.25+edgeC*.45,ed*.5*step(0.,d.y)); c=mix(c,ink,m*step(0.,d.y));}
  if(d.y<0.&&city<.5){c=plainAt(d);} // past the floor the ground runs on
  return c;}
float shadowAt(vec3 w,vec3 n){vec4 q=lvp*vec4(w+n*.035+L*.02,1.);vec3 c=q.xyz*.5+.5;if(any(lessThan(c,vec3(0)))||any(greaterThan(c,vec3(1))))return 1.;
  float s=0.;for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++)s+=texture(sm,vec3(c.xy+vec2(i,j)*1.2/${SHADOW}.,c.z-.0008));return s/9.;}
// lines ruled every per metres, wd wide, that fade before they crowd into a grey: mpp is the metres one pixel covers
float ruled(float x,float per,float wd,float mpp){float d=abs(fract(x/per+.5)-.5)*per,w=max(wd,mpp*.9);return (1.-smoothstep(w*.5,w*.5+mpp*.9,d))*smoothstep(2.6,7.,per/mpp);}
// a paved roof: courses of worn stone laid with staggered joints. x the stone's own tone, y the joint, z a crack, w how bare its middle is
// the light of a fire on what stands near it, in two flat steps with a brushed edge
float firelit(vec3 w,vec3 n,vec4 F,float wob){if(F.w<=0.)return 0.;vec3 v=F.xyz-w;float d=length(v),flick=1.+.10*(h1(vec2(boil,F.x))-.5),f=F.w*flick*(1.-d/(3.4*sqrt(F.w)))*(.35+.65*max(dot(n,v/max(d,.001)),0.))+wob*.06;return smoothstep(.16,.19,f)*.42+smoothstep(.40,.43,f)*.58;}
vec4 pavedAt(vec2 q,float mpp){float row=floor(q.y/.62),r0=h1(vec2(row,2.)),len=.86+.5*h1(vec2(row,5.)),u=q.x/len+r0,cell=floor(u);
  vec2 g=vec2((u-cell)*len,q.y-row*.62),e=vec2(min(g.x,len-g.x),min(g.y,.62-g.y))+(vn(q*9.)-.5)*.018; float corner=length(max(vec2(.045)-e,0.)),edge=min(min(e.x,e.y),.045-corner),fine=1.-smoothstep(.05,.22,mpp);
  float r=h1(vec2(cell*3.+.5,row)),j=(1.-smoothstep(.008,.008+max(.006,mpp*1.2),edge))*fine; float cr1=abs(vn(q*3.1+r*40.)-.5+(vn(q*13.)-.5)*.16);
  return vec4(r,j,(1.-smoothstep(.006,.006+max(.010,mpp),cr1))*step(.80,h1(vec2(cell,row+9.)))*fine,smoothstep(.02,.16,edge));}
// what a puddle at w shows: whatever stands in the way of the mirrored look, found in the picture itself, or the sky
vec3 mirrorAt(vec3 w,vec3 R,vec2 p){for(int i=0;i<26;i++){float t=.05*pow(1.235,float(i)); vec3 v=w+R*t-eye; float z=dot(v,cf); if(z<.05)break; vec2 s=vec2(dot(v,cr)/(z*tanf.x),dot(v,cu)/(z*tanf.y))*.5+.5; if(any(lessThan(s,vec2(0.)))||any(greaterThan(s,vec2(1.))))break;
    ivec2 a=ivec2(s*res);vec4 H=texelFetch(gP,a,0);float far=length(v);if(H.w>0.&&H.w<far&&H.w>far-.10-t*.30&&H.y>.03&&H.w<40.)return texelFetch(gA,a,0).rgb*mix(shade,vec3(1.),.45);}
  vec3 d=normalize(vec3(R.x,max(R.y,.02),R.z)); return mix(mix(hill1,hill2,.5),skyAt(d,p),smoothstep(.10,.22,d.y+(vn(vec2(atan(d.x,-d.z)*26.,1.))-.5)*.16));}
// the city: pigment by distance, each tower its own mix, with its floors, arches, friezes and ribs drawn on in line
vec3 cityAt(vec4 A,vec3 n,vec4 P,vec2 f,float ws,out vec3 lineC,out float glow){float far=P.w,mpp=far*2.*tanf.y/res.y,id=A.r*255.,ty=floor(A.g*8.+.5),hf=A.b,s1=h1(vec2(id,3.7)),s2=h1(vec2(id,9.1)),s3=h1(vec2(id,17.3)); glow=0.;
  float t=clamp(log(max(far,22.)/22.)/log(17.),0.,1.); t=clamp(t+(s2-.5)*.20,0.,1.);
  vec3 b=t<.42?mix(hill0,hill1,smoothstep(.12,.42,t)):mix(hill1,hill2,smoothstep(.42,.80,t)); float nr=1.-smoothstep(.25,.62,t);
  b=mix(b,leafC,step(.70,s1)*nr*.92); b=mix(b,set,step(s1,.16)*(.75*nr+.25)); b=mix(b,hill0,step(.84,s3)*.45*smoothstep(.3,.6,t)); b*=.90+.22*s2;
  bool roof=abs(n.y)>.72; vec2 q=vec2(dot(P.xz,normalize(vec2(-n.z,n.x)+1e-5)),P.y-lift); q+=.30*(vec2(vn(q*.33+id),vn(q*.33+id+9.))-.5)*smoothstep(.9,.1,mpp); // no ruler: every line wavers
  float l=dot(n,L)*.5+.5,lit=smoothstep(cut-.03,cut+.03,l+(ws-.5)*.22); vec3 hi=mix(b*1.12,sunC,.20+.16*hf),sd=mix(mix(b*shade*1.35,b*.72,.35),b*mix(vec3(.90,.66,.74),sky1,.25),smoothstep(.25,.65,t)); vec3 c=mix(sd,hi,lit*.85+.15*ws);
  lineC=mix(mix(b*.30,ink,.35),b*vec3(.80,.46,.52),smoothstep(.2,.7,t)); float ln=0.,win=0.,fl=ty==2.?1.5:3.3,bay=ty==1.?2.2:ty==4.?4.2:2.4+1.2*s3;
  if(roof){ln=.6*max(ruled(P.x+P.z*.2,3.1,.10,mpp),ruled(P.z-P.x*.2,3.1,.10,mpp)); c=mix(c,mix(b,sunC,.45),.55);if(ty==7.){c=mix(hill1,sky2,.35);}}
  else if(ty<5.5&&abs(A.g*8.-ty)>.12){ // plain stone, or a dome laid in courses of tile
    if(A.g*8.<ty){vec3 tile=mix(b,s3>.62?accent:s3>.3?leafC:set,.50); c=mix(tile*mix(shade,vec3(1.),.30),mix(tile,sunC,.25+.2*hf),lit*.85+.15*ws); ln=max(ln,.55*ruled(q.y,1.3,.08,mpp));}
    else {float per=ty==2.?1.5:1.65,yy=fract(q.y/per),n0=floor(q.y/per),seen=smoothstep(3.,8.,per/mpp); // courses of stone: each its own tone, shaded under its lip, every other one with a carved boss
      c=mix(c,mix(b,sunC,.45),.08+.14*lit); c*=1.+(h1(vec2(id,n0))-.5)*.16*seen; c=mix(c,mix(sd,ink,.2),seen*(ty==2.?.75:.45)*step(ty==2.?.68:.82,yy)); ln=max(ln,.7*ruled(q.y,per,.09,mpp));
      float wide=ty==2.?.9:1.65,z=length(vec2((fract(q.x/wide+n0*.5)-.5)*wide,(yy-.42)*per)),w3=max(.04,mpp*.8); if(ty!=2.&&mod(n0,5.)<.5)ln=max(ln,.6*seen*smoothstep(1.5,3.5,per/mpp/5.)*(1.-smoothstep(w3,w3*2.,abs(z-.30))));}
    float hs=(f.x*.75+f.y)/6.5+(ws-.5)*3.; ln=max(ln,(1.-lit)*.5*nr*smoothstep(.62,.80,abs(fract(hs)-.5)*2.)*step(.35,vn(f/22.)));
  } else if(ty<5.5){ float floorN=floor(q.y/fl),cell=floor(q.x/bay); vec2 g=vec2(fract(q.x/bay)-.5,fract(q.y/fl))*vec2(bay,fl);
    ln=max(ln,.75*ruled(q.y,fl,.12,mpp)); if(ty==3.||s2>.78) ln=max(ln,.7*ruled(q.x+bay*.5,bay,.11,mpp));
    bool band=mod(floorN+floor(s1*7.),7.)<.5; float see=smoothstep(3.,8.,fl/mpp);
    // the wall is carved, not painted: a window is sunk into it, so what shows through the opening shifts with the eye and the sun
    vec3 T=normalize(vec3(-n.z,0.,n.x)+1e-5),V=normalize(P.xyz-eye); vec2 look=vec2(dot(V,T),V.y)/max(-dot(V,n),.22),sunw=vec2(dot(L,T),L.y)/max(dot(L,n),.12); float facing=step(.02,dot(L,n)),fine=smoothstep(7.,18.,fl/mpp);
    vec3 raised=mix(c,mix(b,sunC,.45),.38+.22*lit),sunk=mix(sd,ink,.34); float lw=max(.05,mpp*.9);
    if(ty!=2.){ // the ledge at each floor and the shade it throws
      float dropY=clamp(.42*sunw.y,.25,1.3)*facing+.35*(1.-facing); c=mix(c,mix(c,sd,.80),see*step(fl-dropY,g.y)*.8); c=mix(c,raised,see*step(g.y,.24)); ln=max(ln,.8*fine*(1.-smoothstep(lw,lw*2.,abs(g.y-.24))));}
    if(band&&ty!=2.){ // a carved band, one of three: a lattice of diamonds, a row of lotus petals, or a chain of discs
      float how=floor(s1*31.),per=mod(how,3.)<.5?2.2:mod(how,3.)<1.5?1.3:1.9,cx=fract(q.x/per)-.5,yy=(g.y-.24)/(fl-.5)-.5,sdv; vec2 e=vec2(cx*per,yy*(fl-.5));
      if(mod(how,3.)<.5)sdv=abs(e.x)/per+abs(yy)-.46; else if(mod(how,3.)<1.5)sdv=max(abs(e.x)/per*2.-pow(clamp(.5-yy,0.,1.),.55)*.98,-.5-yy); else sdv=length(e)/per-.44;
      float in_=smoothstep(.03,-.03,sdv),core=smoothstep(.03,-.03,sdv+.20); vec3 tint=mix(b,s3>.5?accent:leafC,.55); c=mix(c,sunk,.45*see*(1.-in_)*step(abs(yy),.5)); c=mix(c,mix(tint*mix(shade,vec3(1.),.45),tint,lit),.8*see*in_);
      float bevel=clamp((abs(sdv+.10)<.10?1.:0.)*sign(e.x*sunw.x+e.y*max(sunw.y,.4)+1e-4),-1.,1.); c=mix(c,bevel>0.?mix(tint,sunC,.55):sunk,abs(bevel)*.55*fine); c=mix(c,raised,.8*core*fine);
      ln=max(ln,see*max(1.-smoothstep(.03,.06+mpp/per,abs(sdv)),fine*.7*(1.-smoothstep(.02,.05+mpp/per,abs(sdv+.20))))*.85);
    } else if(ty!=2.){float ww=bay*(.22+.08*s3),hh=fl*.56-(ty==4.||s3>.45?ww:0.),cusp=ty==4.||s3>.45?1.:0.,D=.62; vec2 w0=vec2(g.x,g.y-fl*.20);
#define OPEN(v) (cusp>.5&&(v).y>hh?ww-length((v)-vec2(0.,hh)):min(ww-abs((v).x),min((v).y,hh-(v).y+(cusp>.5?9.:0.))))
      float o0=OPEN(w0),in_=step(0.,o0); vec2 w1=w0+look*D; float o1=OPEN(w1); float r=h1(vec2(cell+id*3.,floorN)); win=in_*see;
      // the frame round it, the sill under it, and the shade the frame throws on the wall
      vec2 wf=w0+sunw*.16*facing; float frame=step(-.20,o0)*(1.-in_),sill=step(abs(w0.x),ww+.34)*step(-.30,w0.y)*step(w0.y,-.02); c=mix(c,mix(c,sd,.75),see*facing*step(-.22,OPEN(wf))*(1.-in_)*.8);
      c=mix(c,raised,fine*max(frame,sill)); ln=max(ln,fine*.75*max((1.-smoothstep(lw*.6,lw*1.6,abs(o0+.20)))*step(-.05,w0.y),sill*(1.-smoothstep(lw*.6,lw*1.6,abs(w0.y+.30))))); ln=max(ln,see*.8*(1.-smoothstep(lw*.6,lw*1.7,abs(o0))));
      // through the opening: the thickness of the wall, or the window at the back of it
      vec3 side=w1.y<0.?mix(raised,sunC,.18*lit):w1.y>hh&&abs(w1.x)<ww*.8?mix(sunk,ink,.35):sign(w1.x)*sunw.x<0.?mix(c,raised,.7*facing):sunk;
      float bars=max(1.-smoothstep(.05,.05+lw,abs(w1.x)),1.-smoothstep(.05,.05+lw,abs(w1.y-hh*.62))),jali=step(.80,h1(vec2(cell*3.+id,floorN+5.)));
      if(jali>.5)bars=max(1.-smoothstep(.05,.05+lw,abs(fract((w1.x+w1.y)/.42)-.5)*.42),1.-smoothstep(.05,.05+lw,abs(fract((w1.x-w1.y)/.42)-.5)*.42));
      vec3 pane=r>.90?mix(sunC,paper,.5):mix(sunk,ink,.30+.25*clamp((w1.y)/fl*2.,0.,1.)); pane=mix(pane,r>.9?mix(sd,sunC,.3):mix(sd,b,.4),bars*fine*.85); if(r<.9&&facing>.5&&OPEN(w1+sunw*D)>0.)pane=mix(pane,mix(b,sunC,.4),.45*lit);
      c=mix(c,mix(mix(sunk,pane,.8),o1>0.?pane:side,fine),win*.94); ln=max(ln,fine*in_*.55*(1.-smoothstep(lw*.5,lw*1.5,abs(o1)))); glow=win*step(.90,r)*step(0.,o1)*.25;
    } else { // a temple's courses: a niche in every other block, each under its own small arch
      vec2 e=vec2((fract(q.x/1.6+floorN*.5)-.5)*1.6,g.y); float o0=e.y>.78?.40-length(e-vec2(0.,.78)):min(.40-abs(e.x),e.y-.22),in_=step(0.,o0); vec2 e1=e+look*.3; float o1=e1.y>.78?.40-length(e1-vec2(0.,.78)):min(.40-abs(e1.x),e1.y-.22);
      c=mix(c,mix(c,sd,.8),see*step(fl-.32,g.y)*.8); c=mix(c,raised,see*max(step(g.y,.16),step(-.16,o0)*(1.-in_)*fine)); c=mix(c,o1>0.?sunk:e1.y<.22?raised:sd,.85*in_*see); ln=max(ln,.7*see*(1.-smoothstep(lw*.6,lw*1.6,abs(o0)))); }
    float hs=(f.x*.75+f.y)/6.5+(ws-.5)*3.; ln=max(ln,(1.-lit)*.55*nr*smoothstep(.62,.80,abs(fract(hs)-.5)*2.)*step(.35,vn(f/22.))); // hatching on the side away from the sun
  } else if(ty==6.) c=lineC;
  c=mix(c,lineC,ln*(1.-.45*smoothstep(.5,1.,t)));
  float air=haze*(.80*smoothstep(.45,1.05,t)+.42*smoothstep(.12,.5,t)*pow(1.-hf,2.2)); c=mix(c,mix(sky2,hill2,.18),clamp(air,0.,.93)); lineC=mix(lineC,sky2,clamp(air*.8,0.,.9)); glow*=1.-air; if(dots>0.) c=mix(c,c*mix(shade,vec3(1.),.3),dotsAt(f,(1.-lit)*.5+.25*(1.-hf),6.,.5)*dots); return c;}
float dist(vec4 p){return p.w>0.?p.w:500.;}
// the contour at a point: how strongly a line belongs there. It is found where depth, figure or colour changes
float contour(vec2 p){ivec2 m=ivec2(res)-1,q=clamp(ivec2(p),ivec2(0),m);vec4 P0=texelFetch(gP,q,0),N0=texelFetch(gN,q,0),A0=texelFetch(gA,q,0);float k0=P0.w>0.?floor(A0.a*32.+.5):A0.a>0.?5.:31.;
  if(k0>4.5&&k0<5.5) return 0.;
  float d0=dist(P0),near=clamp(5.5/d0,.3,1.25),swell=1.-taper*.8*smoothstep(.3,.75,vn(p/px/38.+boil*.13));
  float r=max(line*px*near*swell*.5,.5),e=0.;
  for(int i=0;i<12;i++){float a=float(i)*.5236;vec2 dv=vec2(cos(a),sin(a));ivec2 s=clamp(ivec2(p+dv*r),ivec2(0),m);
    vec4 P1=texelFetch(gP,s,0),N1=texelFetch(gN,s,0),A1=texelFetch(gA,s,0);float k1=P1.w>0.?floor(A1.a*32.+.5):A1.a>0.?5.:31.;if(k1>4.5&&k1<5.5)continue;
    if(k0>30.&&k1>11.5&&k1<12.5) continue; // a city's outline is drawn on the city, in its own colour
    if((k0>1.5&&k0<2.5&&k1>30.)||(k1>1.5&&k1<2.5&&k0>30.))continue; // the ground runs on, so its edge is not drawn
    float d1=dist(P1),dn=min(d0,d1); bool fig=k0<1.5||k1<1.5;
    if(abs(d1-d0)>(fig?.10+.02*dn:.35+.07*dn)) e=max(e,fig?1.:(k0>11.5&&k0<12.5)?1.-.6*smoothstep(40.,420.,dn):(dn>60.?0.:.8));
    else if(k0<1.5&&k1<1.5&&abs(N0.w-N1.w)>.5) e=1.;
    ivec2 h=clamp(ivec2(p+dv*r*.45),ivec2(0),m);vec4 N2=texelFetch(gN,h,0),A2=texelFetch(gA,h,0);float k2=A2.a>0.||k0>1.5?floor(A2.a*32.+.5):texelFetch(gP,h,0).w>0.?0.:31.;
    bool painted=A0.a*32.>.12&&abs(A0.a-A2.a)*32.<.1; // strands of hair and the forms of skin are painted, not outlined
    if(k0<1.5&&k2<1.5&&!painted&&abs(fract(N0.w)-.25)>.1&&abs(fract(N2.w)-.25)>.1&&length(A2.rgb-A0.rgb)>.09) e=max(e,.9);
    if((k0>9.5||k0<1.5)&&(k2==k0||max(k0,k2)<1.5)&&dot(N0.xyz,N2.xyz)<(k0<1.5?.1:.5)) e=max(e,k0<1.5?.8:.6);}
  return e;}
void main(){vec2 p=gl_FragCoord.xy; ivec2 q=ivec2(p); vec4 A=texelFetch(gA,q,0),N=texelFetch(gN,q,0),P=texelFetch(gP,q,0); float k=floor(A.a*32.+.5);
  vec2 nd=uv*2.-1.; vec3 d=normalize(cf+cr*nd.x*tanf.x+cu*nd.y*tanf.y); vec2 f=p/px; float glow=0.; vec3 c; bool flatC=k>4.5&&k<5.5,bg=P.w<=0.&&!flatC;
  if(hit.z>.5){ // an impact frame: two colours and a burst
    vec2 v=nd-hit.xy;v.x*=res.x/res.y;float r=length(v),a=atan(v.y,v.x);float n=vn(vec2(a*26.,boil*3.))*.7+.3*vn(vec2(a*90.,boil));
    float ray=step(.62-.30*smoothstep(.15,1.6,r),n)*smoothstep(.10,.34,r+.2*n); c=mix(paper,ink,ray);
    if(!bg&&k<1.5){float t=step(cut+.06,dot(N.xyz,L)*.5+.5);c=mix(ink,accent,t);} else if(!bg&&k>7.5&&k<12.) c=mix(c,ink,.85);
    if(flatC) c=lum(A.rgb)>.5?paper:ink;
    o=vec4(c,0.);return;}
  vec3 lineC=ink; bool town=k>11.5&&k<12.5;
  float wet=kindOf==5?1.:0.,ws=fbm(f/60.+k*3.);
  if(wet>.5&&(town||bg)){ // watercolour sits a little beside its drawing: the colour is looked up a few pixels away from the line
    ivec2 q2=clamp(ivec2(p+(vec2(3.2,-2.4)+5.*(vec2(vn(f/34.),vn(f/34.+50.))-.5))*px),ivec2(0),ivec2(res)-1); vec4 A2=texelFetch(gA,q2,0),P2=texelFetch(gP,q2,0); float k2=P2.w>0.?floor(A2.a*32.+.5):A2.a>0.?5.:31.;
    if(k2>11.5&&k2<12.5){c=cityAt(A2,texelFetch(gN,q2,0).xyz,P2,f,ws,lineC,glow);} else {c=skyAt(d,p); if(town){vec3 z;float z2;cityAt(A,N.xyz,P,f,ws,lineC,z2);}}
  } else if(town){c=cityAt(A,N.xyz,P,f,ws,lineC,glow);}
  else if(bg){c=skyAt(d,p);}
  else if(flatC){c=A.rgb; glow=max(0.,lum(A.rgb)-.6)*.5;}
  else {vec3 n=N.xyz,E=normalize(eye-P.xyz),base=A.rgb; float sh=shadowAt(P.xyz,n),wob=(fbm(f/7.)-.5)*brush*(k>.5&&k<1.5?.30:1.),l=dot(n,L)*.5+.5; // the edge of a shadow runs clean over skin
    bool land=k>13.5; if(k<1.5||(k>9.5&&k<12.)||land){ // figures, wood and set pieces, and the houses and stones close by (14 stone, 15 wood)
      if(land&&k<14.5){ // stone weathers: moss where it faces up, a stain of damp, and hairline cracks
        float m0=fbm(P.xz*2.6+P.y*1.7),m1=vn(P.xz*17.+P.y*13.); base*=.88+.26*fbm(vec2(P.x+P.z,P.y)*3.3+7.); base=mix(base,mix(leafC,ground,.18)*(.80+.30*m1),smoothstep(.0,.05,n.y*.62+m0*.80+(m1-.5)*.16-.98)*.85);
        float cr_=abs(fbm(vec2(P.x-P.z,P.y*1.4+P.x*.3)*1.9+3.)-.5);base=mix(base,base*mix(shade,ink,.4),(1.-smoothstep(.002,.007,cr_))*.50*smoothstep(26.,9.,P.w)*step(.60,vn(P.xz*1.7+P.y*2.+9.)));}
      else if(land){float along=abs(n.y)>.7?P.x+P.z:P.y;base*=.90+.20*vn(vec2((P.x+P.z)*21.,along*2.3));} // the grain of the wood
      float bare=k>.5&&k<1.5?.38:1.,cl=l+wob*.10,soft=bare<1.?.017:.012,lit=smoothstep(cut-soft,cut+soft,cl)*smoothstep(.35,.6,sh+wob*.15);
      vec3 sd=mix(base*shade*1.25,shade*.45,.14); float dk=min(l,mix(cut-.13,1.,smoothstep(.3,.6,sh)));
      if(land)sd=mix(sd,base*mix(shade,vec3(1.),.30),.72);else if(kindOf==5&&k>9.5)sd=mix(sd,mix(base,hill0,.45)*.92,.80); float dp=1.-smoothstep(cut-.30,cut-.30+.26*deep+.02,dk+wob*.12);
      bool woven=abs(fract(N.w)-.25)<.1;if(woven)sd=mix(sd,base*mix(shade,vec3(1.),.45),.7);
      if(hatch>0.&&!woven){float hl=fract((f.x*.8+f.y)/5.5+wob*.3),w=hatch*.75*bare*(land?.45:1.)*(1.-smoothstep(cut-.34,cut-.02,dk));sd=mix(sd,mix(sd,ink,.85),smoothstep(1.-w-.12,1.-w+.02,hl));}
      sd=mix(sd,ink,dp*min(1.,deep*1.1)*bare); if(bare<1.){ // skin out of the light keeps its shape: light thrown back from the far side picks out one plane, the rest falls away
        vec3 F=normalize(vec3(-L.x,.10,-L.z)*.75+E*.85+cu*.18); float turn=dot(n,F)+wob*.08,pl=smoothstep(.55,.63,turn),top_=smoothstep(.90,.95,turn),low=smoothstep(.45,.37,turn);
        vec3 a0=base*mix(shade,vec3(1.),.50),a1=mix(base*mix(shade,vec3(1.),.66),edgeC*base,.16),a2=mix(base*mix(shade,vec3(1.),.84),edgeC*base,.34);
        vec3 t3=mix(mix(a0,a1,pl),a2,top_*.75);t3=mix(t3,a0*mix(shade,vec3(1.),.45),low*.6);t3=mix(t3,mix(ground,base,.5)*base*1.5,.30*smoothstep(-.15,-.75,n.y)); // and a little comes up off the ground
        sd=mix(sd,t3,.86);}
      vec3 hi=mix(base,min(base*1.18+.03,vec3(1.)),smoothstep(.86,.88,cl));
      c=mix(sd,hi,lit); if(bare<1.)c=mix(c,base*vec3(1.02,.72,.62),.34*lit*(1.-smoothstep(cut+.02,cut+.05,cl))); // blood under the skin, where light turns to shade
      if(bare<1.){ // skin holds a soft sheen where it turns to the light, and gathers shade where something stands close over it
        vec3 H=normalize(L+E);float s=pow(max(dot(n,H),0.),22.);c=mix(c,min(base*1.28+edgeC*.16,vec3(1.)),smoothstep(.45,.75,s+wob*.12)*.60*lit);
        float occ=0.,reach=.055/P.w/tanf.y*res.y*.5;for(int i=0;i<22;i++){float a=float(i)*2.399+h1(p)*.6,q3=reach*sqrt((float(i)+.7)/22.);vec4 P1=texelFetch(gP,clamp(ivec2(p+vec2(cos(a),sin(a))*q3),ivec2(0),ivec2(res)-1),0);if(P1.w>0.){vec3 v=P1.xyz-P.xyz;float dl=length(v);occ+=max(0.,dot(n,v)/max(dl,1e-4)-.18)*smoothstep(.13,.04,dl);}}
        c=mix(c,c*mix(shade,vec3(1.),.30)*.80,smoothstep(.10,.34,occ/22.)*.75);
        vec2 up_=normalize(vec2(dot(L,cr),max(dot(L,cu),.0))*.55+vec2(0.,1.));float mp=1./P.w/tanf.y*res.y*.5,hs=0.; // hair just above throws its own shape on the skin, clean as a cut-out
        for(int i=1;i<5;i++){vec2 s0=p+up_*mp*.0052*float(i),sd_=vec2(-up_.y,up_.x)*mp*.0011;float both=1.;for(int j=-1;j<2;j+=2){ivec2 at=clamp(ivec2(s0+sd_*float(j)),ivec2(0),ivec2(res)-1);float a1=texelFetch(gA,at,0).a*32.;vec4 P1=texelFetch(gP,at,0);both*=a1>.12&&a1<.45&&P1.w>0.&&P1.w<P.w+.01&&P.w-P1.w<.09?1.:0.;}hs=max(hs,both);} // a single stray hair throws none
        c=mix(c,c*mix(shade,vec3(1.),.42)*.90,hs*mix(.45,.85,lit));}
      if(dots>0.&&lit>.5) c=mix(c,sd,dotsAt(f,(cut+.20-l)/.20*dots,6.,.52));
      if(A.a*32.>.12&&A.a*32.<.45){float v=dot(n,normalize(cu*.80+E*.62)),z=.03*sin(atan(n.x,n.z)*22.)+.02*sin(atan(n.x,n.z)*9.);c=mix(c,mix(base,edgeC,.42),smoothstep(.885,.895,v+z)*(1.-smoothstep(.955,.965,v-z))*max(lit,.30));} // the ring of light on hair, fainter in the shade
      if(gloss>0.&&k<1.5&&!(A.a*32.>.12&&A.a*32.<.45)){vec3 R=reflect(-E,n);float s=smoothstep(.965,.975,dot(R,L)),b=smoothstep(.80,.83,dot(R,normalize(L*vec3(-.6,1.,-.6)+cr*.3)));c=mix(c,vec3(1.),s*gloss*sh);c=mix(c,mix(c,sky1,.5),b*gloss*.3);glow+=s*gloss*.7;}
      if(k<1.5&&rim>0.){vec2 lv=vec2(dot(L,cr),dot(L,cu));lv/=max(length(lv),.2);float w=rim*px*clamp(5./P.w,.35,1.4)*(.75+.5*vn(f/26.)); // the lit edge, the same width all along
        float in_=0.;for(int i=1;i<4;i++)in_=max(in_,dist(texelFetch(gP,clamp(ivec2(p-lv*w*.5*float(i)),ivec2(0),ivec2(res)-1),0)));if(in_>P.w+.22)w*=.3; // a strap thinner than its lit edge keeps most of its own colour
        ivec2 at=clamp(ivec2(p+lv*(w+line*px*.5)),ivec2(0),ivec2(res)-1);float d1=dist(texelFetch(gP,at,0)),k1=texelFetch(gA,at,0).a*32.;if(d1>P.w+.22&&!(k1>4.5&&k1<5.5)){c=mix(c,edgeC,.92);glow+=.35;}}
      if(k>9.5){float f2=fbm(P.xz*3.+P.y*4.);c*=1.+(f2-.5)*brush*.5;}
      if(fireA.w+fireB.w>0.){float fl=min(1.,firelit(P.xyz,n,fireA,wob)+firelit(P.xyz,n,fireB,wob));c=mix(c,min(c*vec3(1.30,1.02,.78)+base*vec3(.62,.30,.06),vec3(1.)),fl*.62);}
      if(k>10.5&&!land&&n.y>.95&&abs(P.y)<.004){ // the floor of a roof
        float mpp=P.w*2.*tanf.y/res.y/max(abs(E.y),.10); vec4 st=pavedAt(P.xz,mpp); float lit2=smoothstep(.35,.6,sh+wob*.15),old=fbm(P.xz*.7+4.);
        c*=1.+(st.x-.5)*.30; c=mix(c,c*mix(hill1,vec3(1.),.45)*1.25,step(.72,st.x)*.55); c=mix(c,min(c*1.14+.015,vec3(1.)),st.w*smoothstep(.45,.6,vn(P.xz*5.+st.x*20.))*.5*lit2);
        c=mix(c,c*mix(shade,vec3(1.),.35),smoothstep(.52,.62,old)*.40); c=mix(c,mix(c*shade,ink,.35),max(st.y*.85,st.z*.7));
        if(wetRoof>0.){float m=fbm(P.xz*vec2(.42,.55)+11.)+(vn(P.xz*3.)-.5)*.05-st.y*.012,w=smoothstep(.0,.012,m-(.66-.14*wetRoof)),rimw=smoothstep(-.035,0.,m-(.66-.14*wetRoof));
          c=mix(c,c*mix(shade,vec3(1.),.35),rimw*.7); if(w>0.){vec2 rp=vec2(vn(P.xz*7.+vec2(boil*.13,0.)),vn(P.xz*7.+vec2(5.,boil*.11)))-.5; vec3 R=reflect(-E,normalize(vec3(rp.x*.035,1.,rp.y*.035))); float fr=.42+.50*pow(1.-clamp(E.y,0.,1.),3.);
            vec3 m2=mirrorAt(P.xyz,R,p); c=mix(c,mix(c*.55,m2,fr),w); float ripple=vn(vec2(dot(P.xz,cr.xz)*2.2,dot(P.xz,normalize(cf.xz))*17.+time*.8)),spark_=smoothstep(.955,.995,dot(R,L))*smoothstep(.56,.62,ripple); c=mix(c,sunC,spark_*w*lit2*.85); glow+=spark_*w*lit2*.06; }}}
    } else if(k>12.5){ // leaves and grass close by: three flat tones of their own colour, no line round each blade
      float cl=l+wob*.12,lit=smoothstep(cut-.03,cut+.03,cl)*smoothstep(.35,.6,sh+wob*.2); vec3 sd=mix(base*mix(shade,vec3(1.),.22),ink,deep*.45*(1.-smoothstep(cut-.25,cut,cl))); c=mix(sd,mix(base,sunC,.10),lit); c=mix(c,mix(base,sunC,.42),smoothstep(.80,.83,cl)*lit);
      if(dots>0.)c=mix(c,sd,dotsAt(f,(cut+.2-l)/.3*dots,6.,.5)*lit); c=mix(c,sky2,haze*.45*smoothstep(8.,40.,P.w));
    } else if(k<2.5){ // the floor: the ground colour in broad strokes, and the figures' cast shadows
      float s=fbm(P.xz*vec2(.55,1.9)),s2=fbm(P.xz*vec2(2.6,7.)+3.); c=ground; c=mix(c,c*shade*1.35,smoothstep(.55,.58,s)*.34*(.4+brush)); c=mix(c,mix(c,paper,.30),smoothstep(.64,.67,s2)*.6*brush);
      float dk=1.-smoothstep(.35,.6,sh+wob*.2); vec3 sd=mix(ground*shade*.85,ink,.25+.6*deep); if(dots>0.) sd=mix(sd,ground*shade,1.-dotsAt(f,.62,6.,.5)); c=mix(c,sd,dk*.9);
      if(kindOf==3){float dk2=dk*.8;c=mix(c,hill2,blots(P.xz*.32,1.3,2.)*(1.-dk2));c=mix(c,hill1,blots(P.xz*.32+7.,1.7,5.)*(1.-dk2));c=mix(c,sky0,blots(P.xz*.32+3.,2.6,11.)*.0);c=mix(c,hill2,dotsAt(f,smoothstep(3.,16.,P.w)*.55,6.,.5));}
      vec3 fd=normalize(P.xyz-eye);c=mix(c,plainAt(fd),smoothstep(4.,15.,P.w));
    } else if(k<3.5){c=mix(base,sky2,.25*haze); vec2 g=vec2(abs(n.x)>.5?P.z:P.x,P.y)*vec2(1.3,1.6),i=floor(g),r=fract(g);float w=step(.25,r.x)*step(r.x,.75)*step(.3,r.y)*step(r.y,.8)*step(.7,h1(i));c=mix(c,accent*.5+sunC*.5,w);glow+=w*.5;}
    else if(k<8.5){float cl=l+wob*.2,lit=smoothstep(cut-.02,cut+.02,cl);vec3 b=leafC;c=mix(b*shade*1.2,b,lit);c=mix(c,mix(b,sunC,.4),smoothstep(.80,.82,cl));c=mix(c,ink,deep*.8*(1.-smoothstep(cut-.3,cut-.05,cl)));
      if(dots>0.)c=mix(c,b*shade,dotsAt(f,(cut+.2-l)/.3*dots,6.,.5)*lit); c=mix(c,sky2,haze*.35*smoothstep(6.,24.,P.w));}
    else { // mountains: nearer ones darker, brushed down the slope, mist at the foot
      float dd=smoothstep(7.,30.,P.w)*2.; vec3 b=dd<1.?mix(hill0,hill1,dd):mix(hill1,hill2,dd-1.); float al=abs(n.x)>abs(n.z)?P.z:P.x;
      float st=fbm(vec2(al*2.1+P.y*.35,P.y*.6+al*.2)),lit=smoothstep(cut-.03,cut+.03,l+(st-.5)*.5*(.4+brush)); vec3 sd=mix(b*shade*1.15,ink,deep*.55); c=mix(sd,mix(b,sunC,.16),lit);
      c=mix(c,mix(c,ink,.5),smoothstep(.66,.69,st)*.55*brush); if(dots>0.)c=mix(c,sd,dotsAt(f,(1.-lit)*.3+.25*(1.-smoothstep(0.,5.,P.y)),7.,.3)*dots);
      c=mix(c,sky2,haze*(.75*exp(-max(P.y,0.)*.75)+.25*smoothstep(10.,40.,P.w)));}
    c*=1.+(fbm(f/3.)-.5)*brush*.16; }
  if(wet>.5&&(town||bg)){ // pigment: it pools and thins across a wash, settles in the grain of the paper, and leaves flecks of it bare
    float w1=fbm(f/150.+3.),gr=vn(f/1.7)*.6+vn(f/3.9+7.)*.4; c=mix(c,c*c*1.12,smoothstep(.45,.75,w1)*.40); c=mix(c,mix(c,paper,.45),smoothstep(.50,.28,w1)*.55); c*=1.+(gr-.5)*.17; if(town)c=mix(c,paper,smoothstep(.87,.90,vn(f/vec2(13.,5.)+31.))*.35);}
  if(bg&&plate.w>.5){c=plate.rgb;glow=0.;}
  if(off>0.){float o2=off*px;c=mix(c,vec3(1.,.12,.48),contour(p+vec2(o2,-o2*.6))*.85);c=mix(c,vec3(.1,.86,1.),contour(p-vec2(o2,-o2*.6))*.85);}
  float e=contour(p)*(k>12.5&&k<13.5?.45:1.); float dn=dist(P); if(town)c=mix(c,lineC,e*.9);else c=mix(c,mix(ink,sky2,haze*.6*smoothstep(9.,34.,k<1.5?0.:min(dn,60.))),e); glow*=1.-e;
  o=vec4(c,glow);}`,{corner:0});
  // the trail: u runs from the blade (0) back along its arc (1); v from the hand (0) past the tip (1.3)
  const trail=program(`in vec3 pos; in vec3 uvs; uniform mat4 vp; out vec3 vU; out float vD; uniform vec3 eye; void main(){vU=uvs;vD=length(eye-pos);gl_Position=vp*vec4(pos,1.);}`,
  `in vec3 vU; in float vD; uniform sampler2D gP; uniform vec3 core,body_,outer,ink; uniform int how; uniform float time,boil,px; layout(location=0) out vec4 o; ${NOISE}
void main(){float u=vU.x,v=vU.y,s=vU.z; vec4 P=texelFetch(gP,ivec2(gl_FragCoord.xy),0); if(P.w>0.&&P.w<vD-.12) discard;
  float a=0.; vec3 c=body_; float glow=0.;
  float wide=pow(1.-u,.8)*s; // the crescent: widest at the blade, a point at its tail
  if(how==10){ // fire: tongues that rise and tear off, pale at the heart
    float h=v,t=time*1.6+s*3.; float x=u+(vn(vec2(h*2.6-t*1.7,s*9.))-.5)*.75*h+(vn(vec2(h*6.-t*3.,s*5.+u))-.5)*.30*h; float w=.52*pow(max(1.-h,0.),.62)*smoothstep(-.06,.16,h)*(1.+.25*sin(t*5.+s)); float tongue=(fbm(vec2(u*3.4+s*7.,h*2.2-t*2.2))-.5)*1.15*smoothstep(.1,.8,h);
    float m=1.-abs(x)/max(w,.001)+tongue; if(m<=0.||h>.99) discard; float heat=m*1.05+(1.-h)*.55-.35; c=heat>.92?core:heat>.44?body_:outer; a=smoothstep(0.,.10,m);
  } else if(how==9){ // a puff of dust: a ragged painted cloud, light on top, that thins out from its edge as it ages
    float age=fract(s),seed=floor(s);vec2 q=vec2(u,v);float n=fbm(q*1.7+seed*3.1+vec2(0.,-age*.8)),n2=vn(q*5.+seed*7.+floor(boil*.5)*.3),m=1.-length(q)+(n-.5)*1.15+(n2-.5)*.22-age*.55;
    if(m<=0.) discard; float t=v*.55+(n-.5)*1.3+.12; c=mix(outer,body_,smoothstep(-.04,.04,t)); c=mix(c,core,smoothstep(.30,.40,t)*.55);
    a=smoothstep(0.,.16,m)*(1.-age)*.78*smoothstep(0.,.05,age); if(P.w>0.) a*=smoothstep(-.12,.16,P.w-vD);
  } else if(how==0){ // flame: tongues that lick outward and back along the arc, in flat tones with an ink edge
    float n=fbm(vec2(u*5.+boil*.35,v*3.2)),n2=vn(vec2(u*15.+boil*.7,v*2.)); float top=1.+.26*wide*(n*1.5-.35)+.12*wide*n2,low=1.-.62*wide*(1.-.35*n);
    float m=min(top-v,v-low); if(m<0.) discard; float h=m/max(top-low,.01)*2.; float fl=fbm(vec2(v*13.+n*2.,u*2.5+boil*.2));
    float heat=h*1.15+(1.-u)*.35+(fl-.5)*.9; c=heat>.98?core:heat>.52?body_:outer; a=1.; if(m<.022) c=ink; glow=heat>.98?.8:heat>.52?.5:.25;
    if(abs(fl-.5)<.025&&heat<.98) c=mix(c,ink,.55);
  } else if(how==1){ // cut: a white crescent as thin as the edge, a red one under it, black round both
    float low=1.-.30*wide,m=min(1.03-v,v-low); if(m<0.) discard; float t=(v-low)/max(1.03-low,.01); c=t>.55?core:body_; a=1.; if(m<.016||abs(t-.55)<.05) c=ink; float br=vn(vec2(v*60.,u*3.+boil)); if(u>.35&&br<(u-.35)*1.3) discard; glow=t>.55?.35:.1;
  } else if(how==2){ // beam: a thin white line of light, and behind it a fan drawn in fine strokes that run along the arc
    float e=exp(-pow((v-.975)/(.022+.034*wide),2.)),fan=smoothstep(1.02,.95,v)*smoothstep(1.-.80*wide,1.,v),
      st=vn(vec2(v*46.,u*1.3+s*3.))*.62+vn(vec2(v*105.,u*2.2+boil*.2))*.38,line=smoothstep(.30+.38*u,.52+.38*u,st);
    c=mix(mix(outer,body_,fan),core,e*(1.-.5*u)); a=clamp(e*(1.-.45*u)+fan*(.15+.62*line)*(1.-.55*u),0.,1.)*smoothstep(0.,.2,wide);
    a*=smoothstep(.7,2.4,vD); // a cut that passes the lens must not white out the shot
  } else { // print: solid slabs, then dots, each a step apart
    float low=1.-.6*wide; if(v<low||v>1.12) discard; float st=floor(u*7.)/7.,t=(v-low)/(1.12-low); vec2 g=gl_FragCoord.xy/px/8.;g=mat2(.88,.47,-.47,.88)*g;float d=length(fract(g)-.5);
    c=t>.72?core:t>.36?body_:outer; a=step(d,.72*sqrt(clamp(1.25-st*1.1,0.,1.))); if(st<.3) a=1.; glow=.2*a; if(abs(t-.72)<.03||abs(t-.36)<.025||t<.03||t>.97) c=ink; }
  if(a<=.003) discard; o=vec4(c*a,how==2?a*.75:a); o.a=clamp(o.a,0.,1.); if(how==2) o.rgb*=1.1; gl_FragDepth=0.; }`,{pos:0,uvs:1});
  const blur=program(FULL,`in vec2 uv; out vec4 o; uniform sampler2D src; uniform vec2 step_; uniform float first; void main(){vec4 s=vec4(0);float t=0.;for(int i=-6;i<=6;i++){float w=exp(-float(i*i)/14.);vec4 c=texture(src,uv+step_*float(i));if(first>.5){float l=max(c.r,max(c.g,c.b));c.rgb*=c.a+smoothstep(.95,1.,l)*.06;}s+=c*w;t+=w;}o=s/t;}`,{corner:0});
  const lens=program(FULL,`in vec2 uv; out vec4 o; uniform sampler2D src,glowT,gP; uniform vec2 res; uniform float bloom,grain,edge,off,focus,time,boil,px,alone; uniform int kindOf; uniform vec3 accent,edgeC,paper; ${NOISE}
vec3 at(vec2 u){return texture(src,u).rgb;}
void main(){vec2 u=uv; float d=texture(gP,u).w; d=d>0.?d:80.; float far=smoothstep(1.5,14.,abs(d-focus)); vec3 c=at(u); if(alone>.5){o=vec4(c,1.);return;} // the figures alone: no lens over them
  if(off>0.){vec2 s=vec2(off*1.1*far*px,0.)/res;c=vec3(at(u+s).r,c.g,at(u-s).b);}
  // drifting specks: embers, rain, bright paper, sparks
  vec2 f=uv*vec2(res.x/res.y,1.); 
  if(kindOf==0||kindOf==2||kindOf>=4&&kindOf<6){for(int i=0;i<2;i++){float z=9.+float(i)*6.;vec2 g=f*z+vec2(-time*(.5+.3*float(i)),-time*(1.+.4*float(i)));vec2 id=floor(g);float r=h1(id+float(i)*17.);if(r>(kindOf==0?.86:.94)){vec2 q=fract(g)-.5-.3*vec2(sin(time*2.+r*90.),cos(time*1.7+r*50.));float s=.035+.05*h1(id+4.);float m=1.-smoothstep(s*.7,s,length(q*vec2(1.,.7)));c=mix(c,kindOf!=2?mix(kindOf>=4?paper:accent,vec3(1.,.85,.5),h1(id+9.)):edgeC,m*.9);}}}
  if(kindOf==1){vec2 g=vec2(f.x*46.+f.y*9.,f.y*2.6+time*7.);vec2 id=floor(g);g.y+=h1(vec2(id.x,1.))*7.;id=floor(g);float r=h1(id);float m=step(.93,r)*smoothstep(.12,.03,abs(fract(g.x)-.5))*smoothstep(0.,.3,fract(g.y))*smoothstep(1.,.6,fract(g.y));c=mix(c,paper,m*.28);}
  c+=texture(glowT,uv).rgb*bloom*1.5; vec2 v=uv-.5; c*=1.-edge*smoothstep(.25,.85,length(v*vec2(1.1,1.)))*.9;
  c+=(h1(gl_FragCoord.xy+mod(boil,50.)*7.)-.5)*grain*.16; o=vec4(c,1.);}`,{corner:0});
  const quadVAO=gl.createVertexArray();gl.bindVertexArray(quadVAO);const qb=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,qb);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([0,0,1,0,1,1,0,0,1,1,0,1]),gl.STATIC_DRAW);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);
  const lineVAO=gl.createVertexArray();gl.bindVertexArray(lineVAO);const lc=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,lc);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([0,-1,1,-1,1,1,0,-1,1,1,0,1]),gl.STATIC_DRAW);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);
  const lb=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,lb);[[1,3,0],[2,3,12],[3,1,24]].forEach(([l,s,o])=>{gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,s,gl.FLOAT,false,36,o);gl.vertexAttribDivisor(l,1)});
  const trVAO=gl.createVertexArray();gl.bindVertexArray(trVAO);const tb=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,tb);[[0,3,0],[1,3,12]].forEach(([l,s,o])=>{gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,s,gl.FLOAT,false,24,o)});gl.bindVertexArray(null);
  function tex(w,h,inf,fmt,type,filter){const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,inf,w,h,0,fmt,type,null);for(const k of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,k,filter);for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,gl.CLAMP_TO_EDGE);return t}
  function target(ts,depth,w,h){const f=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,f);ts.forEach((t,i)=>gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0+i,gl.TEXTURE_2D,t,0));gl.drawBuffers(ts.length?ts.map((_,i)=>gl.COLOR_ATTACHMENT0+i):[gl.NONE]);
    let rb=null;if(depth){rb=gl.createRenderbuffer();gl.bindRenderbuffer(gl.RENDERBUFFER,rb);gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT24,w,h);gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,rb)}
    if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw new Error('this GPU cannot hold the style layers');return {f,rb}}
  const smT=tex(SHADOW,SHADOW,gl.DEPTH_COMPONENT24,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_FUNC,gl.LEQUAL);
  const smF=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,smF);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,smT,0);gl.drawBuffers([gl.NONE]);gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  // the city stands still, so it is sent to the GPU once
  const stillVAO=gl.createVertexArray(),stillBuf=gl.createBuffer();let stillFor=null;
  const cityVAO=gl.createVertexArray(),cityBuf=gl.createBuffer();let cityFor=null;
  let B=null;
  function buffers(w,h){if(B&&B.w===w&&B.h===h)return B;if(B){for(const t of B.tex)gl.deleteTexture(t);for(const f of B.fb){gl.deleteFramebuffer(f.f);if(f.rb)gl.deleteRenderbuffer(f.rb)}}
    const A=tex(w,h,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,gl.NEAREST),N=tex(w,h,gl.RGBA16F,gl.RGBA,gl.HALF_FLOAT,gl.NEAREST),P=tex(w,h,gl.RGBA32F,gl.RGBA,gl.FLOAT,gl.NEAREST),C=tex(w,h,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,gl.LINEAR),bw=Math.max(1,w>>2),bh=Math.max(1,h>>2),b0=tex(bw,bh,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,gl.LINEAR),b1=tex(bw,bh,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,gl.LINEAR);
    const g=target([A,N,P],true,w,h),c=target([C]),x=target([b0]),y=target([b1]);return B={w,h,bw,bh,A,N,P,C,b0,b1,g,c,x,y,tex:[A,N,P,C,b0,b1],fb:[g,c,x,y]}}
  const mul=(a,b)=>{const o=new Float32Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+r]*b[c*4+k];o[c*4+r]=s}return o};
  const norm=v=>{const l=Math.hypot(...v)||1;return v.map(x=>x/l)},cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  function lightView(L,at,r){const z=L,x=norm(cross([0,1,0],z)),y=cross(z,x),e=at.map((v,i)=>v+z[i]*30);
    const v=[x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,e),-dot(y,e),-dot(z,e),1];return mul([1/r,0,0,0,0,1/r,0,0,0,0,-2/60,0,0,0,-1,1],v)}
  const SKY={agni:0,chhaya:1,vira:2,rangoli:3,sandhya:4,nagari:5},HOW={flame:0,cut:1,beam:2,print:3};
  function draw(o){const S=o.style,D=S.dials,ss=o.ss||1,w=Math.round(o.W*ss),h=Math.round(o.H*ss),b=buffers(w,h),px=w/1280;
    const lvp=lightView(o.light,o.focus,o.reach||9),set=(p,m)=>{for(const [k,v] of Object.entries(m)){const l=p.u[k];if(l===undefined)continue;if(typeof v==='number')gl.uniform1f(l,v);else if(v.length===2)gl.uniform2fv(l,v);else if(v.length===3)gl.uniform3fv(l,v);else if(v.length===4)gl.uniform4fv(l,v);else gl.uniformMatrix4fv(l,false,v)}},
      bind=(p,m)=>{let i=0;for(const [k,t] of Object.entries(m)){gl.activeTexture(gl.TEXTURE0+i);gl.bindTexture(gl.TEXTURE_2D,t);if(p.u[k]!==undefined)gl.uniform1i(p.u[k],i);i++}gl.activeTexture(gl.TEXTURE0)};
    gl.bindVertexArray(o.solidVAO);gl.bindBuffer(gl.ARRAY_BUFFER,o.solidBuf);gl.bufferData(gl.ARRAY_BUFFER,o.tris,gl.DYNAMIC_DRAW);const nT=o.tris.length/10;
    const bodies=(p,m)=>{for(const f of o.bodies){set(p,{vp:m,id:f.id});gl.uniform4fv(p.u.bones,f.bones);gl.uniform3fv(p.u.sway,f.sway||NO_SWAY);set(p,{hip:f.hip||[0,0,0,0],thighs:f.thighs||[0,0,0,0],drape:f.drape||[0,0,0,0],rack:f.rack||[0,0]});if(p.u.look!==undefined)gl.uniform4fv(p.u.shape,f.rest.shape||NO_SHAPE),set(p,{headAt:f.rest.head,chestAt:f.rest.chest,look:f.rest.look,feel:f.rest.feel,wear:f.rest.wear||[0,0,0]});if(p.u.matC!==undefined)gl.uniform3fv(p.u.matC,f.mats);gl.bindVertexArray(f.vao);gl.drawElements(gl.TRIANGLES,f.count,f.type,0)}};
    gl.disable(gl.BLEND);gl.disable(gl.CULL_FACE);gl.enable(gl.DEPTH_TEST);gl.depthMask(true);gl.depthFunc(gl.LEQUAL);
    if(o.still&&stillFor!==o.still){stillFor=o.still;gl.bindVertexArray(stillVAO);gl.bindBuffer(gl.ARRAY_BUFFER,stillBuf);gl.bufferData(gl.ARRAY_BUFFER,o.still,gl.STATIC_DRAW);[[locs.solid.pos,3,0],[locs.solid.nrm,3,12],[locs.solid.col,3,24],[locs.solid.kind,1,36]].forEach(([l,s,q])=>{if(l<0)return;gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,s,gl.FLOAT,false,40,q)})}
    const blow=[...(o.wind||[1.2,.5]),o.t],stills=()=>{if(o.still){gl.bindVertexArray(stillVAO);gl.drawArrays(gl.TRIANGLES,0,o.still.length/10)}};
    if(o.city&&cityFor!==o.city){cityFor=o.city;gl.bindVertexArray(cityVAO);gl.bindBuffer(gl.ARRAY_BUFFER,cityBuf);gl.bufferData(gl.ARRAY_BUFFER,o.city,gl.STATIC_DRAW);[[locs.solid.pos,3,0],[locs.solid.nrm,3,12],[locs.solid.col,3,24],[locs.solid.kind,1,36]].forEach(([l,s,q])=>{if(l<0)return;gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,s,gl.FLOAT,false,40,q)})}
    // 1. shadows. The floor casts none, so only what stands on it is drawn
    gl.bindFramebuffer(gl.FRAMEBUFFER,smF);gl.viewport(0,0,SHADOW,SHADOW);gl.clear(gl.DEPTH_BUFFER_BIT);gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1.5,3);
    gl.useProgram(dSolid.p);set(dSolid,{vp:lvp,lift:0,blow});gl.bindVertexArray(o.solidVAO);gl.drawArrays(gl.TRIANGLES,0,nT);stills();gl.useProgram(dSkin.p);bodies(dSkin,lvp);gl.disable(gl.POLYGON_OFFSET_FILL);
    // 2. flat colour, facing and depth
    gl.bindFramebuffer(gl.FRAMEBUFFER,b.g.f);gl.viewport(0,0,w,h);for(let i=0;i<3;i++)gl.clearBufferfv(gl.COLOR,i,[0,0,0,0]);gl.clear(gl.DEPTH_BUFFER_BIT);
    gl.useProgram(gSolid.p);set(gSolid,{vp:o.vp,eye:o.cam.eye,id:0,boil:o.boil,lift:0,blow});gl.bindVertexArray(o.solidVAO);gl.drawArrays(gl.TRIANGLES,0,nT);stills();if(o.city){set(gSolid,{lift:o.cityLift||0});gl.bindVertexArray(cityVAO);gl.drawArrays(gl.TRIANGLES,0,o.city.length/10)}
    gl.useProgram(gSkin.p);set(gSkin,{eye:o.cam.eye,boil:o.boil});bodies(gSkin,o.vp);
    if(o.lines.length){gl.useProgram(gLine.p);set(gLine,{vp:o.vp,res:[w/2,h/2],eye:o.cam.eye,ink:hex(S.ink)});const L=o.lines.slice();for(let i=6;i<L.length;i+=9)L[i]*=px;gl.bindVertexArray(lineVAO);gl.bindBuffer(gl.ARRAY_BUFFER,lb);gl.bufferData(gl.ARRAY_BUFFER,L,gl.DYNAMIC_DRAW);gl.drawArraysInstanced(gl.TRIANGLES,0,6,L.length/9)}
    // 3. the painting
    const f=norm(o.cam.look.map((v,i)=>v-o.cam.eye[i])),r=norm(cross(f,[0,1,0])),u=cross(r,f),tf=Math.tan(o.cam.fov*Math.PI/360);
    gl.bindFramebuffer(gl.FRAMEBUFFER,b.c.f);gl.disable(gl.DEPTH_TEST);gl.useProgram(paint.p);bind(paint,{gA:b.A,gN:b.N,gP:b.P,sm:smT});
    set(paint,{lvp,wetRoof:o.wet||0,fireA:(o.fires||[])[0]||[0,0,0,0],fireB:(o.fires||[])[1]||[0,0,0,0],city:o.city?1:0,lift:o.cityLift||0,set:hex(S.set),res:[w,h],px,eye:o.cam.eye,cr:r,cu:u,cf:f,tanf:[tf*o.W/o.H,tf],L:o.light,time:o.t,boil:o.boil,sun:o.sun||[0,1,0,0],hit:o.impact?[o.impact[0],o.impact[1],1]:[0,0,0],plate:o.plate?[...o.plate,1]:[0,0,0,0],
      sky0:hex(S.sky[0]),sky1:hex(S.sky[1]),sky2:hex(S.sky[2]),sunC:hex(S.sun),ground:hex(S.ground),hill0:hex(S.hills[0]),hill1:hex(S.hills[1]),hill2:hex(S.hills[2]),leafC:hex(S.leaves),ink:hex(S.ink),shade:hex(S.shade),edgeC:hex(S.edge_light),paper:hex(S.paper),accent:hex(S.accent),
      cut:D.cut,deep:D.deep,rim:D.rim,gloss:D.gloss,line:D.line,taper:D.taper,dots:D.dots,hatch:D.hatch,off:D.off,brush:D.brush,haze:D.haze});
    const sky=SKY[S.name]===undefined?0:SKY[S.name];gl.uniform1i(paint.u.kindOf,sky);gl.bindVertexArray(quadVAO);gl.drawArrays(gl.TRIANGLES,0,6);
    // 4. sword trails
    if(o.trails.length&&!o.impact){gl.useProgram(trail.p);bind(trail,{gP:b.P});set(trail,{vp:o.vp,eye:o.cam.eye,core:hex(S.trail[0]),body_:hex(S.trail[1]),outer:hex(S.trail[2]),ink:hex(S.ink),time:o.t,boil:o.boil,px});gl.uniform1i(trail.u.how,HOW[S.trail_kind]||0);
      gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);gl.bindVertexArray(trVAO);gl.bindBuffer(gl.ARRAY_BUFFER,tb);for(const q of o.trails){gl.bufferData(gl.ARRAY_BUFFER,q,gl.DYNAMIC_DRAW);gl.drawArrays(gl.TRIANGLES,0,q.length/6)}gl.disable(gl.BLEND)}
    if(o.puffs&&o.puffs.length&&!o.impact){const g=hex(S.ground),mix3=(a,b,k)=>a.map((v,i)=>v+(b[i]-v)*k);gl.useProgram(trail.p);bind(trail,{gP:b.P});set(trail,{vp:o.vp,eye:o.cam.eye,core:mix3(g,hex(S.paper),.62),body_:mix3(g,hex(S.paper),.34),outer:mix3(g,hex(S.shade),.38),ink:hex(S.ink),time:o.t,boil:o.boil,px});gl.uniform1i(trail.u.how,9);
      gl.enable(gl.BLEND);gl.blendFuncSeparate(gl.ONE,gl.ONE_MINUS_SRC_ALPHA,gl.ZERO,gl.ONE_MINUS_SRC_ALPHA);gl.bindVertexArray(trVAO);gl.bindBuffer(gl.ARRAY_BUFFER,tb);gl.bufferData(gl.ARRAY_BUFFER,o.puffs,gl.DYNAMIC_DRAW);gl.drawArrays(gl.TRIANGLES,0,o.puffs.length/6);gl.disable(gl.BLEND)}
    if(o.flames&&o.flames.length&&!o.impact){gl.useProgram(trail.p);bind(trail,{gP:b.P});set(trail,{vp:o.vp,eye:o.cam.eye,core:hex(S.trail[0]),body_:hex(S.trail[1]),outer:hex(S.trail[2]),ink:hex(S.ink),time:Math.floor(o.t*12)/12,boil:o.boil,px});gl.uniform1i(trail.u.how,10);
      gl.enable(gl.BLEND);gl.blendColor(0,0,0,.42);gl.blendFuncSeparate(gl.ONE,gl.ONE_MINUS_SRC_ALPHA,gl.CONSTANT_ALPHA,gl.ONE_MINUS_SRC_ALPHA);gl.bindVertexArray(trVAO);gl.bindBuffer(gl.ARRAY_BUFFER,tb);gl.bufferData(gl.ARRAY_BUFFER,o.flames,gl.DYNAMIC_DRAW);gl.drawArrays(gl.TRIANGLES,0,o.flames.length/6);gl.disable(gl.BLEND)}
    // 5. the lens
    const pass=(to,src,step,first)=>{gl.bindFramebuffer(gl.FRAMEBUFFER,to);gl.viewport(0,0,b.bw,b.bh);gl.useProgram(blur.p);bind(blur,{src});set(blur,{step_:step,first});gl.bindVertexArray(quadVAO);gl.drawArrays(gl.TRIANGLES,0,6)},k=px*2.2/ss/b.bw*ss/4;
    pass(b.x.f,b.C,[k*4*.5,0],1);pass(b.y.f,b.b0,[0,k*4*.5*b.bw/b.bh],0);
    gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,o.W,o.H);gl.useProgram(lens.p);bind(lens,{src:b.C,glowT:b.b1,gP:b.P});
    const fd=Math.hypot(...o.cam.eye.map((v,i)=>v-o.focus[i]));set(lens,{alone:o.plate?1:0,res:[o.W,o.H],bloom:o.impact?0:D.bloom,grain:D.grain,edge:o.impact?0:D.edge,off:o.impact?0:D.off,focus:fd,time:o.t,boil:o.boil,px:o.W/1280,accent:hex(S.accent),edgeC:hex(S.edge_light),paper:hex(S.paper)});gl.uniform1i(lens.u.kindOf,o.impact?9:sky);
    gl.bindVertexArray(quadVAO);gl.drawArrays(gl.TRIANGLES,0,6);gl.enable(gl.DEPTH_TEST);gl.bindVertexArray(null)}
  return {draw};
};

'use strict';
// Receivers on the new original art reuse the same light directions and soft-shadow model as Windward.
const emberReceivers=[
 [emberPaths.armor,311,617,266,204,.73], [emberPaths.neck,328,435,107,92,.65],
 [emberPaths.face,320,300,118,138,.89], [emberPaths.bangs,303,205,153,105,.72],
 [emberPaths.raised,141,674,173,135,.78], [emberPaths.cloak,366,858,348,174,.83],
].map(([d,x,y,rx,ry,weight])=>({path:new Path2D(d),x,y,rx,ry,weight,rotated:false}));
const emberBody=new Path2D(emberPaths.armor),emberHand=new Path2D(emberPaths.raised),emberHair=new Path2D(emberPaths.bangs),emberFace=new Path2D(emberPaths.face);
const emberNoHand=new Path2D('M-100 -100H740V1000H-100Z '+emberPaths.raised),emberNoHair=new Path2D('M-100 -100H740V1000H-100Z '+emberPaths.bangs),emberNoFace=new Path2D('M-100 -100H740V1000H-100Z '+emberPaths.face);
function drawEmberLight(ctx,index,state,finish){
 if(!windLightCache||!state.power)return;
 const ray=windLightCache.rays[state.angle/5],edge=windLightCache.penumbra[state.soft/5];
 const look=windLightCache.looks.find(x=>x.key===finish),power=state.power/100*look.gain;
 if(index===0){drawWindLight(ctx,0,state,finish);return;}
 if(index===4){windRegionShade(ctx,emberReceivers[5],ray,look,power);return;}
 if(index!==3)return;
 const shade=(i,mask)=>{ctx.save();if(mask)ctx.clip(mask,'evenodd');windRegionShade(ctx,emberReceivers[i],ray,look,power);ctx.restore();};
 shade(0,emberNoHand);shade(1,emberNoFace);shade(2,emberNoHair);shade(3);shade(4);
 ctx.save();ctx.clip(emberNoHand,'evenodd');windCast(ctx,emberHand,[[emberBody,false]],ray,{...edge,reach:edge.reach*.71},look,power);ctx.restore();
 ctx.save();ctx.clip(emberNoHair,'evenodd');windCast(ctx,emberHair,[[emberFace,false]],ray,{...edge,reach:edge.reach*.50,blur:edge.blur*.53,density:edge.density*.60},look,power);ctx.restore();
}

// Kosika's own poster lettering: block capitals cut from straight strokes, drawn on a canvas.
//
//   KosikaLettering.draw(ctx, "THE WIND COURIER", {x, y, width, height, fill, ink, shade})
//     x, y      the left of the line and its foot; width: the line is set to fill it
//     height    how tall the letters stand
//   KosikaLettering.has("WORDS")   whether every letter has a shape here
//
// Each letter is a few strokes on a grid 4 wide and 6 high, so no font is needed and the same
// words look the same on every machine. The strokes are thick, cornered and a little uneven.
(function(root){
  const G={A:[[[0,0],[0,4.6],[1.4,6],[2.6,6],[4,4.6],[4,0]],[[0,2.4],[4,2.4]]],B:[[[0,0],[0,6],[3,6],[3.7,5.3],[3.7,3.8],[3,3.1],[0,3.1]],[[3,3.1],[4,2.3],[4,.8],[3.2,0],[0,0]]],C:[[[4,4.8],[2.8,6],[1.2,6],[0,4.8],[0,1.2],[1.2,0],[2.8,0],[4,1.2]]],D:[[[0,0],[0,6],[2.6,6],[4,4.6],[4,1.4],[2.6,0],[0,0]]],
    E:[[[3.7,6],[0,6],[0,0],[3.7,0]],[[0,3],[3,3]]],F:[[[3.7,6],[0,6],[0,0]],[[0,3],[3,3]]],G:[[[4,4.8],[2.8,6],[1.2,6],[0,4.8],[0,1.2],[1.2,0],[4,0],[4,2.8],[2.2,2.8]]],H:[[[0,0],[0,6]],[[4,0],[4,6]],[[0,3],[4,3]]],I:[[[.6,0],[.6,6]]],J:[[[3.4,6],[3.4,1.2],[2.2,0],[1.2,0],[0,1.2],[0,2]]],
    K:[[[0,0],[0,6]],[[4,6],[.4,3],[4,0]]],L:[[[0,6],[0,0],[3.6,0]]],M:[[[0,0],[0,6],[2.4,2.6],[4.8,6],[4.8,0]]],N:[[[0,0],[0,6],[4,0],[4,6]]],O:[[[1.2,0],[0,1.2],[0,4.8],[1.2,6],[2.8,6],[4,4.8],[4,1.2],[2.8,0],[1.2,0]]],P:[[[0,0],[0,6],[2.9,6],[4,5],[4,3.5],[2.9,2.5],[0,2.5]]],
    Q:[[[1.2,0],[0,1.2],[0,4.8],[1.2,6],[2.8,6],[4,4.8],[4,1.2],[2.8,0],[1.2,0]],[[2.4,1.8],[4.3,-.5]]],R:[[[0,0],[0,6],[2.9,6],[4,5],[4,3.6],[2.9,2.7],[0,2.7]],[[2,2.7],[4,0]]],S:[[[4,5],[3,6],[1,6],[0,5],[0,4],[4,2.1],[4,1],[3,0],[1,0],[0,1]]],T:[[[0,6],[4.2,6]],[[2.1,6],[2.1,0]]],
    U:[[[0,6],[0,1.2],[1.2,0],[2.8,0],[4,1.2],[4,6]]],V:[[[0,6],[2.1,0],[4.2,6]]],W:[[[0,6],[1.3,0],[2.7,4.2],[4.1,0],[5.4,6]]],X:[[[0,6],[4,0]],[[4,6],[0,0]]],Y:[[[0,6],[2,3],[4,6]],[[2,3],[2,0]]],Z:[[[0,6],[4,6],[0,0],[4,0]]],'-':[[[.4,3],[2.6,3]]],"'":[[[.4,6],[.2,4.6]]],'.':[[[.4,0],[.4,.1]]],',':[[[.6,.2],[.2,-1]]],
    0:[[[1.2,0],[0,1.2],[0,4.8],[1.2,6],[2.8,6],[4,4.8],[4,1.2],[2.8,0],[1.2,0]]],1:[[[0,4.8],[1.4,6],[1.4,0]]],2:[[[0,5],[1,6],[3,6],[4,5],[4,3.8],[0,0],[4,0]]],3:[[[0,6],[4,6],[2,3.6],[4,2.4],[4,1],[3,0],[1,0],[0,1]]],4:[[[3,0],[3,6],[0,2],[4.2,2]]],5:[[[4,6],[0,6],[0,3.4],[3,3.4],[4,2.4],[4,1],[3,0],[0,0]]],6:[[[3.6,6],[1.4,6],[0,4],[0,1],[1,0],[3,0],[4,1],[4,2.4],[3,3.4],[0,3.4]]],7:[[[0,6],[4,6],[1.4,0]]],8:[[[1,3.2],[0,4.2],[0,5],[1,6],[3,6],[4,5],[4,4.2],[3,3.2],[1,3.2],[0,2.2],[0,1],[1,0],[3,0],[4,1],[4,2.2],[3,3.2]]],9:[[[.4,0],[2.6,0],[4,2],[4,5],[3,6],[1,6],[0,5],[0,3.6],[1,2.6],[4,2.6]]]};
  const wide=c=>c===' '?2.2:Math.max(...(G[c]||[[[1,0]]]).flat().map(p=>p[0]))+1.75;
  const measure=text=>[...text.toUpperCase()].reduce((s,c)=>s+wide(c),0)-1.75;
  function draw(ctx,text,o){const T=[...text.toUpperCase()],w=measure(text)+1.3,sx=o.width/w,sy=o.height/7.3,th=1.32;
    const path=(grow,dx,dy,col)=>{ctx.save();ctx.lineJoin='miter';ctx.miterLimit=3;ctx.lineCap='square';ctx.strokeStyle=col;let x=.65;T.forEach((c,n)=>{const j=k=>{const s=Math.sin((n*7.7+k*3.1)*12.9898)*43758.5453;return (s-Math.floor(s)-.5)};
        for(const s of G[c]||[]){ctx.save();ctx.translate(o.x+dx,o.y+dy);ctx.scale(sx,-sy);ctx.translate(x,.65+j(1)*.16);ctx.rotate(j(2)*.022);ctx.beginPath();s.forEach((p,i)=>i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]));ctx.lineWidth=th+grow/Math.min(sx,sy);if(s.length>2&&s[0][0]===s[s.length-1][0]&&s[0][1]===s[s.length-1][1])ctx.closePath();ctx.stroke();ctx.restore()}
        x+=wide(c)});ctx.restore()};
    const u=o.height/100;if(o.shade)path(5*u,5*u,6*u,o.shade);if(o.ink)path(9*u,0,0,o.ink);path(0,0,0,o.fill)}
  const has=text=>[...text.toUpperCase()].every(c=>c===" "||c==="|"||c in G);
  root.KosikaLettering={draw,measure,has};
})(typeof window!=='undefined'?window:globalThis);

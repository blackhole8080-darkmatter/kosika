let ready=false;
self.addEventListener('message',async({data})=>{
 try{
  if(data.start){self.mayaSources=data.sources;self.mayaReady=()=>{ready=true;postMessage({ready:true})};const g=new Go();const stream=new Blob([data.wasm]).stream().pipeThrough(new DecompressionStream('gzip'));const result=await WebAssembly.instantiate(await new Response(stream).arrayBuffer(),g.importObject);g.run(result.instance).catch(e=>postMessage({error:String(e)}));return}
  if(!ready)return;
  const result=JSON.parse(self.mayaNative(data.module));postMessage({job:data.job,result});
 }catch(e){postMessage({job:data.job,error:String(e)})}
});

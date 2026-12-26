import {basicSetup} from "codemirror";
import {EditorView} from "@codemirror/view";
import {cpp} from "@codemirror/lang-cpp";
import {oneDark} from "@codemirror/theme-one-dark";
const $=id=>document.getElementById(id);
$("studio").href="https://"+location.hostname+":8770/ide/";
const fmt=n=>(n/1000).toFixed(3)+" µs";
const bytes=n=>n>=1048576?(n/1048576).toFixed(2)+" MiB":n>=1024?(n/1024).toFixed(1)+" KiB":n+" B";
const intro={
 lanes:["一个 warp 发出了哪些读请求？","点击运行。每个线程都会将自己的读地址偏移和实际读到的值写回 GPU 缓冲区。把 stride 从 1 改成 8，观察同样的 32 个线程覆盖了多少个不同的 32 B 区间。","图中以相对偏移划分地址段。这描述了地址分布，实际缓存命中率和 DRAM 事务需要额外的硬件测量。"],
 saxpy:["从一行乘加找到机器指令","在左边点击 y[i] = a * x[i] + y[i]。对照 PTX 和 SASS 中的乘加指令。关闭 FMA 后再编译，寻找 FMUL 和 FADD。","点击「运行并追踪」查看两次上传、一次 kernel 和一次下载。每个数组有 2²⁰ 个 float，为什么每次是 4 MiB？"],
 rmsnorm:["让一个 block 共同处理一行数据","运行后先检查与双精度 CUDA 参考实现的误差，再将 T 从 256 调为 128。观察资源面板的 SHARED 字节数和计时。","「运行」用 CUDA Events 测 50 次启动的均值。追踪会带来额外开销。这个例子没有可学习权重，只演示归一化。"],
 warps:["同一个 block，为什么各 warp 耗时不同？","运行后观察 8 条时间线。把循环条件中的 64*(warp+1) 改成 256，再运行。","每个 warp 由 lane 0 记录两次 %globaltimer 的差。这是手动插桩的时间窗口，包含调度等待和插桩成本。"]
};
const element=(tag,cls,text)=>{const n=document.createElement(tag);n.className=cls||"";if(text!==undefined)n.textContent=text;return n};
let editor, examples, lesson, result, view="sass", bottom="guide", snapshot="",busy=false,selected=0;
const source=()=>editor.state.doc.toString();
const spec=()=>({source:source(),fma:$("fma").checked,fast:$("fast").checked,debug:$("debug").checked});
const current=()=>snapshot===JSON.stringify(spec());
const stamp=msg=>{$("state").textContent=msg;$("state").classList.remove("fail")};
const fail=msg=>{stamp(msg);$("state").classList.add("fail")};
function select(parent,key,value){
 $(parent).querySelectorAll("button").forEach(b=>b.classList.toggle("selected",b.dataset[key]===value));
}
function focus(line,scroll){
 if(!current())return;
 selected=line;
 let first=null;
 for(const n of $("code").querySelectorAll(".link")){
  const active=+n.dataset.line===line;
  n.classList.toggle("on",active);
  if(active&&!first)first=n;
 }
 if(scroll&&first)first.scrollIntoView({block:"center"});
}
function navigate(num){
 if(!current()||num>editor.state.doc.lines)return;
 editor.dispatch({selection:{anchor:editor.state.doc.line(num).from},scrollIntoView:true});
 editor.focus();focus(num,false);
}
function tokens(row,text){
 for(const part of text.split(/(\/\*[^*]*\*\/|\/\/.*|\b(?:U?R\d+|P\d+|RZ|URZ|SR_\w+)\b|%\w+|\b[A-Z][A-Z0-9_]*(?:\.[A-Z0-9_]+)*\b|\b[a-z]+(?:\.[a-z0-9]+)+\b)/g)){
  if(!part)continue;
  const cls=part.startsWith("/*0x")?"comment":part.startsWith("/*")?"offset":part.startsWith("//")?"comment":/^(U?R\d+|P\d+|RZ|URZ|SR_|%)/.test(part)?"register":/^[A-Z]|^[a-z]+\./.test(part)?"op":"";
  row.append(cls?element("span",cls,part):document.createTextNode(part));
 }
}
function code(){
 select("tabs","view",view);
 const box=$("code"); box.replaceChildren();box.scrollTop=0;
 $("hex").parentElement.hidden=view!=="sass";
 if(!result){box.textContent="等待编译…";return}
 if(view==="log"||view==="resources"){
  box.textContent=view==="log"?result.command+"\n\n"+result.log:(result.resources||"没有资源信息")+"\n\n"+result.log;
  return;
 }
 let line=0,count=0;
 const text=result[view]||"没有可显示的结果，请查看构建日志。";
 const files=new Set([...text.matchAll(/\.file\s+(\d+)\s+"(?:\/job\/)?main\.cu"/g)].map(m=>m[1]));
 const frag=document.createDocumentFragment();
 for(let s of text.split("\n")){
  if(++count>5500){frag.append(element("div","comment","… 当前仅展示前 5500 行"));break}
  if(view==="sass"){
   if(s.includes("//## File")){line=Number(s.match(/"(?:\/job\/)?main\.cu", line (\d+)/)?.[1]||0);continue}
   if(!$("hex").checked)s=s.replace(/\s*\/\* 0x[0-9a-f]+ \*\//gi,"");
   s=s.trim().replace(/^(\/\*\w+\*\/)\s+/,"$1  ");
   if(!s||s.startsWith("//---"))continue;
   if(s.startsWith(".section"))line=0;
  }
  if(view==="ptx"){
   const m=s.match(/\.loc\s+(\d+)\s+(\d+)/);
   if(m)line=files.has(m[1])?+m[2]:0;
   if(s.startsWith("//main.cu:")||m)continue;
   if(s.startsWith("}")||s.includes(".entry "))line=0;
  }
  const row=element("div");
  if(view!=="live"){
   row.append(element("span","loc",line||""));
   if(line){row.className="link";row.dataset.line=line;row.onclick=()=>navigate(+row.dataset.line)}
  }
  if(view==="live")row.textContent=s;
  else tokens(row,s.slice(0,1800).replace(/\/\* 0x/g,"/*0x"));
  frag.append(row);
 }
 box.append(frag);
 if(selected)focus(selected,true);
}
function bars(events){
 const total=Math.max(1,...events.map(e=>e.start+e.duration));
 const rows=element("div","rows");
 for(const e of events.slice(0,256)){
  const row=element("div","event"),track=element("div","track"),bar=element("i",e.kind);
  bar.style.left=Math.min(99.7,e.start/total*100)+"%";bar.style.width=e.duration/total*100+"%";track.append(bar);
  const info=e.kind==="kernel"?"grid "+e.grid+" · block "+e.block+" · "+e.shared+" B shared":e.size?bytes(e.size):"";
  row.title=e.name+" · 起点 "+fmt(e.start)+" · "+info;
  row.append(element("span","",e.name),track,element("small","",e.duration?fmt(e.duration):"●"),element("span","",info));
  rows.append(row)
 }
 if(events.length>256)rows.append("仅绘制前 256 条事件");
 $("output").append(rows)
}
function output(){
 select("lower","bottom",bottom);
 const box=$("output");box.replaceChildren();box.scrollTop=0;
 if(bottom==="guide"){
  const [title,...parts]=intro[lesson];
  const card=element("div","lesson");
  card.append(element("b","",title),...parts.map(x=>element("p","",x)));
  box.append(card);return
 }
 if(!result){box.append(element("pre","","请先编译或运行。"));return}
 if(bottom==="console"){box.append(element("pre","",result.stdout||result.log||"程序未打印输出。"));return}
 const ev=result.events, kernels=ev.filter(e=>e.kind==="kernel"),copies=ev.filter(e=>e.kind==="copy");
 let used=0,peak=0;
 ev.forEach(e=>{used+=e.kind==="alloc"?e.size:e.kind==="free"?-e.size:0;peak=Math.max(used,peak)});
 const ribbon=element("div","ribbon");
 const stat=(k,v)=>{let n=element("span","",k+"  ");n.append(element("b","",v));ribbon.append(n)};
 if(ev.length){
  stat("CUPTI",ev.length+" 个事件");stat("Kernel 累计",fmt(kernels.reduce((s,k)=>s+k.duration,0)));
  stat("拷贝量",bytes(copies.reduce((s,k)=>s+k.size,0)));stat("记录到的分配峰值",bytes(peak));
 }
 box.append(ribbon);
 const warps=[...result.stdout.matchAll(/warp (\d+)  SM (\d+)  start (\d+) ns  duration (\d+) ns/g)].map(m=>({name:"Warp "+m[1]+"  /  SM "+m[2],kind:"warp",start:+m[3],duration:+m[4]}));
 if(warps.length){stat("Warp","手动插桩 · 相对时间");bars(warps)}
 const lanes=[...result.stdout.matchAll(/lane (\d+)  offset (\d+)  value (-?\d+)/g)];
 if(lanes.length){
  const grid=element("div","lanes");
  const covered=new Set();
  for(const [,thread,offset,value] of lanes.slice(0,32)){
   const sector=Math.floor(+offset/32);covered.add(sector);
   const tile=element("div");
   tile.style.borderColor="hsl("+(sector*79+151)%360+" 62% 64%)";
   tile.append(element("span","muted","lane "+thread),element("strong","",offset+" B"),element("span","","段 "+sector+" · 值 "+value));
   grid.append(tile)
  }
  stat("覆盖范围",covered.size+" 个 32 B 地址段 · 根据插桩偏移计算");
  box.append(grid)
 }
 if(result.stdout&&!warps.length&&!lanes.length)box.append(element("pre","",result.stdout));
 if(ev.length)bars(ev);
 else if(!warps.length&&!lanes.length)box.append(element("pre","muted",result.mode==="trace"?"没有采集到 CUPTI 事件。":"选择「运行并追踪」采集 GPU 活动。"))
}
async function post(path,data){
 const r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json","X-Cuda-Lab":"1"},body:JSON.stringify(data)});
 if(!r.ok)throw new Error((await r.text()).slice(0,300));
 return r.json()
}
async function build(mode){
 if(busy)return;
 busy=true;const data=spec();
 const buttons=document.querySelectorAll(".actions button,.actions input,select");
 buttons.forEach(b=>b.disabled=true);
 stamp(mode==="compile"?"正在编译…":"编译并在 RTX PRO 6000 上运行…");
 try{
  result=await post("/api/jobs",{...data,mode});
  snapshot=JSON.stringify(data);
  view=result.status&&!result.sass?"log":view==="log"?"sass":view;
  bottom=mode==="compile"?"guide":result.status?"console":mode==="trace"||["warps","lanes"].includes(lesson)?"trace":"console";
  if(result.status)fail("退出码 "+result.status);
  else stamp("编译 "+result.build_ms+" ms  ·  CUBIN "+bytes(result.cubin_bytes||0)+(mode==="compile"?"":"  ·  退出码 0"));
  if(!current())fail("源码已修改，显示上次结果");
  code();output()
 }catch(e){fail(e.message)}
 finally{busy=false;buttons.forEach(b=>b.disabled=false)}
}
function changed(){
 if(result&&!current())fail("参数或源码已修改，需重新编译");
}
function load(reset=false){
 lesson=$("lesson").value;
 let value=reset?examples[lesson]:localStorage.getItem("draft-"+lesson)??examples[lesson];
 result=null;selected=0;view="sass";bottom="guide";
 if(editor)editor.destroy();
 editor=new EditorView({doc:value,parent:$("editor"),extensions:[basicSetup,cpp(),oneDark,EditorView.updateListener.of(u=>{
  if(u.docChanged){localStorage.setItem("draft-"+lesson,source());$("draft").textContent="已存于此浏览器";changed()}
  if(u.selectionSet&&!u.docChanged)focus(u.state.doc.lineAt(u.state.selection.main.head).number,true)
 })]});
 $("filename").textContent=lesson+".cu";$("draft").textContent=value===examples[lesson]?"示例":"本地草稿";
 code();output();if(value===examples[lesson])build("compile");else stamp("草稿已恢复")
}
$("lesson").onchange=()=>load();
$("reset").onclick=()=>{if(confirm("还原本实验的源码，覆盖浏览器中的草稿？")){localStorage.removeItem("draft-"+lesson);load(true)}};
$("save").onclick=()=>{const a=element("a");a.href=URL.createObjectURL(new Blob([source()]));a.download=lesson+".cu";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
document.querySelectorAll("[data-action]").forEach(b=>b.onclick=()=>build(b.dataset.action));
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>{view=b.dataset.view;code()});
document.querySelectorAll("[data-bottom]").forEach(b=>b.onclick=()=>{bottom=b.dataset.bottom;output()});
document.querySelectorAll(".opts input").forEach(i=>i.onchange=changed);
$("hex").onchange=code;
document.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&!$("tutor").open){e.preventDefault();build("compile")}});
$("coach").onclick=()=>{
 $("facts").textContent=current()&&result.stdout?"程序输出 · "+result.stdout.slice(0,400):"";
 $("answer").textContent="";
 $("tutor").showModal();
};
$("ask").onclick=async()=>{
 $("ask").disabled=true;$("answer").textContent="本机模型正在阅读实验…";
 try{
  const r=current()?result:null;
  const facts=r?{command:r.command,log:r.log.slice(0,1300),sass:r.sass?.slice(0,2400),stdout:r.stdout.slice(0,1200),events:r.events.slice(0,9)}:null;
  const data=await post("/api/coach",{question:$("question").value,source:source().slice(0,5500),facts});
  $("answer").textContent=data.answer;
 }catch(e){$("answer").textContent=e.message}finally{$("ask").disabled=false}
};
fetch("/api/examples").then(r=>r.json()).then(data=>{examples=data;load()}).catch(e=>fail(e.message));

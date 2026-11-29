const $ = (id) => document.getElementById(id);
const esc = (value) => String(value).replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const logText = (id, text) => { $(id).textContent = text; };

// Navegação por etapas
document.querySelectorAll("[data-tab]").forEach((tab) => tab.addEventListener("click", () => showStage(tab.dataset.tab)));
document.querySelectorAll("[data-go]").forEach((button) => button.addEventListener("click", () => showStage(button.dataset.go)));
function showStage(id) {
  document.querySelectorAll(".stage-tab").forEach((tab) => {
    const active = tab.dataset.tab === id;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".stage-panel").forEach((panel) => {
    const active = panel.id === id;
    panel.classList.toggle("active", active);
    panel.hidden = !active;
  });
  document.querySelector(".stage-nav-wrap").scrollIntoView({behavior:"smooth",block:"start"});
}

// Etapa 1 — disco indexado com i-node e blocos de dados
const fs = {dirs:new Set(["/"]), files:new Map(), blocks:Array(64).fill(null)};
function normPath(path) {
  const parts=[];
  for (const part of path.split("/")) { if (!part || part === ".") continue; if (part === "..") parts.pop(); else parts.push(part); }
  return "/" + parts.join("/");
}
function parentPath(path) { const at=path.lastIndexOf("/"); return at===0?"/":path.slice(0,at); }
function freeIndices(excluded=new Set()) { return fs.blocks.map((v,i)=>v===null&&!excluded.has(i)?i:-1).filter(i=>i>=0); }
function allocate(path,size,content="") {
  const current=fs.files.get(path); const excluded=new Set(current?[current.inode,...current.blocks]:[]);
  const dataCount=Math.ceil(size/4096); const available=freeIndices(excluded);
  if(available.length < dataCount+(current?0:1)) throw Error("Espaço insuficiente; nenhum bloco foi alterado.");
  const inode=current?current.inode:available.shift(); const data=available.slice(0,dataCount);
  if(current) for(const b of current.blocks) fs.blocks[b]=null;
  fs.blocks[inode]={type:"I",path}; data.forEach(b=>fs.blocks[b]={type:"D",path});
  fs.files.set(path,{path,size,content,inode,blocks:data});
}
function renderFs() {
  const lines=["/"];
  function visit(dir,prefix){
    const entries=[...fs.dirs].filter(p=>p!=="/"&&parentPath(p)===dir).map(path=>({path,dir:true,name:path.split("/").pop()}));
    for(const path of fs.files.keys())if(parentPath(path)===dir)entries.push({path,dir:false,name:path.split("/").pop()});
    entries.sort((a,b)=>a.name.localeCompare(b.name));
    entries.forEach((entry,i)=>{const last=i===entries.length-1;lines.push(`${prefix}${last?"└── ":"├── "}${entry.dir?"📁":"📄"} ${entry.name}${entry.dir?"/":` (${fs.files.get(entry.path).size} B)`}`);if(entry.dir)visit(entry.path,prefix+(last?"    ":"│   "));});
  }
  visit("/","");
  $("fsTree").textContent=lines.join("\n");
  const used=fs.blocks.filter(Boolean).length; const waste=[...fs.files.values()].reduce((n,f)=>n+f.blocks.length*4096-f.size,0);
  $("fsUsage").textContent=`${used} / ${fs.blocks.length} blocos`;
  $("fsFragmentation").textContent=`Fragmentação interna: ${waste} B`;
  $("fsBlocks").innerHTML=fs.blocks.map((item,i)=>`<div class="disk-block ${item?.type==="I"?"inode":item?.type==="D"?"data":""}" title="${item?esc(item.path):"Livre"}"><span>${item?.type??""}</span>${String(i).padStart(2,"0")}</div>`).join("");
}
$("fsAction").addEventListener("change",()=>{
  const action=$("fsAction").value;
  $("fsSizeLabel").classList.toggle("hidden",!(["create"].includes(action)));
  $("fsContentLabel").classList.toggle("hidden",action!=="write");
});
$("fsForm").addEventListener("submit",(event)=>{
  event.preventDefault();const action=$("fsAction").value;const path=normPath($("fsPath").value);let msg="";
  try {
    if(action==="mkdir") { const parent=parentPath(path);if(fs.dirs.has(path)||fs.files.has(path))throw Error("O caminho já existe.");if(!fs.dirs.has(parent))throw Error(`Diretório pai não encontrado: ${parent}`);fs.dirs.add(path);msg=`Diretório criado: ${path}`; }
    if(action==="create") { if(!fs.dirs.has(parentPath(path)))throw Error("O diretório pai não existe.");if(fs.files.has(path)||fs.dirs.has(path))throw Error("O caminho já existe.");const size=Number($("fsSize").value);if(size<0)throw Error("Tamanho inválido.");allocate(path,size);msg=`Arquivo criado: ${path}. I-node ${fs.files.get(path).inode}; blocos de dados ${fs.files.get(path).blocks.join(", ")||"nenhum"}.`; }
    if(action==="write") { if(!fs.files.has(path))throw Error("Arquivo não encontrado.");const content=$("fsContent").value;allocate(path,new TextEncoder().encode(content).length,content);msg=`${content.length} caracteres gravados em ${path}.`; }
    if(action==="read") { const f=fs.files.get(path);if(!f)throw Error("Arquivo não encontrado.");msg=`Leitura de ${path}: ${f.content||"(conteúdo virtual zerado)"}\nTamanho: ${f.size} bytes; blocos de dados: ${f.blocks.join(", ")||"nenhum"}.`; }
    if(action==="remove") { const f=fs.files.get(path);if(!f)throw Error("Arquivo não encontrado.");[f.inode,...f.blocks].forEach(b=>fs.blocks[b]=null);fs.files.delete(path);msg=`Arquivo removido; ${f.blocks.length+1} bloco(s) liberado(s).`; }
    renderFs();logText("fsLog",msg);
  } catch(error) { logText("fsLog",`ERRO: ${error.message}`); }
});
$("fsDemo").addEventListener("click",()=>{
  fs.dirs.add("/sistema");fs.dirs.add("/sistema/logs");allocate("/sistema/logs/app.log",10240,"Registro de inicialização");renderFs();logText("fsLog","Demonstração carregada: /sistema/logs/app.log usa um i-node e três blocos de dados. O último bloco tem espaço não utilizado.");
});
renderFs();

// Etapa 2 — FCFS/SSTF e estado simplificado dos discos de paridade
function scheduleTracks() {
  const head=Number($("diskHead").value);const tracks=$("diskQueue").value.split(",").map(v=>Number(v.trim())).filter(Number.isFinite);
  if(!tracks.length){logText("diskResult","Informe ao menos uma trilha.");return;}
  if(tracks.some(v=>v<0)){logText("diskResult","Trilhas devem ser não negativas.");return;}
  let pending=[...tracks],current=head,order=[],movement=0;
  while(pending.length){let next;if($("diskAlgo").value==="fcfs")next=pending.shift();else{let i=0;for(let j=1;j<pending.length;j++)if(Math.abs(current-pending[j])<Math.abs(current-pending[i]))i=j;next=pending.splice(i,1)[0];}movement+=Math.abs(current-next);current=next;order.push(next);}
  $("diskMovement").textContent=String(movement);$("diskOrder").textContent=order.join(" → ");
  const all=[head,...order],min=Math.min(...all),max=Math.max(...all),range=Math.max(1,max-min);const pct=((current-min)/range)*78+4;
  $("track-head").style.left=`${Math.max(4,Math.min(82,pct))}%`;$("track-head").innerHTML=`<span>${current}</span>`;
  logText("diskResult",`${$("diskAlgo").value.toUpperCase()}\nOrdem: ${head} → ${order.join(" → ")}\nMovimento total: ${movement} trilhas.`);
}
$("runDisk").addEventListener("click",scheduleTracks);scheduleTracks();
let failedDisks=new Set();
function renderRaid(){
  $("raidDisks").innerHTML=[1,2,3].map(n=>`<div class="raid-disk ${failedDisks.has(n)?"failed":""}"><span class="disk-icon">D${n}</span><div><b>Disco ${n}</b><small>${failedDisks.has(n)?"FALHA · XOR ativo":"OPERACIONAL"}</small></div></div>`).join("");
  $("raidStatus").textContent=failedDisks.size===0?"3 discos operacionais":failedDisks.size===1?"Degradado · 1 falha tolerada":"Arranjo indisponível";
  $("raidStatus").className=`status-pill ${failedDisks.size<2?"good":"warn"}`;
}
$("failDisk").addEventListener("click",()=>{const d=Number($("raidTarget").value);failedDisks.add(d);renderRaid();logText("raidLog",failedDisks.size>1?"Duas falhas simultâneas: RAID 5 indisponível.":`Falha simulada no Disco ${d}. Leituras podem reconstruir um bloco por paridade XOR.`);});
$("rebuildDisk").addEventListener("click",()=>{const d=Number($("raidTarget").value);if(!failedDisks.has(d)){logText("raidLog",`Disco ${d} já está operacional.`);return;}failedDisks.delete(d);renderRaid();logText("raidLog",`Reconstrução do Disco ${d} concluída usando os blocos de dados e paridade das faixas.`);});
renderRaid();

// Etapa 3 — visualização educativa do modelo de acesso; a implementação real fica no Python
let identity="visitor";const audit=[];
function paintIdentity(){const labels={visitor:["visitante","MODO_USUARIO","?","DESLOGADO"],ana:["ana","MODO_USUARIO","A","USUÁRIO"],root:["root","MODO_KERNEL","R","ADMIN"]};const [name,mode,avatar,session]=labels[identity];$("secUser").textContent=name;$("secMode").textContent=mode;$("secAvatar").textContent=avatar;$("secSession").textContent=session;}
$("secIdentity").addEventListener("change",()=>{identity=$("secIdentity").value;paintIdentity();});
$("secLogin").addEventListener("click",()=>{identity=$("secIdentity").value;paintIdentity();audit.push(`${new Date().toLocaleTimeString()} · login: ${identity}`);logText("secLog",`Sessão ativa como ${identity}. Modo: ${identity==="root"?"MODO_KERNEL":"MODO_USUARIO"}.`);});
$("secRead").addEventListener("click",()=>{const path=$("secPath").value;const allowed=identity==="root"||(identity==="ana"&&path.startsWith("/home/ana/"));const line=`${identity} tentou ler ${path}: ${allowed?"ACESSO PERMITIDO":"ACESSO NEGADO"}`;audit.push(`${new Date().toLocaleTimeString()} · ${line}`);logText("secLog",line);});
$("secAudit").addEventListener("click",()=>logText("secLog",audit.length?audit.join("\n"):"Auditoria vazia."));paintIdentity();

// Etapa 4 — molduras compartilhadas pelo painel de processos
let memoryFrames=[],memoryClock=0,memoryFaults=0,memoryHits=0,memorySwaps=0,secondChanceHand=0;
function resetMemory(count=Number($("memFrameCount").value)||3){count=Math.min(8,Math.max(2,count));memoryFrames=Array(count).fill(null);memoryClock=memoryFaults=memoryHits=memorySwaps=secondChanceHand=0;renderMemory();}
function renderMemory(){
  $("frameList").innerHTML=memoryFrames.map((f,i)=>`<div class="frame-row ${f?"":"empty"}"><span class="frame-number">F${String(i).padStart(2,"0")}</span><span class="frame-page">${f?`PID ${f.pid??"demo"} · Página ${f.page}`:"LIVRE"}</span><span class="frame-lru">${f?`último uso ${f.last}`:"—"}</span></div>`).join("");
  $("memFaults").textContent=memoryFaults;$("memHits").textContent=memoryHits;$("memSwap").textContent=memorySwaps;$("memPolicy").textContent=$("memAlgo").value==="lru"?"LRU":"SEGUNDA CHANCE";
}
function accessPage(page,pid="demo"){
  page=String(page);
  memoryClock++;let index=memoryFrames.findIndex(f=>f&&f.page===page&&f.pid===pid);let fault=index<0;let extra="";
  if(!fault){memoryHits++;memoryFrames[index].last=memoryClock;memoryFrames[index].ref=true;return `[HIT] PID ${pid}, página ${page} na moldura F${index}; LRU t=${memoryClock}.`;}
  memoryFaults++;index=memoryFrames.findIndex(f=>f===null);
  if(index<0){memorySwaps++;if($("memAlgo").value==="lru"){index=memoryFrames.reduce((best,f,i)=>f.last<memoryFrames[best].last?i:best,0);extra=`LRU: página ${memoryFrames[index].page} removida para swap. `;}else{let checked=0;while(memoryFrames[secondChanceHand].ref&&checked<memoryFrames.length*2){memoryFrames[secondChanceHand].ref=false;secondChanceHand=(secondChanceHand+1)%memoryFrames.length;checked++;}index=secondChanceHand;secondChanceHand=(secondChanceHand+1)%memoryFrames.length;extra=`Segunda Chance: moldura F${index} escolhida após varredura. `;} }
  memoryFrames[index]={page,pid,last:memoryClock,ref:true};return `[PAGE FAULT] Página ${page} → moldura F${index}. ${extra}Último acesso LRU t=${memoryClock}.`;
}
$("runMemory").addEventListener("click",()=>{resetMemory();const seq=$("memSequence").value.split(",").map(v=>v.trim()).filter(Boolean);const result=[];seq.forEach((page,i)=>result.push(`${i+1}. ${accessPage(page)}`));renderMemory();logText("memResult",result.join("\n"));});
$("memReset").addEventListener("click",()=>{resetMemory();logText("memResult","Memória limpa. Nenhuma página residente.");});
$("memFrameCount").addEventListener("change",()=>resetMemory());$("memAlgo").addEventListener("change",renderMemory);resetMemory();

// Etapa 5 — prioridade fixa e Round-Robin com bloqueio de I/O
let processes=[],nextPid=1;
$("procIo").addEventListener("change",()=>{const show=$("procIo").value==="scheduled";$("procAtLabel").classList.toggle("hidden",!show);$("procIoDurationLabel").classList.toggle("hidden",$("procIo").value==="none");});
function addProcess(name,burst,priority,ioType="none",ioAt=0,ioDuration=0){if(!name||burst<1||priority<1)throw Error("Informe nome, burst e prioridade válidos.");if(processes.some(p=>p.name===name))throw Error("Já existe um processo com esse nome.");const pages=Math.max(1,Math.ceil(burst/4));const randomAt=ioType==="random"?1+((nextPid*7+burst)%burst):null;processes.push({pid:nextPid++,name,burst,remaining:burst,priority,state:"NOVO",cpu:0,wait:0,finish:null,ioType,ioAt:ioType==="scheduled"?Number(ioAt):randomAt,ioDuration:Number(ioDuration)||0,ioDone:false,pages});renderProcesses();}
$("procForm").addEventListener("submit",(e)=>{e.preventDefault();try{addProcess($("procName").value.trim(),Number($("procBurst").value),Number($("procPriority").value),$("procIo").value,Number($("procAt").value),Number($("procIoDuration").value));logText("procLog",`Processo ${$("procName").value} criado como NOVO e adicionado à fila.`);}catch(err){logText("procLog",`ERRO: ${err.message}`);}});
function renderProcesses(){const ready=processes.filter(p=>p.state!=="CONCLUÍDO");$("readyQueue").classList.toggle("empty-state",!ready.length);$("readyQueue").innerHTML=ready.length?ready.sort((a,b)=>a.priority-b.priority||a.pid-b.pid).map(p=>`<div class="process-chip"><b>PID ${p.pid} · ${esc(p.name)}</b><span>P${p.priority} · burst ${p.burst}ms</span><span class="state">${p.state}</span></div>`).join(""):"Todos os processos foram concluídos.";}
function runScheduler(){
  const quantum=Number($("procQuantum").value);if(quantum<1){logText("procLog","Quantum deve ser positivo.");return;}if(!processes.length){logText("procLog","Cadastre ao menos um processo.");return;}
  processes.forEach(p=>{if(p.state==="CONCLUÍDO"){p.remaining=p.burst;p.cpu=p.wait=0;p.finish=null;p.ioDone=false;p.state="NOVO";}});
  const ready=processes.filter(p=>p.state==="NOVO");ready.forEach(p=>{p.state="PRONTO";});const blocked=[];let time=0,busy=0,context=0,previous=null;const log=["[0ms] Processos NOVO → PRONTO."];
  let guard=0;
  while(processes.some(p=>p.state!=="CONCLUÍDO")&&guard++<10000){
    for(let i=blocked.length-1;i>=0;i--){if(blocked[i].until<=time){const p=blocked.splice(i,1)[0].p;if(p.remaining<=0){p.state="CONCLUÍDO";p.finish=time;log.push(`[${time}ms] PID ${p.pid}: BLOQUEADO → CONCLUÍDO após E/S.`);}else{p.state="PRONTO";ready.push(p);log.push(`[${time}ms] PID ${p.pid}: BLOQUEADO → PRONTO (E/S concluída).`);}}}
    if(!ready.length){if(!blocked.length)break;const next=Math.min(...blocked.map(x=>x.until));if(next>time)log.push(`[${time}ms-${next}ms] CPU ociosa aguardando E/S.`);time=next;continue;}
    ready.sort((a,b)=>a.priority-b.priority);const p=ready.shift();if(previous!==null&&previous!==p.pid)context++;p.state="EXECUTANDO";log.push(`[${time}ms] PID ${p.pid}: PRONTO → EXECUTANDO.`);let used=0;
    while(used<quantum&&p.remaining>0){ready.forEach(q=>q.wait++);const page=(p.cpu*7+p.pid)%p.pages;log.push(`[t=${time+1}ms] ${accessPage(page,p.pid)}`);p.cpu++;p.remaining--;used++;busy++;time++;
      const ioFire=!p.ioDone&&p.ioType!=="none"&&p.cpu===p.ioAt;
      if(ioFire){p.ioDone=true;p.state="BLOQUEADO";blocked.push({p,until:time+p.ioDuration});log.push(`[${time}ms] PID ${p.pid}: EXECUTANDO → BLOQUEADO (syscall); retorno previsto em t=${time+p.ioDuration}ms.`);break;}
      if(p.remaining===0){p.state="CONCLUÍDO";p.finish=time;log.push(`[${time}ms] PID ${p.pid}: EXECUTANDO → CONCLUÍDO.`);break;}
    }
    if(p.state==="EXECUTANDO"){p.state="PRONTO";ready.push(p);log.push(`[${time}ms] PID ${p.pid}: quantum expirou; volta à fila.`);}previous=p.pid;
  }
  if(guard>=10000)log.push("Limite de segurança da demonstração atingido.");const avgWait=processes.reduce((s,p)=>s+p.wait,0)/processes.length;const avgTat=processes.reduce((s,p)=>s+(p.finish??time),0)/processes.length;const usage=time?100*busy/time:0;
  $("contextSwitches").textContent=context;$("cpuUsage").textContent=`${usage.toFixed(1)}%`;$("metricsTable").innerHTML=`<div class="metrics-head"><span>Processo</span><span>Prioridade</span><span>WT</span><span>TAT</span><span>Estado</span></div>`+processes.map(p=>`<div class="metric-entry"><span>PID ${p.pid} · ${esc(p.name)}</span><span>${p.priority}</span><span>${p.wait} ms</span><span>${(p.finish??time)} ms</span><span>${p.state}</span></div>`).join("")+`<div class="empty-row">Médias: WT ${avgWait.toFixed(2)} ms · TAT ${avgTat.toFixed(2)} ms · ${context} troca(s) · CPU ${usage.toFixed(1)}% (${busy}/${time} ms).</div>`;
  renderProcesses();renderMemory();logText("procLog",log.join("\n"));
}
$("runScheduler").addEventListener("click",runScheduler);
$("procDemo").addEventListener("click",()=>{processes=[];nextPid=1;addProcess("App_Web",8,1,"scheduled",3,4);addProcess("App_Render",5,2,"random",0,2);$("procName").value="App_Web";renderProcesses();logText("procLog","Exemplo carregado. Execute o escalonador para observar syscalls, referências de página e métricas.");});
$("mutexDemo").addEventListener("click",()=>{const events=["t=1ms · Thread T1 adquire Mutex Buffer.","t=2ms · Thread T2 tenta adquirir Buffer; mutex ocupado por T1.","Thread T2: EXECUTANDO → BLOQUEADO (aguardando mutex).","t=4ms · Thread T1 libera Buffer; propriedade transferida para T2.","Thread T2: BLOQUEADO → PRONTO."];$("mutexLog").innerHTML=events.map((line,i)=>`<div class="mutex-event"><time>${i<2||i===3?line.slice(0,5):"evento"}</time><span>${esc(i<2||i===3?line.slice(8):line)}</span></div>`).join("");});
renderProcesses();

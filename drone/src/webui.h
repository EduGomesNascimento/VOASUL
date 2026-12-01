#pragma once
#include <Arduino.h>

// Interface de pilotagem servida pela propria placa.
// Conecte o celular na rede WiFi do drone e abra http://192.168.4.1
//
// Sem PROGMEM: ESP32 e RP2040 mapeiam a flash em memoria, entao a string e
// lida direto. PROGMEM so faz diferenca no AVR.

static const char WEBUI_HTML[] = R"HTML(<!DOCTYPE html>
<html lang="pt-BR"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,user-scalable=no,viewport-fit=cover">
<title>VoaSul VS-1 - controle</title>
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="VoaSul">
<meta name="theme-color" content="#0d1117">
<link rel="apple-touch-icon" href="/icone.png">
<link rel="manifest" href="/manifest.webmanifest">
<style>
*{box-sizing:border-box;-webkit-user-select:none;user-select:none;-webkit-tap-highlight-color:transparent}
html{background:#0d1117}
body{margin:0;background:#0d1117;color:#c9d1d9;font:14px/1.4 system-ui,sans-serif;
     height:100dvh;display:flex;flex-direction:column;overflow:hidden;touch-action:none;overscroll-behavior:none;
     padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)}
header{display:flex;gap:8px;align-items:center;padding:8px 12px;background:#161b22;flex-wrap:wrap}
#link{width:10px;height:10px;border-radius:50%;background:#f85149;flex:none}
#link.on{background:#3fb950}
button{touch-action:manipulation;background:#21262d;color:#c9d1d9;border:1px solid #30363d;border-radius:6px;
       padding:7px 12px;font-size:13px;font-weight:600}
button.on{background:#1f6feb;border-color:#1f6feb;color:#fff}
#arm{margin-left:auto}
#site{display:none;background:#0a2050;border-color:#29abe2;color:#fff}
#arm.on{background:#da3633;border-color:#da3633;color:#fff}
#tele{display:grid;grid-template-columns:repeat(auto-fit,minmax(72px,1fr));gap:4px;
      padding:6px 12px;font-size:12px;background:#161b22;border-top:1px solid #30363d}
#tele div{background:#0d1117;border-radius:4px;padding:4px 6px}
#tele b{display:block;color:#8b949e;font-size:10px;font-weight:500;text-transform:uppercase}
.warn{color:#f0883e}.bad{color:#f85149}.ok{color:#3fb950}
#pads{flex:1;display:flex;min-height:0}
.pad{flex:1;position:relative;touch-action:none}
.pad canvas{width:100%;height:100%;display:block}
#msg{padding:4px 12px;font-size:12px;color:#8b949e;min-height:22px}
#dica{display:none;align-items:center;gap:8px;background:#0a2050;color:#fff;padding:7px 12px;font-size:13px}
#dica.on{display:flex}
#dica button{margin-left:auto;padding:3px 9px}
#gire{display:none;text-align:center;background:#161b22;color:#8b949e;font-size:12px;padding:3px}
@media (orientation:portrait){#gire{display:block}}
@media (orientation:landscape) and (max-height:500px){
  header{padding:4px 10px;gap:6px} button{padding:6px 10px}
  #tele{grid-template-columns:repeat(9,1fr);padding:3px 10px;font-size:11px}
  #tele div{padding:2px 4px} #msg{padding:2px 12px;min-height:18px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
}
#mt{display:none;position:fixed;inset:0;background:#0d1117f2;z-index:5;padding:14px;flex-direction:column;gap:10px;overflow:auto}
#mt.on{display:flex}
#mt h3{margin:0;color:#fff;font-size:16px}
.aviso{background:#3d1d00;border:1px solid #f0883e;color:#ffc58a;border-radius:6px;padding:8px 10px;font-size:13px}
#mtx{display:grid;grid-template-columns:1fr 1fr;gap:10px;max-width:420px;width:100%;align-self:center}
#mtx button{padding:20px 6px;font-size:16px;line-height:1.3;touch-action:none}
#mtx button small{display:block;font-size:11px;font-weight:500;color:#8b949e}
#mtx button.on{background:#da3633;border-color:#da3633;color:#fff}
#mtx button.on small{color:#fff}
#mtx:not(.ok) button{opacity:.35}
#mtx button[data-m="4"]{grid-column:1/3}
.lin{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
#mtp{flex:1;min-width:140px}
/* paisagem: painel dos motores numa tela so (vem por ultimo para valer sobre as regras do #mt) */
@media (orientation:landscape) and (max-height:500px){
  #mt{padding:8px 12px;gap:6px} #mt .aviso{padding:5px 8px;font-size:12px}
  #mtx{grid-template-columns:repeat(5,1fr);max-width:none}
  #mtx button{padding:12px 4px;font-size:15px} #mtx button[data-m="4"]{grid-column:auto}
  #mt > div:last-child{display:none}
}
</style></head><body>

<header>
  <span id="link"></span><span id="st">conectando</span>
  <button id="alt" class="on">ALT HOLD</button>
  <button id="desvio">DESVIO</button>
  <button id="pousar">POUSAR</button>
  <button id="motores">MOTORES</button>
  <button id="site">SITE</button>
  <button id="arm">ARMAR</button>
</header>

<div id="dica"><span id="dicat"></span><button id="dicax">OK</button></div>
<div id="gire">Deite o celular para pilotar melhor &#8635;</div>
<div id="mt">
  <div class="lin"><h3>Teste dos motores</h3><button id="mtf" style="margin-left:auto">FECHAR</button></div>
  <div class="lin">
    <button id="mm1" class="on">SENTIDO (sem helice)</button>
    <button id="mm2">FORCA TOTAL (empuxo)</button>
  </div>
  <div class="aviso" id="mta1"><b>SEM HELICE.</b> Drone desarmado, preso na mao ou na mesa. Segure o botao do motor:
  ele gira enquanto o dedo estiver em cima. Olhe de CIMA e confira o sentido. Ate 30%.</div>
  <div class="aviso" id="mta2" style="display:none"><b>COM HELICE, DRONE PRESO.</b> De cabeca para baixo em cima de um peso,
  na balanca (fase 8). Oculos, maos e rosto longe. Acima de 30% cada aperto dura no maximo 3 s.</div>
  <label class="lin"><input type="checkbox" id="mtok"> <span id="mtokt">Tirei as 4 helices</span></label>
  <div class="lin">Potencia <input type="range" id="mtp" min="5" max="30" value="10"> <b id="mtv">10%</b></div>
  <div style="text-align:center;color:#3fb950;font-size:12px">&#9650; FRENTE (lado do MT3608)</div>
  <div id="mtx">
    <button data-m="3">FL<small>frente-esquerda<br>gira HORARIO &#8635;</small></button>
    <button data-m="0">FR<small>frente-direita<br>gira ANTI-HORARIO &#8634;</small></button>
    <button data-m="2">RL<small>tras-esquerda<br>gira ANTI-HORARIO &#8634;</small></button>
    <button data-m="1">RR<small>tras-direita<br>gira HORARIO &#8635;</small></button>
    <button data-m="4">OS 4 JUNTOS<small>teste de empuxo na balanca</small></button>
  </div>
  <div style="font-size:12px;color:#8b949e">Girou ao contrario: troque os dois fios daquele motor. Girou outro motor:
  confira as soldas dos fios. Nao girou: veja o MOSFET e a solda (manual, guia de defeitos).</div>
</div>

<div id="pads">
  <div class="pad"><canvas id="cL"></canvas></div>
  <div class="pad"><canvas id="cR"></canvas></div>
</div>

<div id="tele">
  <div><b>Roll</b><span id="tr">-</span></div>
  <div><b>Pitch</b><span id="tp">-</span></div>
  <div><b>Yaw</b><span id="ty">-</span></div>
  <div><b>Altura</b><span id="ta">-</span></div>
  <div><b>Vert</b><span id="tv">-</span></div>
  <div><b>Bateria</b><span id="tb">-</span></div>
  <div><b>Frente</b><span id="tf">-</span></div>
  <div><b>IR E/D</b><span id="ti">-</span></div>
  <div><b>Loop</b><span id="tl">-</span></div>
</div>
<div id="msg">Arme com o drone no chao e nivelado. ALT HOLD: manche esquerdo no centro = mantem a altura, para cima = sobe. Soltou o direito = fica parado.</div>

<script>
const S={roll:0,pitch:0,yaw:0,thr:0.5,arm:0,alt:1,av:0,land:0,armT:0};
let ws,alive=0;
// sinc: ja chegou telemetria do DRONE depois de (re)conectar? Antes disso a pagina nao manda
// nada: ela nao sabe se o drone esta armado, e "desarmar" por engano no ar derruba o drone.
let sinc=false;
let avisoRn=0;

// ---- joysticks ----
function pad(cv,vert,onMove){
  const ctx=cv.getContext('2d');
  let cx=0,cy=0,r=0,px=0,py=0,id=null;
  function size(){
    const d=window.devicePixelRatio||1;
    cv.width=cv.clientWidth*d; cv.height=cv.clientHeight*d;
    ctx.setTransform(d,0,0,d,0,0);
    cx=cv.clientWidth/2; cy=cv.clientHeight/2;
    r=Math.min(cx,cy)*0.72; px=cx; py=cy;
    // o manche de throttle desenha onde o throttle ESTA: girar o celular no meio do voo
    // nao pode mexer nele (antes voltava para o minimo no modo manual)
    if(vert && !S.alt) py=cy-(S.thr*2-1)*r;
    draw();
  }
  function draw(){
    ctx.clearRect(0,0,cv.clientWidth,cv.clientHeight);
    ctx.strokeStyle='#30363d'; ctx.lineWidth=2;
    ctx.beginPath(); ctx.arc(cx,cy,r,0,7); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(cx-r,cy); ctx.lineTo(cx+r,cy);
    ctx.moveTo(cx,cy-r); ctx.lineTo(cx,cy+r); ctx.stroke();
    ctx.fillStyle=id!==null?'#1f6feb':'#484f58';
    ctx.beginPath(); ctx.arc(px,py,r*0.28,0,7); ctx.fill();
  }
  function set(x,y){
    let dx=x-cx, dy=y-cy;
    const d=Math.hypot(dx,dy);
    if(d>r){ dx=dx/d*r; dy=dy/d*r; }
    px=cx+dx; py=cy+dy;
    onMove(dx/r, -dy/r);
    draw();
  }
  function release(){
    id=null;
    // Manual: o throttle fica onde esta. ALT HOLD: tudo volta ao centro (centro = mantem a altura).
    if(vert && !S.alt){ px=cx; onMove(0,-(py-cy)/r); }
    else              { px=cx; py=cy; onMove(0,0); }
    draw();
  }
  cv.addEventListener('pointerdown',e=>{id=e.pointerId;cv.setPointerCapture(id);set(e.offsetX,e.offsetY);});
  cv.addEventListener('pointermove',e=>{if(e.pointerId===id)set(e.offsetX,e.offsetY);});
  cv.addEventListener('pointerup',release);
  cv.addEventListener('pointercancel',release);
  addEventListener('resize',size); setTimeout(size,0);
  return { centro(){ px=cx; py=cy; onMove(0,0); draw(); },
           minimo(){ px=cx; py=cy+r; onMove(0,-1); draw(); } };
}

// esquerda: Y = throttle (mantem posicao), X = yaw
const padL=pad(document.getElementById('cL'),true,(x,y)=>{ S.yaw=x; S.thr=Math.max(0,Math.min(1,(y+1)/2)); });
// direita: X = roll, Y = pitch
pad(document.getElementById('cR'),false,(x,y)=>{ S.roll=x; S.pitch=y; });

// ---- botoes ----
document.getElementById('alt').onclick=function(){
  if(S.arm){ msg('Troque o ALT HOLD com o drone desarmado.'); return; }
  S.alt=S.alt?0:1; this.classList.toggle('on',!!S.alt);
  if(S.alt) padL.centro(); else padL.minimo();
};
// desvio de obstaculos (sonar da frente + 2 IR): comeca DESLIGADO; liga quando quiser
document.getElementById('desvio').onclick=function(){
  S.av=S.av?0:1; this.classList.toggle('on',!!S.av);
  msg(S.av?'DESVIO ligado: recua de parede na frente e foge de obstaculo dos lados.':'DESVIO desligado.');
};
document.getElementById('pousar').onclick=function(){
  if(!S.arm) return;
  S.land=1; this.classList.add('on'); msg('Pousando sozinho...');
};
let confirmaT=0;
function botaoArm(){
  const b=document.getElementById('arm');
  b.classList.toggle('on',!!S.arm); b.textContent=S.arm?'DESARMAR':'ARMAR';
}
document.getElementById('arm').onclick=function(){
  if(!S.arm && !S.alt && S.thr>0.05){ msg('Baixe o throttle antes de armar.'); return; }
  // Desarmar CORTA os motores: no ar o drone cai. Pede um segundo toque em 2 s (para descer
  // e POUSAR). Um toque sem querer no meio do voo nao derruba mais o drone.
  if(S.arm && Date.now()-confirmaT>2000){
    confirmaT=Date.now(); this.textContent='CONFIRMA?';
    msg('Toque de novo para DESARMAR: os motores param na hora. Para descer, use POUSAR.');
    setTimeout(()=>{ if(S.arm && Date.now()-confirmaT>=2000) botaoArm(); },2050);
    return;
  }
  confirmaT=0;
  S.arm=S.arm?0:1; S.armT=Date.now(); S.land=0;
  document.getElementById('pousar').classList.remove('on');
  botaoArm();
};
function msg(t){ document.getElementById('msg').textContent=t; }

// ---- diario de voo para o site (voasul.com.br/perfil/NOME/controle-drone) ----
// O site abre esta pagina com ?volta=<endereco do painel>&drone=<id>. Cada voo (armou ->
// desarmou) fica guardado aqui; o botao SITE leva os voos de volta para o diario do drone.
// O site ignora voo repetido (pelo id), entao nada se perde se a volta falhar sem internet.
const Q=new URLSearchParams(location.search);
let volta=Q.get('volta')||'', droneId=Q.get('drone')||'';
try{ if(volta) localStorage.setItem('vs_volta',volta); else volta=localStorage.getItem('vs_volta')||'';
     if(droneId) localStorage.setItem('vs_drone',droneId); else droneId=localStorage.getItem('vs_drone')||''; }catch(_){}
if(!/^https:\/\/(www\.)?voasul\.com\.br\//.test(volta)) volta='';
function voos(){ try{ return JSON.parse(localStorage.getItem('vs_voos')||'[]'); }catch(_){ return []; } }
function guardaVoos(v){ try{ localStorage.setItem('vs_voos',JSON.stringify(v.slice(-30))); }catch(_){} }
function botaoSite(){
  const b=document.getElementById('site'); if(!volta){ b.style.display='none'; return; }
  const n=voos().length; b.style.display='inline-block'; b.textContent=n?('SITE ('+n+' voo'+(n>1?'s':'')+')'):'SITE';
}
let voo=null;
function registraVoo(t){
  if(t.armed && !voo) voo={i:Date.now(),d:new Date().toISOString(),vb0:t.vb,vbMin:t.vb,alt:0};
  if(voo && t.armed){ voo.vbMin=Math.min(voo.vbMin,t.vb); voo.alt=Math.max(voo.alt,t.alt); }
  if(voo && !t.armed){
    voo.s=Math.round((Date.now()-voo.i)/1000);
    if(voo.s>=3){ const v=voos(); v.push({i:voo.i,d:voo.d,s:voo.s,vb0:+voo.vb0.toFixed(2),vb1:+t.vb.toFixed(2),
                  vbMin:+voo.vbMin.toFixed(2),alt:+voo.alt.toFixed(2),st:t.st||''}); guardaVoos(v); }
    voo=null; botaoSite();
  }
}
document.getElementById('site').onclick=()=>{
  if(S.arm){ msg('Pouse e desarme antes de voltar ao site.'); return; }
  msg('Troque o Wi-Fi do celular para a internet. Se a pagina nao abrir, recarregue depois de trocar.');
  const sep=volta.includes('?')?'&':'?';
  location.href=volta+sep+'drone='+encodeURIComponent(droneId)+'&voos='+encodeURIComponent(JSON.stringify(voos()));
};
botaoSite();

// ---- ligacao ----
function connect(){
  ws=new WebSocket('ws://'+location.hostname+':81/');
  ws.onopen =()=>{ document.getElementById('st').textContent='conectado';
                   document.getElementById('link').classList.add('on'); };
  // pela terra, o ponto verde so acende quando o DRONE responde (ver show)
  // Caiu: NAO desarma. O drone, sem comando por 0,4 s, ja pousa sozinho devagar; ao voltar,
  // a pagina espera a telemetria para saber em que estado ele esta.
  ws.onclose=()=>{ document.getElementById('st').textContent='reconectando';
                   document.getElementById('link').classList.remove('on');
                   sinc=false; setTimeout(connect,700); };
  ws.onmessage=e=>{ try{ show(JSON.parse(e.data)); }catch(_){} };
}
connect();

// ---- "app" no iPhone: dica de Adicionar a Tela de Inicio (uma vez) ----
(()=>{
  const app=navigator.standalone||matchMedia('(display-mode: fullscreen), (display-mode: standalone)').matches;
  let visto=''; try{ visto=localStorage.getItem('vs_dica')||''; }catch(_){}
  const d=document.getElementById('dica'), t=document.getElementById('dicat');
  if(!app && !visto){
    t.innerHTML=/iPhone|iPad|iPod/.test(navigator.userAgent)
      ? 'Vire app: toque em Compartilhar (&#9633;&#8593;) &rarr; <b>Adicionar a Tela de Inicio</b>.'
      : 'Vire app: menu do navegador &rarr; <b>Adicionar a tela inicial</b>.';
    d.classList.add('on');
  } else if(app && visto!=='app'){
    t.innerHTML='Desligue o <b>Bloqueio Automatico</b> da tela enquanto voa: tela apagada = sinal perdido = o drone pousa sozinho.';
    d.classList.add('on');
  }
  document.getElementById('dicax').onclick=()=>{ d.classList.remove('on');
    try{ localStorage.setItem('vs_dica', app?'app':'1'); }catch(_){} };
})();

// ---- teste dos motores (so desarmado; o drone corta sozinho 0,25 s depois do ultimo pacote) ----
S.mt=-1;
const MT=document.getElementById('mt'), MTX=document.getElementById('mtx'), MTOK=document.getElementById('mtok');
document.getElementById('motores').onclick=()=>{
  if(S.arm){ msg('Desarme antes de testar os motores.'); return; }
  MT.classList.add('on');
};
document.getElementById('mtf').onclick=()=>{ S.mt=-1; MT.classList.remove('on'); };
MTOK.onchange=()=>MTX.classList.toggle('ok',MTOK.checked);
const MTP=document.getElementById('mtp');
MTP.oninput=e=>document.getElementById('mtv').textContent=e.target.value+'%';
function modoTeste(forca){
  document.getElementById('mm1').classList.toggle('on',!forca);
  document.getElementById('mm2').classList.toggle('on',forca);
  document.getElementById('mta1').style.display=forca?'none':'';
  document.getElementById('mta2').style.display=forca?'':'none';
  document.getElementById('mtokt').textContent=forca?'O drone esta PRESO e ninguem perto das helices':'Tirei as 4 helices';
  MTOK.checked=false; MTX.classList.remove('ok');
  MTP.max=forca?95:30; if(+MTP.value>+MTP.max) MTP.value=MTP.max;
  MTP.oninput({target:MTP});
}
document.getElementById('mm1').onclick=()=>modoTeste(false);
document.getElementById('mm2').onclick=()=>modoTeste(true);
MTX.querySelectorAll('button').forEach(b=>{
  const solta=()=>{ S.mt=-1; b.classList.remove('on'); };
  b.addEventListener('pointerdown',e=>{
    e.preventDefault();
    if(!MTOK.checked){ msg('Marque a confirmacao de seguranca primeiro.'); return; }
    if(S.arm) return;
    S.mt=+b.dataset.m; b.classList.add('on'); b.setPointerCapture(e.pointerId);
  });
  b.addEventListener('pointerup',solta); b.addEventListener('pointercancel',solta);
  b.addEventListener('lostpointercapture',solta);
});

// 50 Hz de comando: menos que isso e o failsafe de 400 ms comeca a disparar
setInterval(()=>{
  if(!ws||ws.readyState!==1||!sinc) return;
  if(S.mt>=0 && !S.arm){
    ws.send('M,'+S.mt+','+(MTP.value/100).toFixed(2));
    return;
  }
  const f=(S.arm?1:0)|(S.alt?2:0)|(S.av?4:0)|(S.land?8:0);
  // desarmado e no primeiro segundo depois de armar: throttle em zero (o drone exige para armar)
  const thr=(!S.arm||Date.now()-S.armT<1000)?0:S.thr;
  ws.send('C,'+S.roll.toFixed(3)+','+S.pitch.toFixed(3)+','+S.yaw.toFixed(3)
          +','+thr.toFixed(3)+','+f);
},20);

const $=i=>document.getElementById(i);
function dist(v){ return v>0? v.toFixed(2)+' m' : '--'; }
let viaTerra=0;
function show(t){
  // estacao terra: avisa se o drone esta respondendo (pelo ESP-NOW)
  if('terra' in t){
    viaTerra=1;
    // rota do radio terra->drone: N normal, L longo alcance (eN/eL = % de entrega)
    const r=t.rota==='L'?' · LONGO ALCANCE '+t.eL+'%':(t.eN!=null?' · rádio '+t.eN+'%':'');
    $('st').textContent=t.drone?'terra + drone ok'+r:'terra ok, SEM SINAL DO DRONE';
    $('link').classList.toggle('on',!!t.drone);
    return;
  }
  $('tr').textContent=t.r.toFixed(1)+'°';
  $('tp').textContent=t.p.toFixed(1)+'°';
  $('ty').textContent=t.y.toFixed(0)+'°';
  $('ta').textContent=t.alt.toFixed(2)+' m';
  $('ta').className=t.snr?'ok':'';
  $('tv').textContent=t.vz.toFixed(2)+' m/s';
  $('tb').textContent=t.vb.toFixed(2)+' V';
  $('tb').className=t.vb<3.35?'bad':t.vb<3.55?'warn':'ok';
  $('tl').textContent=t.hz+' Hz';
  if('fr' in t){
    $('tf').textContent=t.fr<0?'livre':t.fr.toFixed(2)+' m';
    $('tf').className=t.fr>=0&&t.fr<0.9?'warn':'';
    if(t.ir<0){$('ti').textContent='desligado';$('ti').className='';}
    else{$('ti').textContent=(t.ir&1?'■':'□')+' '+(t.ir&2?'■':'□');
    $('ti').className=t.ir?'warn':'';}
  }
  if(t.st) msg(t.st);
  registraVoo(t);
  // O drone reiniciou sozinho (queda de energia / travou): e isso que derruba a conexao.
  if(t.rr && t.rn!==avisoRn){
    avisoRn=t.rn;
    $('dicat').innerHTML='<b>O drone REINICIOU sozinho: '+t.rr+'</b> ('+t.rn+'x desde que ligou). '+
      (t.rr.indexOf('energia')>=0?'A bateria afundou: carregue, ligue direto no J1 (sem a placa do DANP) e confira o C2 junto do ESP32.':'Anote quando acontece e me avise.');
    $('dica').classList.add('on');
  }
  if(!sinc){
    // Primeira telemetria depois de conectar: adota o estado do drone. Se ele esta armado
    // (pousando sozinho depois da queda do sinal, ou a pagina foi recarregada no ar), segue
    // armado e o pouso continua; mandar "desarmado" aqui cortaria os motores no ar.
    sinc=true;
    if(t.armed && !S.arm){ S.arm=1; S.armT=Date.now()-5000; botaoArm(); msg('Drone armado: controle retomado. Ele continua o pouso.'); }
  }
  // O drone desarmou sozinho (pousou, bateria, capotou). Espera 0,7 s depois de ARMAR:
  // a telemetria que ja estava a caminho ainda diz "desarmado".
  if(!t.armed && S.arm && Date.now()-S.armT>700){
    S.arm=0; S.land=0; $('pousar').classList.remove('on'); botaoArm();
  }
}
</script></body></html>)HTML";

// Bedieningspagina (wordt door de ESP32 zelf geserveerd).
#pragma once
#include <Arduino.h>

static const char WEBPAGINA[] PROGMEM = R"HTML(<!DOCTYPE html>
<html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Silhouet-wisselaar</title>
<style>
 :root{--hout:#c9a27a;--donker:#3b2e24;--licht:#f6f1ea}
 body{font-family:system-ui,sans-serif;background:var(--licht);color:var(--donker);margin:0;padding:20px;max-width:520px;margin:auto}
 h1{font-size:1.4rem;margin:.2rem 0 1rem}
 .kaart{background:#fff;border-radius:10px;padding:14px 16px;margin-bottom:14px;box-shadow:0 1px 3px #0001}
 .rij{display:flex;flex-wrap:wrap;gap:8px}
 button{font:inherit;border:0;border-radius:8px;padding:10px 14px;background:var(--hout);color:var(--donker);cursor:pointer}
 button.actief{background:var(--donker);color:#fff}
 button.licht{background:#eee}
 label{display:block;margin:.4rem 0}
 input[type=range]{width:100%}
 .status{font-size:.95rem;line-height:1.6}
 .fout{color:#b3261e}
 small{color:#7a6a5c}
</style></head><body>
<h1>Silhouet-wisselaar</h1>
<div class="kaart status" id="status">Verbinden…</div>
<div class="kaart"><b>Silhouetten</b><div class="rij" id="vormen" style="margin-top:8px"></div>
 <div class="rij" style="margin-top:8px"><button class="licht" onclick="api('chaos')">Chaos</button>
 <button class="licht" onclick="api('stop')">Stop</button></div></div>
<div class="kaart"><label><input type="checkbox" id="show" onchange="api('show?aan='+(this.checked?1:0))"> Automatische show</label>
 <label>Snelheid: <span id="rpmtxt"></span> omw/min
 <input type="range" id="rpm" min="0.5" max="20" step="0.5" onchange="api('snelheid?rpm='+this.value)"></label></div>
<div class="kaart"><b>Onderhoud</b>
 <div class="rij" style="margin-top:8px">
  <button class="licht" onclick="api('stap?omw=-0.05')">◀ bijdraaien</button>
  <button class="licht" onclick="api('stap?omw=0.05')">bijdraaien ▶</button>
  <button class="licht" onclick="api('zoek')">Nulstand zoeken</button>
  <button class="licht" onclick="kal()">Kalibreren</button></div>
 <small>Kalibreren alleen in de montagestand: alle streepjes op de lagen wijzen naar voren.</small></div>
<script>
let s={};
async function api(p){try{const r=await fetch('/api/'+p);s=await r.json();toon();}catch(e){}}
function kal(){if(confirm('Staan alle lagen in de montagestand (streepjes naar voren)?'))api('kalibreer?zeker=ja');}
function toon(){
 const v=document.getElementById('vormen');
 if(v.childElementCount!==s.vormen.length){v.innerHTML='';s.vormen.forEach((f,i)=>{const b=document.createElement('button');b.textContent=f.naam;b.onclick=()=>api('vorm?i='+i);v.appendChild(b);});}
 [...v.children].forEach((b,i)=>b.className=(s.vorm===i?'actief':'')+(s.doel===i?' actief':''));
 const naam=s.vorm>=0?s.vormen[s.vorm].naam:(s.doel>=0?'→ '+s.vormen[s.doel].naam:'—');
 document.getElementById('status').innerHTML=
  `Toestand: <b>${s.toestand}</b> · silhouet: <b>${naam}</b><br>`+
  `As: ${s.psi.toFixed(2)} omw. (venster ${s.venster[0]}–${s.venster[1]}) · tijd ${s.tijd}`+
  (s.fout?`<div class="fout">${s.fout}</div>`:'');
 document.getElementById('show').checked=s.show;
 const r=document.getElementById('rpm');r.max=s.rpmMax;if(document.activeElement!==r)r.value=s.rpm;
 document.getElementById('rpmtxt').textContent=s.rpm;
}
setInterval(()=>api('status'),1000);api('status');
</script></body></html>)HTML";

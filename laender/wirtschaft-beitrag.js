/* wirtschaft-beitrag.js - Standard-Baustein "Beiträge zum BIP-Wachstum" für die Wirtschaftsseiten aller Länder (USA, UK, Australien, Kanada, Neuseeland, weitere).
   Felix, 2026-12-27: gehört als Standard auf jede Länder-Wirtschaftsseite (Vorlage: Australien).
   Aufruf: wirtschaftBeitrag({host:"bt", titel:"...", unter:"...", n:12, lab:q=>"Q3 2026", komp:[[key,label,farbe],...], daten:{key:[[periode,wert],...]}, bip:[[periode,wert],...], fuss:"Quelle ..."})
   Alle Werte in Prozentpunkten Wachstum der jeweiligen Periode. Das BIP wird als Punkt gezeichnet, die Beiträge als gestapelte Balken (positiv nach oben, negativ nach unten). */
(function(){
 var NS="http://www.w3.org/2000/svg";
 if(!document.getElementById("wb-css")){
  var st=document.createElement("style");st.id="wb-css";
  st.textContent=".wb{background:var(--flaeche);border:1px solid var(--rand);border-radius:12px;padding:12px 14px;box-shadow:var(--schatten);margin-bottom:14px}"+
   ".wb .wb-kopf{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:baseline;margin-bottom:6px}.wb .wb-kopf h3{margin:0;font-size:15px}.wb .wb-kopf span{font-size:12.5px;color:var(--text2)}"+
   ".wb .wb-leg{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--text2);margin:4px 0 6px}.wb .wb-leg i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:4px;vertical-align:-1px}"+
   ".wb svg{width:100%;height:auto;display:block}.wb svg text{font-size:11px;fill:var(--text2)}.wb svg g.wb-s{cursor:pointer}.wb svg g.wb-s:hover rect,.wb svg g.wb-s:focus rect{opacity:.8}.wb svg g.wb-s:focus{outline:none}"+
   ".wb .wb-info{font-size:12.5px;color:var(--text);margin-top:6px;min-height:34px}.wb .wb-fuss{font-size:12px;color:var(--stumm);margin-top:6px}";
  document.head.appendChild(st)}
 function el(n,a,p){var e=document.createElementNS(NS,n);for(var k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e}
 function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]})}
 function nf(v,d){return v.toLocaleString("de-DE",{minimumFractionDigits:d,maximumFractionDigits:d})}
 function plus(v,d){return (v>0?"+":"")+nf(v,d)}
 function at(a,q){if(!a)return null;for(var i=0;i<a.length;i++)if(a[i][0]===q)return a[i][1];return null}
 window.wirtschaftBeitrag=function(o){
  var host=document.getElementById(o.host);if(!host)return;
  var n=o.n||12,komp=o.komp,B=o.daten,bip=o.bip||[],lab=o.lab||function(q){return q};
  var qs=bip.slice(-n).map(function(p){return p[0]});
  if(!qs.length){host.innerHTML='<div class="hinw">Noch keine Daten für die Beiträge zum Wachstum.</div>';return}
  host.className="wb";
  host.innerHTML='<div class="wb-kopf"><h3>'+esc(o.titel||"Beiträge zum BIP-Wachstum")+'</h3><span>'+esc(o.unter||("in Prozentpunkten, letzte "+qs.length+" Perioden"))+'</span></div><div class="wb-leg"></div><svg viewBox="0 0 1000 300" role="img" aria-label="Beiträge zum BIP-Wachstum nach Verwendung"></svg><div class="wb-info">Balken anklicken oder mit der Maus darüberfahren.</div>'+(o.fuss?'<div class="wb-fuss">'+esc(o.fuss)+'</div>':'');
  var leg=host.querySelector(".wb-leg"),svg=host.querySelector("svg"),info=host.querySelector(".wb-info");
  leg.innerHTML=komp.map(function(t){return '<span><i style="background:'+t[2]+'"></i>'+esc(t[1])+'</span>'}).join("")+'<span><i style="background:var(--text);border-radius:50%"></i>BIP gesamt</span>';
  var Wd=1000,Hd=300,L=44,R=10,T=14,Bm=30;
  var sums=qs.map(function(q){var p=0,m=0;komp.forEach(function(t){var v=at(B[t[0]],q);v=v===null?0:v;if(v>=0)p+=v;else m+=v});return [p,m]});
  var bipV=qs.map(function(q){var v=at(bip,q);return v===null?0:v});
  var mx=Math.max(1,Math.max.apply(null,sums.map(function(s){return s[0]})),Math.max.apply(null,bipV))*1.1,mn=Math.min(-1,Math.min.apply(null,sums.map(function(s){return s[1]})),Math.min.apply(null,bipV))*1.1;
  var step=(mx-mn)>14?2:1;
  function Y(v){return T+(1-(v-mn)/(mx-mn))*(Hd-T-Bm)}
  var bw=(Wd-L-R)/qs.length*.62;function X(i){return L+(i+.5)*(Wd-L-R)/qs.length}
  for(var v=Math.ceil(mn/step)*step;v<=mx;v+=step){el("line",{x1:L,x2:Wd-R,y1:Y(v),y2:Y(v),stroke:v===0?"var(--text2)":"var(--raster)"},svg);var t=el("text",{x:L-6,y:Y(v)+4,"text-anchor":"end"},svg);t.textContent=nf(v,0)}
  function text(q){var b=at(bip,q);return lab(q)+": BIP "+(b===null?"–":plus(b,1)+" %")+" · "+komp.map(function(t){var x=at(B[t[0]],q);return t[1]+" "+(x===null?"–":plus(x,1))}).join(" · ")+" (Prozentpunkte)"}
  qs.forEach(function(q,i){var p=0,m=0;var g=el("g",{tabindex:0,role:"img","class":"wb-s","aria-label":lab(q)},svg);
   komp.forEach(function(t){var v=at(B[t[0]],q);v=v===null?0:v;var y0,y1;if(v>=0){y0=p;p+=v;y1=p}else{y0=m;m+=v;y1=m}
    var r=el("rect",{x:X(i)-bw/2,y:Y(Math.max(y0,y1)),width:bw,height:Math.max(.5,Math.abs(Y(y0)-Y(y1))),fill:t[2]},g);var ti=el("title",{},r);ti.textContent=t[1]+": "+plus(v,1)+" Pp."});
   var b=at(bip,q);if(b!==null)el("circle",{cx:X(i),cy:Y(b),r:5,fill:"var(--text)",stroke:"var(--flaeche)","stroke-width":1.5},g);
   var lb=el("text",{x:X(i),y:Hd-10,"text-anchor":"middle"},svg);lb.textContent=(o.kurz?o.kurz(q):lab(q));
   var f=function(){info.textContent=text(q)};g.addEventListener("mouseenter",f);g.addEventListener("focus",f);g.addEventListener("click",f)});
  info.textContent=text(qs[qs.length-1]);
 };
 /* Hilfsfunktion: Beiträge aus Niveaureihen berechnen (Kettenvolumen). Beitrag = Veränderung der Komponente / BIP der Vorperiode * 100, Importe mit umgekehrtem Vorzeichen.
    niv = {bip:[[q,v]], key:[[q,v]], ...}; vorz = {key:-1} für Abzugsposten; rest = Schlüssel für die Restgröße (BIP-Wachstum minus Summe) oder null. */
 window.wirtschaftBeitragAusNiveau=function(niv,keys,vorz,rest,restLabel){
  var bip=niv.bip,out={},bipQ=[];
  for(var i=1;i<bip.length;i++){var q=bip[i][0];bipQ.push([q,(bip[i][1]/bip[i-1][1]-1)*100])}
  keys.forEach(function(k){var a=niv[k]||[],d={},r=[];a.forEach(function(p){d[p[0]]=p[1]});
   for(var i=1;i<bip.length;i++){var q=bip[i][0],q0=bip[i-1][0];if(d[q]!==undefined&&d[q0]!==undefined)r.push([q,(d[q]-d[q0])/bip[i-1][1]*100*((vorz&&vorz[k])||1)])}
   out[k]=r});
  if(rest){var r2=[];bipQ.forEach(function(p){var s=0;keys.forEach(function(k){var v=at(out[k],p[0]);if(v!==null)s+=v});r2.push([p[0],p[1]-s])});out[rest]=r2}
  return {beitrag:out,bip:bipQ};
 };
})();

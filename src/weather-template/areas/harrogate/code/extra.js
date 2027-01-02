var METW={{BLOCK:METW}};
function moLink(u){return /^https:\/\/www\.metoffice\.gov\.uk\//.test(String(u||""))?String(u):"https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings"}
function renderMetw(){var el=$("metw");if(!el)return;var M=METW||{},it=M.items||[],old=M.asofMs&&Date.now()-M.asofMs>108e5;
 if(!M.asofMs){el.innerHTML='<p class="small">Met Office warnings have not been fetched for this copy of the page. See <a href="https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings" target="_blank" rel="noopener">Met Office weather warnings</a>.</p>';return}
 el.innerHTML=(it.length?'<ul class="wq" style="list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px">'+it.map(function(x){return '<li><span><b><a href="'+he(moLink(x.l))+'" target="_blank" rel="noopener">'+he(x.t)+'</a></b>'+(x.d?'<br><span class="small">'+he(x.d)+'</span>':'')+'</span></li>'}).join("")+'</ul>':'<b>No Met Office weather warnings are in force for Yorkshire &amp; Humber</b>')+
 '<p class="small" style="margin:6px 0 0">Source: Met Office, Yorkshire &amp; Humber warnings feed, checked '+fmMs(M.asofMs)+(old?' <b>and now out of date, so check the Met Office</b>':'')+'. &copy; Crown copyright. <a href="https://www.metoffice.gov.uk/weather/warnings-and-advice/uk-warnings" target="_blank" rel="noopener">All Met Office warnings</a>.</p>'}
var HARW={{BLOCK:HARW}};
var HARWLL=[53.993714,-1.511011];
function renderHarw(){var el=$("air"),H=HARW;if(!el||!H||!H.asofMs)return;var age=(Date.now()-H.asofMs)/36e5,
 cell=function(lab,x){return '<div><div class="pl">'+lab+'</div>'+(x?'<b>'+Math.round(x[0])+'</b><br><span class="dq dq'+aqBand(x[1])+'">'+AQLAB[x[1]]+' '+x[1]+'</span>':'<span class="small">not measured</span>')+'</div>'},
 ov=Math.max(H.pm25?H.pm25[1]:0,H.pm10?H.pm10[1]:0),d=dist(LAT,LON,HARWLL[0],HARWLL[1]),
 div=document.createElement("div");div.className="aqs";div.id="harw";
 div.innerHTML='<h3>Harrogate Woodlands</h3><div class="small">About '+Math.round(d)+' km '+bearing(LAT,LON,HARWLL[0],HARWLL[1])+' of '+he(LOC.name)+'. Particles only: 24-hour running means from the UK-AIR Yorkshire &amp; Humber table at '+he(H.when)+' UK time'+(age>6?' <b style="color:var(--poor)">(about '+Math.round(age)+' hours old)</b>':'')+'. Overall: <span class="dq dq'+aqBand(ov)+'"><i class="cd"></i>'+(ov?AQLAB[ov]+' '+ov:'n/a')+'</span></div><div class="aqg">'+cell("PM2.5",H.pm25)+cell("PM10",H.pm10)+'</div>';
 var first=el.querySelector(".aqs");if(first)el.insertBefore(div,first);else el.appendChild(div)}
var renderAir_lh=renderAir;renderAir=function(){renderAir_lh.apply(this,arguments);try{renderHarw()}catch(e){}};
var setTab_lh=setTab;setTab=function(){setTab_lh.apply(this,arguments);try{renderMetw()}catch(e){}};

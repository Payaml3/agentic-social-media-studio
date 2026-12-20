// Engagement from the watch page's own data, so it works in a background tab (the rendered counts do not load there).
window.__eng = async function(id){
 id = id || new URL(location.href).searchParams.get('v');
 const h = await fetch('/watch?v=' + id).then(r => r.text());
 const views = +((h.match(/"viewCount":"(\d+)"/) || [])[1] || 0);
 const likes = +(((h.match(/along with ([\d,]+) other/) || [])[1] || '0').replace(/,/g, ''));
 const c = (h.match(/"contextualInfo":\{"runs":\[\{"text":"([^"]+)"/) || [])[1] || '';
 const comments = /k$/i.test(c) ? parseFloat(c) * 1e3 : /m$/i.test(c) ? parseFloat(c) * 1e6 : parseFloat(c) || 0;
 const desc = JSON.parse('"' + ((h.match(/"shortDescription":"((?:[^"\\]|\\.)*)"/) || [])[1] || '') + '"');
 return {views, likes_per_1k: views ? +(likes / views * 1000).toFixed(1) : null,
         comments_per_1k: views ? +(comments / views * 1000).toFixed(2) : null,
         desc_first_line: desc.split('\n')[0].slice(0, 160),
         asks: (desc.match(/(comment|follow|subscribe|let me know)[^.!?\n]*/ig) || []).slice(0, 3)};
};
window.__an = async function(step=0.5, maxT=90, sheetTimes=[0.1,1,2,3,5,8,12,20]){
 const v=document.querySelector('video.html5-main-video'); v.muted=true; v.pause();
 const seek=t=>new Promise(r=>{const h=()=>{v.removeEventListener('seeked',h);r()}; v.addEventListener('seeked',h); v.currentTime=t; setTimeout(r,2500)});
 const c=document.createElement('canvas'); c.width=27;c.height=48; const x=c.getContext('2d',{willReadFrequently:true});
 const end=Math.min(v.duration-0.1,maxT); let prev=null, cuts=[];
 for(let t=0;t<=end;t+=step){ await seek(t); x.drawImage(v,0,0,27,48); const d=x.getImageData(0,0,27,48).data;
  if(prev){let s=0; for(let i=0;i<d.length;i+=4){s+=Math.abs(d[i]-prev[i])+Math.abs(d[i+1]-prev[i+1])+Math.abs(d[i+2]-prev[i+2]);} s/=(d.length/4*3); if(s>28) cuts.push(+t.toFixed(2));}
  prev=d; }
 const W=180,H=320; const sh=document.createElement('canvas'); sh.width=W*sheetTimes.length; sh.height=H; const sx=sh.getContext('2d');
 for(let i=0;i<sheetTimes.length;i++){ if(sheetTimes[i]>v.duration) continue; await seek(sheetTimes[i]); sx.drawImage(v,i*W,0,W,H); sx.fillStyle='#ff0';sx.font='bold 22px sans-serif'; sx.fillText(sheetTimes[i]+'s',i*W+6,26);}
 document.getElementById('__sheet')?.remove(); sh.id='__sheet'; Object.assign(sh.style,{position:'fixed',left:'0',top:'0',zIndex:999999,width:'100vw',height:'auto',background:'#000'}); document.body.appendChild(sh);
 const info=document.querySelector('#info-container')?.innerText||'';
 return {title:document.title.replace(' - YouTube',''), info:info.slice(0,40), dur:+v.duration.toFixed(1), cuts:cuts.length, avgShot:+(end/(cuts.length+1)).toFixed(2), first3sCuts:cuts.filter(t=>t<=3).length};
};
window.__cc = async function(upto=12){ const mp=document.getElementById('movie_player'); try{mp.loadModule('captions'); mp.setOption('captions','track',{languageCode:'en'});}catch(e){} const v=document.querySelector('video.html5-main-video'); v.muted=true; v.currentTime=0; v.playbackRate=1.5; await v.play().catch(e=>0); let out=[],last=''; const t0=Date.now(); while(v.currentTime<upto && Date.now()-t0<20000){ const s=[...document.querySelectorAll('.ytp-caption-segment')].map(e=>e.innerText).join(' ').trim(); if(s && s!==last){ out.push(v.currentTime.toFixed(1)+' '+s); last=s;} await new Promise(r=>setTimeout(r,250)); } v.pause(); const txt=out.map(o=>o.slice(o.indexOf(' ')+1)); return out.length? out.filter((o,i)=>i==out.length-1 || !txt[i+1].includes(txt[i].split(' ').slice(-3).join(' '))).join(' | ').slice(0,900) : 'none' };
await new Promise(r=>setTimeout(r,1500)); const cc=await window.__cc(9); const a=await window.__an(0.5,45,[0.1,1,2,3,5,8]); a.cc=cc; a.engagement=await window.__eng(); a;

"""Interfaz ligera sobre los jobs existentes; sin dependencias de frontend."""
# ruff: noqa: E501
from fastapi.responses import HTMLResponse


def dashboard() -> HTMLResponse:
    return HTMLResponse("""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Comments Lab · TikTok</title>
<style>
:root{font-family:Inter,ui-sans-serif,system-ui,sans-serif;color:#e8e8e5;background:#101210;
--muted:#a0a6a0;--line:#353b35;--accent:#baf46b}*{box-sizing:border-box}
body{margin:0;background:radial-gradient(circle at 80% 0%,#293828 0,transparent 34%),#101210}
a{color:var(--accent)}button,input,select{font:inherit}button{cursor:pointer}
.wrap{max-width:1100px;margin:auto;padding:32px 24px 80px}.top{display:flex;justify-content:space-between;
align-items:center;border-bottom:1px solid var(--line);padding-bottom:18px}.brand{font-size:14px;font-weight:800;
letter-spacing:.13em;text-transform:uppercase}.tag{font-size:12px;color:var(--muted)}
main{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(280px,.8fr);gap:42px;margin-top:72px}
.eyebrow{color:var(--accent);font-family:ui-monospace,monospace;font-size:12px;letter-spacing:.12em}
h1{font-size:clamp(44px,7vw,84px);line-height:.95;letter-spacing:-.07em;margin:18px 0 24px;max-width:740px}
.lead{color:#b8beb8;font-size:17px;line-height:1.55;max-width:620px;margin-bottom:36px}
.panel{background:#1c211d;border:1px solid #4a5548;padding:26px;box-shadow:12px 12px 0 #0a0d0a}
label{display:block;font-size:13px;font-weight:700;margin:18px 0 8px}input,select{width:100%;border:1px solid #5a6658;
background:#111511;color:#fff;padding:13px 14px;border-radius:0;outline:none}input:focus,select:focus,
button:focus-visible,a:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.row{display:grid;grid-template-columns:1fr 1fr;gap:14px}.check{display:flex;align-items:center;gap:10px;
font-weight:400;color:#c8cec7}.check input{width:auto;accent-color:var(--accent)}
.submit{width:100%;background:var(--accent);color:#111;border:0;padding:15px;margin-top:20px;font-weight:800}
.submit:disabled{opacity:.55;cursor:wait}.side{border-top:2px solid var(--accent);padding-top:22px;align-self:start}
.side h2{font-size:20px;margin:0 0 18px}.step{display:grid;grid-template-columns:34px 1fr;gap:12px;
padding:17px 0;border-bottom:1px solid var(--line);color:#b8beb8;font-size:14px}.num{color:var(--accent);
font-family:ui-monospace,monospace}.result{margin-top:52px;border-top:1px solid var(--line);padding-top:24px;
display:none}.result.show{display:block}.stats{display:flex;gap:28px;flex-wrap:wrap}.stat b{display:block;font-size:30px}
.stat span{font-size:12px;color:var(--muted)}.actions{display:flex;gap:12px;margin-top:24px;flex-wrap:wrap}
.actions button,.actions a{display:inline-block;border:1px solid var(--accent);background:transparent;color:var(--accent);
padding:10px 14px;text-decoration:none;font-size:13px}.comment{border-bottom:1px solid var(--line);padding:14px 0;
color:#cbd0cb;font-size:14px}.comment b{color:#fff}.warn{color:#e8c089}.status{min-height:24px;color:var(--accent);
font-family:ui-monospace,monospace;font-size:13px;margin-top:16px}
@media(max-width:760px){main{display:block;margin-top:42px}.side{margin-top:48px}.wrap{padding:20px 18px 60px}}
</style></head><body><div class="wrap"><header class="top"><div class="brand">Comments Lab <span style="color:var(--accent)">/</span> TikTok</div>
<a class="tag" href="/docs">API Docs ↗</a></header><main><section><div class="eyebrow">EXTRACCIÓN / 01</div>
<h1>Comentarios, directo a tus datos.</h1><p class="lead">Ingresa un enlace de TikTok. El navegador propio intenta
la extracción primero y la API recurre a otros proveedores si el resultado queda parcial.</p>
<form id="form" class="panel"><label for="url">Enlace del video</label><input id="url" name="url" type="url"
placeholder="https://www.tiktok.com/@usuario/video/..." required autocomplete="url">
<div class="row"><div><label for="backend">Proveedor</label><select id="backend" name="backend">
<option value="auto">Automático</option><option value="browser">Navegador propio</option>
<option value="tikwm">TikWM</option><option value="tiktokapi">TikTokApi</option></select></div>
<div><label for="max">Máximo de comentarios</label><input id="max" name="max" type="number" min="0" value="0"></div></div>
<label class="check"><input id="replies" type="checkbox" checked>Incluir respuestas</label>
<label for="key">Clave API (si tu instancia la requiere)</label><input id="key" type="password" autocomplete="off">
<button id="submit" class="submit" type="submit">Iniciar extracción ↗</button>
<div id="status" class="status" role="status" aria-live="polite"></div></form></section>
<aside class="side"><h2>Cómo funciona</h2><div class="step"><span class="num">01</span><span>TikTok abre en Camoufox y firma sus propias solicitudes de comentarios.</span></div>
<div class="step"><span class="num">02</span><span>La API pagina, une respuestas y deduplica los registros por ID.</span></div>
<div class="step"><span class="num">03</span><span>Si la extracción queda parcial, compara el resultado con los proveedores de respaldo.</span></div>
<div class="step"><span class="num">04</span><span>Descarga los datos en JSON o CSV. Los jobs persisten tras reinicios.</span></div></aside></main>
<section id="result" class="result" aria-live="polite"><div class="eyebrow">RESULTADO / 02</div><h2 id="headline">Extracción lista</h2>
<div class="stats"><div class="stat"><b id="total">—</b><span>Registros</span></div><div class="stat"><b id="top-count">—</b><span>Principales</span></div>
<div class="stat"><b id="reply-count">—</b><span>Respuestas</span></div><div class="stat"><b id="source">—</b><span>Proveedor</span></div></div>
<p id="warnings" class="warn"></p><div class="actions"><button id="csv">Descargar CSV</button><button id="json">Descargar JSON</button></div>
<div id="preview"></div></section></div><script>
const $=id=>document.getElementById(id),form=$('form');let jobId=null,data=null,key='';
function headers(json=false){return {...(key?{'X-API-Key':key}:{}),...(json?{'Content-Type':'application/json'}:{})}}
async function checked(res){if(!res.ok){let body=await res.json().catch(()=>({}));throw Error(body.error||`HTTP ${res.status}`)}return res}
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
form.addEventListener('submit',async e=>{e.preventDefault();$('submit').disabled=true;$('result').classList.remove('show');
 key=$('key').value;jobId=null;data=null;$('status').textContent='Creando job…';try{
 const res=await checked(await fetch('/v1/comments',{method:'POST',headers:headers(true),body:JSON.stringify({
 url:$('url').value,backend:$('backend').value,max_comments:Number($('max').value)||0,
 include_replies:$('replies').checked,async:true})}));jobId=(await res.json()).job_id;
 for(;;){await delay(3000);const state=await (await checked(await fetch(`/v1/jobs/${jobId}`,{headers:headers()}))).json();
 $('status').textContent=`${state.status} · ${state.extracted} registros`;if(state.status==='error')throw Error(state.error||'Extracción fallida');
 if(state.status==='done')break}
 data=await (await checked(await fetch(`/v1/jobs/${jobId}/result`,{headers:headers()}))).json();
 $('status').textContent='Extracción terminada';$('result').classList.add('show');$('result').scrollIntoView({behavior:'smooth'});
 $('headline').textContent=data.complete?'Extracción terminada':'Extracción parcial';$('total').textContent=data.count;
 $('top-count').textContent=data.top_level_count;$('reply-count').textContent=data.reply_count;
 $('source').textContent=data.backend;$('warnings').textContent=(data.warnings||[]).join(' · ');
 const preview=$('preview');preview.replaceChildren();for(const comment of data.comments.slice(0,12)){
 const row=document.createElement('div');row.className='comment';const name=document.createElement('b');
 name.textContent=(comment.is_reply?'↳ ':'')+(comment.author?.username||'usuario');row.append(name,' · '+comment.text);preview.append(row)}
 }catch(err){$('status').textContent=err.message}finally{$('submit').disabled=false}});
async function download(format){if(!jobId)return;try{const res=await checked(await fetch(
 `/v1/jobs/${jobId}/result?format=${format}`,{headers:headers()}));const blob=await res.blob();
 const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download=`tiktok-${data.video_id}.${format}`;
 document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),1000)
 }catch(err){$('status').textContent=err.message}}
 $('csv').addEventListener('click',()=>download('csv'));$('json').addEventListener('click',()=>download('json'));
</script></body></html>""")

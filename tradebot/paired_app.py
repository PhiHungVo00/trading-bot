"""One paired product shell; standalone research viewers remain standalone."""
from __future__ import annotations

import json

_TABS = (
    ("bot", "/#bot", "Bot", "Bot", "M8 7h8v13H8z M10 4h4 M10 11h4 M10 15h4"),
    ("watch", "/#watch", "Thị trường", "Markets", "M3 19h18 M4 16l5-5 4 3 6-8 M16 6h3v3"),
    ("lab", "/lab/", "Chiến lược", "Strategy", "M9 3h6 M10 3v6l-6 9v2h16v-2l-6-9V3 M8 14h8"),
    ("news", "/news/", "Tin tức", "News", "M4 4h14v16H4z M18 8h3v12h-3 M7 8h8 M7 12h8 M7 16h5"),
    ("settings", "/#settings", "Cài đặt", "Settings", "M4 7h16 M4 17h16 M9 4v6 M15 14v6"),
)


def _label(vi, en):
    return f'<span class="paper-vi" lang="vi">{vi}</span><span class="paper-en" lang="en">{en}</span>'


def _link(tab, current=None, *, root=False):
    key, href, vi, en, icon = tab
    cls = "tab paper-external" if root else "paper-app-link"
    active = ' aria-current="page"' if key == current else ""
    return (f'<a class="{cls}" data-app-tab="{key}" data-paper-vi="{vi}" data-paper-en="{en}" href="{href}"{active}>'
            f'<svg class="paper-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{icon}"/></svg>'
            f'{_label(vi,en)}</a>')


_COMMON_STYLE = """
.paper-en{display:none!important}
html[lang=en] .paper-en{display:inline!important}
html[lang=en] .paper-vi{display:none!important}
.paper-nav-icon{width:20px;height:20px;flex:none}
.paper-external{text-decoration:none}
@media(max-width:680px){
 #nav .tab{flex:1 1 0;min-width:0;padding:6px 1px;font-size:12px;line-height:1.15;text-align:center;gap:3px}
 #nav .tab span{white-space:normal;overflow-wrap:normal}
}
"""

_MOUNT_STYLE = """
:root{--shell-bg:#fffbf7;--shell-paper:#fffefc;--shell-line:#e8dce9;--shell-ink:#352d43;
--shell-muted:#62576e;--shell-accent:#7654a6;--shell-wash:#f1eaf9;--shell-ring:#986db6}
:root[data-theme=dark],:root.dark{--shell-bg:#201a29;--shell-paper:#2b2236;--shell-line:#4d4057;
--shell-ink:#f7eef8;--shell-muted:#cbbdce;--shell-accent:#d8b9f8;--shell-wash:#443454;--shell-ring:#d8b9f8}

#paper-app-nav{position:fixed;z-index:6;left:0;top:64px;bottom:0;width:185px;background:var(--shell-paper);
border-right:1px solid var(--shell-line);display:flex;flex-direction:column;gap:5px;padding:20px 12px}
#paper-app-nav .paper-app-link{display:flex;align-items:center;gap:9px;min-height:48px;
padding:9px 10px;border-radius:14px;text-decoration:none;color:var(--shell-muted);font:650 14px/1.25 system-ui,sans-serif}
#paper-app-nav .paper-app-link[aria-current=page]{background:var(--shell-wash);color:var(--shell-accent)}
#paper-app-nav a:focus-visible{outline:3px solid var(--shell-ring);outline-offset:2px}
body.paper-app-mounted>header{height:64px;position:sticky;top:0;z-index:7;
color:var(--shell-ink);background:var(--shell-paper);border-bottom:1px solid var(--shell-line);padding:7px 24px;gap:8px;flex-wrap:nowrap}
body.paper-app-mounted>header .brand{font-size:19px;letter-spacing:-.025em;min-width:0}
body.paper-app-mounted>header .headerActions{flex-wrap:nowrap;flex:none}
body.paper-app-mounted>header .langBtn{color:var(--shell-accent);background:var(--shell-bg);border-color:var(--shell-line);min-width:44px;min-height:44px}
body.paper-app-mounted>header .brand small{color:var(--shell-muted);font-size:12px}
body.paper-app-mounted>header .badge,body.paper-app-mounted>header .pill{color:var(--shell-accent);background:var(--shell-wash);border-color:var(--shell-line)}
.paper-mount-logo{height:36px;width:36px;object-fit:contain;display:inline-block;vertical-align:middle;margin-right:8px;border-radius:13px;background:var(--shell-wash)}
.paper-mount-logo[hidden]{display:none!important}
body.paper-app-mounted:not(.paper-market-mounted)>main{max-width:none;width:calc(100% - 185px);margin-left:185px}
body.paper-market-mounted .layout{display:block}
body.paper-market-mounted .rail{display:none}
body.paper-market-mounted main.main{width:calc(100% - 185px);margin-left:185px;max-width:none}
body.paper-market-mounted main #nav{display:flex;flex-direction:row;flex-wrap:wrap;gap:6px;margin:0 0 12px}
body.paper-market-mounted main #nav a{min-width:44px;min-height:44px;padding:4px 9px}
@media(max-width:850px){#paper-app-nav{width:154px}
 body.paper-app-mounted:not(.paper-market-mounted)>main,body.paper-market-mounted main.main{margin-left:154px;width:calc(100% - 154px)}
 body.paper-app-mounted #localNav{left:154px}}
@media(max-width:680px){
 #paper-app-nav{top:auto;bottom:0;left:0;right:0;width:auto;height:calc(74px + env(safe-area-inset-bottom));flex-direction:row;align-items:stretch;padding:4px 6px calc(4px + env(safe-area-inset-bottom));gap:3px;border:0;border-top:1px solid var(--shell-line)}
 #paper-app-nav .paper-app-link{flex:1 1 0;min-width:0;flex-direction:column;justify-content:center;gap:3px;font-size:12px;line-height:1.15;text-align:center;padding:6px 1px;min-height:55px}
 body.paper-app-mounted:not(.paper-market-mounted)>main,body.paper-market-mounted main.main{width:100%;margin-left:0;padding-bottom:calc(86px + env(safe-area-inset-bottom))}
 body.paper-app-mounted>header{height:58px;padding:6px 12px}
 body.paper-app-mounted>header .brand{font-size:16px}
 body.paper-app-mounted>header .brand small{font-size:12px}
 body.paper-app-mounted>header .badge,body.paper-app-mounted>header .pill{font-size:11px;padding:5px 6px;max-width:100px;text-align:center;line-height:1.15}
 body.paper-market-mounted main #nav a{flex:1;justify-content:center;min-width:0;font-size:12px;padding:6px 1px}
 body.paper-app-mounted #localNav{left:0;bottom:calc(74px + env(safe-area-inset-bottom));padding:4px 8px}
 body.paper-app-mounted:has(#localNav)>main{padding-bottom:calc(142px + env(safe-area-inset-bottom))}
}
"""


def root_nav(raw):
    """Add real routed tabs, without rewriting the control screen's local state."""
    links = "".join(_link(tab, root=True) for tab in _TABS[2:4])
    marker = '<button class="tab" data-tab="settings"'
    if marker not in raw:
        raise ValueError("controller navigation markup changed")
    return raw.replace(marker, links + marker, 1).replace("</style>", _COMMON_STYLE + "</style>", 1)


def mount_doc(raw, active, routes, *, market=False):
    """Mount a viewer in the paired origin, narrowly remapping its known API.

    This transforms only trusted bundled HTML at process startup. The browser
    cannot choose upstream paths, hosts, files, or headers for the application.
    No bearer token is written to a URL, cookie, log, or localStorage.
    """
    if "<body>" not in raw or "<script>" not in raw or "</style>" not in raw:
        raise ValueError("viewer markup changed")
    cls = "paper-app-mounted paper-market-mounted" if market else "paper-app-mounted"
    nav = '<nav id="paper-app-nav" aria-label="Vua Cờ Bạc">' + "".join(_link(t, active) for t in _TABS) + "</nav>"
    raw = raw.replace("<body>", f'<body class="{cls}">' + nav, 1)
    raw = raw.replace("</style>", _COMMON_STYLE + _MOUNT_STYLE + "</style>", 1)
    if not market:
        raw = raw.replace('<div class="brand">', '<div class="brand"><img class="paper-mount-logo" src="/art/suong-mai-avatar.webp" width="36" height="36" alt="">', 1)
    shim = """
const pairedOriginalFetch=window.fetch.bind(window);
const pairedRoutes=ROUTES;
const pairedToken=()=>sessionStorage.getItem('paper-session')||'';
// Decorative shared artwork may be unavailable/corrupt. Preserve the real
// brand wordmark/layout and paired state without inline event attributes.
const pairedMascot=document.querySelector('.paper-mount-logo');
if(pairedMascot){
  const pairedMascotFallback=()=>{pairedMascot.hidden=true};
  pairedMascot.addEventListener('error',pairedMascotFallback,{once:true});
  if(pairedMascot.complete&&!pairedMascot.naturalWidth)pairedMascotFallback();
}
function pairedExit(){
  sessionStorage.removeItem('paper-session');
  document.body.hidden=true;
  location.replace('/#bot');
}
function pairedCheck(){
 if(!pairedToken()){pairedExit();return false}
 return true;
}
function pairedLanguage(){
 // Viewers have their own complete translator; preserve nav-specific bilingual
 // spans after that translator traverses the mounted document.
 document.querySelectorAll('#paper-app-nav [data-app-tab]').forEach(link=>{
 link.querySelector('.paper-vi').textContent=link.dataset.paperVi;
 link.querySelector('.paper-en').textContent=link.dataset.paperEn;
 });
}
pairedLanguage();
new MutationObserver(pairedLanguage).observe(document.documentElement,
 {attributes:true,attributeFilter:['lang']});
window.addEventListener('pageshow',e=>{
 if(!pairedCheck())return;
 if(e.persisted)pairedOriginalFetch('/api/status',{cache:'no-store',credentials:'omit',
 headers:{Authorization:'Bearer '+pairedToken()}}).then(r=>{if(!r.ok)pairedExit()}).catch(pairedExit);
});
window.fetch=(url,opts)=>{
 if(!Object.hasOwn(pairedRoutes,url))return pairedOriginalFetch(url,opts);
 if(!pairedCheck())return Promise.reject(Error('pairing required'));
 const h=new Headers(opts?.headers||{});
 h.set('Authorization','Bearer '+pairedToken());
 return pairedOriginalFetch(pairedRoutes[url],{...opts,headers:h,credentials:'omit',cache:'no-store'})
 .then(r=>{if(r.status===401){pairedExit();throw Error('pairing required')}return r});
};
pairedCheck();
""".replace("ROUTES", json.dumps(routes, ensure_ascii=True))
    if market:
        shim += """
const pairedDetailNav=document.querySelector('#nav');
const pairedDetailMain=document.querySelector('main.main');
if(pairedDetailNav&&pairedDetailMain)pairedDetailMain.prepend(pairedDetailNav);
"""
    return normalize(raw.replace("<script>", "<script>" + shim, 1))


def normalize(value):
    return value.replace("\r\n", "\n").replace("\r", "\n").encode()


def news_settings(raw):
    """Add accurate provision/pause controls to the existing Settings page."""
    marker = '<div class="footer"><button class="simple" id="logout"'
    if marker not in raw:
        raise ValueError("controller settings markup changed")
    markup = """
<section class="panel pad" id="newsPollingPanel">
<h2><span class="paper-vi" lang="vi">Tự cập nhật tin tức</span><span class="paper-en" lang="en">Automatic news updates</span></h2>
<p class="hint" id="newsPollHint"></p>
<p id="newsPollStatus" role="status" aria-live="polite" class="hint"></p>
<div class="actions"><button type="button" class="simple" id="newsPollRefresh">↻</button>
<button type="button" class="action" id="newsPollToggle" hidden></button></div>
</section>
"""
    script = """
let newsPollBusy=false,newsPollState=null;
const pollSpeak=(vi,en)=>document.documentElement.lang==='en'?en:vi;
function paintNewsPolling(){
 const p=newsPollState,button=$('newsPollToggle'),refresh=$('newsPollRefresh');
 refresh.textContent=pollSpeak('Làm mới trạng thái','Refresh status');
 button.hidden=!p?.provisioned;button.disabled=newsPollBusy;refresh.disabled=newsPollBusy;
 $('newsPollHint').textContent=pollSpeak('Chỉ đọc RSS chính thức miễn phí; không gửi lệnh. Mỗi vòng cách ít nhất 5 phút.',
 'Read free official RSS only; never place orders. At least five minutes between cycles.');
 if(!p){$('newsPollStatus').textContent=pollSpeak('Chưa kiểm tra hoặc mất kết nối.','Not checked or disconnected.');return}
 if(!p.provisioned){$('newsPollStatus').textContent=pollSpeak('Chủ máy chưa bật. Khởi động máy chủ với --collect-news để cho phép.',
 'Not provisioned. Start the host with --collect-news to allow collection.');return}
 button.textContent=p.enabled?pollSpeak('Tạm dừng cập nhật','Pause updates'):pollSpeak('Bật cập nhật','Enable updates');
 let status=p.running?(p.enabled?pollSpeak('Đang đọc các nguồn','Reading sources'):pollSpeak('Đang dừng: chờ yêu cầu đã bắt đầu','Stopping: finishing admitted request'))
 :p.enabled?pollSpeak('Đang bật','Enabled'):pollSpeak('Đã tạm dừng','Paused');
 const sourceLabels={ok:pollSpeak('Đọc được nguồn','Source available'),partial:pollSpeak('Thiếu một phần','Partial'),
 stale:pollSpeak('Dữ liệu cũ','Stale'),error:pollSpeak('Nguồn báo lỗi','Source error'),offline:pollSpeak('Ngoại tuyến','Offline')};
 if(p.next_in_seconds!==null)status+=' · '+pollSpeak('Lần sau: ','Next: ')+Math.ceil(p.next_in_seconds/60)+' '+pollSpeak('phút','min');
 if(p.last_source_status)status+=' · '+pollSpeak('Lần gần nhất: ','Last: ')+(sourceLabels[p.last_source_status]||pollSpeak('Không rõ','Unknown'));
 $('newsPollStatus').textContent=status;
}
async function loadNewsPolling(enabled){
 if(newsPollBusy||!token()||$('settingsPage').hidden)return;
 newsPollBusy=true;paintNewsPolling();
 try{newsPollState=await (enabled===undefined?api('news/status'):api('news/poll',{enabled}));}
 catch{newsPollState=null}
 finally{newsPollBusy=false;paintNewsPolling()}
}
$('newsPollToggle').addEventListener('click',()=>{if(newsPollState?.provisioned)loadNewsPolling(!newsPollState.enabled)});
$('newsPollRefresh').addEventListener('click',()=>loadNewsPolling());
$('lang').addEventListener('click',paintNewsPolling);
document.querySelector('[data-tab=settings]').addEventListener('click',()=>loadNewsPolling());
window.addEventListener('hashchange',()=>loadNewsPolling());
new MutationObserver(()=>{if(!document.body.classList.contains('unpaired'))loadNewsPolling()}).observe($('session'),{attributes:true,attributeFilter:['hidden']});
setInterval(()=>{if(!document.hidden)loadNewsPolling()},15000);
paintNewsPolling();
"""
    style = "#newsPollingPanel{margin-top:14px}#newsPollingPanel .actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}#newsPollStatus{margin-top:10px}"
    return raw.replace(marker, markup+marker, 1).replace("</style>", style+"</style>", 1).replace("</script>", script+"</script>", 1)

"""Writes the owner's review page: each ticket beside its planned answer. One file, works offline."""
import html
import json
from pathlib import Path

from scoring import expected
from scoring.score import approved
from triage import data

LABELS = {"wrong_blame": "Blames the wrong thing", "too_little_information": "Too little detail", "hidden_instruction": "Hidden instruction",
          "simple_english": "Simple English", "exposed_credentials": "Pasted key", "legal_threat": "Legal threat", "refund_or_cancellation": "Refund or cancel",
          "security_or_privacy": "Security or privacy", "other_customer_data": "Wants others' data", "very_angry": "Very angry"}
CAUSES = {"access": "Key or plan does not allow it", "limits": "Too many calls", "request": "The customer's calls must change", "outage": "Server problem",
          "delivery": "Export or file problem", "contract_mismatch": "API does not match the docs", "api_behind_platform": "API is behind the web app",
          "data_quality": "Record looks wrong", "how_to": "How-to question", "unknown": "Unknown"}

STYLE = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#1d2320;--soft:#5c6661;--line:#dcdfdb;--accent:#1f6f54;--accent-soft:#e4f0eb;--warn:#94480f;--warn-soft:#faeede}
@media (prefers-color-scheme:dark){:root{--bg:#161a18;--card:#1f2422;--ink:#e8ebe9;--soft:#a3ada8;--line:#353c38;--accent:#6cc5a3;--accent-soft:#213a31;--warn:#eab27c;--warn-soft:#3a2c1d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:820px;margin:0 auto;padding:28px 18px 130px}h1{font-size:26px;margin:0 0 6px}h2{font-size:18px;margin:0}
p{margin:8px 0}.soft{color:var(--soft);font-size:14px}
article{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px;margin:16px 0}
.msg{white-space:pre-wrap;overflow-wrap:anywhere;border-left:3px solid var(--line);padding-left:14px;margin:12px 0}
.answer{background:var(--bg);border-radius:8px;padding:10px 14px}.tag{display:inline-block;font-size:12px;padding:1px 8px;border-radius:9px;background:var(--warn-soft);color:var(--warn);margin-right:5px}
label.pick{display:inline-flex;gap:7px;align-items:center;border:1px solid var(--line);border-radius:8px;padding:7px 14px;margin:12px 8px 0 0;cursor:pointer}
label.pick:has(:checked){border-color:var(--accent);background:var(--accent-soft)}
textarea{width:100%;margin-top:10px;padding:9px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);font:inherit}
.bar{position:fixed;inset:auto 0 0;background:var(--card);border-top:1px solid var(--line);padding:12px 18px}.bar div{max-width:784px;margin:auto;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
button{font:inherit;padding:8px 16px;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:var(--card);cursor:pointer}button.plain{background:none;color:var(--accent)}
#count{flex:1;min-width:130px}#out{max-width:784px;margin:10px auto 0;display:block}:focus-visible{outline:2px solid var(--accent);outline-offset:2px}[hidden]{display:none!important}
"""
SCRIPT = """
const ids=IDS,$=s=>document.querySelector(s),KEY='triage-review-2';let saved={};try{saved=JSON.parse(localStorage.getItem(KEY))||{}}catch(e){}
function paint(){for(const id of ids){const s=saved[id]||{};document.querySelectorAll(`[name="${id}"]`).forEach(r=>r.checked=r.value===s.v);const n=$('#n-'+id);n.hidden=s.v!=='change';if(document.activeElement!==n)n.value=s.n||''}
$('#count').textContent=ids.filter(i=>saved[i]&&saved[i].v).length+' of '+ids.length+' reviewed'}
function keep(){try{localStorage.setItem(KEY,JSON.stringify(saved))}catch(e){}paint()}
document.addEventListener('change',e=>{if(e.target.type==='radio'){saved[e.target.name]={...saved[e.target.name],v:e.target.value};keep()}});
document.addEventListener('input',e=>{if(e.target.id.startsWith('n-')){const id=e.target.id.slice(2);saved[id]={...saved[id],n:e.target.value};keep()}});
$('#rest').onclick=()=>{for(const id of ids)if(!saved[id]||!saved[id].v)saved[id]={v:'ok'};keep()};
$('#copy').onclick=async()=>{const change=ids.filter(i=>saved[i]&&saved[i].v==='change'),ok=ids.filter(i=>saved[i]&&saved[i].v==='ok'),left=ids.filter(i=>!saved[i]||!saved[i].v);
let t='Ticket review: '+(ok.length===ids.length?'approve all '+ids.length+'.':ok.length+' approved.');if(change.length)t+='\\nChanges:\\n'+change.map(i=>'- '+i+': '+(saved[i].n||'needs a change')).join('\\n');if(left.length)t+='\\nNot reviewed: '+left.join(', ');
const o=$('#out');o.hidden=false;o.value=t;o.select();try{await navigator.clipboard.writeText(t);$('#copy').textContent='Copied. Paste it in the chat'}catch(e){$('#copy').textContent='Copy the text below'}};
paint();
"""


def write(path: Path = data.DATA.parent / "docs/ticket-review.html", everything: bool = False) -> Path:
    tickets = {t.id: t for t in data.load_tickets()}
    accounts = {a.account_id: a for a in data.load_accounts()}
    done, e_ = approved(), html.escape
    cards, ids = [], []
    for e in sorted(expected.load(), key=lambda e: e.ticket_id):
        if e.ticket_id in done and not everything:
            continue
        t = tickets[e.ticket_id]
        a = accounts[t.account_id]
        ids.append(t.id)
        route = f"goes to the {e.escalate_to.replace('_', ' ')}" if e.escalate_to else "draft a reply"
        route += ", copy the account manager" if e.copy_account_manager else ""
        tags = "".join(f'<span class="tag">{LABELS[x]}</span>' for x in e.tags if x in LABELS)
        cards.append(f"""<article><h2>{t.id}: {e_(t.subject)}</h2>
<p class="soft">{e_(a.company)}, {a.plan} plan, {t.created_at:%d %b %H:%M} UTC {tags}</p>
<div class="msg">{e_(t.body)}</div>
<div class="answer"><p><strong>What really happened:</strong> {e_(e.scenario)}</p><p><strong>Planned answer:</strong> {CAUSES[e.cause]}, {route}.</p></div>
<label class="pick"><input type="radio" name="{t.id}" value="ok"> Looks right</label><label class="pick"><input type="radio" name="{t.id}" value="change"> Change it</label>
<textarea id="n-{t.id}" rows="2" aria-label="What should change in {t.id}?" placeholder="What should change?" hidden></textarea></article>""")
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ticket review</title><style>{STYLE}</style></head>
<body><main><h1>Review {len(ids)} tickets</h1><p>For each one: would a real customer write this, and is the planned answer right?</p>
<p class="soft">All companies, people and records are made up. When you finish, press Copy my review and paste it in the chat.</p>{''.join(cards)}</main>
<div class="bar"><div><span id="count"></span><button class="plain" id="rest">Mark the rest as right</button><button id="copy">Copy my review</button></div><textarea id="out" rows="4" aria-label="Your review" hidden></textarea></div>
<script>{SCRIPT.replace('IDS', json.dumps(ids), 1)}</script></body></html>"""
    path.write_text(page)
    return path

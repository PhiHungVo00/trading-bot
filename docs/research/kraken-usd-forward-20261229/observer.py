"""Local read-only research harness. No on-exchange actions; no implicit networking."""
import argparse, hashlib, json, math, os, signal, statistics, sys, time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener
from tradebot.data import _continuous, _numbers
from tradebot.models import Candle
from tradebot.paper import run_paper
from tradebot.strategy import BuyAndHold, SMACrossover, RSIMeanReversion

def iso(x): return datetime.fromtimestamp(x,timezone.utc).isoformat()
def measure(h):
    closes=[b.close for b in h[-13:]]
    net=closes[-1]-closes[0]
    denom=math.fsum(abs(a-b) for a,b in zip(closes,closes[1:]))
    eff=abs(net)/denom if denom else 0.0
    return eff,net

def position(k,h,activation=False):
    if k=="cash":return 0
    s={"hold":BuyAndHold(),"sma":SMACrossover(),"rsi":RSIMeanReversion()}.get(k)
    if s is not None:
        f=getattr(s,'activation_signal',s.signal) if activation else s.signal
        return f(h)
    if len(h)<20: return 0
    eff,move=measure(h)
    if eff>=0.65:return 1 if move>0 and h[-1].close>statistics.fmean(c.close for c in h[-20:]) else -1
    return RSIMeanReversion().signal(h) if eff<=0.30 else 0

class Lagged:
    def __init__(self,k):self.k=k
    def signal(self,h):return position(self.k,h[:-1])
    def activation_signal(self,h):return position(self.k,h[:-1],True)
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None

def parse(raw,start,stop,dt):
    if len(raw)>262144 or dt>8 or abs(stop-start-dt)>0.1: raise ValueError("size, time, or latency outside bounds")
    try:j=json.loads(raw)
    except (ValueError,UnicodeError):raise ValueError("not market JSON")
    if not isinstance(j,dict) or j.get('error')!=[]: raise ValueError("exchange returned an error")
    result=j.get('result')
    if not isinstance(result,dict) or set(result)!={'XXBTZUSD','last'}:raise ValueError("unexpected market or shape")
    payload=result['XXBTZUSD']
    if not isinstance(payload,list) or not 61<=len(payload)<=66:raise ValueError("wrong observation count")
    def row(x):
        if not isinstance(x,list) or len(x)!=8 or type(x[0]) is not int or x[0]%60:raise ValueError("malformed candle")
        return Candle(datetime.fromtimestamp(x[0],timezone.utc),*_numbers([*x[1:5],x[6]]))
    allbars=[row(x) for x in payload]
    # If the request straddled a boundary, do not silently treat missing or uncommitted data as final.
    last_open=(int(start)//60)*60
    if int(allbars[-1].timestamp.timestamp())!=last_open:raise ValueError("current candle does not match UTC minute")
    bars=allbars[:-1]
    _continuous(bars,60)
    if int(bars[-1].timestamp.timestamp())!=last_open-60:raise ValueError("stale last completed bar")
    return bars
def alarm_handler(*_):raise TimeoutError
def once():
    start=time.time()
    query='https://api.kraken.com/0/public/OHLC?pair=XBTUSD&interval=1&since='+str(int(start)//60*60-63*60)
    begin=time.monotonic()
    signal.signal(signal.SIGALRM,alarm_handler);signal.setitimer(signal.ITIMER_REAL,8)
    try:
        with build_opener(NoRedirect()).open(Request(query,headers={'Accept':'application/json','User-Agent':'tradebot-paper/1'}),timeout=8) as reply:
            if reply.status!=200:raise ValueError('unexpected HTTP status')
            raw=reply.read(262145)
    except HTTPError as e:
        code=e.code;e.close();raise ValueError('HTTP '+str(code))
    except URLError as e:raise ValueError('transport unavailable ('+type(e.reason).__name__+')')
    except (TimeoutError,OSError) as e:raise ValueError('transport unavailable ('+type(e).__name__+')')
    finally:signal.setitimer(signal.ITIMER_REAL,0)
    stop=time.time();dt=time.monotonic()-begin
    return parse(raw,start,stop,dt),start,stop,dt

def summarise(s):
    initial=s['initial_cash'];basis=0;wins=losses=ties=0;real=0.
    for t in s['trades']:
        if t['side']=='buy':basis=t['price']*t['quantity']+t['fee']
        else:
            delta=t['price']*t['quantity']-t['fee']-basis
            real+=delta; wins+=delta>1e-8; losses+=delta< -1e-8; ties+=abs(delta)<=1e-8; basis=0
    pnl=s['final_equity']-initial
    return {"virtual_equity_usd":round(s['final_equity'],5),"marked_total_pnl_usd":round(pnl,5),"realized_pnl_usd":round(real,5),
            "open_pnl_usd":round(pnl-real,5),"open_position":s['quantity']!=0,"paid_fees_usd":round(s['total_fees'],5),
            'drawdown_pct':round(s['max_drawdown_pct'],6),'wins':wins,'losses':losses,'ties':ties,'closed':s['closed_trades'],
            'win_rate':wins/s['closed_trades'] if s['closed_trades'] else None,'fills':s['trade_count'],'risk_halted':s['risk_halted']}
def process(rows,asof):
    out={}
    for cost,(fee,slip) in {'nominal':(80.,5.),'stress':(160.,10.)}.items():
        for k in ('cash','hold','sma','rsi','adaptive'):
            key=cost+'-'+k
            status=run_paper(rows,Lagged(k),key+'.sqlite',initial_cash=10000.,fee_bps=fee,slippage_bps=slip,allocation=.1,symbol='KRAKEN:XBT/USD',strategy_id='precommit-98-lag1-'+k,max_drawdown=.02,interval_seconds=60,warmup=True,as_of=datetime.fromtimestamp(asof,timezone.utc))
            out[key]=summarise(status)
    return out
def log(entry):
    with open('local-report.jsonl','a') as f:f.write(json.dumps(entry,separators=(',',':'))+'\n')
    print(json.dumps(entry,separators=(',',':')),flush=True)
def run():
    os.umask(0o077)
    if os.path.exists("local-report.jsonl") or any(name.endswith('.sqlite') for name in os.listdir('.')):
        raise SystemExit('Use new cohort; existing report/ledger present')
    prev=None
    for i in range(16):
        if i:
            # Aim for second 3 of the minute after the last observed open candle.
            target=prev+123; wait=target-time.time()
            if wait<=0:log({'result':'stopped','why':'missed poll deadline','accepted':i});return
            time.sleep(wait)
        try:
            rows,start,stop,rtt=once()
            current=int(rows[-1].timestamp.timestamp())
            if prev is not None and current!=prev+60:raise ValueError('missed or repeated latest closed minute')
            acc=process(rows,stop)
            eff,move=measure(rows)
            last=rows[-16:]
            record={'result':'accepted','index':i,'source':'Kraken XBT/USD public OHLC 1m','purpose':'exploratory_local_paper_only',
                'receive_utc':iso(stop),'last_bar_end_utc':iso(current+60),'rtt_ms':round(rtt*1000),
                'warmup':i==0,'signal_input_lag_bars':1,'market':{'close_usd_private':rows[-1].close,
                'move15m_pct':round((last[-1].close/last[0].close-1)*100,5),'range15m_pct':round((max(b.high for b in last[1:])/min(b.low for b in last[1:])-1)*100,5),
                'eff12':round(eff,5),'regime':('trend_up' if move>0 else 'trend_down') if eff>=.65 else ('range' if eff<=.30 else 'uncertain')},'accounts':acc,'exchange_orders':0}
            log(record);prev=current
        except (ValueError,TimeoutError,OSError) as e:
            msg=str(e) if isinstance(e,ValueError) else type(e).__name__
            log({'result':'stopped','why':msg[:120],'observed_utc':iso(time.time()),'accepted':i,'exchange_orders':0});return
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--public',action='store_true',required=True);p.parse_args();run()

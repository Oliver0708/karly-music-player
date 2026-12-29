import asyncio,sys,urllib.parse
sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import aiohttp
from karly_app.gate import GateLink
P=53999
async def opened(urls):                       # 승인 창이 열릴 때까지(느린 시험용 컴퓨터는 0.3초로 모자람)
    for _ in range(100):
        await asyncio.sleep(.05 if urls else .1)
        if urls: return
async def main():
    g=GateLink(lambda:"ws://x",lambda:"",lambda:None,lambda *a:None)
    sent=[]; seen=[]; back=[f"http://127.0.0.1:{P}/callback"]; check=[1]; where=["ws://x",""]
    g.get_url,g.get_pin=lambda:where[0],lambda:where[1]
    async def one(p):
        if p["type"]=="oauth_info": await asyncio.sleep(.05); return {"type":"oauth_info","client_id":"1","redirect_uri":back[0],"scope":"identify email","check":check[0]}
        sent.append(p); return {"type":"paired","token":"t"}
    g._one_shot=one; urls=[]
    st=lambda u:urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["state"][0]
    async def hit(state,**q):
        async with aiohttp.ClientSession() as h, h.get(f"http://127.0.0.1:{P}/callback",params={"state":state,**q}) as r:
            t=await r.text(); seen.append(t); assert r.content_type=="text/html" and t.count("http")==(0 if "승인이 끝났어요" in t else 1) and not any(v in t for v in q.values()) and state not in t; return r.status
    a=asyncio.create_task(g.login("d",browser=urls.append)); await opened(urls)
    b=asyncio.create_task(g.login("d",browser=urls.append)); await asyncio.sleep(.4)
    assert (await a)["reason"]=="replaced" and len(urls)==2
    assert await hit(st(urls[0]),code="CODEold77")==400 and not b.done()
    assert await hit(st(urls[1]),code="CODEnew77")==200
    assert (await b)["type"]=="paired" and sent[-1]["code"]=="CODEnew77"; assert "예전에 열린" in seen[0] and "승인이 끝났어요" in seen[1]; print("두 번 누름·마무리 화면: 통과")
    # 같은 순간 두 번
    urls.clear(); a=asyncio.create_task(g.login("d",browser=urls.append)); b=asyncio.create_task(g.login("d",browser=urls.append)); await asyncio.sleep(.5)
    assert (await a)["reason"]=="replaced" and len(urls)==1; await hit(st(urls[0]),error="access_denied"); assert "취소했어요" in seen[-1]
    assert (await b)["reason"]=="cancelled"; print("동시에 누름·취소: 통과")
    r=await g.login("d",browser=lambda u:None,timeout_s=.2); assert r["reason"]=="timeout"
    urls.clear(); c=asyncio.create_task(g.login("d",browser=urls.append)); await opened(urls); await hit(st(urls[0]),code="CODEz77"); assert (await c)["type"]=="paired"; print("시간 지남 뒤 다시: 통과")
    # 승인 창에 넣는 것: 요약만 나가고, 만든 값은 접속구에만 감
    from karly_app.net import gate_id,login_proof
    where[:]=["wss://k.example.com:8765/karly","AB"*32]; urls.clear(); c=asyncio.create_task(g.login("d",browser=urls.append)); await opened(urls); q=urllib.parse.parse_qs(urllib.parse.urlparse(urls[0]).query)
    await hit(st(urls[0]),code="CODEp77"); await c; s=sent[-1]
    assert q["scope"]==["identify"] and q["code_challenge_method"]==["S256"] and s["to"]=="pin" and q["code_challenge"]==[login_proof(s["check"],"pin","ab"*32)[1]] and s["check"] not in urls[0]
    assert login_proof("s","pin","ab"*32)!=login_proof("s","pin","cd"*32)!=login_proof("s","host","cd"*32) and 43<=len(login_proof("s","local","")[0])<=128
    assert [gate_id(*w) for w in (("wss://K.example.com:1/karly",""),("ws://127.0.0.1:1/karly",""),("ws://x/karly",""))]==[("host","k.example.com"),("local",""),("host","x")]; print("승인 창에 넣는 값: 통과")
    # 로그인하는 사이에 주소를 바꾸면 그만둠
    n=len(sent); urls.clear(); c=asyncio.create_task(g.login("d",browser=urls.append)); await opened(urls); where[1]="cd"*32; await hit(st(urls[0]),code="CODEm77"); assert (await c)["reason"]=="moved" and len(sent)==n; print("사이에 주소를 바꿈: 통과")
    # 브라우저를 열기 전에 그만두는 것
    urls.clear(); check[0]=None; assert (await g.login("d",browser=urls.append))["reason"]=="gate_login_old"; check[0]=1
    for b in ("https://k.example.com/callback","http://k.example.com/callback",""): back[0]=b; assert (await g.login("d",browser=urls.append))["reason"]=="oauth_off"
    assert not urls; print("옛 접속구·이상한 돌아올 주소: 통과")
asyncio.run(main())

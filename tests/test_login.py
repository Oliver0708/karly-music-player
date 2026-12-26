import asyncio,sys,urllib.parse
sys.path.insert(0,__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
import aiohttp
from karly_app.gate import GateLink
P=53999
async def main():
    g=GateLink(lambda:"ws://x",lambda:"",lambda:None,lambda *a:None)
    sent=[]
    async def one(p):
        if p["type"]=="oauth_info": await asyncio.sleep(.05); return {"type":"oauth_info","client_id":"1","redirect_uri":f"http://127.0.0.1:{P}/callback"}
        sent.append(p); return {"type":"paired","token":"t"}
    g._one_shot=one; urls=[]
    st=lambda u:urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["state"][0]
    async def hit(state,**q):
        async with aiohttp.ClientSession() as h, h.get(f"http://127.0.0.1:{P}/callback",params={"state":state,**q}) as r: return r.status
    a=asyncio.create_task(g.login("d",browser=urls.append)); await asyncio.sleep(.3)
    b=asyncio.create_task(g.login("d",browser=urls.append)); await asyncio.sleep(.4)
    assert (await a)["reason"]=="replaced" and len(urls)==2
    assert await hit(st(urls[0]),code="old")==400 and not b.done()
    assert await hit(st(urls[1]),code="new")==200
    assert (await b)["type"]=="paired" and sent[-1]["code"]=="new"; print("두 번 누름: 통과")
    # 같은 순간 두 번
    urls.clear(); a=asyncio.create_task(g.login("d",browser=urls.append)); b=asyncio.create_task(g.login("d",browser=urls.append)); await asyncio.sleep(.5)
    assert (await a)["reason"]=="replaced" and len(urls)==1; await hit(st(urls[0]),error="access_denied")
    assert (await b)["reason"]=="cancelled"; print("동시에 누름·취소: 통과")
    r=await g.login("d",browser=lambda u:None,timeout_s=.2); assert r["reason"]=="timeout"
    urls.clear(); c=asyncio.create_task(g.login("d",browser=urls.append)); await asyncio.sleep(.3); await hit(st(urls[0]),code="z"); assert (await c)["type"]=="paired"; print("시간 지남 뒤 다시: 통과")
asyncio.run(main())

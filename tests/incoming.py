"""Exercise signed Meta delivery using an isolated local server and fixture credentials."""
import hashlib
import hmac
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


def test_delivery():
    with tempfile.TemporaryDirectory() as directory:
        env = {k: v for k, v in os.environ.items() if not k.startswith("DAYMARK_")}
        env["DAYMARK_DB"] = str(Path(directory)/"inbox.db")
        env["DAYMARK_CHANNELS_1"] = json.dumps(dict(verify="verify", app_secret="fixture", version="v22.0",
                                                      whatsapp_id="123", whatsapp_token="fixture"))
        server = subprocess.Popen([sys.executable, "-m","uvicorn","main:app","--port","0"],
                                  env=env, stderr=subprocess.PIPE, text=True)
        try:
            url = next(line.split("running on ")[1].split()[0] for line in server.stderr if "running on " in line)
            req = urllib.request.Request(url+"/api/demo",b"{}",{"X-Daymark":"1","Content-Type":"application/json"})
            with urllib.request.urlopen(req) as res:
                cookie = res.headers["Set-Cookie"].split(";")[0]
            hook = url+"/hooks/1/meta"
            with urllib.request.urlopen(hook+"?hub.mode=subscribe&hub.verify_token=verify&hub.challenge=abcd") as res:
                assert res.read()==b"abcd"
            value = dict(metadata={"phone_number_id":"123"},messages=[{"from":"15551112222","id":"mid","text":{"body":"Hi"}}])
            raw = json.dumps(dict(object="whatsapp_business_account",entry=[dict(changes=[dict(value=value)])])).encode()
            signature = "sha256="+hmac.new(b"fixture",raw,hashlib.sha256).hexdigest()
            for target, sig, expected in [(hook,"bad",403),(url+"/hooks/2/meta",signature,403),
                                          (hook,signature,200),(hook,signature,200)]:
                request = urllib.request.Request(target,raw,{"Content-Type":"application/json","X-Hub-Signature-256":sig})
                try:
                    with urllib.request.urlopen(request) as res:
                        assert res.status==expected
                except urllib.error.HTTPError as error:
                    assert error.code==expected
            request = urllib.request.Request(url+"/api/chatList",b"{}",{"X-Daymark":"1","X-Member":"1",
                                                                        "Cookie":cookie,"Content-Type":"application/json"})
            with urllib.request.urlopen(request) as res:
                result = json.load(res)
                assert len(result["messages"])==1 and result["messages"][0]["body"]=="Hi"
                assert result["items"][0]["channel"]=="WhatsApp"
                assert "fixture" not in json.dumps(result)
            print("Signed delivery, tenant isolation and duplicate protection passed")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    test_delivery()

import sys 
from pathlib import Path 

import os
import json
import urllib.request
import urllib.error

def exchange_square_code(code) -> dict:
    # 读环境变量 → json.dumps → Request POST → urlopen → json.loads。
    client_id = os.environ.get("SQUARE_APPLICATION_ID")
    client_secret = os.environ.get("SQUARE_APPLICATION_SECRET")
    square_connect_host = os.environ.get("SQUARE_CONNECT_HOST")
    square_redirect_uri = os.environ.get("SQUARE_REDIRECT_URI")
    if not client_id or not client_secret or not square_connect_host or not square_redirect_uri:
        raise ValueError("请先 export SQUARE_APPLICATION_ID 和 SQUARE_APPLICATION_SECRET 和 SQUARE_CONNECT_HOST") 

    url = f"{square_connect_host}/oauth2/token"
    body = json.dumps({
        "grant_type":"authorization_code",
        "code":code,
        "client_id":client_id,
        "client_secret":client_secret,
        "redirect_uri":square_redirect_uri,
    }).encode()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())
            path = Path(__file__).resolve().parent.parent / "data" / "local" / "square_oauth.json"
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(data),encoding="utf-8")
            return data
    except urllib.error.HTTPError as e:
        raise ValueError(e.read().decode()) from e

def list_square_locations(token) -> list:
    host = os.environ.get('SQUARE_CONNECT_HOST')
    if not host or not token:
        raise ValueError("缺少 SQUARE_CONNECT_HOST 或 token")
    req = urllib.request.Request(f"{host}/v2/locations",method="GET")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Square-Version", "2025-01-23")
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())
            return data.get("locations",[])
    except urllib.error.HTTPError as e:
        raise ValueError(e.read().decode()) from e
"""One bounded check per administrator-supplied service. No redirect following."""
import asyncio
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

TLS = ssl.create_default_context()


def host_name(value):
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        host = value.encode("idna").decode().lower()
        if len(host)>253 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",p)
                                    for p in host.split(".")):
            raise ValueError()
        return host


def parse(kind,target):
    if re.search(r"[\s\\\x00-\x1f\x7f#]",target):
        raise ValueError()
    if kind=="dns":
        return host_name(target),None,None,False
    url=urlsplit(target if kind=="http" else "//"+target)
    if not url.hostname or url.username is not None or url.port==0:
        raise ValueError()
    host=host_name(url.hostname)
    if kind=="tcp":
        if not url.port or url.path or url.query:
            raise ValueError()
        return host,url.port,None,False
    if url.scheme not in ("http","https") or url.query or "?" in target:
        raise ValueError()
    secure=url.scheme=="https"
    path=url.path or "/"
    path.encode("ascii")
    return host,url.port or (443 if secure else 80),path,secure


async def probe(kind,target):
    host,port,path,secure=parse(kind,target)
    if not port:
        await asyncio.get_running_loop().getaddrinfo(host,None,type=socket.SOCK_STREAM)
        return True,"DNS OK",None
    reader,writer=await asyncio.open_connection(host,port,ssl=TLS if secure else None,limit=8192)
    try:
        if not path:
            return True,"TCP OK",None
        expires=None
        if secure:
            cert=writer.get_extra_info("ssl_object").getpeercert()
            expires=int(ssl.cert_time_to_seconds(cert["notAfter"]))
        authority=f"[{host}]" if ":" in host else host
        if port!=(443 if secure else 80):
            authority+=f":{port}"
        writer.write(f"GET {path} HTTP/1.1\r\nHost: {authority}\r\nUser-Agent: Bazaltix-Monitor/0.1\r\nConnection: close\r\n\r\n".encode())
        await writer.drain()
        match=re.match(rb"HTTP/1\.[01] ([0-9]{3})\b",await reader.readline())
        if not match:
            return False,"Некорректный ответ HTTP",expires
        code=int(match[1])
        return 200<=code<400,f"HTTP {code}",expires
    finally:
        writer.close()


async def measure(kind,target):
    start=time.monotonic()
    try:
        ok,detail,expires=await asyncio.wait_for(probe(kind,target),8)
    except (OSError,ValueError,asyncio.TimeoutError) as error:
        ok,expires=False,None
        detail=next((msg for cls,msg in [
            (asyncio.TimeoutError,"Тайм-аут"),(socket.gaierror,"Ошибка DNS"),
            (ssl.SSLCertVerificationError,"Сертификат недействителен"),
            (ssl.SSLError,"Ошибка TLS"),(ConnectionRefusedError,"Соединение отклонено"),
            (ValueError,"Некорректный ответ")] if isinstance(error,cls)),"Ошибка соединения")
    return ok,detail,expires,round(1000*(time.monotonic()-start))

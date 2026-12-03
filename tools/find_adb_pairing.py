"""Finner Androids traadloese ADB-endepunkter via mDNS (ingen eksterne avhengigheter).

Spor etter _adb-tls-pairing._tcp og _adb-tls-connect._tcp paa 224.0.0.251:5353
og skriver ut IP, port og tjenestenavn.
"""
import socket
import struct
import sys
import time

MDNS_ADDR = "224.0.0.251"
MDNS_PORT = 5353
SERVICES = ["_adb-tls-pairing._tcp.local", "_adb-tls-connect._tcp.local",
            "_adb._tcp.local"]


def encode_name(name: str) -> bytes:
    out = b""
    for label in name.split("."):
        if not label:
            continue
        out += bytes([len(label)]) + label.encode()
    return out + b"\x00"


def build_query(name: str) -> bytes:
    header = struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0)
    q = encode_name(name) + struct.pack(">HH", 12, 1)  # PTR, IN
    return header + q


def parse_name(data: bytes, off: int) -> tuple[str, int]:
    labels = []
    while off < len(data):
        ln = data[off]
        if ln == 0:
            off += 1
            break
        if ln & 0xC0 == 0xC0:  # peker
            ptr = struct.unpack(">H", data[off:off + 2])[0] & 0x3FFF
            sub, _ = parse_name(data, ptr)
            labels.append(sub)
            off += 2
            return ".".join([l for l in labels if l]), off
        labels.append(data[off + 1:off + 1 + ln].decode("utf-8", "replace"))
        off += 1 + ln
    return ".".join([l for l in labels if l]), off


def parse_response(data: bytes) -> list[dict]:
    if len(data) < 12:
        return []
    _, _, qd, an, ns, ar = struct.unpack(">HHHHHH", data[:12])
    off = 12
    for _ in range(qd):
        _, off = parse_name(data, off)
        off += 4
    out = []
    for _ in range(an + ns + ar):
        try:
            name, off = parse_name(data, off)
            rtype, rclass, ttl, rdlen = struct.unpack(">HHIH", data[off:off + 10])
            off += 10
            rdata = data[off:off + rdlen]
            rec = {"name": name, "type": rtype}
            if rtype == 12:  # PTR
                rec["target"], _ = parse_name(data, off)
            elif rtype == 33:  # SRV
                _, _, port = struct.unpack(">HHH", rdata[:6])
                rec["port"] = port
                rec["target"], _ = parse_name(data, off + 6)
            elif rtype == 1:  # A
                rec["ip"] = ".".join(str(b) for b in rdata)
            out.append(rec)
            off += rdlen
        except Exception:
            break
    return out


def main() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    try:
        sock.bind(("", MDNS_PORT))
    except OSError:
        sock.bind(("", 0))
    sock.settimeout(2.0)

    for svc in SERVICES:
        try:
            sock.sendto(build_query(svc), (MDNS_ADDR, MDNS_PORT))
        except Exception as exc:
            print(f"send feilet for {svc}: {exc}")

    records: list[dict] = []
    end = time.time() + 6
    while time.time() < end:
        try:
            data, _addr = sock.recvfrom(9000)
        except socket.timeout:
            continue
        records.extend(parse_response(data))

    # Slå sammen SRV + A pr tjeneste
    ips = {r["name"]: r["ip"] for r in records if r.get("type") == 1 and r.get("ip")}
    srv_by_target = {}
    for r in records:
        if r.get("type") == 33 and r.get("port"):
            srv_by_target[r["target"]] = r["port"]

    found = []
    for r in records:
        if r.get("type") == 33 and r.get("port"):
            target = r["target"]
            ip = ips.get(target) or next((v for k, v in ips.items() if k.startswith(target.split(".")[0])), None)
            found.append({"service": r["name"], "target": target, "port": r["port"], "ip": ip})

    if not found:
        print("INGEN mDNS-treff")
        return 1
    seen = set()
    for f in found:
        key = (f["service"], f["port"], f["ip"])
        if key in seen:
            continue
        seen.add(key)
        print(f"{f['ip']}:{f['port']}  <-  {f['service']}  ({f['target']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

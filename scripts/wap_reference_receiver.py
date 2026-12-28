"""Terminal WAP 1.x receiver for fixed XHTML and WML conformance fixtures."""

import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import ipaddress
import json
import logging
from pathlib import Path
import re
import socket
import tempfile
from time import monotonic
from urllib.parse import parse_qsl

if __package__:
    from .wap_wml import compile_wml
else:
    from wap_wml import compile_wml


# Wire fields are from Wireshark 4.4.0 and Kannel 1.4.5. See the runbook.
INVOKE, RESULT, ACK, ABORT, SEGMENTED_INVOKE = 1, 2, 3, 4, 5
CON, GTR, TTR, RID = 0x80, 0x04, 0x02, 0x01
ACK_TID_VERIFY = 0x04
TID_RESPONSE = 0x8000
PSN_TPI = 0x03
CONNECT, CONNECT_REPLY, REPLY, DISCONNECT, GET, POST = 1, 2, 4, 5, 0x40, 0x60
CLIENT_SDU, SERVER_SDU = 0x80, 0x81
HEADER_CODE_PAGES = 0x86
OPENWAVE_HEADER_PAGE = 0x10
OPENWAVE_HEADER_OFFER = bytes((OPENWAVE_HEADER_PAGE,)) + b"x-up-1\0"
PEER_CAPABILITIES = {0x82: "protocol_options", 0x83: "method_mor", 0x84: "push_mor"}
WAP_FORM = "application/vnd.wap.multipart.form-data"
URLENCODED = "application/x-www-form-urlencoded"
XHTML, WML, WMLC = "application/vnd.wap.xhtml+xml", "text/vnd.wap.wml", "application/vnd.wap.wmlc"
MEDIA = {
    0x82: "text/html",
    0x83: "text/plain",
    0x9D: "image/gif",
    0x9E: "image/jpeg",
    0xA0: "image/png",
    0xA4: WAP_FORM,
    0xC5: XHTML,
}
PAGE_MEDIA = {XHTML: 0xC5, WML: 0x88, WMLC: 0x94}
HEADER_NAMES = {0x8D: "content-length", 0x91: "content-type",
                0xAE: "content-disposition", 0xC5: "content-disposition"}
PARAM_NAMES = {0x85: "name", 0x86: "filename", 0x97: "name", 0x98: "filename"}
PDU_NAMES = {INVOKE: "Invoke", RESULT: "Result", ACK: "Ack", ABORT: "Abort",
             SEGMENTED_INVOKE: "SegmentedInvoke"}

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROFILE = ROOT / "profiles/ot756.json"
WML_FIXTURES = ROOT / "fixtures/openwave-receiver"
WML_FORM_URI = "http://origin.test/form"
WML_SUBMIT_URI = "http://origin.test/submit"
MAX_SDU = 1_048_576
MAX_REPLY = 1200  # Local bound for a single result datagram.
MAX_URLENCODED = 1024
MAX_PARTS = 128
MAX_TRANSACTIONS = 32
MAX_SESSIONS = 16
TRANSACTION_TIMEOUT = 120
SESSION_TIMEOUT = 1800
# L3 can spend several minutes between native SAR groups.
SAR_IDLE_TIMEOUT = 1800
LOG = logging.getLogger("wap-reference")

# Keep this page identical to fixtures/openwave-receiver/SUPLOAD.XHTML.
FORM_PAGE = (
    b'<html xmlns="http://www.w3.org/1999/xhtml">\n'
    b'<head><title>Upload check</title></head>\n'
    b'<body><form action="http://origin.test/upload" method="post" enctype="multipart/form-data">\n'
    b'<p>File <input type="file" name="f" /><br /><input type="submit" value="Send" /></p>\n'
    b'</form></body></html>\n'
)


class ProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class ReceiverProfile:
    wsp_version: str
    client_sdu: int
    server_sdu: int
    peer_offer: dict[str, int]
    sar: bool
    group_size: int
    port: int
    default_content_type: str


def check_range(name, value, maximum):
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError(f"{name} must be an integer in 1–{maximum}")
    return value


def load_profile(path):
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    fields = {"wsp_version", "capabilities", "sar", "group_size", "port", "default_content_type"}
    if not isinstance(profile, dict) or set(profile) - {"evidence"} != fields:
        raise ValueError("expected receiver profile fields: " + ", ".join(sorted(fields)))
    version = profile["wsp_version"]
    if not isinstance(version, str) or not re.fullmatch(r"1\.(?:x|[0-9]|1[0-5])", version):
        raise ValueError("wsp_version must be 1.x or an exact version from 1.0 to 1.15")
    caps = profile["capabilities"]
    if not isinstance(caps, dict) or set(caps) - {"peer_offer"} != {"client_sdu", "server_sdu"}:
        raise ValueError("capabilities requires client_sdu and server_sdu with optional peer_offer")
    offer = caps.get("peer_offer", {})
    if (not isinstance(offer, dict) or not set(offer).issubset(PEER_CAPABILITIES.values())
            or any(type(value) is not int or not 0 <= value <= 255 for value in offer.values())):
        raise ValueError("peer_offer must contain known capability names and byte values")
    sar = profile["sar"]
    if type(sar) is not bool:
        raise ValueError("sar must be a boolean")
    media = profile["default_content_type"]
    if not isinstance(media, str) or media not in PAGE_MEDIA:
        raise ValueError("default_content_type must be XHTML, WML or compiled WML media")
    return ReceiverProfile(version, check_range("Client SDU Size", caps["client_sdu"], MAX_SDU),
                           check_range("Server SDU Size", caps["server_sdu"], MAX_SDU), offer, sar,
                           check_range("group size", profile["group_size"], 256),
                           check_range("port", profile["port"], 65535), media)


class Cursor:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def __bool__(self):
        return self.offset < len(self.data)

    def take(self, size):
        end = self.offset + size
        if end > len(self.data):
            raise ProtocolError("length exceeds enclosing field")
        value = self.data[self.offset:end]
        self.offset = end
        return value

    def byte(self):
        return self.take(1)[0]

    def uintvar(self):
        value = 0
        for _ in range(5):
            octet = self.byte()
            value = (value << 7) | (octet & 0x7F)
            if value > 0xFFFFFFFF:
                break
            if not octet & 0x80:
                return value
        raise ProtocolError("invalid uintvar")

    def rest(self):
        return self.take(len(self.data) - self.offset)

    def end(self):
        if self:
            raise ProtocolError("trailing bytes in bounded field")

    def value(self):
        first = self.byte()
        if first < 31:
            return self.take(first)
        if first == 31:
            return self.take(self.uintvar())
        if first >= 0x80:
            return first
        start = self.offset - (first != 0x7F)
        end = self.data.find(b"\0", start)
        if end == -1:
            raise ProtocolError("unterminated WSP text")
        self.offset = end + 1
        return self.data[start:end].decode("latin-1")


def uintvar(value):
    octets = [value & 0x7F]
    value >>= 7
    while value:
        octets.append(0x80 | (value & 0x7F))
        value >>= 7
    return bytes(reversed(octets))


def content_type(headers, *, allow_urlencoded=False):
    value = headers.value()
    if isinstance(value, bytes):
        value = Cursor(value).value()
    if isinstance(value, str):
        return value.lower()
    if isinstance(value, int):
        if allow_urlencoded and value == 0x92:
            return URLENCODED
        return MEDIA.get(value, f"unknown WSP media 0x{value:02x}")
    raise ProtocolError("unsupported Content-Type value")


def header_fields(headers):
    fields = []
    while headers:
        # Keep other header code pages opaque. The fixed exchange uses page 1.
        name_octet = headers.data[headers.offset]
        if name_octet <= 31 or name_octet == 0x7F:
            fields.append(("opaque header code page", headers.rest()))
            break
        name = headers.value()
        if isinstance(name, int):
            name = HEADER_NAMES.get(name, f"unknown WSP header 0x{name:02x}")
        fields.append((name.lower(), headers.value()))
    return fields


def dispositions(fields):
    entries = []
    for name, value in fields:
        if name != "content-disposition":
            continue
        if not isinstance(value, bytes) or not value:
            entries.append({"value": log_value(value)})
            continue
        cursor = Cursor(value)
        disposition = cursor.value()
        entry = {"value": "form-data" if disposition == 0x80 else log_value(disposition)}
        while cursor:
            key, parameter = cursor.value(), cursor.value()
            key = key.lower() if isinstance(key, str) else PARAM_NAMES.get(key)
            if key in ("name", "filename") and isinstance(parameter, str):
                entry[key] = parameter.strip('"')
        entries.append(entry)
    return entries


def log_value(value):
    if isinstance(value, bytes):
        return {"hex": value.hex()}
    if isinstance(value, int):
        return f"0x{value:02x}"
    return value


def multipart(body):
    cursor = Cursor(body)
    count = cursor.uintvar()
    if count > MAX_PARTS:
        raise ProtocolError(f"multipart exceeds {MAX_PARTS} parts")
    parts = []
    for index in range(1, count + 1):
        header_size, data_size = cursor.uintvar(), cursor.uintvar()
        raw_headers = cursor.take(header_size)
        headers = Cursor(raw_headers)
        media = content_type(headers)
        fields = header_fields(headers)
        entries = dispositions(fields)
        data_offset = cursor.offset
        payload = cursor.take(data_size)
        info = {
            "file": f"part-{index:03d}.bin",
            "bytes": data_size,
            "sha256": sha256(payload).hexdigest(),
            "offset": data_offset,
            "media_type": media,
            "field_name": next((entry["name"] for entry in entries if "name" in entry), None),
            "filename": next((entry["filename"] for entry in entries if "filename" in entry), None),
            "content_disposition": entries,
            "headers_hex": raw_headers.hex(),
        }
        parts.append((info, payload))
    cursor.end()
    return parts


def capabilities(data):
    cursor = Cursor(data)
    fields = {}
    while cursor:
        cap = Cursor(cursor.take(cursor.uintvar()))
        kind = cap.value()
        if kind in (CLIENT_SDU, SERVER_SDU):
            value = cap.uintvar()
            cap.end()
            if not value or kind in fields:
                raise ProtocolError("zero or duplicate WSP SDU capability")
            fields[kind] = value
        elif kind == HEADER_CODE_PAGES or kind in PEER_CAPABILITIES:
            fields[kind] = cap.rest()
    return fields


def size_capability(kind, value):
    data = bytes((kind,)) + uintvar(value)
    return uintvar(len(data)) + data


def wsp_reply(page, media=XHTML):
    # Content-Type is the first value in the header block, without a name.
    return bytes((REPLY, 0x20, 1, PAGE_MEDIA[media])) + page


def urlencoded_fields(body):
    if len(body) > MAX_URLENCODED:
        raise ProtocolError(f"urlencoded form exceeds {MAX_URLENCODED} bytes")
    if re.search(rb"%(?![0-9a-fA-F]{2})", body):
        raise ProtocolError("invalid percent escape in urlencoded form")
    try:
        return parse_qsl(body.decode("ascii"), keep_blank_values=True, strict_parsing=True,
                         encoding="ascii", errors="strict", max_num_fields=16)
    except ValueError as error:
        raise ProtocolError("invalid ASCII urlencoded form") from error


@dataclass
class Packet:
    flags: int
    tid: int
    kind: int
    psn: int | None
    invoke_options: int
    payload: bytes


def parse_datagram(data):
    cursor = Cursor(data)
    flags = cursor.byte()
    kind = (flags >> 3) & 0x0F
    tid = int.from_bytes(cursor.take(2), "big")
    options = cursor.byte() if kind == INVOKE else 0
    psn = cursor.byte() if kind == SEGMENTED_INVOKE else None
    if kind == ABORT:
        cursor.byte()  # Abort reason is a fixed header field.
    if flags & CON:
        while True:
            tpi = cursor.byte()
            size = cursor.byte() if tpi & 0x04 else tpi & 0x03
            value = cursor.take(size)
            if ((tpi >> 3) & 0x0F) == PSN_TPI and size == 1 and kind == ACK:
                psn = value[0]
            if not tpi & CON:
                break
    payload = cursor.rest()
    if kind in (ACK, ABORT) and payload:
        raise ProtocolError("unexpected data after WTP control PDU")
    return Packet(flags, tid, kind, psn, options, payload)


def response_header(kind, tid, flags=0):
    return bytes(((kind << 3) | flags,)) + (tid | TID_RESPONSE).to_bytes(2, "big")


def group_ack(tid, psn, retry=False):
    return response_header(ACK, tid, CON | (RID if retry else 0)) + bytes(((PSN_TPI << 3) | 1, psn))


@dataclass
class Session:
    session_id: int
    server_sdu: int
    client_sdu: int
    touched: float


@dataclass
class Transaction:
    transaction_class: int
    touched: float
    chunks: dict = field(default_factory=dict)
    size: int = 0
    group_start: int = 0
    group_end: int | None = None
    acked_groups: set = field(default_factory=set)
    finished: bool = False
    result_acked: bool = False
    response: tuple = ()

    @property
    def awaiting_segments(self):
        return bool(self.chunks) and not self.finished


class Receiver:
    def __init__(self, output, group_size=None, server_sdu=None, hex_dumps=False,
                 *, client_sdu_limit=None, profile=None, sar_idle_timeout=SAR_IDLE_TIMEOUT,
                 transaction_timeout=TRANSACTION_TIMEOUT, session_timeout=SESSION_TIMEOUT):
        self.profile = load_profile(DEFAULT_PROFILE) if profile is None else profile
        self.group_size = self.profile.group_size if group_size is None else group_size
        self.server_sdu = self.profile.server_sdu if server_sdu is None else server_sdu
        self.client_sdu_limit = (min(self.profile.client_sdu, MAX_REPLY)
                                 if client_sdu_limit is None else client_sdu_limit)
        self.sar_idle_timeout = sar_idle_timeout
        self.transaction_timeout = transaction_timeout
        self.session_timeout = session_timeout
        self.wml_pages = {}
        if self.profile.default_content_type in (WML, WMLC):
            for page in ("cards", "form", "ack"):
                deck = (WML_FIXTURES / f"{page}.wml").read_bytes()
                if self.profile.default_content_type == WMLC:
                    deck = compile_wml(deck)
                self.wml_pages[page] = wsp_reply(deck, self.profile.default_content_type)
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=True)
        self.sessions = {}
        self.transactions = {}
        self.next_session = 1
        self.datagram_index = 0
        self.dump_dir = Path(tempfile.mkdtemp(prefix="datagrams-", dir=output)) if hex_dumps else None

    def log_datagram(self, direction, peer, data, packet=None, detail=""):
        self.datagram_index += 1
        if self.dump_dir is not None:
            path = self.dump_dir / f"{self.datagram_index:06d}-{direction.lower()}.hex"
            path.write_text(data.hex(" ") + "\n", encoding="ascii")
        if packet is None:
            LOG.info("%s peer=%r WTP=malformed tid=- SAR=- bytes=%d %s",
                     direction, peer, len(data), detail)
            return
        flags = packet.flags
        sar_type = packet.kind in (INVOKE, SEGMENTED_INVOKE, RESULT)
        psn = 0 if packet.kind == INVOKE else packet.psn
        LOG.info("%s peer=%r WTP=%s tid=%04x wire_tid=%04x PSN=%s GTR=%s TTR=%s RID=%d TPI=%d bytes=%d payload=%d %s",
                 direction, peer, PDU_NAMES.get(packet.kind, f"unknown-{packet.kind}"),
                 packet.tid & 0x7FFF, packet.tid, psn if psn is not None else "-",
                 int(bool(flags & GTR)) if sar_type else "-", int(bool(flags & TTR)) if sar_type else "-",
                 bool(flags & RID), bool(flags & CON), len(data), len(packet.payload), detail)

    def receive(self, peer, data):
        try:
            packet = parse_datagram(data)
        except ProtocolError as error:
            self.log_datagram("RX", peer, data, detail=str(error))
            return ()
        self.log_datagram("RX", peer, data, packet)
        try:
            replies = self.handle_packet(peer, packet)
        except (ProtocolError, OSError) as error:
            LOG.warning("drop peer=%r tid=%04x reason=%s", peer, packet.tid, error)
            return ()
        return replies

    def expire(self, now):
        retained = {}
        active_peers = set()
        for key, tx in self.transactions.items():
            peer, tid = key
            timeout = self.sar_idle_timeout if tx.awaiting_segments else self.transaction_timeout
            if now - tx.touched >= timeout:
                if tx.awaiting_segments:
                    LOG.info("expired incomplete SAR peer=%r tid=%04x idle=%.3fs collected=%d",
                             peer, tid, now - tx.touched, tx.size)
                continue
            retained[key] = tx
            if tx.awaiting_segments:
                active_peers.add(peer)
        self.transactions = retained
        self.sessions = {key: session for key, session in self.sessions.items()
                         if key in active_peers or now - session.touched < self.session_timeout}

    def handle_packet(self, peer, packet):
        now = monotonic()
        self.expire(now)
        if packet.tid & TID_RESPONSE:
            raise ProtocolError("expected an initiator-side TID")
        key = peer, packet.tid
        transaction = self.transactions.get(key)

        if packet.kind == ACK:
            # The ACK's 0x04 bit is Tve/Tok, unlike an Invoke's GTR bit.
            if transaction and transaction.finished and not packet.flags & ACK_TID_VERIFY:
                transaction.result_acked = True
                transaction.touched = now
            return ()
        if packet.kind == ABORT:
            self.transactions.pop(key, None)
            return ()
        if packet.kind not in (INVOKE, SEGMENTED_INVOKE):
            raise ProtocolError("unsupported WTP PDU")
        if not self.profile.sar and (packet.kind != INVOKE or not packet.flags & TTR):
            raise ProtocolError("segmented WTP request with SAR disabled")
        if packet.kind == INVOKE:
            transaction_class = packet.invoke_options & 3
            if packet.invoke_options & 0xCC or transaction_class == 3:
                raise ProtocolError("unsupported WTP version, class or reserved bits")
            if transaction_class != 2 and not (
                packet.flags & TTR and packet.payload[:1] == bytes((DISCONNECT,))
            ):
                raise ProtocolError("expected class 2 or an unsegmented Disconnect")
            if transaction and transaction.result_acked and not packet.flags & RID:
                first_chunk = (packet.payload, packet.flags & (GTR | TTR))
                if transaction.chunks.get(0) != first_chunk:
                    transaction = None  # A fresh request may reuse an acknowledged TID.
            if transaction is None:
                if key not in self.transactions and len(self.transactions) >= MAX_TRANSACTIONS:
                    # Completed, acknowledged entries are only needed for replay suppression.
                    expired = next((k for k, tx in self.transactions.items() if tx.result_acked), None)
                    if expired is None:
                        raise ProtocolError("transaction capacity reached")
                    del self.transactions[expired]
                transaction = self.transactions[key] = Transaction(transaction_class, now)
            elif transaction.transaction_class != transaction_class:
                raise ProtocolError("transaction class changed")
        elif transaction is None or packet.psn == 0:
            raise ProtocolError("segmented Invoke without its initial Invoke")

        session = self.sessions.get(peer)
        limit = session.server_sdu if session is not None else self.server_sdu
        return self.receive_segment(peer, packet, transaction, limit, now)

    def receive_segment(self, peer, packet, tx, limit, now):
        psn = packet.psn if packet.psn is not None else 0
        trailers = packet.flags & (GTR | TTR)
        chunk = (packet.payload, trailers)
        if psn in tx.chunks:
            if tx.chunks[psn] != chunk:
                raise ProtocolError("conflicting segment for this PSN")
            tx.touched = now
            if psn in tx.acked_groups:
                return (group_ack(packet.tid, psn, retry=True),)
            if tx.finished and (not tx.result_acked or tx.transaction_class == 1) and (psn == 0 or trailers & TTR):
                return tuple(bytes((item[0] | RID,)) + item[1:] for item in tx.response)
            return ()
        if tx.finished or not tx.group_start <= psn < tx.group_start + self.group_size:
            raise ProtocolError("PSN outside the active group")
        if tx.group_end is not None and (psn > tx.group_end or trailers):
            raise ProtocolError("segment conflicts with the group trailer")
        if trailers and any(index > psn for index in tx.chunks):
            raise ProtocolError("group trailer precedes received data")
        if tx.size + len(packet.payload) > limit:
            raise ProtocolError(f"assembled WSP PDU would exceed Server SDU Size {limit}")
        tx.touched = now
        tx.chunks[psn] = chunk
        tx.size += len(packet.payload)
        if trailers:
            tx.group_end = psn
        if tx.group_end is None or any(i not in tx.chunks for i in range(tx.group_start, tx.group_end + 1)):
            return ()

        end = tx.group_end
        if not tx.chunks[end][1] & TTR:
            tx.acked_groups.add(end)
            tx.group_start, tx.group_end = end + 1, None
            return (group_ack(packet.tid, end),)

        request = b"".join(tx.chunks[index][0] for index in range(end + 1))
        tx.finished = True
        reply = self.handle_wsp(peer, packet.tid, request, now)
        if reply is None:
            if tx.transaction_class != 0:
                tx.response = (response_header(ACK, packet.tid),)
            tx.result_acked = tx.transaction_class != 2
            return tx.response
        result = response_header(RESULT, packet.tid, GTR | TTR) + reply
        if end and tx.chunks[end][1] & GTR:
            tx.response = group_ack(packet.tid, end), result
        else:
            tx.response = (result,)
        return tx.response

    def handle_wsp(self, peer, tid, data, now):
        cursor = Cursor(data)
        kind = cursor.byte()
        session = self.sessions.get(peer)
        if kind == CONNECT:
            return self.connect(peer, tid, cursor, now)
        if session is None:
            raise ProtocolError("WSP Connect required")
        if kind == DISCONNECT:
            session_id = cursor.uintvar()
            cursor.end()
            if session_id != session.session_id:
                raise ProtocolError("unknown WSP session ID")
            del self.sessions[peer]
            LOG.info("WSP Disconnect tid=%04x session=%d", tid, session_id)
            return None
        if kind not in (GET, POST):
            raise ProtocolError(f"unsupported WSP PDU 0x{kind:02x}")

        uri_size = cursor.uintvar()
        header_size = cursor.uintvar() if kind == POST else None
        uri = cursor.take(uri_size).decode("latin-1")
        if kind == GET:
            LOG.info("WSP Get tid=%04x session=%d uri=%r headers=%d",
                     tid, session.session_id, uri, len(cursor.rest()))
            reply = self.get_reply(uri, session.client_sdu)
        else:
            header_data = cursor.take(header_size)
            headers = Cursor(header_data)
            media = content_type(headers, allow_urlencoded=bool(self.wml_pages))
            if media == WAP_FORM:
                reply = wsp_reply(self.save_post(peer, tid, session, uri, media, header_data, cursor.rest()))
            elif media == URLENCODED and self.wml_pages:
                if uri != WML_SUBMIT_URI:
                    raise ProtocolError("urlencoded POST target must match the form fixture")
                body = cursor.rest()
                fields = urlencoded_fields(body)
                reply = self.wml_pages["ack"]
                if len(reply) <= session.client_sdu:
                    LOG.info("WSP Post tid=%04x session=%d uri=%r media=%s bytes=%d fields=%s",
                             tid, session.session_id, uri, media, len(body), json.dumps(fields))
            else:
                raise ProtocolError(f"unsupported WSP POST Content-Type {media!r}")
        session.touched = now
        if len(reply) > session.client_sdu:
            raise ProtocolError("fixed reply exceeds Client SDU Size")
        if self.wml_pages:
            LOG.info("WSP Reply tid=%04x session=%d media=%s bytes=%d",
                     tid, session.session_id, self.profile.default_content_type, len(reply))
        return reply

    def get_reply(self, uri, client_sdu):
        if self.wml_pages:
            return self.wml_pages["form" if uri == WML_FORM_URI else "cards"]
        return wsp_reply(FORM_PAGE)

    def connect(self, peer, tid, cursor, now):
        version = cursor.byte()
        if version >> 4 != 1 or self.profile.wsp_version not in ("1.x", f"1.{version & 15}"):
            raise ProtocolError(f"unsupported WSP version 0x{version:02x}")
        cap_size, header_size = cursor.uintvar(), cursor.uintvar()
        offered = capabilities(cursor.take(cap_size))
        cursor.take(header_size)
        cursor.end()
        if peer not in self.sessions and len(self.sessions) >= MAX_SESSIONS:
            raise ProtocolError("session capacity reached")
        server_sdu = min(self.server_sdu, offered.get(SERVER_SDU, self.server_sdu))
        client_sdu = min(self.client_sdu_limit, offered.get(CLIENT_SDU, MAX_REPLY))
        session_id = self.next_session
        self.next_session = 1 + session_id % 0xFFFFFFFF
        self.transactions = {key: tx for key, tx in self.transactions.items()
                             if key[0] != peer or key[1] == tid}
        self.sessions[peer] = Session(session_id, server_sdu, client_sdu, now)
        accepted = size_capability(SERVER_SDU, server_sdu) + size_capability(CLIENT_SDU, client_sdu)
        if offered.get(HEADER_CODE_PAGES) == OPENWAVE_HEADER_OFFER:
            # Openwave scans the reply's list of assigned page IDs at 0x03F42B2C.
            # Method headers on this page are opaque to the terminal receiver.
            accepted += bytes((2, HEADER_CODE_PAGES, OPENWAVE_HEADER_PAGE))
            LOG.info("WSP accepted header code page 0x10 (x-up-1) tid=%04x", tid)
        LOG.info("WSP Connect tid=%04x session=%d version=%d.%d server_sdu=%d client_sdu=%d headers=%d",
                 tid, session_id, version >> 4, version & 15, server_sdu, client_sdu, header_size)
        if self.profile.peer_offer:
            observed = {name: offered.get(code, b"").hex() for code, name in PEER_CAPABILITIES.items()
                        if name in self.profile.peer_offer}
            LOG.info("WSP client capabilities tid=%04x offered_hex=%s expected_hex=%s", tid, observed,
                     {name: f"{value:02x}" for name, value in self.profile.peer_offer.items()})
        return bytes((CONNECT_REPLY,)) + uintvar(session_id) + uintvar(len(accepted)) + b"\0" + accepted

    def save_post(self, peer, tid, session, uri, media, headers, body):
        parts = multipart(body)
        body_hash = sha256(body).hexdigest()
        directory = Path(tempfile.mkdtemp(prefix="post-", dir=self.output))
        (directory / "entity.bin").write_bytes(body)
        LOG.info("WSP Post tid=%04x session=%d uri=%r media=%s bytes=%d sha256=%s output=%s",
                 tid, session.session_id, uri, media, len(body), body_hash, directory)
        for info, payload in parts:
            (directory / info["file"]).write_bytes(payload)
            LOG.info("part tid=%04x file=%s name=%r filename=%r media=%s bytes=%d sha256=%s dispositions=%d",
                     tid, info["file"], info["field_name"], info["filename"], info["media_type"],
                     info["bytes"], info["sha256"], len(info["content_disposition"]))
        receipt = {"peer": peer, "tid": tid, "session": session.session_id, "uri": uri,
                   "content_type": media, "headers_hex": headers.hex(), "entity_bytes": len(body),
                   "entity_sha256": body_hash, "parts": [info for info, _ in parts]}
        (directory / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        first = parts[0][0] if parts else {"bytes": 0, "sha256": sha256(b"").hexdigest()}
        summary = next((info for info, _ in parts if info["filename"]), first)
        return upload_page(summary["bytes"], summary["sha256"])


def upload_page(size, digest):
    return ('<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Upload received</title></head>'
            f'<body><p>{size} bytes. SHA-256 {digest[:8]}.</p></body></html>\n').encode("ascii")


def serve(receiver, listener):
    while True:
        data, peer = listener.recvfrom(65535)
        for response in receiver.receive(peer, data):
            listener.sendto(response, peer)
            receiver.log_datagram("TX", peer, response, parse_datagram(response))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", type=ipaddress.ip_address, default="127.0.0.1", help="literal IPv4 or IPv6 address")
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE, help="JSON receiver profile (default: OT-756)")
    parser.add_argument("--port", type=int, help="override the profile UDP port")
    parser.add_argument("--allow-nonloopback", action="store_true")
    parser.add_argument("--group-size", type=int, help="override the profile SAR group size")
    parser.add_argument("--server-sdu-size", type=int, help="override the profile Server SDU Size")
    parser.add_argument("--output", type=Path, default=Path("captures/wap-reference"))
    parser.add_argument("--hex-dumps", action="store_true")
    args = parser.parse_args(argv)
    if not args.bind.is_loopback and not args.allow_nonloopback:
        parser.error("a non-loopback bind requires --allow-nonloopback")
    try:
        profile = load_profile(args.profile)
        port = profile.port if args.port is None else check_range("port", args.port, 65535)
        group_size = (profile.group_size if args.group_size is None
                      else check_range("group size", args.group_size, 256))
        server_sdu = (profile.server_sdu if args.server_sdu_size is None
                      else check_range("Server SDU Size", args.server_sdu_size, MAX_SDU))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    family = socket.AF_INET if args.bind.version == 4 else socket.AF_INET6
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as listener:
            listener.bind((str(args.bind), port))
            receiver = Receiver(args.output, group_size, server_sdu, args.hex_dumps, profile=profile)
            LOG.info("listening UDP %s port=%d group_size=%d server_sdu=%d output=%s",
                     args.bind, port, group_size, server_sdu, args.output)
            serve(receiver, listener)
    except KeyboardInterrupt:
        return 0
    except OSError as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())

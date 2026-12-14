# C2 Protocol Reversing

Goal: understand the malware's command-and-control protocol well enough to (a) detect it on
the network, (b) write a re-implementation that can talk to the C2 server (for honeypots or
research), and (c) extract commands that have been received for IR/forensics.

This reference covers the workflow. For tools (Wireshark, mitmproxy, Frida TLS hooks), see
`references/dynamic-analysis.md`. For the actual C2 client implementation, see the
"Python/C Snippets" section below.

## Strategy

The protocol is a layered problem. Solve it in this order:

1. **Identify the transport** — TCP raw, HTTP, HTTPS, DNS, ICMP, others.
2. **Identify the framing** — how are individual messages delimited on the transport?
3. **Identify the encryption / encoding** — XOR, AES, custom, base64, custom alphabet.
4. **Identify the message structure** — fields, types, sizes, field semantics.
5. **Identify the message types** — beacon, command, response, registration, heartbeat.
6. **Build a parser** — Python/C re-implementation that decodes a captured exchange.
7. **Build a fake server** — replay the protocol, observe behavior with different commands.

## Step 1 — Transport Identification

From the sandbox or dynamic analysis, identify what the malware does on the network:

| Symptom | Likely transport |
|---|---|
| `WinHttpOpenRequest` calls | HTTPS |
| `InternetOpenUrl` calls | HTTP(S) |
| `socket` + `connect` calls with raw `send`/`recv` | TCP raw |
| `DnsQuery_A` calls with high volume | DNS tunneling |
| Raw `socket` with ICMP type set | ICMP tunneling |
| `WebSocket` (rare in malware) | WebSocket over TLS |
| UDP `socket` with no `connect` | UDP (rare; often QUIC lately) |

Look at the captured pcap for the first packet to a non-LAN destination. That's the
transport.

## Step 2 — Framing Identification

For each transport, identify how messages are framed.

### HTTP / HTTPS

Easier — HTTP itself is the framing layer. Look at:

- **Method**: GET or POST? POST is more common for command responses; GET is common for
  beacons.
- **URL path**: many malware families use a hardcoded path (`/api/v1/check`,
  `/images/logo.png`, etc.). Some compute a path from the bot ID — `/<md5(botid)>.php`.
- **Query parameters**: often encrypted config in a single query parameter (`?id=...`).
  Some use distinct parameters for each field (`?botid=...&cmd=...&seq=...`).
- **Headers**: User-Agent is often unique enough to be a detection signal. Cookies may
  carry session ID. Custom headers (`X-Custom-Header: ...`) are sometimes used.
- **Body**: usually a single blob (encrypted with a session key or static key). Sometimes
  multipart form data with multiple fields.

### Raw TCP / UDP

Look at the byte structure of the first packet:

```
00 00 00 84 41 42 43 44 45 46 47 48 49 4A 4B 4C    ...ABCDEFGH IJKL
```

Common patterns:

- **Length-prefixed**: first 4 bytes are message length (big-endian or little-endian),
  followed by message body. The next message starts at `len + 4`.
- **Magic header**: fixed bytes that identify the protocol family (`AABBCCDD`, etc.).
  Often followed by length, then body.
- **Delimiter-based**: messages separated by a fixed byte sequence (`\x00`, `\r\n`, etc.).
- **Tag-Length-Value (TLV)**: each field has a tag, length, value. Multiple TLVs per
  message.
- **No framing, fixed-length**: every message is the same size.

### DNS Tunneling

Look at DNS queries to a specific domain controlled by the actor. The query name often
encodes data:

- `<base32-encoded-data>.subdomain.evil.com` — common for data exfiltration
- `<hex-encoded-data>.subdomain.evil.com`
- `<random-prefix>.subdomain.evil.com` with each query encoding one byte (slow)

DNS response records (TXT, A, CNAME) carry data back. TXT records are common because they
can carry arbitrary bytes.

## Step 3 — Encryption / Encoding Identification

### Common Encryption Patterns

| Pattern | Detection |
|---|---|
| Single-byte XOR | Bytes in capture show distribution skew; look for repeating byte frequency; known plaintext (e.g., HTTP responses start with `HTTP/1.1 200 OK\r\n`) XOR'd with the capture reveals the key byte |
| Multi-byte XOR | Similar to single-byte but the key length can be derived via Kasiski or autocorrelation; or, look at a known plaintext aligned to 16-byte boundaries |
| AES-ECB | Identical 16-byte plaintext blocks produce identical 16-byte ciphertext blocks; look for repeated patterns |
| AES-CBC | First 16 bytes of each "block" are often IV (random looking); subsequent blocks depend on previous |
| RC4 | Stream cipher; no fixed block size; output looks random; you'll need the key to decrypt |
| Custom (often simple) | Try XOR with rolling key derived from bot_id, CRC of bot_id, hash of a constant, etc. |

### Encoding on Top of Encryption

| Encoding | Detection |
|---|---|
| Base64 | Alphabet `[A-Za-z0-9+/]` with `=` padding; sometimes URL-safe (`-_` instead of `+/`) |
| Base32 | Alphabet `[A-Z2-7]` with `=` padding |
| Hex | Alphabet `[0-9a-f]` |
| Custom base64 (some malware rotates the alphabet) | Looks like base64 but doesn't decode with standard alphabet; try permutations |
| Gzip / Deflate after encryption | Magic header `1F 8B` after decryption; you'll see it in the decrypted bytes |
| Protobuf | Field tags encoded as varint; recognizable pattern: `08 xx 10 xx 1a xx ...` |

### Key Recovery Approaches

| Key source | How to recover |
|---|---|
| Hardcoded in binary | Extract from static analysis. Find the bytes near the encryption function. |
| Derived from bot_id (e.g., MD5 of bot_id, first 16 bytes) | Look for `MD5_Init` / `MD5_Update` / `MD5_Final` calls; correlate inputs/outputs. |
| Derived from a constant + bot_id (HMAC) | Same; identify the constant in static analysis. |
| Per-session random, exchanged at session start | Look at the first few packets of the session; one side sends the key, the other uses it. |
| Public-key encrypted session key (RSA, ECDSA) | You'd need the private key; if you have it (e.g., sinkholed server with extracted key), decrypt the session key first. |
| No encryption at all (just encoding) | Just decode. |

## Step 4 — Message Structure Identification

Once you can decrypt messages, identify the fields. Work from common patterns:

### Common Field Orderings

```
[magic] [size] [sequence_number] [command_id] [payload]
```

- **Magic**: 2–4 bytes identifying the protocol family. Often recognizable from multiple
  samples.
- **Size**: total message size or payload size (u32 LE or BE).
- **Sequence number**: incrementing counter; useful for ordering.
- **Command ID**: u8/u16 that identifies the message type.
- **Payload**: variable length, format depends on command_id.

### Field Type Inference

For each field, infer the type from observed values:

| Behavior | Type |
|---|---|
| Always 0 or 1 | bool / flag |
| Counts up by 1 between messages | sequence number (u16/u32 LE) |
| Always within 0–255 | u8 |
| Within 0–65535 | u16 |
| Within 0–4 billion | u32 |
| Within 0–18 quintillion | u64 |
| Variable length, ends with `\x00` | null-terminated string |
| Variable length, prefixed with u32 | Pascal string |
| Looks like IPv4 (`a.b.c.d`) | u32 (network byte order) |
| Looks like MAC address | 6 bytes |
| Has known protobuf field tags | protobuf |

### Protobuf Detection

If the payload starts with low-value bytes that look like field tags, try parsing as
protobuf:

```bash
protoc --decode_raw < payload.bin
```

Output will show field numbers and values. Use the malware's source (if you have it) or
the binary's strings to infer the field types and names.

## Step 5 — Message Type Catalog

Build a table of every command ID you observe and what it does:

| Command ID | Name | Direction | Payload | Notes |
|---|---|---|---|---|
| 0x00 | REGISTER | beacon → C2 | bot_id, hostname, OS, arch | First message after connect |
| 0x01 | HEARTBEAT | beacon → C2 | timestamp | Periodic; every 60s default |
| 0x02 | CMD_RESPONSE | beacon → C2 | cmd_id, status, data | Response to a command from C2 |
| 0x10 | EXEC | C2 → beacon | process_path, args | Spawn a process |
| 0x11 | DOWNLOAD | C2 → beacon | file_path | Read a file and send back |
| 0x12 | UPLOAD | C2 → beacon | file_path, contents | Write a file |
| 0x13 | EXEC_SHELLCODE | C2 → beacon | shellcode_bytes | Run shellcode in this process |
| 0x20 | KILL | C2 → beacon | none | Kill the beacon |
| 0x21 | UPDATE | C2 → beacon | new_binary | Replace the beacon |

This catalog is the heart of the C2 reversing output.

## Step 6 — Parser Implementation

Once you have the structure, write a Python parser:

```python
import struct

class MyC2Protocol:
    MAGIC = b'\xAA\xBB'  # 2-byte magic

    def __init__(self, encryption_key: bytes = b''):
        self.encryption_key = encryption_key
        self.sequence = 0

    def decrypt(self, data: bytes) -> bytes:
        # Replace with actual algorithm (XOR, AES, RC4, etc.)
        if not self.encryption_key:
            return data
        return bytes(b ^ self.encryption_key[i % len(self.encryption_key)]
                     for i, b in enumerate(data))

    def encrypt(self, data: bytes) -> bytes:
        # Often the same as decrypt (XOR is symmetric)
        return self.decrypt(data)

    def parse_message(self, raw: bytes) -> dict:
        # 1. Validate magic
        if raw[:2] != self.MAGIC:
            raise ValueError(f"Bad magic: {raw[:2].hex()}")
        offset = 2

        # 2. Read size (u32 LE)
        size = struct.unpack('<I', raw[offset:offset+4])[0]
        offset += 4
        if len(raw) - offset < size:
            raise ValueError(f"Truncated: expected {size} bytes payload, got {len(raw) - offset}")

        # 3. Read sequence (u32 LE)
        seq = struct.unpack('<I', raw[offset:offset+4])[0]
        offset += 4

        # 4. Read command ID (u16 LE)
        cmd_id = struct.unpack('<H', raw[offset:offset+2])[0]
        offset += 2

        # 5. Decrypt remaining payload
        encrypted_payload = raw[offset:]
        payload = self.decrypt(encrypted_payload)

        return {
            'magic': self.MAGIC.hex(),
            'size': size,
            'seq': seq,
            'cmd_id': cmd_id,
            'cmd_name': self.CMD_NAMES.get(cmd_id, f'UNKNOWN_{cmd_id:#x}'),
            'payload': payload,
        }

    CMD_NAMES = {
        0x00: 'REGISTER',
        0x01: 'HEARTBEAT',
        0x02: 'CMD_RESPONSE',
        0x10: 'EXEC',
        0x11: 'DOWNLOAD',
        0x12: 'UPLOAD',
        0x13: 'EXEC_SHELLCODE',
        0x20: 'KILL',
        0x21: 'UPDATE',
    }

    def build_message(self, cmd_id: int, payload: bytes) -> bytes:
        encrypted = self.encrypt(payload)
        size = len(encrypted)
        seq = self.sequence
        self.sequence += 1
        msg = self.MAGIC + struct.pack('<I', size) + struct.pack('<I', seq) + struct.pack('<H', cmd_id) + encrypted
        return msg
```

## Step 7 — Fake Server

For honeypots and research, build a fake server that talks the protocol:

```python
import socket
import threading
from my_c2_protocol import MyC2Protocol

class FakeC2Server:
    def __init__(self, host: str = '0.0.0.0', port: int = 443):
        self.host = host
        self.port = port
        self.protocol = MyC2Protocol(encryption_key=b'hardcoded_key_from_binary')

    def handle_client(self, conn, addr):
        print(f'[+] Connection from {addr}')
        try:
            data = b''
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
                # Try to parse one full message
                try:
                    msg = self.protocol.parse_message(data)
                    print(f'  [{addr}] Received: {msg}')
                    data = b''
                    # Send a response (e.g., respond to HEARTBEAT)
                    if msg['cmd_name'] == 'HEARTBEAT':
                        response = self.protocol.build_message(0x02, b'\x00')  # ACK
                        conn.send(response)
                except ValueError as e:
                    # Not enough data yet, keep accumulating
                    pass
        except Exception as e:
            print(f'[-] Error with {addr}: {e}')
        finally:
            conn.close()

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        srv.listen(5)
        print(f'[+] Fake C2 listening on {self.host}:{self.port}')
        while True:
            conn, addr = srv.accept()
            t = threading.Thread(target=self.handle_client, args=(conn, addr))
            t.daemon = True
            t.start()

if __name__ == '__main__':
    FakeC2Server().run()
```

**Honeypot legal note:** Running a fake C2 server that imitates a real actor's C2 is
generally legal as long as you're only responding to beacons that connect to you
(they were already seeking your server, you just reply). Do not actively redirect
beacons to your fake C2 unless you own the legitimate C2 infrastructure or have
written authorization from the actor (which is never).

## Common C2 Protocol Families — Pattern Recognition

These patterns appear across many malware families. Recognize them and you'll be 80% of
the way there:

### CobaltStrike Beacon (HTTP)

- **Transport**: HTTP or HTTPS
- **Method**: POST for beacon responses, GET for staging
- **URL**: configurable; default `/dpixel`, `/submit.php`, etc.
- **Cookie**: `__cfduid=<base64(session_id)>` (and others, configurable)
- **Beacon body**: encrypted with AES, key derived from the beacon's public key + a shared
  secret (the "license key")
- **Response**: encrypted the same way
- **Detection**: the metadata hash, the SHA256 of the config blob, the User-Agent pattern

### Metasploit Meterpreter (HTTP)

- **Transport**: HTTP or HTTPS, also TCP raw (older)
- **URL**: configurable; default `/random_path_1/uuid`
- **Body**: TLV format (Type-Length-Value)
- **Encryption**: TLV-based XOR with a per-session key
- **Detection**: TLV magic, specific TLV type values

### DNS Tunneling (Cobalt Strike, DNScat, etc.)

- **Domain**: `<random>.<subdomain>.evil.com` where `<random>` encodes data
- **Record types**: TXT for large data, A for short data
- **Encoding**: base32 (Cobalt Strike), base64 (some), hex (some)
- **Detection**: high volume of DNS queries to a single domain, with random-looking
  subdomains

### Custom HTTP Beacon

Many families use a custom HTTP beacon. Common pattern:

- **GET** to `/path` with `User-Agent: <custom>` for heartbeat
- **POST** to `/path` with encrypted body for response data
- **Body** structure: `<u32 size><u32 seq><u8 cmd><u8[] data>`, all encrypted with a static
  AES key derived from bot_id

### QUIC-based C2 (modern, e.g., some 2024+ loaders)

- **Transport**: UDP/443 (QUIC)
- **Issue**: most monitoring doesn't decode QUIC by default. Need to enable QUIC decryption
  in Wireshark or use a QUIC-aware proxy.
- **Detection**: high-volume UDP/443 with QUIC handshake patterns

## Output Format

For each C2 reversing task, produce:

1. **Protocol summary** — transport, framing, encryption, message structure.
2. **Encryption key recovery** — how you got the key.
3. **Message type catalog** — table of commands observed.
4. **Parser code** — Python re-implementation, saved to `parsers/<family>_c2.py`.
5. **Fake server code** — for honeypot/research, saved to `servers/<family>_fake.py`.
6. **Detection signatures** — Suricata/Snort rules targeting the protocol's stable
   features (magic bytes, URL paths, User-Agent).

This becomes the "C2 Analysis" section of the report.

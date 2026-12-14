# Credential & Token Extraction

Goal: identify and recover credentials, tokens, secrets, and other authentication material
that the malware captures, encrypts, or exfiltrates. This is one of the highest-value
outputs of malware analysis — the credentials often enable follow-on attacks by the same
actor, and credential extraction is a primary reason for the malware existing in the first
place.

This reference covers:

1. Identifying the credential sources targeted by the malware
2. Extracting the credential-harvesting code from the binary
3. Decrypting captured credentials from C2 traffic or local dumps
4. Building credential extraction re-implementations for forensic use

## Credential Sources Targeted by Malware

### Web Browser Credentials

The most common target. Modern browsers encrypt stored credentials using OS-native
keystores:

| Browser | Storage location | Encryption |
|---|---|---|
| Chrome (Windows) | `%LocalAppData%\Google\Chrome\User Data\Default\Login Data` (SQLite) | DPAPI-encrypted AES key, AES-GCM-encrypted credentials |
| Chrome (Linux) | `~/.config/google-chrome/Default/Login Data` (SQLite) | PBKDF2-derived key from `kwallet` or `gnome-keyring` (or fallback to a fixed key) |
| Chrome (macOS) | `~/Library/Application Support/Google/Chrome/Default/Login Data` | Keychain-encrypted AES key |
| Firefox (all) | `~/.mozilla/firefox/<profile>/logins.json` + `key4.db` | 3DES-CBC with master password (or no encryption if no master password) |
| Edge (Windows) | Same as Chrome (Chromium-based) | Same as Chrome |
| Safari (macOS) | Keychain | Keychain-encrypted |

For Chromium on Windows, the decryption chain is:

1. The AES key is stored in `%LocalAppData%\Google\Chrome\User Data\Local State` (JSON),
   encrypted with DPAPI.
2. The malware calls `CryptUnprotectData` on the encrypted key — this decrypts it using
   the user's DPAPI master key (which requires the user to be logged in; no admin
   required).
3. The decrypted AES key is used to AES-GCM-decrypt the individual credential entries in
   the SQLite database.

Many infostealers (RedLine, Raccoon, Vidar, etc.) replicate this exact sequence. Detection
of browser credential theft:

- Static: imports `CryptUnprotectData`, `sqlite3_open`, `sqlite3_prepare_v2`, reads
  `%LocalAppData%\Google\Chrome\User Data\Default\Login Data` or `Local State`.
- Behavioral (Sysmon): Event ID 11 file access to the Login Data file, Event ID 10 process
  access to `lsass.exe` (sometimes combined).

### Windows Credential Manager

```
%AppData%\Microsoft\Credentials\<GUID>\CREDENTIAL
%LocalAppData%\Microsoft\Vault\<GUID>\
```

Stored credentials (Windows Vault). Decryption requires DPAPI. Many infostealers target
this — generic Credential Manager dumps are valuable.

Detection:

- Imports: `CredEnumerateA` / `CredReadA`, `VaultEnumerateVaults`, `VaultEnumerateItems`,
  `VaultGetItemInformation`.
- Behavioral: file access to `%AppData%\Microsoft\Credentials\`.

### LSASS Memory Dump

For domain-joined systems, the LSASS process holds NTLM hashes, Kerberos tickets, and
cleartext passwords (if WDigest is enabled, which Microsoft disabled by default since
Windows 8.1 but is sometimes re-enabled by admins).

Malware techniques:

- **Mimikatz-style** — direct `lsass.exe` process memory read via `OpenProcess` +
  `ReadProcessMemory`. Requires admin.
- **LSASS dump** — `lsass.exe` is dumped to a file using `MiniDumpWriteDump` (a Windows
  API for writing process memory dumps). The dumped file is then parsed offline (with
  Mimikatz, pypykatz, or similar) to extract the credentials.
- **COM SVR / Task Scheduler dump** — use `rundll32 comsvcs.dll MiniDump` or scheduled
  tasks to dump LSASS without writing a tool to disk.

Detection:

- Sysmon Event ID 10 (process access) — `TargetImage` ending in `lsass.exe`. Filter by
  `GrantedAccess` value (`0x1410`, `0x1010`, `0x1f0fff` common for credential-dumping
  tools).
- Sysmon Event ID 11 (file creation) — `.dmp` file in unusual location.

### Kerberoasting & AS-REP Roasting

Active Directory-specific. Both target Kerberos service tickets, but:

- **Kerberoasting** — request a TGS (service ticket) for a service, then crack the
  ticket offline to recover the service account password.
- **AS-REP roasting** — for accounts with "Do not require Kerberos preauthentication"
  enabled, request an AS-REP without authentication. The response contains encrypted
  material that can be cracked offline.

Detection:

- Network: large volume of TGS-REQ tickets for various SPNs from a single source.
- Domain Controller logs: Event ID 4769 (Kerberos service ticket requested) with high
  volume of distinct SPNs.

### LSA Secrets

```
HKLM\SECURITY\Policy\Secrets
HKLM\SECURITY\Policy\Names
```

Stored LSA secrets (service account passwords, etc.). Requires SYSTEM access to read.

### SAM Database

```
C:\Windows\System32\config\SAM
C:\Windows\System32\config\SYSTEM
```

SAM contains the local account password hashes. Reading the SAM file directly is blocked
on a running system (it's in use); malware typically uses `reg save HKLM\SAM sam.hive` or
the Volume Shadow Copy trick (`vssadmin create shadow`) to copy it out for offline
cracking.

### WiFi Profiles

```
netsh wlan show profile name=<SSID> key=clear
```

Many infostealers dump WiFi profiles (saved passwords) via `netsh`. Useful for lateral
movement to other networks the user has used.

### Instant Messaging Clients

Telegram, Discord, etc. store session tokens in well-known locations. Infostealers
extract these for session hijacking.

- Telegram: `%AppData%\Telegram Desktop\tdata\` (entire directory is the session)
- Discord: `%AppData%\discord\Local Storage\leveldb\` (LeveldB containing the Discord
  token)

### FTP / SSH / Email Clients

FileZilla, WinSCP, PuTTY, Outlook (saved IMAP/POP3 passwords), Thunderbird.

- FileZilla: `%AppData%\FileZilla\recentservers.xml` (cleartext passwords)
- WinSCP: `%AppData%\WinSCP.ini` (cleartext or RC4-encrypted with hard-coded key)
- PuTTY: registry `HKCU\Software\SimonTatham\PuTTY\Sessions` (cleartext)
- Outlook: registry `HKCU\Software\Microsoft\Office\<version>\Outlook\Profiles\Outlook\9f0e...`

### Crypto Wallets

Bitcoin Core, Electrum, MetaMask (browser extension), Phantom (Solana), etc.

- Bitcoin Core: `%AppData%\Bitcoin\wallet.dat`
- Electrum: `%AppData%\Electrum\wallets\`
- MetaMask: in browser's LevelDB (`%LocalAppData%\Google\Chrome\User Data\Default\Local Extension Settings\<MetaMask extension ID>\`)

Crypto wallet theft is the primary motivator for many modern infostealers (RedLine, Vidar).

### Cloud Provider Credentials

AWS, Azure, GCP credentials.

- AWS: `%UserProfile%\.aws\credentials`
- Azure: `%UserProfile%\.azure\` (tokens, etc.)
- GCP: `%UserProfile%\.config\gcloud\` (credentials, tokens)
- Kubernetes: `%UserProfile%\.kube\config`

### SSH Keys

```
~/.ssh/id_rsa
~/.ssh/id_dsa
~/.ssh/id_ecdsa
~/.ssh/id_ed25519
~/.ssh/known_hosts
```

Less common target on Windows malware; common on Linux-based malware (Mirai variants
spread via SSH key reuse).

### Game Launchers

Steam, Epic Games, Battle.net. Store session tokens for account hijacking.

- Steam: `C:\Program Files (x86)\Steam\config\config.vdf` and `ssfn<XXXX>` files
- Steam login: `C:\Program Files (x86)\Steam\steamapps\*` (less interesting for credentials)

## Identifying Credential-Harvesting Code in a Binary

Static analysis signals:

| Signal | What it implies |
|---|---|
| Strings referencing browser paths (`%LocalAppData%\Google\Chrome\...`) | Browser credential theft |
| Strings referencing `%AppData%\Telegram Desktop\tdata` | Telegram session theft |
| Imports `CryptUnprotectData` | DPAPI decryption (Chrome, Edge, Credential Manager) |
| Imports `CredEnumerateA`, `CredReadA` | Windows Credential Manager harvesting |
| Imports `MiniDumpWriteDump` or `comsvcs.dll!MiniDump` LSASS dump |
| Strings referencing `lsass.exe`, `lsass.dmp` | LSASS dump |
| Strings referencing `vssadmin create shadow` | Volume Shadow Copy for SAM/SYSTEM hive extraction |
| Strings referencing `reg save HKLM\SAM`, `reg save HKLM\SYSTEM` | SAM/SYSTEM hive extraction |
| Strings referencing `netsh wlan show profile` | WiFi profile dump |
| Strings referencing `net accounts` or `nltest` | Domain account enumeration |
| Strings referencing `klist` or `whoami /groups` | Kerberos ticket enumeration |
| Strings referencing specific browser-wallet paths | Crypto wallet theft |

## Building a Credential Extraction Re-Implementation

For forensic or red-team use, you may want to write your own version of the credential
extraction logic (for example, to recover credentials from a captured beacon dump file).

### Example: Chromium Browser Credential Extractor (Python)

```python
import os
import json
import base64
import sqlite3
from Crypto.Cipher import AES
import win32crypt   # pywin32, only on Windows

def get_chrome_master_key(local_state_path: str) -> bytes:
    """Extract the Chrome master key from Local State and DPAPI-decrypt it."""
    with open(local_state_path, 'r', encoding='utf-8') as f:
        local_state = json.load(f)
    encrypted_key_b64 = local_state['os_crypt']['encrypted_key']
    encrypted_key = base64.b64decode(encrypted_key_b64)
    # Remove DPAPI prefix
    if encrypted_key[:5] != b'DPAPI':
        raise ValueError("Expected DPAPI prefix in encrypted key")
    encrypted_key = encrypted_key[5:]
    # Decrypt using DPAPI
    _, decrypted_key = win32crypt.CryptUnprotectData(encrypted_key, None, None, None, 0)
    return decrypted_key

def decrypt_chrome_credential(encrypted_value: bytes, master_key: bytes) -> str:
    """Decrypt a single Chrome credential entry."""
    # Format: 'v10' or 'v11' prefix (3 bytes), then 12-byte IV, then AES-GCM ciphertext
    if encrypted_value[:3] in (b'v10', b'v11'):
        iv = encrypted_value[3:15]
        ciphertext = encrypted_value[15:]
        cipher = AES.new(master_key, AES.MODE_GCM, nonce=iv)
        decrypted = cipher.decrypt_and_verify(ciphertext[:-16], ciphertext[-16:])
        return decrypted.decode('utf-8')
    else:
        # Older format: DPAPI-encrypted directly
        _, decrypted = win32crypt.CryptUnprotectData(encrypted_value, None, None, None, 0)
        return decrypted.decode('utf-8')

def extract_chrome_credentials(login_data_path: str, local_state_path: str) -> list:
    """Extract all stored Chrome credentials."""
    master_key = get_chrome_master_key(local_state_path)
    conn = sqlite3.connect(login_data_path)
    cursor = conn.cursor()
    cursor.execute("SELECT origin_url, username_value, password_value FROM logins")
    results = []
    for url, username, encrypted_password in cursor.fetchall():
        try:
            password = decrypt_chrome_credential(encrypted_password, master_key)
            results.append({'url': url, 'username': username, 'password': password})
        except Exception as e:
            print(f"Failed to decrypt {url}: {e}")
    conn.close()
    return results

# Usage:
# creds = extract_chrome_credentials(
#     r'C:\Users\<user>\AppData\Local\Google\Chrome\User Data\Default\Login Data',
#     r'C:\Users\<user>\AppData\Local\Google\Chrome\User Data\Local State'
# )
```

### Example: LSASS Mini-Dump Parser (using pypykatz)

For parsing LSASS dumps captured during an engagement:

```python
# pip install pypykatz
from pypykatz.pypykatz import pypykatz

def parse_lsass_dump(dump_path: str) -> dict:
    """Parse an LSASS mini-dump and extract credentials."""
    mimi = pypykatz.parse_minidump_file(dump_path)
    results = {
        'logon_passwords': [],
        'kerberos_tickets': [],
        'ntlm_hashes': [],
        'cached_credentials': []
    }
    for luid, entry in mimi.logon_entries.items():
        if entry.username and entry.username != '(null)':
            results['logon_passwords'].append({
                'username': entry.username,
                'domain': entry.domainname,
                'lmhash': entry.LMHash.hex() if hasattr(entry, 'LMHash') else None,
                'nthash': entry.NThash.hex() if hasattr(entry, 'NThash') else None,
                'password': entry.password.string if hasattr(entry, 'password') and entry.password else None,
            })
    return results

# Usage:
# creds = parse_lsass_dump('C:\\path\\to\\lsass.dmp')
```

### Example: DPAPI Blob Decryptor (for credentials captured from C2 traffic)

```python
import win32crypt

def decrypt_dpapi_blob(blob_bytes: bytes) -> bytes:
    """Decrypt a DPAPI-encrypted blob (requires running as the user whose master key protects it)."""
    try:
        _, decrypted = win32crypt.CryptUnprotectData(blob_bytes, None, None, None, 0)
        return decrypted
    except Exception as e:
        raise ValueError(f"DPAPI decryption failed (likely wrong user context): {e}")
```

## Recovering Captured Credentials from C2 Traffic or Dumps

When analyzing C2 traffic or captured dumps from malware, you may find blobs of encrypted
credentials. To decrypt:

1. Identify the encryption algorithm used by the malware for storing credentials
   (often AES with a hardcoded key, XOR, or simple RC4).
2. Recover the key from the binary's static analysis.
3. Write a Python decryption helper.
4. Apply to the captured blobs.

For DPAPI-encrypted blobs, you need either:
- Access to the user's master keys (in `C:\Users\<user>\AppData\Roaming\Microsoft\Protect\<SID>\`)
- The user's password (to derive the master key)

For LSASS dump credentials, you need the dump itself (which requires admin access on the
target to acquire).

## Output Format

For each credential-extraction task, produce:

1. **Credential sources targeted** — table listing each source (Chrome, LSASS, etc.),
   confirmation (static / dynamic), and the function in the binary that handles it.
2. **Extraction algorithm** — for each source, the decryption / extraction algorithm
   with key recovery.
3. **Python re-implementation** — saved to `extractors/<family>_<source>.py`.
4. **Detection rules** — Sigma / Sysmon / EDR rules for the specific behavior (e.g.,
   Sysmon config rule for `TargetImage = lsass.exe` access by an unusual process).
5. **Recovery procedure** — for incident response, the steps to recover credentials that
   may have been exfiltrated (rotate passwords, dump LSASS on affected hosts, audit
   browser credential stores, etc.).

## Defensive Recommendations

For credential-theft-focused malware, the defensive recommendations should focus on:

- **DPAPI master key backup** — domain-joined machines have their DPAPI keys backed up
  to the domain controller. Ensure this is functioning; without backup, lost machines
  mean unrecoverable user data, but with backup, the attacker (with domain admin) can
  recover everything.
- **LSASS protection** — enable `RunAsPPL` (Protected Process Light) via registry
  (`HKLM\SYSTEM\CurrentControlSet\Control\Lsa\RunAsPPL = 1`) or via Windows Defender
  Credential Guard (UEFI-configurable). Both prevent non-protected processes from reading
  LSASS memory.
- **WDigest disablement** — verify `HKLM\SYSTEM\CurrentControlSet\Control\SecurityProviders\Wdigest\UseLogonCredential = 0`
  (default on Win8.1+, but admins sometimes re-enable for compat).
- **Browser isolation** — for high-value users, consider running browsers in a separate
  VM or using ephemeral browser profiles.
- **Credential Guard** — Windows 11 Enterprise / Education with virtualization-based
  security; isolates LSASS in a secure enclave.
- **Multi-factor authentication** — the single most effective control against credential
  theft. Stolen passwords are useless if MFA blocks the follow-on auth.
- **Privileged access workstation** — for admins, separate high-trust workstation for
  privileged actions.

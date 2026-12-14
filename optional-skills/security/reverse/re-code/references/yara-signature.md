# YARA / Sigma / Suricata Rule Authoring

Goal: produce detection signatures that defenders can deploy. The output of Phase 2 (static)
and Phase 3 (dynamic) is meaningless to a SOC if it doesn't translate into actionable rules.

This reference covers the conventions, anti-patterns, and templates for the three primary
detection languages: YARA (file/memory), Sigma (log), and Suricata/Snort (network).

## YARA Rules

YARA rules match byte patterns in files or memory. Use cases:

- Detect the malware family on disk / in memory
- Detect specific campaigns via shared code
- Detect malicious infrastructure (cert fingerprints in captures)
- Detect suspicious packer configurations

### YARA Rule Anatomy

```yara
rule <name> {
    meta:
        author      = "..."
        date        = "2024-09-15"
        description = "Detects the RedLine infostealer loader"
        reference   = "https://example.com/report"
        tlp         = "amber"
        malware_family = "RedLine"
        campaign    = "RedLine 2024-Q3"

    strings:
        $string1 = "C:\\Users\\evil\\source\\repos\\RedLine"     // PDB path (very specific)
        $string2 = "Global\\{A3F8AB2E"                          // Mutex GUID prefix
        $string3 = "Mozilla/5.0 (Windows NT 10.0; Win64) CustomUpdate/1.0"   // Custom User-Agent
        $hex1    = { 33 C0 40 33 DB 8B C7 89 03 89 4B 04 }      // Specific code pattern
        $regex1  = /http:\/\/[a-z0-9]{4,8}\.example-actor\.com\/api\/check/   // C2 URL pattern
        $config_marker = { 4D 5A ?? ?? ?? ?? 00 00 00 00 }      // Embedded PE header (drop)

    condition:
        // combine string conditions for high-confidence detection
        uint16(0) == 0x5A4D and                                 // MZ header (PE)
        filesize < 5MB and
        (
            ($string1 and $string3) or                         // PDB + UA = very high confidence
            ($hex1 and ($string2 or $regex1)) or                // code pattern + one IOC = high
            ($config_marker and filesize < 100KB)               // embedded PE + small size
        ) and
        not pe.imphash() == "abc123def456..."                   // exclude false positive sample
}
```

### YARA Anti-Patterns

The single most common mistake: writing a YARA rule that fires on benign software. The
SOC will receive alerts from legitimate apps and lose trust in the rule (and you). Avoid:

1. **Generic byte patterns.** A 12-byte pattern that "looks unique" almost certainly
   appears in benign software too. Always anchor YARA rules with additional context
   (import count, section entropy, file type, specific string).
2. **String-only rules with short strings.** A 20-char string like `Mozilla/5.0 (Windows`
   appears in every browser-like binary. Use longer strings or combine multiple strings.
3. **Rules that fire on the entire PE.** Use `pe.imphash()`, `pe.sections()`,
   `pe.imports()` to be specific.
4. **Rules that fire on strings that exist in the packer.** If you write a rule that
   matches a string inside the UPX runtime, it will fire on every UPX-packed binary,
   including legitimate tools.
5. **Rules without false-positive validation.** Before publishing, test against a
   corpus of known-clean files (your downloads, Windows install media, common tools).

### YARA Best Practices

1. **Include `meta:` always.** Future analysts will need the context. At minimum:
   `author`, `date`, `description`, `reference`. Add `tlp` (white/green/amber/red), 
   `malware_family`, `campaign` if applicable.
2. **Use `uint16(0) == 0x5A4D and`** as the first condition for PE rules. Cheap and
   rules out non-PE files immediately.
3. **Use `pe.imphash()`, `pe.number_of_imports()`, `pe.sections()`, `pe.imports()`.**
   YARA's `pe` module gives you strong constraints that reduce false positives.
4. **Anchor with at least 2 strings.** Two distinct strings + a byte pattern is much
   more reliable than a single string.
5. **Use `regex` for variable patterns.** C2 URLs often have a fixed prefix and variable
   middle. `regex` lets you match the variable part.
6. **Add `filesize < N` constraints.** A rule that only fires on files under 100KB is
   much less likely to false-positive on large legitimate binaries.
7. **Test on clean corpus.** Run your rule against `C:\Windows`, common apps (Chrome,
   Office, etc.), and see what it fires on. If it fires on something unexpected,
   tighten.

### YARA Module Quick Reference

```yara
// PE module (loaded by default with `import "pe"`)
pe.imphash()                       // string
pe.number_of_sections              // int
pe.number_of_imports               // int
pe.sections[0].name                // string
pe.sections[0].entropy             // float
pe.imports("kernel32.dll", "VirtualAllocEx")    // bool
pe.imports(/kernel32\.dll/i)                    // bool (regex)
pe.timestamp                        // int (compile timestamp)
pe.is_dll                          // bool
pe.is_32bit()                      // bool
pe.is_64bit()                      // bool

// ELF module (`import "elf"`)
elf.machine                        // int (e_machine)
elf.type                           // int (e_type)
elf.entry_point                    // int
elf.number_of_sections             // int

// Hash module (`import "hash"`)
hash.md5(0, filesize)              // string
hash.sha256(0, filesize)           // string
hash.sha1(0, filesize)            // string

// Math module (`import "math"`)
math.entropy(0, filesize)         // float (overall entropy)
math.entropy(offset, length)       // float (entropy of a range)

// Time module (`import "time"`)
time.now()                         // int (current unix time)
pe.timestamp > time.now() - 86400  // sample compiled in last 24 hours

// String module (`import "string"`)
string.to_int(string, base)        // int
```

### YARA Generator Workflow

The `scripts/generate_yara.py` helper scaffolds a YARA rule from a sample and a
user-provided description. The model fills in the conditions and validates the rule:

1. Run `scripts/generate_yara.py --sample path/to/sample.exe --author "..." --description "..."`.
2. The script outputs a YARA rule template with the sample's hashes, sections,
   imports, and high-signal strings pre-populated.
3. The model selects 3–5 of the most distinctive strings and/or byte patterns.
4. The model writes the condition (typically `pe.imphash() == ... or ($string1 and
   $string2 and ...)`).
5. The model (or user) tests against a clean corpus.
6. Final rule is saved to `yara_rules/<family>_<campaign>.yar`.

### Sample YARA Rule — RedLine Loader

```yara
rule RedLine_Loader_2024Q3 {
    meta:
        author      = "Analyst"
        date        = "2024-09-15"
        description = "Detects RedLine stealer loader from 2024 Q3 campaign"
        reference   = "internal://campaign/redline-2024-q3"
        tlp         = "amber"
        malware_family = "RedLine"
        campaign    = "RedLine 2024-Q3"

    strings:
        // PDB path — strong attribution signal
        $pdb        = "C:\\Users\\evil\\source\\repos\\RedLine\\build\\Release\\RedLine.pdb"

        // Custom mutex GUID prefix — common to multiple samples in this campaign
        $mutex      = "Global\\{A3F8AB2E-"

        // Custom User-Agent — string is reused across the campaign
        $ua         = "Mozilla/5.0 (Windows NT 10.0; Win64) CustomUpdate/1.0"

        // Decryption loop pattern — XOR with key 0x5F, repeated
        $xor_loop   = { 8A 04 30 34 5F 88 04 30 46 3B 75 ?? 72 ?? }

        // Config blob marker — first dword is always the campaign ID
        $config_marker = { 4D 5A ?? ?? ?? ?? 00 00 00 00 }   // embedded PE header

    condition:
        uint16(0) == 0x5A4D and                              // MZ header
        filesize < 500KB and
        pe.is_64bit() and
        pe.imphash() == "abcdef0123456789..." and
        (
            $pdb or
            ($mutex and $ua) or
            $xor_loop or
            $config_marker
        )
}
```

### Sample YARA Rule — Firmware Backdoor

```yara
rule IoT_Mirai_Variant_Busybox_Backdoor {
    meta:
        author      = "Analyst"
        date        = "2024-09-15"
        description = "Detects Mirai variant backdoored busybox binary (MIPS BE)"
        reference   = "internal://campaign/mirai-2024-q3"
        malware_family = "Mirai variant"

    strings:
        // Hardcoded backdoor credential
        $cred_str   = "username=guest\\npassword=letmein"
        $cred_str2  = "auth_magic=\\x4d\\x49\\x52\\x41\\x49"

        // Hidden backdoor command handler
        $cmd_handler = { 27 BD 00 30 AF A0 00 14 }

        // Telnet listener on unusual port
        $telnet_banner = "BackdoorTelnet v2.0"

    condition:
        uint16(0) == 0x7F45 and                              // ELF magic
        elf.machine == elf.MACHINE_MIPS and
        filesize < 2MB and
        $cred_str and ($cmd_handler or $telnet_banner)
}
```

## Sigma Rules

Sigma is a generic signature format for log-based detection (Sysmon, Windows Event Log,
Office 365, etc.). Rules are translated to specific SIEM query languages (Splunk SPL,
Elasticsearch, QRadar AQL, Kibana KQL) via Sigma's `sigmac` translator.

### Sigma Rule Anatomy

```yaml
title: Suspicious LSASS Memory Dump via MiniDumpWriteDump
id: 5ed5-d9ad-467a-aa4d-38f7098a1234
status: stable
description: >
    Detects a non-system process calling MiniDumpWriteDump on lsass.exe — credential
    dumping attempt.
author: Analyst
date: 2024-09-15
references:
    - https://attack.mitre.org/techniques/T1003/001/
    - https://attack.mitre.org/techniques/T1006/
tags:
    - attack.t1003.001
    - attack.credential_access
logsource:
    product: windows
    category: process_access
detection:
    selection:
        TargetImage|endswith: '\lsass.exe'
        GrantedAccess:
            - '0x1410'
            - '0x1010'
            - '0x1f0fff'   # PROCESS_ALL_ACCESS
    filter_system:
        SourceImage|startswith:
            - 'C:\Windows\System32\'
            - 'C:\Windows\SysWOW64\'
        SourceImage|endswith:
            - '\svchost.exe'
            - '\smss.exe'
            - '\csrss.exe'
            - '\wininit.exe'
            - '\services.exe'
            - '\lsass.exe'
    condition: selection and not filter_system
fields:
    - CommandLine
    - SourceImage
    - TargetImage
    - GrantedAccess
falsepositives:
    - Legitimate debugging tools
    - EDR solutions
level: high
```

### Sigma Anti-Patterns

1. **No filters.** A rule that detects `TargetImage = lsass.exe` will fire on every
   legitimate access (defender scans, EDR queries). Always include filters.
2. **Vague conditions.** A rule that fires on `Image = powershell.exe` will drown the SOC.
   Add a CommandLine filter that targets the specific misuse pattern.
3. **No `falsepositives` documentation.** Future analysts need to know what legitimate
   activity may trigger the rule. List likely false positives explicitly.
4. **No `level` field.** SOC prioritization depends on `level: high/critical/medium/low`.
5. **No `tags` (ATT&CK mapping).** Without ATT&CK tags, the rule won't show up in
   ATT&CK-mapped SIEM dashboards.

### Sigma Best Practices

1. **Use `logsource` properly.** Specify `product` and `category` so the rule translates
   to the right log source. Common combinations:
   - `product: windows, category: process_creation` (Sysmon Event ID 1, Win Event 4688)
   - `product: windows, category: process_access` (Sysmon Event ID 10)
   - `product: windows, category: registry_event` (Sysmon Event IDs 12, 13, 14)
   - `product: windows, category: file_event` (Sysmon Event ID 11)
   - `product: windows, category: network_connection` (Sysmon Event ID 3)
2. **Use field modifiers.** `|endswith`, `|contains`, `|startswith`, `|re` (regex),
   `|all` (all values must match) are powerful.
3. **Test with `sigmac`.** Translate to your target SIEM (e.g., Splunk SPL) and validate
   the translated query against your log data.
4. **Include `fields` list.** Helps SOC analysts know which fields to look at when the
   rule fires.

### Sigma Templates — Common Detection Patterns

#### Persistence Detection

```yaml
title: New Persistence via Run Key
logsource:
    product: windows
    category: registry_set
detection:
    selection:
        TargetObject|contains:
            - '\CurrentVersion\Run'
            - '\CurrentVersion\RunOnce'
    filter_legitimate:
        Image|startswith:
            - 'C:\Windows\System32\'
            - 'C:\Program Files\'
            - 'C:\Program Files (x86)\'
    condition: selection and not filter_legitimate
level: medium
```

#### Suspicious Process Creation

```yaml
title: Suspicious PowerShell Encoded Command
logsource:
    product: windows
    category: process_creation
detection:
    selection:
        Image|endswith: '\powershell.exe'
        CommandLine|contains:
            - '-enc '
            - '-encodedcommand '
            - '-e '
            - 'IEX('
            - 'DownloadString'
            - 'Invoke-Expression'
    condition: selection
level: high
```

#### Network Connection to Suspicious Domain

```yaml
title: Outbound Connection to Suspicious Domain
logsource:
    product: windows
    category: network_connection
detection:
    selection:
        DestinationHostname|endswith:
            - '.example-actor.com'
            - '.malware-c2.net'
    condition: selection
level: critical
```

#### Suspicious Process Injection (Sysmon)

```yaml
title: Potential Process Injection via VirtualAllocEx
logsource:
    product: windows
    category: process_access
detection:
    selection:
        GrantedAccess:
            - '0x1028'      # VM_WRITE
            - '0x1010'      # VM_WRITE | VM_READ
            - '0x1f0fff'    # PROCESS_ALL_ACCESS
        CallTrace|contains:
            - 'VirtualAllocEx'
            - 'WriteProcessMemory'
            - 'CreateRemoteThread'
    filter_legitimate:
        SourceImage|startswith:
            - 'C:\Windows\System32\'
            - 'C:\Program Files\'
    condition: selection and not filter_legitimate
level: high
```

## Suricata / Snort Rules

Network detection rules. Suricata and Snort share most syntax.

### Suricata Rule Anatomy

```
alert http $HOME_NET any -> $EXTERNAL_NET any (
    msg: "C2 Beacon — RedLine Campaign 2024Q3";
    flow: established, to_server;
    content: "User-Agent|3a| Mozilla/5.0 (Windows NT 10.0; Win64) CustomUpdate/1.0";
    http_header;
    content: "/api/check";
    http_uri;
    depth: 9;
    reference: url, internal.example.com/campaigns/redline-2024-q3;
    classtype: trojan-activity;
    sid: 1000001;
    rev: 1;
    metadata: former_category CURRENT;
    tag: session, 600, 10;
)
```

### Suricata Anti-Patterns

1. **Matching on User-Agent only.** User-Agents are spoofable and reused. Combine with
   URL path or destination IP/domain.
2. **No flow: established.** Without this, the rule fires on half-open connections.
3. **No `depth`/`distance`/`within` constraints.** Without these, content matches can
   fire anywhere in the packet — leading to false positives.
4. **No `tag` for session capture.** When a rule fires, you want to capture the next
   N packets of the session for analyst review. Use `tag: session, 600, 10`.

### Suricata Best Practices

1. **Use `flow: established, to_server`** for client-to-server detections — this
   constrains to established connections in the request direction.
2. **Use `http_uri`, `http_header`, `http_client_body`, `http_method`** for HTTP rules —
   much more precise than matching on the raw TCP payload.
3. **Use `tls.sni` for TLS SNI matches.** SNI is in cleartext even with TLS, so it's
   detectable.
4. **Use `tls.cert_subject`, `tls.cert_issuer`** for TLS certificate fingerprinting.
5. **Use `dns.query` for DNS rules.**
6. **Add `metadata`** for SIEM enrichment: `former_category CURRENT`,
   `attack_target Client_Endpoint`, etc.

### Sample Suricata Rule — C2 Beacon

```
alert http $HOME_NET any -> $EXTERNAL_NET any (
    msg: "RedLine C2 Beacon — Known URI Path";
    flow: established, to_server;
    content: "/api/v1/check";
    http_uri;
    depth: 14;
    content: "POST";
    http_method;
    content: "User-Agent|3a| Mozilla/5.0 (Windows NT 10.0; Win64; x64) CustomUpdate/1.0";
    http_header;
    pcre: "/^Host: [a-z0-9]{4,8}\.example-actor\.com$/H";
    reference: url, internal.example.com/campaigns/redline-2024-q3;
    classtype: trojan-activity;
    sid: 1000002;
    rev: 1;
)
```

### Sample Suricata Rule — DNS Tunneling

```
alert dns $HOME_NET any -> any 53 (
    msg: "Possible DNS Tunneling — High Query Volume";
    dns.query;
    pcre: "/^[a-z0-9]{32,}\.(sub1|sub2)\.example-actor\.com$/";
    threshold: type both, track by_src, count 50, seconds 60;
    reference: url, internal.example.com/campaigns/redline-2024-q3;
    classtype: trojan-activity;
    sid: 1000003;
    rev: 1;
)
```

### Sample Suricata Rule — TLS Certificate Fingerprint

```
alert tls $HOME_NET any -> $EXTERNAL_NET 443 (
    msg: "RedLine C2 — TLS Certificate Fingerprint Match";
    flow: established;
    tls.cert_subject;
    content: "CN=*.example-actor.com";
    reference: url, internal.example.com/campaigns/redline-2024-q3;
    classtype: trojan-activity;
    sid: 1000004;
    rev: 1;
)
```

## Output Format

For each detection rule, produce:

1. **YARA rules** — saved to `yara_rules/<family>_<campaign>.yar`. Each rule includes the
   full `meta` block, 3–5 strings/bytes, and a specific condition.
2. **Sigma rules** — saved to `sigma_rules/<technique>_<campaign>.yml`. Each rule includes
   `logsource`, `detection`, `fields`, `falsepositives`, `level`, `tags`.
3. **Suricata/Snort rules** — saved to `suricata_rules/<family>_<campaign>.rules`. Each
   rule includes `msg`, `flow`, content with appropriate `http_*`/`tls_*`/`dns.*`
   modifiers, `reference`, `classtype`, `sid`/`rev`.
4. **README** — in each rules directory, explain what each rule detects, false-positive
   risk, and deployment notes (where to install, what to alert on).

## Deployment Notes

When handing off detection rules to a defender, include:

- **Where to install**: YARA → file servers, EDRs, mail gateways. Sigma → SIEM (Splunk,
  Elastic, etc.) via `sigmac` translation. Suricata → network sensors at perimeter + EDR
  agents where applicable.
- **Alert volume expectations**: high-volume rules may need to be tuned to the
  organization's environment.
- **Sensitivity**: a rule with `level: high` deserves a SOAR playbook; `level: low` may
  just be logged.
- **Test plan**: deploy in monitor-only mode for 1–2 weeks, check for false positives,
  promote to active alerting if clean.

# Campaign Mapping & Attribution

Goal: connect this sample to a larger picture — same actor, same toolkit, same delivery
vector, same infrastructure — and produce a threat intelligence output that other analysts
and platforms can consume.

Campaign mapping is where reverse engineering transitions from "understand this binary"
to "understand this threat." It requires looking at the sample in context with other
samples, other analysts' reports, and public threat intelligence.

## Strategy

The campaign mapping workflow has four stages:

1. **IOC Extraction** — pull every artifact from this sample that could be a tracking or
   matching signal.
2. **TTP Mapping** — translate the binary's behaviors into MITRE ATT&CK techniques.
3. **Cross-Sample Correlation** — find other samples that share IOCs / TTPs / build
   artifacts.
4. **Attribution** — assign confidence-scored attribution to an actor or campaign.

## Stage 1 — IOC Extraction

### What Counts as an IOC

An Indicator of Compromise is any artifact that:

1. Is stable across samples of the same campaign/family.
2. Can be detected on host, network, or in another sample.
3. Is sufficiently distinct to be useful (a single common byte sequence is not a useful IOC).

### IOC Categories

| Category | Examples | Detection surface |
|---|---|---|
| File hash | MD5, SHA1, SHA256, imphash, ssdeep, TLSH | Sample identification |
| Network | Domain, IP, URL, URI path, User-Agent, TLS cert fingerprint | Network detection |
| Host | Registry path, file path, mutex, service name, scheduled task name | Host detection |
| Email | Sender, subject, attachment name, attachment hash | Email gateway |
| Behavior | API call sequence, file system sequence, network beacon timing | EDR / sandbox |
| Build artifacts | PDB path, compile timestamp, compiler version, language metadata | Sample correlation |
| Code patterns | Specific decryption routines, custom crypto constants, string obfuscation | YARA detection |
| Infrastructure | C2 hosting provider, SSL certificate chain, AS number | Threat intel |

### Extraction Workflow

For each sample, produce a structured IOC list. Use `scripts/extract_iocs.py` (which wraps
common regexes) to extract most network/file/registry IOCs from a text/markdown analysis
file. Manually review the output — the script is fast but produces false positives.

Sample IOC extraction output:

```json
{
  "samples": [
    {
      "sha256": "abc123...",
      "imphash": "def456...",
      "filename": "invoice.exe",
      "first_seen": "2024-09-15T08:32:11Z",
      "iocs": {
        "network": [
          {"type": "domain", "value": "c2.example-actor.com", "context": "C2 server"},
          {"type": "ipv4", "value": "192.0.2.45", "context": "Stage 2 download"},
          {"type": "url", "value": "http://c2.example-actor.com/api/check", "context": "C2 beacon URL"},
          {"type": "user_agent", "value": "Mozilla/5.0 (Windows NT 10.0; Win64) CustomUpdate/1.0", "context": "C2 beacon"}
        ],
        "host": [
          {"type": "registry", "value": "HKCU\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run\\MicrosoftUpdate", "context": "Persistence"},
          {"type": "file", "value": "C:\\Users\\Public\\Documents\\msupdate.exe", "context": "Persistence binary"},
          {"type": "mutex", "value": "Global\\{A3F8AB2E-...-8B2E}", "context": "Single-instance lock"},
          {"type": "scheduled_task", "value": "\\Microsoft\\Windows\\Update\\UpdateTask", "context": "Persistence"}
        ],
        "build": [
          {"type": "pdb_path", "value": "C:\\Users\\evil\\source\\repos\\RedLine\\build\\Release\\RedLine.pdb", "context": "Build environment"},
          {"type": "compile_time", "value": "2024-09-15T08:32:11Z", "context": "Build timestamp"},
          {"type": "compiler", "value": "MSVC 19.39 (Visual Studio 2022)", "context": "Compiler"}
        ]
      }
    }
  ]
}
```

### STIX 2.1 Output

For ingestion into MISP, OpenCTI, or other threat intel platforms, convert to STIX 2.1.
The `scripts/extract_iocs.py` script does this; format:

```json
{
  "type": "bundle",
  "id": "bundle--<uuid>",
  "objects": [
    {
      "type": "indicator",
      "spec_version": "2.1",
      "id": "indicator--<uuid>",
      "name": "RedLine C2 Domain",
      "pattern": "[domain-name:value = 'c2.example-actor.com']",
      "pattern_type": "stix",
      "valid_from": "2024-09-15T08:32:11Z",
      "labels": ["malicious-activity", "c2"]
    }
  ]
}
```

## Stage 2 — TTP Mapping (MITRE ATT&CK)

For each observed behavior in static / dynamic analysis, identify the corresponding
ATT&CK technique.

### TTP Mapping Rules

1. **Be specific.** Use the sub-technique when available. "T1059 — Command and Scripting
   Interpreter" is too vague; "T1059.001 — PowerShell" is the right level.
2. **Cite the evidence.** For each TTP, name the observation. "T1059.001 — PowerShell,
   observed: sample invokes `powershell.exe -exec bypass -c IEX(...)` via `CreateProcessW`".
3. **Score confidence.** High (directly observed in dynamic analysis), Medium (inferred
   from static analysis), Low (inferred from sample structure but not directly observed).
4. **Don't double-count.** If `T1053.005 — Scheduled Task` is the persistence method, it's
   the persistence technique; don't also list it under Execution.
5. **Map all tactics.** Walk through the ATT&CK tactics in order: Initial Access →
   Execution → Persistence → Privilege Escalation → Defense Evasion → Credential Access
   → Discovery → Lateral Movement → Collection → Command and Control → Exfiltration →
   Impact.

### ATT&CK Mapping Template

| Tactic | Technique ID | Technique Name | Sub-technique | Observation | Confidence |
|---|---|---|---|---|---|
| Initial Access | T1566 | Phishing | T1566.001 Spearphishing Attachment | Sample delivered as `.zip` containing `.exe` renamed as `invoice.pdf.exe` | High (delivery context) |
| Execution | T1059 | Command and Scripting Interpreter | T1059.001 PowerShell | Sample invokes `powershell.exe -exec bypass -c IEX(...)` | High (dynamic) |
| Persistence | T1053 | Scheduled Task/Job | T1053.005 Scheduled Task | Creates `schtasks /create /tn \Microsoft\Windows\Update\UpdateTask ...` | High (dynamic) |
| Persistence | T1547 | Boot or Logon Autostart Execution | T1547.001 Registry Run Keys / Startup Folder | Writes `HKCU\...\Run\MicrosoftUpdate = C:\path\to\malware.exe` | High (dynamic) |
| Privilege Escalation | T1548 | Abuse Elevation Control Mechanism | T1548.002 Bypass UAC | Uses `ICMLuaUtil` COM interface (auto-elevates) | Medium (static inference) |
| Defense Evasion | T1027 | Obfuscated Files or Information | T1027.002 Software Packing | Sample is UPX-packed | High (static) |
| Defense Evasion | T1140 | Deobfuscate/Decode Files or Information | — | Sample unpacks itself at runtime to RWX memory | High (dynamic) |
| Credential Access | T1003 | OS Credential Dumping | T1003.001 LSASS Memory | Sample calls `OpenProcess(lsass.exe)` + `MiniDumpWriteDump` | High (static) |
| Credential Access | T1555 | Credentials from Password Stores | T1555.003 Credentials from Web Browsers | Sample reads Chrome `Login Data` + DPAPI-decrypts master key | High (dynamic) |
| Discovery | T1087 | Account Discovery | T1087.002 Domain Account | Sample runs `nltest /domain_trusts` via `CreateProcessW` | High (dynamic) |
| Lateral Movement | T1021 | Remote Services | T1021.002 SMB/Admin Shares | Sample attempts to spread via SMB to enumerated hosts | Low (inferred from capability) |
| Collection | T1005 | Data from Local System | — | Sample reads browser cookies, credentials, files in user profile | High (dynamic) |
| Command and Control | T1071 | Application Layer Protocol | T1071.001 Web Protocols | Sample uses HTTPS on port 443 to `c2.example-actor.com` | High (dynamic) |
| Exfiltration | T1041 | Exfiltration Over C2 Channel | — | Sample POSTs collected data to C2 over HTTPS | High (dynamic) |
| Impact | — | — | — | Sample does not directly impact the host (data theft only) | — |

### ATT&CK Navigator Layer

For visualization, produce an ATT&CK Navigator layer JSON:

```json
{
  "name": "RedLine Campaign — Sept 2024",
  "versions": { "attack": "14", "navigator": "4.8.0", "layer": "4.5" },
  "domain": "enterprise-attack",
  "description": "TTPs observed in RedLine campaign, September 2024 samples",
  "techniques": [
    {
      "techniqueID": "T1566.001",
      "confidence": "100",
      "comment": "Delivered as spearphishing attachment"
    },
    {
      "techniqueID": "T1059.001",
      "confidence": "100",
      "comment": "PowerShell download cradle"
    }
    // ... more techniques
  ]
}
```

Upload to https://mitre-attack.github.io/attack-navigator/ for visualization.

## Stage 3 — Cross-Sample Correlation

### Correlation Signals

Group samples into clusters based on shared:

1. **Static hash correlations** — imphash match, ssdeep similarity ≥70%, TLSH distance ≤30.
2. **Build artifacts** — same PDB path user, same compile timestamp cluster (samples
   compiled within minutes/hours).
3. **Code patterns** — same decryption routine, same custom crypto constants, same
   string obfuscation algorithm.
4. **Network IOCs** — same C2 domain (subdomain variance), same IP, same SSL cert
   fingerprint, same AS.
5. **Behavioral signatures** — same TTP profile (same persistence + same C2 + same
   delivery method).
6. **YARA hits** — when a YARA rule that targets this campaign matches another sample.

### Clustering Process

For a batch of N samples:

1. Compute all pairwise ssdeep similarities and TLSH distances.
2. Build a graph where samples are nodes, edges weighted by similarity.
3. Use a threshold (ssdeep ≥70% OR TLSH ≤30) to keep edges.
4. Find connected components — each is a sample cluster.
5. For each cluster, find the "highest-confidence" sample (most-documented) and use it as
   the cluster's representative.

For larger batches (1000+ samples), use MISP's built-in correlation engine or
MalwareBazaar's clustering API.

### Campaign Identification

A "campaign" is a cluster + delivery + timing:

- **Cluster**: the set of related samples
- **Delivery**: the initial access method (phishing, drive-by, supply chain, etc.)
- **Timing**: the period during which the campaign was active
- **Targets**: the organizations/sectors targeted (if known)

### Naming Campaigns

If the campaign doesn't have a public name (often the case for new campaigns), the analyst
may assign one. Conventions:

- **Threat actor name pattern**: "<Adjective> <Animal>" (Cozy Bear, Fancy Bear) — APT
  convention
- **Tool name**: named after the malware family (RedLine Campaign, LockBit 3.0)
- **Operation name**: "Operation <Word>" (Operation Aurora, Operation Cobalt) — research
  convention
- **Sector + year**: "Finance Sector Campaign 2024-Q3"

Avoid reusing existing public names; check MITRE ATT&CK Groups list, CISA advisories, and
the Mallory Knowledge Base before naming.

## Stage 4 — Attribution

### Confidence Ladder

| Confidence level | Standard |
|---|---|
| **Low** | Single data source (e.g., only TTP overlap) |
| **Medium** | Two independent data sources corroborate (e.g., TTP + infrastructure) |
| **High** | Three+ independent data sources corroborate, OR a unique identifier (specific builder leak, specific developer username) |
| **Very High** | Authoritative public attribution (government advisory, vendor report with high confidence) |

### Independent Data Sources

For attribution to be reliable, the corroborating signals should be independent. Don't
list "TTP match" twice if both come from the same YARA rule.

Truly independent sources:

1. **Code overlap** — same developer-specific patterns (variable naming, string
   obfuscation algorithm, crypto key reuse)
2. **Infrastructure overlap** — same hosting provider + same registration pattern + same
   SSL cert chain
3. **Targeting overlap** — same victimology (same sector, same region, same
   organization types)
4. **Language / timezone clues** — build timestamps consistent with a specific timezone
   ("office hours" pattern), language strings in the binary (Cyrillic, Chinese, Korean,
   etc.)
5. **Operational patterns** — same delivery vector, same decoy document themes, same
   campaign timing
6. **Historical continuity** — samples evolve from previously attributed samples (same
   cluster, different versions)

### Attribution Output Format

For each attribution statement:

```
Attribution: Consistent with APT29 (medium confidence)

Evidence:
- TTP overlap (12 of 15 techniques in this sample's ATT&CK profile match APT29's known
  TTPs per MITRE ATT&CK Group G0016):
  - T1566.001 (Spearphishing Attachment) — APT29 known user
  - T1059.001 (PowerShell) — APT29 known user
  - T1547.001 (Registry Run Key) — APT29 known user
  - ... (9 more)
- Infrastructure overlap: C2 domain `c2.example-actor.com` was registered by the same
  registrar as previously attributed APT29 domains (Namecheap, registered within 24h of
  known APT29 campaigns, same WHOIS anonymization service).
- Build artifact: PDB path `D:\work\adversary\loader_v3\Release\loader.pdb` matches pattern
  of previous APT29 samples (drive letter D:, path structure).
- Language clue: error message in Russian ("Ошибка обновления") in fallback path.

Counter-evidence / Caveats:
- TTP overlap is high but uses common techniques; many actors use similar TTPs.
- Domain registration is not unique; could be coincidental.
- PDB path could be spoofed.
- Russian error message could be a false flag.

Confidence: Medium (single strong source for TTPs + multiple weaker sources, but no
unique identifier)
```

### Avoiding the False-Flag Trap

Sophisticated actors plant false flags:

- Russian actors using Chinese strings
- Chinese actors using Russian error messages
- North Korean actors using English/Persian strings to mimic Iranian
- Western actors using Russian tooling

To avoid being fooled:

- Don't rely on a single signal. Triangulate.
- Treat language strings as a weak signal (one bit of info).
- Treat TTP overlap as medium-confidence (most APTs have overlapping TTPs).
- Treat unique code patterns (specific crypto, specific builder leaks) as
  high-confidence.
- Watch for inconsistency: if the TTPs say APT29 but the language says "Farsi" and the
  timezone says "Asia/Tehran", either the actor is multi-lingual or there's a false flag.

## Output Format

For each campaign mapping task, produce:

1. **IOC list** — CSV + STIX 2.1 bundle, saved to `iocs/`.
2. **TTP mapping table** — Markdown table with confidence levels.
3. **ATT&CK Navigator layer** — JSON for visualization, saved to `attack_layers/`.
4. **Sample correlation summary** — what other samples are in this cluster, how they
   were identified.
5. **Attribution statement** — confidence-scored, with explicit counter-evidence.
6. **Kill chain diagram** — Mermaid source, see `scripts/attack_flow.py`.

This becomes the "Campaign Mapping" section of the report.

## External Resources for Correlation

- **VirusTotal** — sample lookups, relation graph (premium), WHOIS for domains
- **MalwareBazaar** — sample database with tags
- **ANY.RUN** — public sandbox submissions with TTP tags
- **MISP Galaxy** — threat actor and campaign taxonomies
- **MITRE ATT&CK Groups list** — known actors with TTP profiles
- **CISA Cyber Advisories** — US government advisories with attribution
- **Mandiant / CrowdStrike / ESET public reports** — vendor reports with attribution
- **Bellingcat / Krebs on Security / Threatpost** — open-source investigations
- **URLhaus / AbuseIPDB** — malicious URL/IP databases for IOC enrichment
- **Shodan / Censys** — infrastructure search for C2 server fingerprinting
- **crt.sh / CertSh** — certificate transparency for SSL cert pivoting

When looking up IOCs in these sources, note both positive hits (confirmed malicious) and
negative (not in database). Negative results are also informative — a brand-new domain
with no VirusTotal history is suspicious.

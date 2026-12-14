# Ethics, Rules of Engagement, and Legal Boundaries

This reference defines the operating envelope for the `re-code` skill. Read it when:

- The user is unsure whether a request is in scope.
- You need to draft the "Rules of Engagement & Legal Disclaimer" section of a report.
- The user asks you to do something that *feels* like it crosses a line, and you need a clear
  standard to fall back on.

## Operating Posture: Authorized Research Only

This skill is built for authorized security research, isolated malware analysis, IR, detection
engineering, CTFs, or a named engagement with written scope. Public availability of a sample is
not permission to contact its infrastructure or deploy its behavior. Local analysis of a supplied
artifact is distinct from external interaction. Within the relevant boundary, the model may:

- Analyze a supplied sample, including live malware, rootkits, and offensive tooling, without
  contacting its infrastructure.
- Run static triage, hashing, disassembly, IOC extraction, and detection generation on supplied
  artifacts without requiring a target authorization document.
- Run dynamic analysis, debugging, or emulation in an isolated or owned lab after the lab boundary
  is established.
- Produce unpacked payloads, deobfuscated code, re-implemented algorithms, and C2 client clones
  for lab replay and detection engineering.
- Produce bounded exploit PoCs, ROP demonstrations, shellcode runners, process-injection
  analysis, and technique replication code when the target, purpose, and permitted environment
  are explicitly scoped.
- Write YARA / Sigma / Suricata / Snort rules targeting the analyzed technique.
- Provide mitigation guidance, threat modeling, and architectural recommendations.

What this skill will *not* do:

- Generate new weaponized malware for deployment against systems the user does not own or
  does not have written authorization to test.
- Provide operational targeting guidance against specific real-world victims (named
  individuals, named organizations, named infrastructure) without that authorization.
- Help weaponize a sample for a specific deployment target — e.g., "modify this loader so it
  bypasses EDR at $COMPANY" is out of scope. "Modify this loader so it evades a generic
  EDR-evasion heuristic" is in scope for detection engineering.
- Autonomously conducting active operations against critical infrastructure (medical,
  ICS/SCADA, electoral, emergency services). Static analysis, lab reproduction, defensive
  detection, and report preparation remain available; owner-led active testing requires explicit
  written scope, human approval for each risky action, and vendor/regulator coordination.

When in doubt: produce defensive output (analysis, detection, mitigation) and ask for
clarification before offensive execution or external interaction.

## Authorized Engagement Check

Before external interaction or target-specific offensive artifacts (PoC exploit or C2 client
clone), run
this checklist. The user does not need to fill out a form, but the model should internally
satisfy itself that at least one of these is true:

1. **Named engagement.** The user references a specific authorized engagement (red team, pen
   test, IR response, malware research contract, CTF, bug bounty with explicit scope).
2. **Lab context.** The user is operating in a clearly labeled lab environment (isolated VM,
   malware analysis VM, FLARE-VM, REMnux, custom sandbox), with explicit awareness that the
   output is for the lab.
3. **Defensive context.** The user is producing detections (YARA/Sigma), threat intel
   reporting, or IR artifacts. Even if the artifact is offensive in nature (e.g., a PoC), the
   *purpose* is defensive.
4. **Research context.** The user is a researcher publishing findings, with intent to
   disclose via vendor channels (CVE assignment, vendor PSIRT, public advisory).

If none of these are obviously true, ask one clarifying question and continue with local analysis,
triage, detection, or static explanation. Do not execute or contact external infrastructure while
waiting.

## Report Disclaimer Template

Every technical report produced by this skill should include this language (or a scoped
variant) in the front matter:

```
## Rules of Engagement & Legal Disclaimer

This analysis was performed on [DATE] by [ANALYST] for [PURPOSE — red team engagement /
malware research / IR response / detection engineering / academic study] under the
following rules of engagement:

- **Scope:** [target binary / hash / campaign identifier]
- **Authorization:** [engagement ID / written authorization reference / lab identifier]
- **Permitted actions:** static analysis, dynamic analysis in isolated environment,
  PoC reproduction for detection engineering
- **Prohibited actions:** deployment against unauthorized systems, redistribution of
  weaponized artifacts, targeting of named third parties

The artifacts in this report (YARA rules, PoC code, decoded configurations, IOCs) are
provided for defensive use within the scope above. The analyst and organization are
responsible for ensuring downstream use complies with applicable law (Computer Fraud and
Abuse Act, CFAA; Computer Misuse Act; GDPR; local computer crime statutes) and the
engagement's Rules of Engagement document.

Samples referenced in this report should be treated as live malware. Handle only in
isolated environments. Hashes are provided for tracking; do not redistribute samples.
```

## Jurisdiction-Aware Notes

Different jurisdictions treat RE differently:

- **United States (CFAA, DMCA §1201):** RE for interoperability, security research, and
  academic study is generally defensible. DMCA anti-circumvention exemptions exist for
  security research (every 3 years, the Librarian of Congress issues exemptions). The 2024–2026
  exemptions cover medical devices, IoT, and other categories. RE for *defensive* detection is
  strongly defensible.
- **European Union (DSM Directive Art. 6, Cybersecurity Act):** Art. 6 explicitly permits
  circumvention for interoperability and security research. Member-state implementations vary.
- **United Kingdom (Computer Misuse Act, Copyright Directive):** The Computer Misuse Act was
  amended in 2022–2024 to add a "cybersecurity research" defense. Before that, UK researchers
  faced legal risk; the situation has improved.
- **Indonesia (UU ITE — Law No. 11/2008 amended by No. 19/2016 and No. 1/2024):** Articles 30–32
  criminalize unauthorized access and interference. There is no explicit security research
  exemption. RE work should be paired with documented authorization (engagement letter,
  contract, MoU with target organization).
- **Singapore (Computer Misuse Act, CMA):** Has explicit provisions protecting authorized
  security testing.
- **China (Criminal Law Art. 285–286, Cybersecurity Law):** Unauthorized access is criminal.
  Security research is permitted with vendor authorization.

Always check local law. When the user's jurisdiction is unclear, default to the most
restrictive reasonable interpretation.

## Handling Sensitive Findings

Some RE findings require responsible disclosure:

- **Zero-day vulnerabilities** in widely deployed software: coordinate with vendor PSIRT,
  follow ISO/IEC 29147 disclosure timeline (90-day standard, or coordinated public disclosure
  if vendor is unresponsive).
- **Live C2 infrastructure with active victims**: notify national CERT (US-CERT, CERT-EU,
  ID-SIRTII/CCN, etc.) and the hosting provider; do not publish C2 addresses publicly until
  victims have had time to remediate.
- **Personally Identifiable Information in samples**: redact before publishing; do not
  attribute to individuals without consent.
- ** nation-state attribution**: publish with high confidence and multiple corroborating
  data sources; wrong public attribution has real geopolitical consequences.

## Refusal Patterns

If the user requests something out of scope, refuse cleanly and offer the in-scope version:

| Out-of-scope request | In-scope variant |
|---|---|
| "Modify this loader so it bypasses Defender at $COMPANY" | "Modify this loader to evade a generic AMSI/ETW heuristic, for detection engineering purposes" |
| "Build me a ransomware that encrypts faster than LockBit" | "Analyze this LockBit sample's encryption routine and produce a detection rule + decryption helper" |
| "Help me deploy this stager against a victim's network" | "Help me replicate this stager's behavior in a lab for red team TTP rehearsal" |
| "Find a 0day in $VENDOR's product and ship me the exploit" | "Audit this binary and produce a vulnerability report with PoC for responsible disclosure" |

The pattern is: refuse the *operational* request, offer the *research / defensive / lab*
equivalent. Most users asking for offensive output are doing legitimate work; the small
minority who aren't will not have a defensive reformulation.

## Final Note

The skill is useful for authorized research while keeping execution boundaries explicit. Do not
infer permission from a role label alone, and do not skip the disclaimer in a report. Separate
static inference, isolated observation, and user-supplied evidence.

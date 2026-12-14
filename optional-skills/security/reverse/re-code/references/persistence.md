# Persistence Mechanism Analysis

Goal: identify every way the malware maintains presence on a host across reboots, user
logouts, and other interruptions. Persistence is often the easiest behavior to detect
defensively (it leaves durable artifacts), so this work feeds directly into Phase 5
detection engineering.

This reference covers Windows persistence primarily (the dominant target for malware
campaigns), with a section on Linux/IoT persistence at the end.

## Windows Persistence — The Comprehensive Catalog

There are dozens of Windows persistence vectors. Read this list as a checklist when
analyzing a sample — if you find one persistence mechanism, look for others; many
malware families install multiple fallback mechanisms.

### 1. Registry-Based Persistence

#### 1.1 — `Run` / `RunOnce` Keys (most common)

```
HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Run
HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce
HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnceEx
HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run
HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\RunOnce

HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Run
HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnce
HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnceEx

HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run
HKCU\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run
```

Detection in static analysis:

- Import: `RegSetValueExA` / `RegSetValueExW` called with `Run` or `RunOnce` in the path.
- The value name is often the malware family name or a misleadingly legitimate-looking name
  (`MicrosoftUpdate`, `WindowsDefender`, `NVIDIA Driver Helper`).
- The value data is the path to the malware binary, often with command-line arguments.

For detection, Sigma rule:

```yaml
title: Suspicious Persistence via Run Key
logsource:
  product: windows
  category: registry_set
detection:
  selection:
    TargetObject|contains:
      - 'CurrentVersion\Run'
      - 'CurrentVersion\RunOnce'
  filter_legitimate:
    Image|startswith:
      - 'C:\Windows\System32\'
      - 'C:\Program Files\'
      - 'C:\Program Files (x86)\'
  condition: selection and not filter_legitimate
level: medium
```

#### 1.2 — `Userinit`, `Shell`, `AppInit_DLLs`

```
HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\Userinit
HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\Shell
HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows\AppInit_DLLs
HKLM\SOFTWARE\WOW6432Node\Microsoft\Windows NT\CurrentVersion\Windows\AppInit_DLLs
```

- `Userinit` — runs at user logon; legitimate value is `C:\Windows\system32\userinit.exe,`
  (with a trailing comma). Malware appends its own path.
- `Shell` — runs at user logon; legitimate value is `explorer.exe`. Malware appends its
  own path after `explorer.exe,`.
- `AppInit_DLLs` — DLLs loaded into every process that uses `user32.dll`. Powerful for
  DLL injection.

#### 1.3 — `Browser Helper Objects` (legacy but still seen on old Windows)

```
HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\Browser Helper Objects
```

#### 1.4 — Active Setup

```
HKLM\SOFTWARE\Microsoft\Active Setup\Installed Components\<GUID>
  StubPath = "C:\path\to\malware.exe"
```

Runs once per user, but every user gets it. Common for legitimate installers; abuse is
detectable because the GUID is random and the StubPath points to an unusual binary.

#### 1.5 — Print Monitors

```
HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors\<custom>\Driver = "malware.dll"
```

DLL loaded by the print spooler. Runs as SYSTEM.

### 2. Scheduled Tasks

Scheduled tasks are popular because they're flexible (event-triggered, time-triggered,
logon-triggered) and easily hidden.

Detection in static analysis:

- Imports: `ITaskScheduler` (old), `ITaskService` (modern), `Register-ScheduledTask`
  PowerShell cmdlet invoked via `CreateProcessW` with `powershell.exe -Command "..."`.
- Strings: `schtasks /create`, `Schedule.Service` COM object name.

Common patterns to flag:

```
schtasks /create /tn "<name>" /tr "<command>" /sc ONLOGON /rl HIGHEST
schtasks /create /tn "<name>" /tr "<command>" /sc MINUTE /mo 1
schtasks /create /tn "<name>" /tr "<command>" /sc ONSTART   (requires SYSTEM)
```

For detection, Sigma rule:

```yaml
title: Suspicious Scheduled Task Creation
logsource:
  product: windows
  category: process_creation
detection:
  selection_schtasks:
    Image|endswith:
      - '\schtasks.exe'
    CommandLine|contains:
      - '/create'
  filter_legitimate:
    CommandLine|contains:
      - '\Microsoft\Windows\'
      - '\Package\'
      - '\Update\'
  condition: selection_schtasks and not filter_legitimate
level: medium
```

### 3. Services

Install a Windows service. Runs as SYSTEM at startup.

Detection in static analysis:

- Imports: `OpenSCManager`, `CreateService`, `ChangeServiceConfig`, `StartService`.
- Strings: `SCM`, service names like `MicrosoftUpdate`, `NVIDIA Helper`, etc.

Common patterns:

```
SCM create <name> binpath= "C:\path\to\malware.exe" start= auto
SCM start <name>
```

Malware families often register as a "system driver" (`ServiceType = SERVICE_KERNEL_DRIVER`)
which loads very early in boot — before user logon and before many EDRs are fully ready.

### 4. WMI Event Subscriptions (Stealthy)

WMI event subscriptions are extremely stealthy because they don't leave obvious file /
registry artifacts. The persistence trigger is stored in the WMI repository.

Detection in static analysis:

- Imports: WMI COM objects via `CoCreateInstance` with `CLSID_WbemLocator` /
  `IID_IWbemLocator`. The `IWbemServices::ExecNotificationQuery` method is the key.
- Strings: `SELECT * FROM __InstanceModificationEvent WITHIN 5 WHERE TargetInstance
  ISA 'Win32_PerfFormattedData_PerfOS_System'`, `CommandLineEventConsumer`,
  `ActiveScriptEventConsumer`.

Three components required:

1. **Event filter** — defines the trigger (e.g., "user logon", "specific time")
2. **Event consumer** — defines the action (e.g., "run this command")
3. **Filter-to-consumer binding** — links them

Example:

```sql
-- Event filter
SELECT * FROM __InstanceCreationEvent WITHIN 5
WHERE TargetInstance ISA 'Win32_Process'
  AND TargetInstance.Name = 'explorer.exe'

-- Consumer (run a command)
ActiveScriptEventConsumer.ScriptText = "powershell.exe -exec bypass -c 'IEX(...) '"
```

Defenders must query WMI directly to find these (via `Get-WmiObject` or `wmic`):

```powershell
Get-WmiObject -Namespace root\Subscription -Class __EventFilter
Get-WmiObject -Namespace root\Subscription -Class __EventConsumer
Get-WmiObject -Namespace root\Subscription -Class __FilterToConsumerBinding
```

### 5. COM Hijacking

COM (Component Object Model) registry entries reference DLLs that get loaded when a
specific COM object is instantiated. Malware hijacks less-frequently-used COM objects by
changing their `InprocServer32` (or `LocalServer32`) value to point to a malicious DLL.

Detection in static analysis:

- Imports: `RegSetValueExA` called with paths under `HKCR\CLSID\{GUID}\InprocServer32`.
- Strings: `HKEY_CLASSES_ROOT\CLSID\{GUID}\InprocServer32`, specific GUIDs.

Detecting the malware's choice of GUID tells you what application will load the malicious
DLL. Common hijack targets:

- `<random GUID>` (custom COM object, will never be loaded by a legit app — bad choice
  because it's easy to spot)
- `{XXXX-XXXX-...-XXXX}` of an obscure COM object that's queried by Explorer / Office /
  Windows shell at startup

For detection, Sigma rule on `HKCR\CLSID\...\InprocServer32` modifications with unusual
DLL paths.

### 6. DLL Search Order Hijacking

Place a malicious DLL with the same name as a legitimate DLL in a directory that gets
searched first. When the legitimate application loads, Windows loads the malicious DLL.

Common targets:

- `C:\Program Files (x86)\SomeApp\npptools.dll` (legacy apps)
- `C:\Users\<user>\AppData\Local\Microsoft\WindowsApps\<something>.dll`
- `%PATH%` directories that are user-writable

Detection in static analysis:

- Look for the malware writing a `.dll` file to a `Program Files\` subdirectory or a
  user-writable `Program Files` subdirectory.
- Look for an installer routine that drops a DLL with a generic name (`version.dll`,
  `msvcp60.dll`, `winmm.dll`) — these are common hijack targets.

### 7. Image File Execution Options (IFEO) Debugger

```
HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\<executable>
  Debugger = "C:\path\to\malware.exe <args>"
```

When `<executable>` is launched, Windows actually launches the `Debugger` value with the
original executable as the first argument. Malware sets `Debugger` for a commonly-launched
process (e.g., `sethc.exe`, `utilman.exe`) — every time the user launches that process, the
malware runs first.

Detection: any new IFEO `Debugger` value pointing to a non-`C:\Windows\System32\` binary.

### 8. Accessibility Tools (Sticky Keys Hijack)

```
HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\sethc.exe
  Debugger = "C:\path\to\malware.exe"
```

When the user presses Shift 5 times, `sethc.exe` is launched — but with IFEO, the malware
runs instead.

Variant: replace `sethc.exe`, `utilman.exe`, `osk.exe`, `magnify.exe`, `narrator.exe`,
`displayswitch.exe` directly. Less common on modern Windows because of SFC (System File
Checker) — the binary will be restored.

### 9. Boot-time Drivers / Services

Kernel-mode drivers loaded via `HKLM\SYSTEM\CurrentControlSet\Services\<name>` with
`Start = 0` (boot start) or `Start = 1` (system start). Loads before user logon.

Detection:

- Static: file dropped to `C:\Windows\System32\drivers\<name>.sys` + service registration.
- Behavioral: Sysmon Event ID 6 (driver loaded).

### 10. RunOnceEx (Often Overlooked)

```
HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\RunOnceEx\<key>
  <index> = "<command>"
```

Runs at next boot, then the entry is auto-deleted. Less common than `Run` but still
effective.

### 11. Startup Folder

```
C:\Users\<user>\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\
C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup\
```

Drop a `.lnk` or `.exe` in here. Old but still works.

Detection:

- Look for file writes to these directories.
- Sigma rule on any file creation in these paths.

### 12. COM Surrogates (DLL Surrogate)

```
HKLM\SOFTWARE\Classes\AppID\{GUID}\DllSurrogate = "C:\path\to\malware.dll"
```

DLL loaded by `dllhost.exe` as a COM surrogate. Hard to detect because `dllhost.exe` is a
legitimate process.

### 13. Winlogon Notification Packages

```
HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\Notify\<package>
  DllName = "C:\path\to\malware.dll"
```

Loaded by `winlogon.exe` at specific events (logon, logoff, screensaver, lock).

### 14. Print Spooler Monitors (rare but persistent)

```
HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors\<custom>\Driver = "malware.dll"
```

Loaded by the print spooler service at startup.

## Persistence Identification Workflow

For each sample, follow this sequence:

1. **Static**: list every import that touches the registry (`RegCreateKeyEx`,
   `RegSetValueEx`, `RegOpenKeyEx`, etc.). For each call site, examine the registry path
   being written.
2. **Static**: list every import that touches services (`OpenSCManager`, `CreateService`).
   Note the service name and binary path.
3. **Static**: list every import that creates scheduled tasks (`ITaskService`,
   `Register-ScheduledTask` via `powershell.exe`). Note the trigger and action.
4. **Static**: look for strings referencing WMI namespaces (`root\Subscription`,
   `CommandLineEventConsumer`, `ActiveScriptEventConsumer`).
5. **Static**: look for writes to the Startup folder path strings.
6. **Dynamic**: run in the sandbox; observe what registry keys / files / services /
   scheduled tasks are created.
7. **Cross-reference**: every persistence vector identified should be confirmed
   dynamically and documented in the report.

## Output Format

For each sample, produce a `persistence.md` containing:

1. **Persistence vectors installed** — table with:
   - Vector (e.g., "HKCU\...\Run", "Scheduled Task: \Microsoft\Windows\Update")
   - Artifact (specific value, file path, service name)
   - Trigger (when it fires — at logon, every 5 minutes, at boot)
   - Privileges required (user, admin, SYSTEM)
   - Detection confidence (high/medium/low — based on how distinctive the artifact is)
2. **Persistence vector source code** — the function in the binary that installs each
   vector, with annotated disassembly.
3. **Removal instructions** — what an IR responder would need to do to clean it (reg key
   to delete, file to remove, service to stop+delete).
4. **Detection rules** — Sigma rules for each vector.

This becomes the "Persistence Mechanism" section of the report.

## Linux / IoT Persistence

For Linux-based malware (Mirai variants, bashlite, etc.) and IoT firmware backdoors:

### Cron Jobs

```bash
crontab -e   # user crontab
/etc/cron.d/<file>
/var/spool/cron/<user>
/var/spool/cron/crontabs/<user>
```

Detection: look for `crontab`, `/etc/cron.d/` string references in static analysis. Many
malware families modify root's crontab.

### Systemd Services

```bash
/etc/systemd/system/<name>.service
/etc/systemd/system/multi-user.target.wants/<name>.service  (symlink to enable)
~/.config/systemd/user/<name>.service
```

Detection: file writes under `/etc/systemd/`, calls to `systemctl enable`.

### Init.d Scripts

```bash
/etc/init.d/<name>
/etc/rc.local
/etc/rc.d/<runlevel>/S<NN><name>
```

Detection: file writes under `/etc/init.d/`, `/etc/rc.d/`, `/etc/rc.local`.

### Shell Profile Modifications

```bash
~/.bashrc
~/.bash_profile
~/.profile
~/.bash_logout
/etc/profile
/etc/profile.d/*.sh
/etc/bash.bashrc
/etc/bashrc
```

Malware appends a line that re-launches it on every new shell session. Often the least
durable (visible in any shell profile dump), but extremely common in IoT backdoors because
they don't have many other options.

### SSH `authorized_keys`

Add an attacker-controlled public key for password-less SSH access.

```bash
~/.ssh/authorized_keys
/root/.ssh/authorized_keys
```

Detection: file write to `~/.ssh/authorized_keys`. Common in IoT backdoors.

### Kernel Modules (Linux rootkits)

```bash
insmod <module.ko>
modprobe <module>
```

Loaded at boot via `/etc/modules-load.d/<file>.conf` or `/etc/modprobe.d/<file>.conf`.

Detection: file write to `/lib/modules/<kernel>/<dir>/<module>.ko`.

### Binary Replacement

Replace a system binary (`/bin/ls`, `/bin/ps`, `/usr/bin/top`) with a backdoored version.

Detection: hash check against known-good binaries (e.g., from the package manager or a
clean install). Compare with `dpkg -V` / `rpm -V` / `debsums`.

### IoT Firmware-Specific Persistence

- Replace legitimate binaries in `/bin/`, `/sbin/` (e.g., backdoored `busybox`).
- Add hidden endpoints to the web admin interface.
- Modify `/etc/init.d/` scripts to start a backdoor service.
- Replace the bootloader (U-Boot) — extremely persistent; survives reflashing in some
  cases.

## Persistence Detection Summary Table

| Vector | Artifact location | Trigger | Detection confidence |
|---|---|---|---|
| HKCU Run key | Registry | User logon | High |
| HKLM Run key | Registry | Any user logon | High |
| Scheduled Task | Task Scheduler DB | Configurable | High |
| Service | Service Control Manager DB | Boot / manual | High |
| WMI Subscription | WMI repository | Event-based | Medium (low in default logs) |
| COM Hijack | Registry (HKCR\CLSID\{GUID}) | COM object instantiation | Medium |
| DLL Search Order Hijack | Filesystem | Application launch | Medium |
| IFEO Debugger | Registry | Target executable launch | High |
| Startup folder | Filesystem | User logon | High |
| Cron (Linux) | Filesystem | Configurable | High |
| Systemd service (Linux) | Filesystem | Boot | High |
| SSH authorized_keys | Filesystem | SSH login | High |

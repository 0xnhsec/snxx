# Mobile Reverse Engineering (Android + iOS)

Goal: reverse engineer Android APKs and iOS IPAs — runtime instrumentation, SSL pinning bypass, root/jailbreak detection bypass, encryption key extraction, and OWASP MASTG-aligned mobile app pentesting.

**Authorized testing only.** See `references/ethics-roe.md` for the full ROE.

## Four-Phase Workflow

### Phase 1 — Reconnaissance

**Android:**
- Acquire APK (Google Play / APKMirror / adb pull)
- Manifest analysis: permissions, exported components, Intent Filters, backup flag
- androguard: `androguard analyze APK` → components/permissions/signature
- APKLeaks: hardcoded API key / token / secret scan
- Packer detection: is it packed (360 / Tencent / Bangcle / ijiami)

**iOS:**
- Acquire IPA (App Store / ipatool / Apple Configurator)
- Decrypt App Store binary: frida-ios-dump / Clutch
- Info.plist analysis: ATS config, URL Scheme, Queries Schemes
- class-dump: export ObjC class structure
- Hardening detection: is it using Swift/ObjC obfuscation

### Phase 2 — Static Analysis

**Cross-platform:**
- JADX-GUI: APK → Java source (Android)
- Ghidra / Hopper: .so / Mach-O decompilation
- radare2 / Cutter: CLI quick recon

**Android-specific:**
- `apktool d app.apk` → smali code + resources
- dex2jar: DEX → JAR → JD-GUI
- smali/baksmali: Dalvik bytecode modification

**iOS-specific:**
- class-dump: export ObjC headers
- Swift symbol recovery: `swift-demangle`
- dsymutil: debug symbol extraction
- `otool -L`: dynamic library dependencies
- jtool2: Mach-O analysis

### Phase 3 — Dynamic Analysis (Frida + Objection)

**Frida — universal dynamic instrumentation:**
- `frida-ps -U`: list device processes
- `frida-trace -U -i "open*" com.app`: trace function calls
- Custom hook scripts: modify arguments/return values, call private methods

**Objection — Frida enhancement layer (no scripting required):**
- `objection -g "com.app" explore`
- `android root disable` / `ios jailbreak disable`
- `android sslpinning disable` / `ios sslpinning disable`
- `android keystore list` / `ios keychain dump`
- `env` / `ls` / `sqlite connect`

**Frida Gadget (no root/jailbreak required):**
- Inject frida-gadget.so / FridaGadget.dylib into APK/IPA
- Re-sign → install → hook without device-level permissions
- `objection patchapk --source app.apk` (fully automated)

### Phase 4 — Network Analysis

- Burp Suite: intercept HTTP/HTTPS, modify requests/responses
- mitmproxy: scripted proxy (Python API)
- Wireshark: PCAP analysis
- Certificate install: Android user cert → system cert (Magisk + MoveCert)
- SSL Pinning bypass: Frida/Objection/Xposed/SSL Kill Switch 2
- WebSocket / gRPC traffic analysis

## Frida Core API

### Java Runtime (Android)

```javascript
Java.perform(function() {
    // Get class instance
    var String = Java.use("java.lang.String");

    // Hook static method
    var System = Java.use("java.lang.System");
    System.getProperty.overload('java.lang.String').implementation = function(key) {
        console.log("System.getProperty: " + key);
        return this.getProperty(key);
    };

    // Hook constructor
    var File = Java.use("java.io.File");
    File.$init.overload('java.lang.String').implementation = function(path) {
        console.log("File opened: " + path);
        return this.$init(path);
    };

    // Enumerate loaded classes
    Java.enumerateLoadedClasses({
        onMatch: function(className) { console.log(className); },
        onComplete: function() {}
    });

    // Modify return value
    var RootDetector = Java.use("com.app.security.RootDetector");
    RootDetector.isDeviceRooted.implementation = function() {
        return false;
    };
});
```

### Native Layer (Android + iOS)

```javascript
// Hook exported function
Interceptor.attach(Module.findExportByName(null, "open"), {
    onEnter: function(args) {
        this.path = Memory.readUtf8String(args[0]);
    },
    onLeave: function(retval) {
        console.log("open(" + this.path + ") = " + retval);
    }
});

// Hook arbitrary address (via offset)
var base = Module.findBaseAddress("libnative.so");
var target = base.add(0x12345);
Interceptor.attach(target, {
    onEnter: function(args) {
        console.log("Function called from: " + Thread.backtrace(this.context, Backtracer.ACCURATE)
            .map(DebugSymbol.fromAddress).join('\n'));
    }
});

// Modify return value
Interceptor.attach(Module.findExportByName(null, "strcmp"), {
    onLeave: function(retval) {
        if (retval.toInt32() === 0) return; // strings equal, skip
        retval.replace(0);  // Force match
    }
});
```

### ObjC Runtime (iOS)

```javascript
// Hook ObjC method
var hook = ObjC.classes.ViewController["- viewDidLoad"];
Interceptor.attach(hook.implementation, {
    onEnter: function(args) {
        console.log("viewDidLoad called");
    }
});

// Enumerate all classes
ObjC.enumerateLoadedClasses({
    onMatch: function(className) { console.log(className); },
    onComplete: function() {}
});

// Call ObjC method
var NSString = ObjC.classes.NSString;
var str = NSString.stringWithString_("Hello from Frida");
```

## Objection Command Quick Reference

### General

```bash
objection -g "com.app" explore           # start interactive
objection -g "com.app" explore -q        # silent (inject only, no waiting)
objection patchapk --source app.apk      # auto-inject Frida Gadget
objection signapk --source app.apk       # sign only

# File system
env                                          # app data directory
ls                                           # list files
file download /path/to/file                  # download file
file upload local.txt /remote/path           # upload file

# SQLite
sqlite connect /path/to/db.sqlite
.tables
select * from users;
```

### Android-specific

```bash
android root disable                          # bypass root detection
android sslpinning disable                    # bypass SSL pinning
android hooking list classes                  # enumerate classes
android hooking list class_methods com.app.Main   # enumerate methods
android hooking watch class com.app.Main      # hook all methods
android intent launch_activity com.app.MainActivity  # launch Activity
android heap search instances com.app.User    # heap search
android keystore list                         # Keystore entries
```

### iOS-specific

```bash
ios jailbreak disable                          # bypass jailbreak detection
ios sslpinning disable                         # bypass SSL pinning
ios keychain dump                              # dump Keychain
ios nsuserdefaults get                         # NSUserDefaults
ios nsurlcache dump                            # HTTP cache
ios cookies get                                # read Cookies
ios pasteboard monitor                          # monitor clipboard
ios ui dump                                     # UI hierarchy
ios plist cat Info.plist                        # read plist
```

## No-Root / No-Jailbreak Deployment

For engagements where you can't root/jailbreak the test device (corporate-owned, MDM-enrolled), inject Frida Gadget directly into the app.

### Android — Frida Gadget Injection

```bash
# 1. Unpack the APK
apktool d app.apk -o app_unpacked

# 2. Download frida-gadget and place in lib directory
cp frida-gadget-17.x.x-android-arm64.so \
   app_unpacked/lib/arm64-v8a/libfrida-gadget.so

# 3. Inject System.loadLibrary("frida-gadget") in smali
# Modify the main Activity's onCreate or attachBaseContext

# 4. Rebuild and sign
apktool b app_unpacked -o app_patched.apk
uber-apk-signer -a app_patched.apk

# 5. Objection automation (does all of the above)
objection patchapk --source app.apk --skip-resources
```

### iOS — Frida Gadget Injection

```bash
# 1. Decrypt the App Store IPA
python3 frida-ios-dump.py -u -p com.app.target

# 2. Inject FridaGadget.dylib
# Modify Mach-O Load Commands, add @executable_path/FridaGadget.dylib

# 3. Re-sign
codesign -f -s "Apple Development" Payload/App.app

# 4. Sideload via Xcode or AltStore
```

## Mobile Crypto Key Extraction

### Android — Hook Cipher.getInstance to capture key + algorithm

```javascript
Java.perform(function() {
    var Cipher = Java.use("javax.crypto.Cipher");
    Cipher.getInstance.overload('java.lang.String').implementation = function(algo) {
        console.log("[Cipher] Algorithm: " + algo);
        return this.getInstance(algo);
    };
    Cipher.init.overload('int', 'java.security.Key').implementation = function(mode, key) {
        console.log("[Cipher] Key: " + bytesToHex(key.getEncoded()));
        return this.init(mode, key);
    };
});
```

### iOS — Hook CCCrypt

```javascript
Interceptor.attach(Module.findExportByName("libcommonCrypto.dylib", "CCCrypt"), {
    onEnter: function(args) {
        console.log("CCCrypt op: " + args[0] + " alg: " + args[1]);
        console.log("Key: " + hexdump(args[3], { length: args[4].toInt32() }));
    }
});
```

## Bypass Cheat Sheet

### SSL Pinning

```bash
# Objection (simplest)
objection -g "com.app" explore
android sslpinning disable         # or: ios sslpinning disable

# Frida generic script
frida -U -l ssl_pinning_bypass.js -f com.app

# Xposed (Android)
TrustMeAlready module → globally disable cert verification

# iOS — SSL Kill Switch 2 (jailbreak)
# Install via Cydia, applies system-wide
```

### Root / Jailbreak Detection

```bash
# Objection
android root disable          # or: ios jailbreak disable

# Frida custom (multi-layer detection)
Java.perform(function() {
    var RootBeer = Java.use("com.scottyab.rootbeer.RootBeer");
    RootBeer.isRooted.implementation = function() { return false; };
    // Also bypass: Magisk su detection, frida-server detection, /proc/self/maps detection
});
```

### Anti-Debug

```bash
# Android
frida -U -l anti_debug_bypass.js -f com.app
# Bypass: ptrace(TracerPid), /proc/self/status, isDebuggerConnected()

# iOS
# Bypass: PT_DENY_ATTACH, sysctl CTL_KERN/KERN_PROC/KERN_PROC_PID
frida -U -l ios_anti_debug.js -f com.app
```

## Detection Layer Model

```
Layer 1: Static detection (at install/launch)
  ├─ Package manager detection (Cydia, apt, Magisk)
  ├─ File detection (su, busybox, frida-server)
  └─ Permission detection (ro.debuggable, ro.secure)

Layer 2: Runtime detection (continuous)
  ├─ Process detection (frida-server, magiskd)
  ├─ Port detection (27042 frida default)
  ├─ Memory detection (/proc/self/maps injection traces)
  └─ Stack detection (Frida call frames)

Layer 3: Environment detection (on demand)
  ├─ ptrace detection (TracerPid)
  ├─ /proc/self/status detection
  ├─ build.prop detection (test-keys)
  └─ Direct syscall detection (bypass libc)
```

## Android Root Detection Bypass

### Common Detection Libraries and Bypass

| Detection lib | Detection method | Bypass |
|---|---|---|
| RootBeer | 8-detection combo | Hook each method to return false |
| SafetyNet | Google Play Services remote attestation | Magisk Hide / Shamiko / Play Integrity Fix |
| Google Play Integrity | Replaces SafetyNet | Trickystore + PIF |
| Custom native detection | syscall read /proc/self/status | Hook syscall or remount /proc |

### Frida Comprehensive Bypass

```javascript
Java.perform(function() {
    // RootBeer
    var RootBeer = Java.use("com.scottyab.rootbeer.RootBeer");
    var methods = ["isRooted", "isRootedWithBusyBox", "checkSuExists",
        "detectRootManagementApps", "detectPotentiallyDangerousApps",
        "detectTestKeys", "checkForDangerousProps", "checkForRWPaths"];
    methods.forEach(function(m) {
        RootBeer[m].implementation = function() { return false; };
    });

    // Build.TAGS detection
    var Build = Java.use("android.os.Build");
    Build.TAGS.value = "release-keys";

    // PackageManager — hide package names
    var PackageManager = Java.use("android.content.pm.PackageManager");
    PackageManager.getPackageInfo.overload('java.lang.String', 'int').implementation = function(pkg, flags) {
        if (pkg == "de.robv.android.xposed.installer" ||
            pkg.includes("magisk") || pkg.includes("frida")) {
            throw Java.use("android.content.pm.PackageManager$NameNotFoundException").$new();
        }
        return this.getPackageInfo(pkg, flags);
    };
});
```

## iOS Jailbreak Detection Bypass

### Multi-layer Frida Hooks

```javascript
// 1. Filesystem detection
var NSFileManager = ObjC.classes.NSFileManager;
var paths = [
    "/Applications/Cydia.app", "/var/lib/apt", "/bin/bash",
    "/usr/sbin/sshd", "/etc/apt", "/Library/MobileSubstrate"
];
// Hook fileExistsAtPath to return NO for these paths

// 2. fork detection (sandbox forbids)
var fork_ptr = Module.findExportByName("libSystem.B.dylib", "fork");
Interceptor.replace(fork_ptr, new NativeCallback(function() {
    return -1;
}, 'int', []));

// 3. Scheme detection
// Hook LSApplicationWorkspace → canOpenURL → return NO for cydia://

// 4. Signature detection
var MISValidateSignature = Module.findExportByName(null, "MISValidateSignature");
Interceptor.attach(MISValidateSignature, {
    onLeave: function(retval) { retval.replace(0); }
});
```

## Anti-Debug Bypass

### Android

```javascript
// 1. ptrace self-attach (prevent debugger)
// Native: ptrace(PTRACE_TRACEME, 0, NULL, 0)
// Bypass: hook ptrace → return 0

// 2. TracerPid detection
// /proc/self/status → TracerPid: 0
var fopen = Module.findExportByName(null, "fopen");
Interceptor.attach(fopen, {
    onEnter: function(args) {
        this.path = Memory.readUtf8String(args[0]);
    },
    onLeave: function(retval) {
        if (this.path && this.path.includes("status")) {
            // Modify the FILE* return to fake content
        }
    }
});

// 3. isDebuggerConnected (Java)
var Debug = Java.use("android.os.Debug");
Debug.isDebuggerConnected.implementation = function() { return false; };
```

### iOS

```javascript
// 1. PT_DENY_ATTACH
// ptrace(PT_DENY_ATTACH, 0, NULL, 0) → prevent debugger attach
var ptrace = Module.findExportByName(null, "ptrace");
Interceptor.replace(ptrace, new NativeCallback(function(request, pid, addr, data) {
    if (request == 31) return 0; // PT_DENY_ATTACH → ignore
    return ptrace(request, pid, addr, data);
}, 'int', ['int', 'int', 'pointer', 'int']));

// 2. sysctl detection
var sysctl = Module.findExportByName(null, "sysctl");
Interceptor.attach(sysctl, {
    onLeave: function(retval) {
        // Modify kinfo_proc p_flag field → clear P_TRACED
    }
});

// 3. getppid detection (debugger ≠ launchd)
// During debug, getppid() != 1
```

## SSL Pinning Bypass — Multi-Layer

### Android — Five Layers

```
Layer 1 — TrustManager: accept all certificates
Layer 2 — OkHttp CertificatePinner: hook to clear pins list
Layer 3 — WebView SSL Error Handler: ignore cert errors
Layer 4 — Network Security Config: modify XML → trust user certs
Layer 5 — Native SSL (OpenSSL/BoringSSL): hook SSL_get_verify_result → X509_V_OK
```

### iOS — Four Layers

```
Layer 1 — NSURLSession: hook SecTrustEvaluate → kSecTrustResultProceed
Layer 2 — Alamofire: hook ServerTrustManager
Layer 3 — AFNetworking: hook AFSecurityPolicy
Layer 4 — libcurl: LD_PRELOAD replacement SSL validation callback
```

### Universal Objection Command

```bash
# Android
objection -g "com.app" explore
android sslpinning disable
# Equivalent to: auto-hooks all 5 layers above

# iOS
objection -g "com.app" explore
ios sslpinning disable
# Equivalent to: auto-hooks all 4 layers above
```

## iOS-Specific — IPA Acquisition and Decryption

```bash
# Download from App Store
ipatool search "Target App"
ipatool purchase -b com.target.app
ipatool download -b com.target.app -o app.ipa

# Extract installed app from device (jailbroken)
scp root@device:/private/var/containers/Bundle/Application/*/Target.app .

# Decrypt (App Store binaries are encrypted FAT format)
# frida-ios-dump (recommended)
python3 dump.py com.target.app -o decrypted.ipa

# Clutch
Clutch -i  # list installed
Clutch -d 1  # decrypt #1

# dumpdecrypted
DYLD_INSERT_LIBRARIES=dumpdecrypted.dylib /path/to/App
```

## iOS-Specific — Mach-O Analysis

```bash
# Basic info
otool -l TargetBinary | grep crypt    # encryption status
otool -L TargetBinary                  # dynamic library dependencies
otool -hv TargetBinary                  # header info
jtool2 --pages TargetBinary             # memory page info

# Fat Binary thinning
lipo -info TargetBinary
lipo TargetBinary -thin arm64 -output TargetBinary_arm64

# Symbol analysis
nm -g TargetBinary                      # exported symbols
nm -a TargetBinary                      # all symbols
swift-demangle <mangled_name>           # Swift symbol recovery

# class-dump
class-dump -H TargetBinary -o headers/
# Export ObjC classes + method declarations to headers/
```

## iOS-Specific — Swift Reverse Engineering

```
Swift name mangling:
$s10ModuleName5ClassC6method3argSi_tF
  │ │         │     │ │      │  │   └─ parameter type
  │ │         │     │ │      │  └──── return type
  │ │         │     │ │      └──────── parameter name
  │ │         │     └──────────────── method name
  │ │         └────────────────────── class name (length + name)
  │ └──────────────────────────────── module name
  └────────────────────────────────── identifier

Tool: swift-demangle, Hopper (auto-restores)
```

## iOS Protection Bypass Cheat Sheet

| Protection | iOS bypass method |
|---|---|
| App Store encryption | frida-ios-dump / Clutch |
| SSL Pinning | Objection `ios sslpinning disable` / SSL Kill Switch 2 |
| Jailbreak detection | Objection `ios jailbreak disable` / custom Frida hook |
| Anti-debug (PT_DENY_ATTACH) | Frida inject after launch / debugserver |
| Integrity check | Hook MAC check / code signature verification |
| Anti-injection | Remove `__RESTRICT` segment from Mach-O |
| Swift obfuscation | swift-demangle + LLM-assisted semantic recovery |
| Screenshot protection | Hook `UIScreen.mainScreen.snapshotViewAfterScreenUpdates` |

## Tool Chain Reference

| Tool | Platform | Purpose |
|---|:---:|---|
| JADX-GUI | A | Java decompiler |
| apktool | A | APK unpack / rebuild |
| Ghidra | A+I | Multi-arch decompiler |
| Hopper | I | iOS-specific disassembler |
| Frida | A+I | Dynamic instrumentation |
| Objection | A+I | Frida REPL enhancement |
| MobSF | A+I | Automated SAST + DAST |
| class-dump | I | ObjC class export |
| frida-ios-dump | I | IPA decryption |
| jtool2 | I | Mach-O analysis |
| Burp Suite | A+I | HTTP interception |
| mitmproxy | A+I | Scripted proxy |

A=Android, I=iOS

## Defensive Recommendations (For Mobile App Pentest Reports)

- **Code obfuscation**: Apply R8/ProGuard (Android) or Swift obfuscation + iTMS (iOS) to raise reverse engineering cost.
- **SSL pinning**: Implement multi-layer pinning (don't rely on a single layer); pin both leaf and intermediate certs.
- **Root/jailbreak detection**: Multiple independent detection methods (don't depend on a single library); fail-closed behavior.
- **Anti-Frida**: Check for frida-server process, frida-gadget library load, default port 27042.
- **Anti-debug**: Combine ptrace self-attach (Android), PT_DENY_ATTACH (iOS), TracerPid check (both).
- **Code signing integrity**: Verify own binary's checksum at runtime; detect tampering attempts.
- **Hardened storage**: Use Android Keystore / iOS Keychain (not plaintext SharedPreferences / NSUserDefaults) for credentials.
- **Certificate transparency monitoring**: Detect when pinned certs are misissued.

## References

- OWASP MASTG: https://mas.owasp.org/
- Frida docs: https://frida.re/docs/
- Objection wiki: https://github.com/sensepost/objection/wiki
- Frida CodeShare: https://codeshare.frida.re/
- frida-ios-dump: https://github.com/AloneMonkey/frida-ios-dump
- SSL Kill Switch 2: https://github.com/nabla-c0d3/ssl-kill-switch2
- APKLeaks: https://github.com/dwisiswant0/apkleaks
- androguard: https://github.com/androguard/androguard
- The iPhone Wiki: https://www.theiphonewiki.com/

## Attribution

Content adapted from the `mobile-reverse` module of the [zhaoxuya520/reverse-skill](https://github.com/zhaoxuya520/reverse-skill) project (MIT license). The original is bilingual (Chinese + English). This reference is an English adaptation with the same technical content. See `references/external-resources.md` for the full module index of the upstream project.

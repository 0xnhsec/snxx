import { contextBridge, ipcRenderer, webFrame, webUtils } from 'electron'

import type { DesktopProfileRoute } from './desktop-profile'
import type { HudModifierApi, HudModifierStatus } from './hud-modifier-types'
import { customWindowControlsEnabled } from './window-controls'

// Which translucency the OS can back. Asked synchronously because the renderer
// needs it before its first paint, and answered by main because deciding it
// needs `os.release()` — a sandboxed preload may only require electron, events,
// timers and url, so importing node:os here throws before contextBridge runs
// and takes the ENTIRE bridge down with it (window.snxxDesktop undefined =>
// "Desktop IPC bridge is unavailable"). No reply means no glass, which degrades
// to an ordinary opaque window rather than a page thinned over nothing.
const translucencySupport = ipcRenderer.sendSync('snxx:translucency:support')
const hudWindowing = ipcRenderer.sendSync('snxx:hud:windowing')
const hudNativeDrag = hudWindowing?.nativeDrag === true

const launchFlags: { localModels?: boolean; assumeFreshInstall?: boolean } | undefined =
  ipcRenderer.sendSync('snxx:feature-flags')

// Local, sanitized skin payload for the first renderer theme paint. This does
// not wait on `gateway.ready`, so an unreachable remote primary cannot force
// the built-in palette over the skin configured on this machine.
const localSkin = ipcRenderer.sendSync('snxx:skin:local')

import { unwrapExpectedNotFound } from './api-expected-404'

contextBridge.exposeInMainWorld('snxxDesktop', {
  glassSupported: translucencySupport?.glass === true,
  translucencySupported: translucencySupport?.translucency === true,
  // Launch-flag fact: the app was started with --local, so the renderer may
  // show the local-models surfaces. Static for the window's lifetime.
  localModelsEnabled: launchFlags?.localModels === true,
  // Dev-only launch fact: an unpackaged app started with --fresh-install, so
  // onboarding treats this launch as a fresh install. Always false when packaged.
  assumeFreshInstall: launchFlags?.assumeFreshInstall === true,
  localSkin: localSkin && typeof localSkin === 'object' ? localSkin : null,
  getConnection: (profile, opts) => ipcRenderer.invoke('snxx:connection', profile, opts),
  // Loopback origin that hosts YouTube's player for the file:// renderer.
  getEmbedHostOrigin: () => ipcRenderer.invoke('snxx:embed-host:origin'),
  // Registry-scoped backend resolution: { connectionId, profile } → descriptor.
  getConnectionFor: payload => ipcRenderer.invoke('snxx:connection:for', payload),
  getProfileRoutes: profiles => ipcRenderer.invoke('snxx:plugin-profile-routes', profiles),
  revalidateConnection: () => ipcRenderer.invoke('snxx:connection:revalidate'),
  getGatewayWsUrl: profile => ipcRenderer.invoke('snxx:gateway:ws-url', profile),
  // Registry-scoped fresh WS URL: { connectionId, profile } → result shape of
  // getGatewayWsUrl, minted against that connection's backend.
  getGatewayWsUrlFor: payload => ipcRenderer.invoke('snxx:gateway:ws-url-for', payload),
  // { connectionId, profile, pluginId, path } → one-use local plugin socket URL, null, or { refused: 'permission' }.
  getPluginWsUrl: payload => ipcRenderer.invoke('snxx:plugin:ws-url', payload),
  // Union agent roster across every registered connection.
  getAgentRoster: () => ipcRenderer.invoke('snxx:agents:roster'),
  openSessionWindow: (sessionId, opts) => ipcRenderer.invoke('snxx:window:openSession', sessionId, opts),
  openSessionInTerminal: (sessionId, opts) => ipcRenderer.invoke('snxx:window:openInTerminal', sessionId, opts),
  openWindow: (options?: DesktopProfileRoute) => ipcRenderer.invoke('snxx:window:openInstance', options),
  openBrowserWindow: tabId => ipcRenderer.invoke('snxx:window:openBrowser', tabId),
  windowRelay: {
    send: payload => ipcRenderer.send('snxx:window:relay', payload),
    onMessage: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:window:relay', listener)

      return () => ipcRenderer.removeListener('snxx:window:relay', listener)
    }
  },
  onBrowserPopoutClosed: callback => {
    const listener = (_event, tabId) => callback(tabId)
    ipcRenderer.on('snxx:browser-popout:closed', listener)

    return () => ipcRenderer.removeListener('snxx:browser-popout:closed', listener)
  },
  claimAmbientCue: key => ipcRenderer.invoke('snxx:ambient:claim', key),
  windowControls: {
    custom: customWindowControlsEnabled(),
    minimize: () => ipcRenderer.send('snxx:window-control', 'minimize'),
    toggleMaximize: () => ipcRenderer.send('snxx:window-control', 'toggle-maximize'),
    close: () => ipcRenderer.send('snxx:window-control', 'close')
  },
  wakeIndicator: {
    getState: () => ipcRenderer.invoke('snxx:wake-indicator:get'),
    setState: state => ipcRenderer.send('snxx:wake-indicator:set', state),
    onState: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('snxx:wake-indicator:state', listener)

      return () => ipcRenderer.removeListener('snxx:wake-indicator:state', listener)
    }
  },
  chatOnboarding: {
    size: mode => ipcRenderer.send('snxx:window:size', mode)
  },
  petOverlay: {
    // Main renderer → main process: window lifecycle + drag. `request` is
    // `{ bounds, screen }`; resolves with the screen bounds it actually used.
    open: request => ipcRenderer.invoke('snxx:pet-overlay:open', request),
    close: () => ipcRenderer.invoke('snxx:pet-overlay:close'),
    setBounds: bounds => ipcRenderer.send('snxx:pet-overlay:set-bounds', bounds),
    setIgnoreMouse: ignore => ipcRenderer.send('snxx:pet-overlay:ignore-mouse', ignore),
    // Flip the overlay focusable (and focus it) while the composer needs keys.
    setFocusable: focusable => ipcRenderer.send('snxx:pet-overlay:set-focusable', focusable),
    // Main renderer → overlay (forwarded by main): push the latest pet state.
    pushState: payload => ipcRenderer.send('snxx:pet-overlay:state', payload),
    // Overlay → main renderer (forwarded by main): pop back in / composer submit.
    control: payload => ipcRenderer.send('snxx:pet-overlay:control', payload),
    // Overlay subscribes to state pushes.
    onState: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:pet-overlay:state', listener)

      return () => ipcRenderer.removeListener('snxx:pet-overlay:state', listener)
    },
    // Main renderer subscribes to overlay control messages.
    onControl: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:pet-overlay:control', listener)

      return () => ipcRenderer.removeListener('snxx:pet-overlay:control', listener)
    }
  },
  // HUD mode: the chrome-free floating chat. A full app renderer (own gateway)
  // sized as a floating bar, so it mounts the real composer. Main owns the
  // window; `onChanged` keeps every window's toggle truthful.
  hud: {
    nativeDrag: hudNativeDrag,
    windowing: {
      clientPlacement: hudWindowing?.clientPlacement !== false,
      controlDrag: hudWindowing?.controlDrag === true,
      nativeDrag: hudNativeDrag,
      solid: hudWindowing?.solid === true,
      workspaceTransfer: hudWindowing?.workspaceTransfer === true
    },
    open: request => ipcRenderer.invoke('snxx:hud:open', request),
    close: () => ipcRenderer.invoke('snxx:hud:close'),
    setIgnoreMouse: ignore => ipcRenderer.send('snxx:hud:ignore-mouse', ignore),
    beginMove: () => ipcRenderer.send('snxx:hud:begin-move'),
    endMove: () => ipcRenderer.send('snxx:hud:end-move'),
    moveBy: delta => ipcRenderer.send('snxx:hud:move-by', delta),
    setWorkspaceTransfer: transferring => ipcRenderer.send('snxx:hud:workspace-transfer', transferring),
    setBounds: bounds => ipcRenderer.send('snxx:hud:set-bounds', bounds),
    resetLayout: () => ipcRenderer.invoke('snxx:hud:reset-layout'),
    // Whether the band covers the window below the bar. Main pairs it with the
    // user's translucency setting to decide the native frost (macOS vibrancy /
    // Windows 11 DWM backdrop) — see hudFrostFor.
    setFrost: showing => ipcRenderer.invoke('snxx:hud:frost', showing),
    // The HUD tells main which session it is on; main hands that back to the
    // app window when the HUD closes, so the app can re-home onto it.
    setSession: sessionId => ipcRenderer.send('snxx:hud:session', sessionId),
    onGoto: callback => {
      const listener = (_event, sessionId) => callback(sessionId)
      ipcRenderer.on('snxx:hud:goto', listener)

      return () => ipcRenderer.removeListener('snxx:hud:goto', listener)
    },
    onChanged: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('snxx:hud:changed', listener)

      return () => ipcRenderer.removeListener('snxx:hud:changed', listener)
    },
    // Linux only, and silent elsewhere: where the cursor is, in page
    // coordinates, or null when it has left the window. Stands in for the
    // mousemove that `setIgnoreMouseEvents(true, { forward: true })` delivers on
    // macOS and Windows but not here.
    onCursor: callback => {
      const listener = (_event, point) => callback(point)
      ipcRenderer.on('snxx:hud:cursor', listener)

      return () => ipcRenderer.removeListener('snxx:hud:cursor', listener)
    },
    // Main's game-overlay watch: whether a fullscreen app (a game) is under
    // the HUD, so the renderer can step back to the low-opacity overlay
    // treatment while one owns the screen.
    onGameOverlay: callback => {
      const listener = (_event, state) => callback(state)
      ipcRenderer.on('snxx:hud:game-overlay', listener)

      return () => ipcRenderer.removeListener('snxx:hud:game-overlay', listener)
    }
  },
  hudModifier: {
    getSettings: () => ipcRenderer.invoke('snxx:hud-modifier:settings:get'),
    setEnabled: enabled => ipcRenderer.invoke('snxx:hud-modifier:settings:set', enabled),
    openPermissionSettings: () => ipcRenderer.invoke('snxx:hud-modifier:permission'),
    onStatus: callback => {
      const listener = (_event: Electron.IpcRendererEvent, status: HudModifierStatus) => callback(status)
      ipcRenderer.on('snxx:hud-modifier:status', listener)

      return () => ipcRenderer.removeListener('snxx:hud-modifier:status', listener)
    }
  } satisfies HudModifierApi,
  // macOS native screenshot gesture; captures require a main-issued request.
  screenshot:
    process.platform === 'darwin'
      ? {
          getSettings: () => ipcRenderer.invoke('snxx:screenshot:settings:get'),
          setEnabled: enabled => ipcRenderer.invoke('snxx:screenshot:settings:set', enabled),
          openPermissionSettings: kind => ipcRenderer.invoke('snxx:screenshot:permission', kind),
          capture: requestId => ipcRenderer.invoke('snxx:screenshot:capture', requestId),
          onStatus: callback => {
            const listener = (_event, status) => callback(status)
            ipcRenderer.on('snxx:screenshot:status', listener)

            return () => ipcRenderer.removeListener('snxx:screenshot:status', listener)
          },
          onRequest: callback => {
            const channel = 'snxx:screenshot:request'
            const listener = (_event, requestId) => callback(requestId)

            if (ipcRenderer.listenerCount(channel) === 0) {
              ipcRenderer.send('snxx:screenshot:subscribe', true)
            }

            ipcRenderer.on(channel, listener)

            return () => {
              ipcRenderer.removeListener(channel, listener)

              if (ipcRenderer.listenerCount(channel) === 0) {
                ipcRenderer.send('snxx:screenshot:subscribe', false)
              }
            }
          }
        }
      : undefined,
  // Quick Entry: the global-hotkey mini composer window. Main owns the OS
  // shortcut + the persisted preference; the quick window only captures text
  // and hands it back, and the primary renderer submits it through the normal
  // prompt path.
  quickEntry: {
    getSettings: () => ipcRenderer.invoke('snxx:quick-entry:settings:get'),
    setSettings: patch => ipcRenderer.invoke('snxx:quick-entry:settings:set', patch),
    // Invoke returns the delivery result so the draft is not lost (#85590).
    submit: payload => ipcRenderer.invoke('snxx:quick-entry:submit', payload),
    // Main cannot invoke the primary renderer, so it receives this ack (#85590).
    ackSubmit: (correlationId, result) => ipcRenderer.send('snxx:quick-entry:ack', { correlationId, result }),
    dismiss: () => ipcRenderer.send('snxx:quick-entry:dismiss'),
    // Primary renderer → main → quick window: gateway connection state + the
    // recent-session options the target picker offers. Main caches the latest
    // payload so a freshly spawned quick window starts from truth.
    pushState: payload => ipcRenderer.send('snxx:quick-entry:state', payload),
    // Quick window subscribes to those pushes.
    onState: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:quick-entry:state', listener)

      return () => ipcRenderer.removeListener('snxx:quick-entry:state', listener)
    },
    // Main → primary renderer: a submit captured by the quick window.
    onSubmit: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:quick-entry:submit', listener)

      return () => ipcRenderer.removeListener('snxx:quick-entry:submit', listener)
    },
    // Main → quick window: you were just summoned (reset draft + refocus).
    onShown: callback => {
      const listener = () => callback()
      ipcRenderer.on('snxx:quick-entry:shown', listener)

      return () => ipcRenderer.removeListener('snxx:quick-entry:shown', listener)
    },
    // Main → quick window: the outcome of a submit whose relay already timed
    // out. Delivery is now KNOWN — reconcile the unknown state instead of
    // leaving the user to resend a prompt that may already be delivered.
    onLateResult: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:quick-entry:late-result', listener)

      return () => ipcRenderer.removeListener('snxx:quick-entry:late-result', listener)
    }
  },
  getBootProgress: () => ipcRenderer.invoke('snxx:boot-progress:get'),
  getConnectionConfig: profile => ipcRenderer.invoke('snxx:connection-config:get', profile),
  saveConnectionConfig: payload => ipcRenderer.invoke('snxx:connection-config:save', payload),
  applyConnectionConfig: payload => ipcRenderer.invoke('snxx:connection-config:apply', payload),
  testConnectionConfig: payload => ipcRenderer.invoke('snxx:connection-config:test', payload),
  // Opt-in OS-keychain encryption for stored gateway secrets (default off —
  // see secret-storage-policy.ts). get never touches the OS keychain.
  getSecretStorageEncryption: () => ipcRenderer.invoke('snxx:secret-storage:get'),
  setSecretStorageEncryption: (on: boolean) => ipcRenderer.invoke('snxx:secret-storage:set', on),
  // v2 multi-connection registry: named agent sources (local / remote / cloud / ssh).
  connections: {
    list: () => ipcRenderer.invoke('snxx:connections:list'),
    save: payload => ipcRenderer.invoke('snxx:connections:save', payload),
    remove: id => ipcRenderer.invoke('snxx:connections:remove', id),
    setPrimary: id => ipcRenderer.invoke('snxx:connections:set-primary', id),
    setLaunchMode: mode => ipcRenderer.invoke('snxx:connections:set-launch-mode', mode),
    setLastUsed: id => ipcRenderer.invoke('snxx:connections:set-last-used', id),
    test: id => ipcRenderer.invoke('snxx:connections:test', id),
    updateManaged: id => ipcRenderer.invoke('snxx:connections:update-managed', id),
    // Fan out `snxx update` to every eligible registered connection.
    // Optional excludeIds skips rows the caller updates through another path.
    updateAll: options => ipcRenderer.invoke('snxx:connections:update-all', options),
    // Registry lifecycle push (main → renderer): a connection was removed or
    // materially edited, so secondaries scoped to it must be disposed (and,
    // for edits, re-dialed at the new target).
    onChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:connections:changed', listener)

      return () => ipcRenderer.removeListener('snxx:connections:changed', listener)
    }
  },
  sshConfigHosts: () => ipcRenderer.invoke('snxx:ssh-config:hosts'),
  sshResolveHost: host => ipcRenderer.invoke('snxx:ssh-config:resolve', host),
  probeConnectionConfig: remoteUrl => ipcRenderer.invoke('snxx:connection-config:probe', remoteUrl),
  // `options` lets a registry-editor draft sign in BEFORE it is saved: the
  // main process settles the draft's connection id up front so the login
  // window writes into the per-connection cookie jar the saved entry will
  // read (not the legacy shared jar an unsaved URL would fall back to).
  oauthLoginConnectionConfig: (remoteUrl, options) =>
    ipcRenderer.invoke('snxx:connection-config:oauth-login', remoteUrl, options),
  oauthLogoutConnectionConfig: remoteUrl => ipcRenderer.invoke('snxx:connection-config:oauth-logout', remoteUrl),
  // Snxx Cloud: one portal login powers discovery + silent per-agent sign-in
  // (cloud-auto-discovery Phase 3).
  cloud: {
    status: () => ipcRenderer.invoke('snxx:cloud:status'),
    login: () => ipcRenderer.invoke('snxx:cloud:login'),
    logout: () => ipcRenderer.invoke('snxx:cloud:logout'),
    discover: org => ipcRenderer.invoke('snxx:cloud:discover', org),
    agentSignIn: dashboardUrl => ipcRenderer.invoke('snxx:cloud:agent-sign-in', dashboardUrl)
  },
  profile: {
    getDefault: () => ipcRenderer.invoke('snxx:profile:default:get'),
    setDefault: (route: DesktopProfileRoute) => ipcRenderer.invoke('snxx:profile:default:set', route),
    onDefaultChanged: (callback: (route: DesktopProfileRoute | null) => void) => {
      const listener = (_event: Electron.IpcRendererEvent, route: DesktopProfileRoute | null) => callback(route)
      ipcRenderer.on('snxx:profile:default:changed', listener)

      return () => ipcRenderer.removeListener('snxx:profile:default:changed', listener)
    },
    get: () => ipcRenderer.invoke('snxx:profile:get'),
    remember: name => ipcRenderer.invoke('snxx:profile:remember', name),
    set: name => ipcRenderer.invoke('snxx:profile:set', name)
  },
  // The handler resolves an expected 404 with a sentinel instead of rejecting
  // (Electron logs a stack for every rejected invoke). Turn it back into the
  // rejection the renderer expects — see electron/api-expected-404.ts.
  api: request => ipcRenderer.invoke('snxx:api', request).then(unwrapExpectedNotFound),
  notify: payload => ipcRenderer.invoke('snxx:notify', payload),
  claimStartupLatency: () => ipcRenderer.invoke('snxx:startup-latency:claim'),
  requestMicrophoneAccess: () => ipcRenderer.invoke('snxx:requestMicrophoneAccess'),
  readWindowBelow: () => ipcRenderer.invoke('snxx:window:readBelow'),
  readFileDataUrl: filePath => ipcRenderer.invoke('snxx:readFileDataUrl', filePath),
  readFileDataUrlForAttach: filePath => ipcRenderer.invoke('snxx:readFileDataUrlForAttach', filePath),
  dataUrlReadMax: {
    get: () => ipcRenderer.invoke('snxx:data-url-read-max:get'),
    set: maxMb => ipcRenderer.invoke('snxx:data-url-read-max:set', maxMb)
  },
  readFileText: filePath => ipcRenderer.invoke('snxx:readFileText', filePath),
  readPluginSource: (filePath: string) => ipcRenderer.invoke('snxx:readPluginSource', filePath),
  selectPaths: options => ipcRenderer.invoke('snxx:selectPaths', options),
  selectSavePath: options => ipcRenderer.invoke('snxx:selectSavePath', options),
  writeClipboard: text => ipcRenderer.invoke('snxx:writeClipboard', text),
  readClipboard: () => ipcRenderer.invoke('snxx:readClipboard'),
  saveGatewayFile: payload => ipcRenderer.invoke('snxx:saveGatewayFile', payload),
  saveImageFromUrl: url => ipcRenderer.invoke('snxx:saveImageFromUrl', url),
  contextMenuEdit: command => ipcRenderer.invoke('snxx:context-menu:edit', command),
  contextMenuCopyImage: () => ipcRenderer.invoke('snxx:context-menu:copy-image'),
  contextMenuSpellcheck: action => ipcRenderer.invoke('snxx:context-menu:spellcheck', action),
  contextMenuGuestAddWord: payload => ipcRenderer.invoke('snxx:context-menu:guest-add-word', payload),
  onContextMenuSpellcheck: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:context-menu-spellcheck', listener)

    return () => ipcRenderer.removeListener('snxx:context-menu-spellcheck', listener)
  },
  saveImageBuffer: (data, ext, name) => ipcRenderer.invoke('snxx:saveImageBuffer', { data, ext, name }),
  capturePreview: payload => ipcRenderer.invoke('snxx:capturePreview', payload),
  savePastedText: text => ipcRenderer.invoke('snxx:savePastedText', { text }),
  saveClipboardImage: () => ipcRenderer.invoke('snxx:saveClipboardImage'),
  getPathForFile: file => {
    try {
      return webUtils.getPathForFile(file) || ''
    } catch {
      return ''
    }
  },
  normalizePreviewTarget: (target, baseDir) => ipcRenderer.invoke('snxx:normalizePreviewTarget', target, baseDir),
  watchPreviewFile: url => ipcRenderer.invoke('snxx:watchPreviewFile', url),
  watchDirectory: dir => ipcRenderer.invoke('snxx:watchDirectory', dir),
  stopPreviewFileWatch: id => ipcRenderer.invoke('snxx:stopPreviewFileWatch', id),
  setActiveWork: payload => ipcRenderer.send('snxx:active-work', payload),
  setTitleBarTheme: payload => ipcRenderer.send('snxx:titlebar-theme', payload),
  setNativeTheme: mode => ipcRenderer.send('snxx:native-theme', mode),
  setTranslucency: payload => ipcRenderer.send('snxx:translucency', payload),
  setKeepAwake: mode => ipcRenderer.send('snxx:keep-awake', mode),
  // Once per computer, after a timed sleep interrupted a turn with keep-awake off.
  onKeepAwakeOffer: callback => {
    const listener = () => callback()
    ipcRenderer.on('snxx:keep-awake-offer', listener)

    return () => ipcRenderer.removeListener('snxx:keep-awake-offer', listener)
  },
  minimizeToTray: {
    get: () => ipcRenderer.invoke('snxx:minimize-to-tray:get'),
    set: on => ipcRenderer.invoke('snxx:minimize-to-tray:set', on),
    onChanged: callback => {
      const listener = (_event, status) => callback(status)
      ipcRenderer.on('snxx:minimize-to-tray:changed', listener)

      return () => ipcRenderer.removeListener('snxx:minimize-to-tray:changed', listener)
    }
  },
  setDisableF12: blocked => ipcRenderer.send('snxx:devtools:disable-f12', blocked),
  setF12ShortcutActive: active => ipcRenderer.send('snxx:f12ShortcutActive', Boolean(active)),
  onF12Shortcut: callback => {
    const listener = (_event, input) => callback(input)
    ipcRenderer.on('snxx:f12-shortcut', listener)

    return () => ipcRenderer.removeListener('snxx:f12-shortcut', listener)
  },
  setPreviewShortcutActive: active => ipcRenderer.send('snxx:previewShortcutActive', Boolean(active)),
  setPreviewGuestHidden: (webContentsId, hidden) =>
    ipcRenderer.send('snxx:preview-guest-hidden', { webContentsId, hidden: Boolean(hidden) }),
  openExternal: url => ipcRenderer.invoke('snxx:openExternal', url),
  freeTierChallenge: {
    // Load the account service's challenge page in a hidden window (revealed
    // only if the page asks for the human). Resolves with how it ended.
    run: request => ipcRenderer.invoke('snxx:freeTierChallenge:run', request)
  },
  mcpOauth: {
    // One-shot loopback listener for MCP OAuth against remote backends: bind
    // on this machine, hand redirectUri to mcp.servers.oauth.start, then wait
    // for the provider redirect and relay code/state via oauth.callback.
    listen: () => ipcRenderer.invoke('snxx:mcp-oauth:listen'),
    wait: (id, timeoutMs) => ipcRenderer.invoke('snxx:mcp-oauth:wait', id, timeoutMs),
    cancel: id => ipcRenderer.invoke('snxx:mcp-oauth:cancel', id)
  },
  openPreviewInBrowser: url => ipcRenderer.invoke('snxx:openPreviewInBrowser', url),
  reachPreviewUrl: url => ipcRenderer.invoke('snxx:preview:reach', url),
  setActiveConnectionRoute: route => ipcRenderer.send('snxx:connection:active-route', route),
  fetchLinkTitle: url => ipcRenderer.invoke('snxx:fetchLinkTitle', url),
  resolveFavicon: url => ipcRenderer.invoke('snxx:resolveFavicon', url),
  sanitizeWorkspaceCwd: cwd => ipcRenderer.invoke('snxx:workspace:sanitize', cwd),
  settings: {
    getDefaultProjectDir: () => ipcRenderer.invoke('snxx:setting:defaultProjectDir:get'),
    setDefaultProjectDir: dir => ipcRenderer.invoke('snxx:setting:defaultProjectDir:set', dir),
    pickDefaultProjectDir: () => ipcRenderer.invoke('snxx:setting:defaultProjectDir:pick')
  },
  preparedSubmissions: {
    read: () => ipcRenderer.invoke('snxx:prepared-submissions:read'),
    update: (key, entry) => ipcRenderer.invoke('snxx:prepared-submissions:update', key, entry),
    compareAndSet: (key, expected, entry) =>
      ipcRenderer.invoke('snxx:prepared-submissions:compare-and-set', key, expected, entry)
  },
  zoom: {
    // Current zoom of this window, as { level, percent }.
    get: () => ipcRenderer.invoke('snxx:zoom:get'),
    // Synchronous zoom factor (1 = 100%). Coordinate math needs it in the
    // same tick as the event it converts, so no IPC round-trip here.
    factor: () => webFrame.getZoomFactor(),
    setPercent: percent => ipcRenderer.send('snxx:zoom:set-percent', percent),
    // Fires on every zoom change, including the Ctrl/Cmd +/-/0 shortcuts,
    // so the settings UI can stay in sync with the keyboard.
    onChanged: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:zoom:changed', listener)

      return () => ipcRenderer.removeListener('snxx:zoom:changed', listener)
    }
  },
  revealLogs: () => ipcRenderer.invoke('snxx:logs:reveal'),
  getRecentLogs: () => ipcRenderer.invoke('snxx:logs:recent'),
  // Fire-and-forget: persists a renderer error-boundary catch (with component
  // stack) to desktop.log so crashes survive the window (#79428).
  reportRendererError: report => ipcRenderer.send('snxx:logs:renderer-error', report),
  logLine: (line: string): void => ipcRenderer.send('snxx:logs:renderer-line', line),
  readDir: dirPath => ipcRenderer.invoke('snxx:fs:readDir', dirPath),
  gitRoot: startPath => ipcRenderer.invoke('snxx:fs:gitRoot', startPath),
  revealPath: targetPath => ipcRenderer.invoke('snxx:fs:reveal', targetPath),
  openDir: dirPath => ipcRenderer.invoke('snxx:fs:openDir', dirPath),
  desktopPluginsRoot: () => ipcRenderer.invoke('snxx:fs:desktopPluginsRoot'),
  reconcileDesktopPlugins: () => ipcRenderer.invoke('snxx:fs:reconcileDesktopPlugins'),
  logsRoot: (profile?: string) => ipcRenderer.invoke('snxx:fs:logsRoot', profile),
  renamePath: (targetPath, newName) => ipcRenderer.invoke('snxx:fs:rename', targetPath, newName),
  writeTextFile: (filePath, content) => ipcRenderer.invoke('snxx:fs:writeText', filePath, content),
  trashPath: targetPath => ipcRenderer.invoke('snxx:fs:trash', targetPath),
  git: {
    worktreeList: repoPath => ipcRenderer.invoke('snxx:git:worktreeList', repoPath),
    worktreeAdd: (repoPath, options) => ipcRenderer.invoke('snxx:git:worktreeAdd', repoPath, options),
    worktreeRemove: (repoPath, worktreePath, options) =>
      ipcRenderer.invoke('snxx:git:worktreeRemove', repoPath, worktreePath, options),
    branchSwitch: (repoPath, branch) => ipcRenderer.invoke('snxx:git:branchSwitch', repoPath, branch),
    branchList: repoPath => ipcRenderer.invoke('snxx:git:branchList', repoPath),
    baseBranchList: repoPath => ipcRenderer.invoke('snxx:git:baseBranchList', repoPath),
    repoStatus: repoPath => ipcRenderer.invoke('snxx:git:repoStatus', repoPath),
    fileDiff: (repoPath, filePath) => ipcRenderer.invoke('snxx:git:fileDiff', repoPath, filePath),
    scanRepos: (roots, options) => ipcRenderer.invoke('snxx:git:scanRepos', roots, options),
    review: {
      list: (repoPath, scope, baseRef) => ipcRenderer.invoke('snxx:git:review:list', repoPath, scope, baseRef),
      diff: (repoPath, filePath, scope, baseRef, staged) =>
        ipcRenderer.invoke('snxx:git:review:diff', repoPath, filePath, scope, baseRef, staged),
      stage: (repoPath, filePath) => ipcRenderer.invoke('snxx:git:review:stage', repoPath, filePath),
      unstage: (repoPath, filePath) => ipcRenderer.invoke('snxx:git:review:unstage', repoPath, filePath),
      revert: (repoPath, filePath) => ipcRenderer.invoke('snxx:git:review:revert', repoPath, filePath),
      revParse: (repoPath, ref) => ipcRenderer.invoke('snxx:git:review:revParse', repoPath, ref),
      commit: (repoPath, message, push) => ipcRenderer.invoke('snxx:git:review:commit', repoPath, message, push),
      commitContext: repoPath => ipcRenderer.invoke('snxx:git:review:commitContext', repoPath),
      push: repoPath => ipcRenderer.invoke('snxx:git:review:push', repoPath),
      shipInfo: repoPath => ipcRenderer.invoke('snxx:git:review:shipInfo', repoPath),
      prList: (repoPath, branches, numbers) =>
        ipcRenderer.invoke('snxx:git:review:prList', repoPath, branches, numbers),
      createPr: repoPath => ipcRenderer.invoke('snxx:git:review:createPr', repoPath)
    }
  },
  terminal: {
    attach: id => ipcRenderer.invoke('snxx:terminal:attach', id),
    cwd: id => ipcRenderer.invoke('snxx:terminal:cwd', id),
    dispose: id => ipcRenderer.invoke('snxx:terminal:dispose', id),
    resize: (id, size) => ipcRenderer.invoke('snxx:terminal:resize', id, size),
    start: options => ipcRenderer.invoke('snxx:terminal:start', options),
    write: (id, data) => ipcRenderer.invoke('snxx:terminal:write', id, data),
    onData: (id, callback) => {
      const channel = `snxx:terminal:${id}:data`
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on(channel, listener)

      return () => ipcRenderer.removeListener(channel, listener)
    },
    onExit: (id, callback) => {
      const channel = `snxx:terminal:${id}:exit`
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on(channel, listener)

      return () => ipcRenderer.removeListener(channel, listener)
    }
  },
  onClosePreviewRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('snxx:close-preview-requested', listener)

    return () => ipcRenderer.removeListener('snxx:close-preview-requested', listener)
  },
  onPreviewNav: callback => {
    const listener = (_event, command) => callback(command)
    ipcRenderer.on('snxx:preview-nav', listener)

    return () => ipcRenderer.removeListener('snxx:preview-nav', listener)
  },
  onOpenFolderRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('snxx:open-folder-requested', listener)

    return () => ipcRenderer.removeListener('snxx:open-folder-requested', listener)
  },
  onOpenUpdatesRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('snxx:open-updates', listener)

    return () => ipcRenderer.removeListener('snxx:open-updates', listener)
  },
  onDeepLink: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:deep-link', listener)

    return () => ipcRenderer.removeListener('snxx:deep-link', listener)
  },
  signalDeepLinkReady: () => ipcRenderer.invoke('snxx:deep-link-ready'),
  probePluginRepo: payload => ipcRenderer.invoke('snxx:plugin:probe', payload),
  installDesktopPlugin: payload => ipcRenderer.invoke('snxx:plugin:installDesktop', payload),
  removeDesktopPlugin: payload => ipcRenderer.invoke('snxx:plugin:removeDesktop', payload),
  onWindowStateChanged: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:window-state-changed', listener)

    return () => ipcRenderer.removeListener('snxx:window-state-changed', listener)
  },
  onFocusSession: callback => {
    const listener = (_event, sessionId) => callback(sessionId)
    ipcRenderer.on('snxx:focus-session', listener)

    return () => ipcRenderer.removeListener('snxx:focus-session', listener)
  },
  onNotificationAction: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:notification-action', listener)

    return () => ipcRenderer.removeListener('snxx:notification-action', listener)
  },
  onNotificationActivate: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:notification-activate', listener)

    return () => ipcRenderer.removeListener('snxx:notification-activate', listener)
  },
  onExternalOpenFailed: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:external-open-failed', listener)

    return () => ipcRenderer.removeListener('snxx:external-open-failed', listener)
  },
  onPreviewFileChanged: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:preview-file-changed', listener)

    return () => ipcRenderer.removeListener('snxx:preview-file-changed', listener)
  },
  onBackendExit: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:backend-exit', listener)

    return () => ipcRenderer.removeListener('snxx:backend-exit', listener)
  },
  // Soft gateway-mode apply finished tearing down the primary backend. Renderer
  // should wipe session lists + re-dial without a window reload.
  onConnectionApplied: callback => {
    const listener = () => callback()
    ipcRenderer.on('snxx:connection:applied', listener)

    return () => ipcRenderer.removeListener('snxx:connection:applied', listener)
  },
  onPowerResume: callback => {
    const listener = () => callback()
    ipcRenderer.on('snxx:power-resume', listener)

    return () => ipcRenderer.removeListener('snxx:power-resume', listener)
  },
  // AC ↔ battery transitions; renderers slow their backstop polls on battery.
  getOnBattery: () => ipcRenderer.invoke('snxx:power-battery:get'),
  onBatteryChanged: callback => {
    const listener = (_event, onBattery) => callback(Boolean(onBattery))
    ipcRenderer.on('snxx:power-battery', listener)

    return () => ipcRenderer.removeListener('snxx:power-battery', listener)
  },
  onBootProgress: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:boot-progress', listener)

    return () => ipcRenderer.removeListener('snxx:boot-progress', listener)
  },
  // First-launch bootstrap progress -- emitted by the install.ps1 stage
  // runner in main.ts (apps/desktop/electron/bootstrap-runner.ts).
  // Renderer's install overlay subscribes to live events and queries the
  // current snapshot via getBootstrapState() to recover after a devtools
  // reload mid-bootstrap.
  getBootstrapState: () => ipcRenderer.invoke('snxx:bootstrap:get'),
  probeLocalBackend: () => ipcRenderer.invoke('snxx:local-backend:probe'),
  continueBootstrapLocal: () => ipcRenderer.invoke('snxx:bootstrap:continue-local'),
  recycleBackend: profile => ipcRenderer.invoke('snxx:backend:recycle', profile),
  resetBootstrap: () => ipcRenderer.invoke('snxx:bootstrap:reset'),
  updateHold: {
    recheck: () => ipcRenderer.invoke('snxx:update-hold:recheck'),
    quit: () => ipcRenderer.invoke('snxx:update-hold:quit'),
    startAnyway: (request: { holdId: string; confirmed: true }) =>
      ipcRenderer.invoke('snxx:update-hold:start-anyway', request)
  },
  repairBootstrap: () => ipcRenderer.invoke('snxx:bootstrap:repair'),
  cancelBootstrap: () => ipcRenderer.invoke('snxx:bootstrap:cancel'),
  onBootstrapEvent: callback => {
    const listener = (_event, payload) => callback(payload)
    ipcRenderer.on('snxx:bootstrap:event', listener)

    return () => ipcRenderer.removeListener('snxx:bootstrap:event', listener)
  },
  getVersion: () => ipcRenderer.invoke('snxx:version'),
  relaunchApp: () => ipcRenderer.invoke('snxx:app:relaunch'),
  getMachineProfile: () => ipcRenderer.invoke('snxx:machine:profile'),
  getRemoteDisplayReason: () => ipcRenderer.invoke('snxx:get-remote-display-reason'),
  uninstall: {
    summary: () => ipcRenderer.invoke('snxx:uninstall:summary'),
    run: mode => ipcRenderer.invoke('snxx:uninstall:run', { mode }),
    openAppsSettings: () => ipcRenderer.invoke('snxx:uninstall:openAppsSettings')
  },
  updates: {
    check: opts => ipcRenderer.invoke('snxx:updates:check', opts),
    apply: opts => ipcRenderer.invoke('snxx:updates:apply', opts),
    setChannel: name => ipcRenderer.invoke('snxx:updates:channel:set', name),
    onProgress: callback => {
      const listener = (_event, payload) => callback(payload)
      ipcRenderer.on('snxx:updates:progress', listener)

      return () => ipcRenderer.removeListener('snxx:updates:progress', listener)
    },
    takePendingRun: () => ipcRenderer.invoke('snxx:updates:metric:take'),
    ackPendingRun: sent => ipcRenderer.invoke('snxx:updates:metric:ack', sent),
    onPendingRun: callback => {
      const listener = () => callback()
      ipcRenderer.on('snxx:updates:metric:pending', listener)

      return () => ipcRenderer.removeListener('snxx:updates:metric:pending', listener)
    }
  },
  desktopMetrics: {
    setEnabled: (on, profile) => ipcRenderer.invoke('snxx:desktop-metrics:set-enabled', on, profile),
    takeRendererCrashes: () => ipcRenderer.invoke('snxx:desktop-metrics:crash:take'),
    ackRendererCrashes: sent => ipcRenderer.invoke('snxx:desktop-metrics:crash:ack', sent)
  },
  themes: {
    fetchMarketplace: id => ipcRenderer.invoke('snxx:vscode-theme:fetch', id),
    searchMarketplace: query => ipcRenderer.invoke('snxx:vscode-theme:search', query)
  },
  // Find-in-page (Ctrl/Cmd+F): delegates to Electron's
  // webContents.findInPage on the IPC sender's window so a Cmd+F pressed
  // in a secondary session window searches THAT window, not the primary.
  // `onFoundInPage` returns the unsubscribe fn; the renderer wires it via
  // `initFindInPageListener` in store/find-in-page.ts and tears it down
  // when the FindBar unmounts.
  findInPage: (query, options) => ipcRenderer.invoke('snxx:find-in-page', query, options),
  stopFindInPage: () => ipcRenderer.invoke('snxx:stop-find-in-page'),
  onFoundInPage: callback => {
    const listener = (_event, result) => callback(result)
    ipcRenderer.on('snxx:found-in-page', listener)

    return () => ipcRenderer.removeListener('snxx:found-in-page', listener)
  },
  // Main-process `before-input-event` forwards Ctrl/Cmd+F here so renderer
  // can open the FindBar even when the GTK compositor has already grabbed
  // the chord at the windowing layer (#81727).
  onOpenFindBarRequested: callback => {
    const listener = () => callback()
    ipcRenderer.on('snxx:open-find-bar', listener)

    return () => ipcRenderer.removeListener('snxx:open-find-bar', listener)
  }
})

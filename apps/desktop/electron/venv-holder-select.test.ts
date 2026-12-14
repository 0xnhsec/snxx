import assert from 'node:assert/strict'

import { test } from 'vitest'

import { hasWindowsPathPrefix, isExternalVenvHolder, isSnxxOwnedVenvDaemon } from './venv-holder-select'

const SCRIPTS = 'C:\\Snxx\\venv\\Scripts'

test('matches the hindsight daemon shim (exe under venv Scripts + hindsight cmdline)', () => {
  assert.equal(
    isSnxxOwnedVenvDaemon(
      'C:\\Snxx\\venv\\Scripts\\pythonw.exe',
      'C:\\Snxx\\venv\\Scripts\\pythonw.exe -m hindsight_api.main --daemon --idle-timeout 300 --port 9177',
      SCRIPTS
    ),
    true
  )
})

test('Windows path prefix match is ordinal case-insensitive', () => {
  assert.equal(
    isSnxxOwnedVenvDaemon(
      'c:\\snxx\\venv\\scripts\\python.exe',
      'python.exe -m hindsight_api.main --daemon',
      'C:\\Snxx\\venv\\Scripts'
    ),
    true
  )
})

test('excludes external venv holders that are not the hindsight daemon', () => {
  // a user terminal running the snxx CLI from the venv — must NOT be killed
  assert.equal(isSnxxOwnedVenvDaemon('C:\\Snxx\\venv\\Scripts\\snxx.exe', 'snxx chat -q "hi"', SCRIPTS), false)
  // an unrelated python script using the venv interpreter
  assert.equal(
    isSnxxOwnedVenvDaemon('C:\\Snxx\\venv\\Scripts\\python.exe', 'python C:\\tools\\import.py', SCRIPTS),
    false
  )
})

test('excludes exes outside the venv even when the cmdline mentions hindsight', () => {
  assert.equal(
    isSnxxOwnedVenvDaemon('C:\\Other\\pythonw.exe', 'pythonw -m hindsight_api.main --daemon', SCRIPTS),
    false
  )
})

test('prefix boundary: sibling dirs (ScriptsX) do not match', () => {
  assert.equal(hasWindowsPathPrefix('C:\\Snxx\\venv\\ScriptsX\\python.exe', SCRIPTS), false)
  assert.equal(hasWindowsPathPrefix('C:\\Snxx\\venv\\Scripts\\python.exe', SCRIPTS), true)
})

test('null/undefined fields never match', () => {
  assert.equal(isSnxxOwnedVenvDaemon(null, 'x', SCRIPTS), false)
  assert.equal(isSnxxOwnedVenvDaemon('C:\\Snxx\\venv\\Scripts\\pythonw.exe', null, SCRIPTS), false)
  assert.equal(isSnxxOwnedVenvDaemon(undefined, undefined, SCRIPTS), false)
})

// --- isExternalVenvHolder (#62311) ------------------------------------------

test('matches the autostart gateway shim (snxx.exe under venv Scripts)', () => {
  assert.equal(
    isExternalVenvHolder(
      'C:\\Snxx\\venv\\Scripts\\snxx.exe',
      '"C:\\Snxx\\venv\\Scripts\\snxx.exe" gateway run --external-supervisor',
      SCRIPTS
    ),
    true
  )
})

test('matches the dashboard scheduled task (python -m snxx_cli / -m snxx)', () => {
  assert.equal(
    isExternalVenvHolder(
      'C:\\Snxx\\venv\\Scripts\\python.exe',
      '"C:\\Snxx\\venv\\Scripts\\python.exe" -m snxx_cli.main dashboard',
      SCRIPTS
    ),
    true
  )
  assert.equal(
    isExternalVenvHolder('C:\\Snxx\\venv\\Scripts\\pythonw.exe', 'pythonw.exe -m snxx serve', SCRIPTS),
    true
  )
})

test('never matches an unrelated process that merely borrows the venv interpreter', () => {
  // a user's own script running on the venv python — NOT Snxx, must NOT be killed
  assert.equal(
    isExternalVenvHolder('C:\\Snxx\\venv\\Scripts\\python.exe', 'python C:\\tools\\import.py', SCRIPTS),
    false
  )
  // hindsight daemon is selected by isSnxxOwnedVenvDaemon, not here
  assert.equal(
    isExternalVenvHolder('C:\\Snxx\\venv\\Scripts\\pythonw.exe', 'pythonw -m hindsight_api.main --daemon', SCRIPTS),
    false
  )
})

test('never matches a process outside the venv, even with snxx in the cmdline', () => {
  // an editor / shell whose command line mentions the install root (#62445 regression guard)
  assert.equal(
    isExternalVenvHolder('C:\\Windows\\System32\\cmd.exe', 'cmd /c cd C:\\Snxx\\venv\\Scripts && dir', SCRIPTS),
    false
  )
  assert.equal(isExternalVenvHolder('C:\\Other\\snxx.exe', 'snxx gateway run', SCRIPTS), false)
})

test('sibling-dir and boundary safety for the external selector', () => {
  assert.equal(isExternalVenvHolder('C:\\Snxx\\venv\\ScriptsX\\snxx.exe', 'snxx gateway run', SCRIPTS), false)
  assert.equal(isExternalVenvHolder(null, 'snxx gateway run', SCRIPTS), false)
  assert.equal(isExternalVenvHolder('C:\\Snxx\\venv\\Scripts\\snxx.exe', null, SCRIPTS), false)
})

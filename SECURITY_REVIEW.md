# CMT Asset Manager 1.1.5 — security review and release notes

Reviewed December 12, 2026. This is a source review and targeted adversarial
validation of the local Windows desktop application, not an independent audit,
a Daybreak scan, an exhaustive penetration test or a guarantee of no vulnerabilities.
No real inventory, production accounts or publisher credentials were accessed.

## Release status

Do not publish the earlier 1.1.4 build. This package requires a fresh signed
Windows build and the Windows acceptance checklist. Source checks pass, but
Windows packaging, the new Qt engine and native recovery dialogs still require
verification on the publisher's PC. The build includes two embedded desktop
checks, normal and software rendering, and stops when either fails.

## Confirmed issues and changes

| Finding | Original exposure | Resolution in 1.1.5 |
|---|---|---|
| Username-only administrator password reset | High: local caller could reset a known administrator without any secret, reactivate it and invalidate sessions | Both native/CLI and web recovery require a 256-bit random saved secret code. Code hashes only are stored; codes are single use, cannot reactivate disabled admins and revoke sessions on successful use. |
| Archived attachment access by ID | Medium: standard/read-only accounts could retrieve archived files; standard accounts could remove their metadata despite archive access being admin-only | File download, preview and deletion check the parent asset's archive state and the caller's role. Active assets remain intentionally shared. |
| Username rotation defeats login account throttle | Medium: attackers could continue guessing across many usernames | Retain five-failure per-account throttle and add a persistent 50-failure global bucket with a five-minute cooldown. Keys cannot collide with valid usernames. |
| Password reauthentication lacked throttling | Medium: an authenticated session could repeatedly guess the current password | Shared persistent five-failure reauthentication throttle for password changes, recovery-code generation and restore confirmation. |
| Body-size checks depended on Content-Length | Medium availability risk: unknown-length/chunked bodies could bypass the declared-size check | ASGI byte counting enforces route-specific limits, even without Content-Length. Multipart operations authorize before parsing uploads. |
| First administrator creation lacked an owner launch secret | Local first-run takeover opportunity for another loopback client | Desktop generates a per-launch secret, injects it only into its local main-frame script context, and setup requires that secret. It is not returned by public HTTP state/pages. |
| Older native image/browser libraries | Vendor advisories affect versions pinned in earlier releases; actual exploitability depends on decoder/features and supplied content | Update Pillow 12.3.0 to 13.0.0 and PySide6 6.11.2 to 6.12.1. Restrict Pillow decoding to JPEG, PNG, GIF and WebP. Disable unneeded WebGL; retain Chromium sandbox and external-request/file restrictions. |

## Additional hardening

- Restore rejects SQLite triggers and views before accessing imported data;
  normal runtime and restore connections use trusted_schema=OFF. SQL identifiers
  in restore checks come from a fixed table list, not request values.
- Recovery hashes are excluded from exported backups and removed on restore.
  Restoring an old backup cannot re-enable a previously used code via that
  restore operation. Safety copies/local database files remain sensitive.
- Password change, admin password reset, demotion, deactivation, deletion and
  explicit code replacement invalidate the affected code.
- Recovery is blocked during a staged restore to avoid a misleading successful
  reset immediately being overwritten by the pending database.
- Disable proxy-header trust on the loopback-only server.
- Defensive validation of UI appearance values before native styling.
- Publisher builds audit the actual installed Python dependency versions against
  OSV before packaging/signing. A matching advisory, incomplete response or
  unavailable service blocks the build. This is additional to vendor review,
  not a replacement for auditing Qt/Chromium and native bundled libraries.

- Source release archives exclude common credential/key formats, environment
  files, local databases and nested ZIP backups as well as build/data folders.

## Requested vulnerability classes

| Area | Evidence and outcome | Limits |
|---|---|---|
| SQL injection | Reviewed runtime query sites; request values use placeholders. Tested quote/SQL payloads in login and asset records, invalid ID expressions and table preservation. No SQLi found in reviewed routes. | Restored SQLite databases require their own schema checks; those were tightened. |
| Stored/reflected XSS | Reviewed HTML/attribute interpolation, escaping, numeric file links and toast/error textContent. Ran actual equipment/header rendering functions with image, SVG and script payloads; markup remained escaped. CSP disallows inline application scripts. | Node string-rendering checks are not a full browser DOM pentest. Native UI checks still run on Windows. |
| Remote code execution | No application HTTP input-to-shell/eval/exec, unsafe deserialization or SQLite extension-loading route found. Uploads reject EXE, script, HTML and SVG suffixes and randomize stored names. Native library advisories were reviewed and pins updated. | Cannot exclude undiscovered native decoder vulnerabilities. Ordinary PDF/Office documents must still be treated as untrusted. |
| IDOR / authorization | Role tests exercise admin routes, readonly writes, user management, sessions, preferences and archived file access. Archived-file bypass fixed. | This is one shared inventory. Assignment to a person is not an ownership/tenant permission boundary. |
| Brute force | Persistent tests cover five bad passwords, username rotation, recovery attempts and current-password reauthentication; no username-only recovery remains. | Cooldowns can be used for temporary denial of service; they are not protection from malware or filesystem access. |
| CSRF / DNS rebinding | Strict host allowlist, Origin/fetch-site validation, per-session CSRF, HttpOnly/SameSite cookies; hostile hosts, wrong ports, null origins, cross-site flags and missing CSRF tested. Setup now has a launch secret. | Local HTTP is not encrypted transport. Do not expose this server on a LAN. |
| Upload / traversal / restore | Filename normalization, randomized stored names, extension and photo-header restrictions, request/file limits, bounded previews, ZIP path rejection and SQLite trigger rejection tested. | No antivirus/content-disarm system is included. No claim that an accepted document is malware-free. |
| Sessions | Hashed random tokens, idle and absolute expiry, role/deactivation checks and revocation on reset/change tested. Backups omit sessions. | Local profile owner controls files and process memory. |
| Spreadsheet injection | CSV formula-prefix escaping and XLSX string cells reviewed and exercised by the existing integration suite. | A user can deliberately remove CSV protection when opening/editing an export. |

## Validation completed here

- 61 Python source tests passed, including 21 new adversarial/security checks.
- Tests used Pillow 13.0.0 from an isolated dependency folder.
- Source launcher smoke check passed over actual loopback HTTP: setup, login,
  resources, assignment, upload/photo/PDF, export, backup, restart and restore.
- JavaScript syntax check passed. Actual equipment/header rendering escaped
  stored HTML payloads in the Node VM check (tests/check_ui_security.cjs).
- Bandit scanned runtime Python files. One low-severity B406 flag was reviewed:
  xml.sax.saxutils.escape is used only to encode output XML for XLSX; no XML
  parser consumes user XML here. It is a false positive, retained in the raw
  scan report rather than silently suppressed.
- OSV lookup for 17 updated direct runtime pins returned no matching advisories.
  Earlier Pillow 12.3.0 returned 62 advisory records, including aliases of the
  same issues; that is not 62 demonstrated exploitable paths in this app.
- Vendor Qt advisories were checked separately because PyPI indexing alone did
  not identify the engine's known issues. New pinned versions are not proof
  that all native components are free of known or unknown vulnerabilities.
- Full native Windows build, frozen-binary checks, new Qt PDF/graphics behavior,
  installed EXE/uninstaller signatures and upgrade/manual recovery are pending.
- The publisher must also review its exact Python patch release and bundled
  SQLite/OpenSSL/native component versions before distribution; PyPI OSV
  results do not attest those components. BUILD_INFO.json now inventories
  SQLite/OpenSSL/PySide/Pillow versions to make that review possible.

## Recovery setup after upgrading

1. Back up inventory and close the old app. Build/sign/install 1.1.5 in a fresh
   build folder using the existing publisher tools and signing account.
2. Sign in with your existing password. Open Workspace / My account /
   Generate or replace recovery code. Confirm your current password.
3. Store the code outside this PC in a password manager or a secure printed
   copy. It is shown once; keep it apart from inventory/backups.
4. Test recovery on disposable inventory, not your only production copy. Both
   Forgot password? and the Start-menu recovery shortcut require that code.
5. After using a code or changing/restoring passwords, sign in and generate a
   new code. If both password and code are lost, use another authenticated
   administrator. No code can be extracted from its stored hash.

## Windows trust boundary — material limitation

The owner of the Windows profile can modify its SQLite/database and program
files, read its process memory or run an older vulnerable CMT binary against
those files. The application login cannot prevent that. Keeping a recovery
secret removes the supported password bypass; it does not turn a locally
writable database into isolation from that OS account. No database encryption,
anti-tamper boundary or separate privileged service is provided. Do not share
that Windows login with someone who must not control its inventory. Do not
publicly distribute old builds. For an IT-team server, separate authenticated
clients from a service-owned database and implement a different deployment
and threat model before permitting remote access.

## Source references checked

- OWASP recovery guidance: https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html
- Pillow 13.0.0 security changes: https://github.com/python-pillow/Pillow/blob/main/docs/releasenotes/13.0.0.rst
- Example native decoder advisory (conditional on format/dependencies): https://github.com/python-pillow/Pillow/security/advisories/GHSA-5x8w-8jj5-q52h
- Qt advisory index: https://www.qt.io/security-advisories
- Qt WebEngine advisory: https://www.qt.io/blog/security-advisory-chrome-155-0-8059-40-webengine
- OSV API: https://google.github.io/osv.dev/api/

Advisory results are time-specific. Review new advisories before each public
release. No Daybreak tool or account was connected or used in this session.

## Follow-up: version 1.1.6 recovery-dialog correction

The 1.1.5 code-generation response worked, but the password dialog's queued
close event could clear the replacement code dialog. This was reproduced by
a failing event-order regression check, then corrected by ignoring close
events while the shared dialog is open and resetting the old dialog marker
before opening new content. Secret clearing after an actual close is retained.
The code-display function also rejects missing or malformed code responses.
The native desktop check now generates a replacement code through the real
form, waits for delayed events and checks for the complete 43-character code.

The corrected build remains pending Windows native validation. Generate a
replacement recovery code after upgrading; the new code invalidates the one
that was generated but not displayed. All prior security changes are retained.

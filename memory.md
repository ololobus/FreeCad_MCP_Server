# Projektgedaechtnis: FreeCAD MCP

Zuletzt aktualisiert: 2026-11-22 (Release 1.1.2 vorbereitet, Linux getestet; W4 offen).
Plan und Arbeitsregeln: [AGENTS.md](AGENTS.md). Bisheriger Audit: [docs/AUDIT.md](docs/AUDIT.md).

## Security-hardening fork (2026-12-27, feature/security-hardening)

- Base: upstream a30e279; plan committed as 9b8ae9e in docs/SECURITY_HARDENING.md.
- Initial implementation: explicit startup, mandatory shared token, configured numeric IPv4 loopback, bounded HTTP reads, explicit RPC methods and operation allowlist, removal of raw-Python RPC/MCP, disabled BIM/FEM/CAM registrations and runtime probes, workspace file policy and non-clobber legacy exports, default destructive approval, API handshake, install source identity including startup scripts, safer installer staging, audit workflow, and dedicated setup/security documentation.
- Verification on macOS, Python 3.12.11: 17/17 dedicated security tests pass (including mocked production HTTP handler), 118 tests reported by full host discovery; 8 errors due to missing mcp/pydantic, 12 skips (local socket bind unavailable and Linux-only launcher cases), no assertion failures. All 100 Python files parsed using ast.parse; git diff --check clean. The full suite is NOT green; SDK-dependent changes remain unverified. No dependency audit, Ruff, real authenticated socket, GUI approval or isolated native FreeCAD smoke result. The new tests/hardened_smoke.py is prepared but not executed.
- Next: install audited locked runtime wheels in a disposable environment, run pip-audit and complete host/runtimes tests, adjust any remaining historical gates, then run isolated native smoke and interactive approval tests. Do not install the addon into the normal profile, connect it to an assistant, or release yet. No push or live FreeCAD restart performed.
- Scope boundary: trusted source/dependencies and CAD input only; path checks and shared token are not OS sandboxing or cryptographic server identity. Native parsing, recomputation and same-user compromise remain outside the protection.


### Follow-up validation (2026-12-27)

- Manual advisory review identified GHSA-wwwj-544w-g5v6 in the original lock. Updated HTTPX2 and HTTPCore2 to 2.18.2 with PyPI-checked hashes; host Python minimum 3.11. The lock was updated narrowly, not fully regenerated; exact binary-only offline install resolved 36 packages but failed at missing cached cryptography 50.0.2.
- Diagnostic environment (Python 3.14.4, MCP 2.3.0, HTTPX2/HTTPCore2 2.18.2, six other transitive version differences): final host discovery **Ran 202 tests, OK (skipped=12)** in 7.791 s. Actual SDK stdio initialization/tool discovery passed (225 tools). uv pip check passed (36 packages), 1,626 hashed RECORD entries verified. Fixed duplicate stale Bridge API version in app.py and migrated old test expectations.
- Native FreeCAD 26.3.0 macOS console gate passed with real dispatcher: sketch, two boxes, grounded revolute assembly (1 DOF, solver code 0), STL, native FCStd save and dispatcher reopen, forbidden operation/file policy checks. GUI-only save/close success not tested. Added eight-path temporary profile preflight after observing that FREECAD_USER_DATA alone leaves real home/cache/config paths. The actual GUI bridge and confirmation gates remain unexecuted (sandbox denies loopback bind).
- macOS signing check inconclusive: installed FreeCAD fails signature verification, but the sandbox also fails trust checks for system binaries and Gatekeeper returns an internal error. Repeat in normal Terminal before use; no modification to application. All 110 Python sources parsed, git diff --check passed.
- Updated CI minimum Python, host gates on fork branch pushes and on-demand Windows hardened GUI smoke (not run remotely). Full pip-audit/Ruff, exact lock install and regeneration, build/CI dependencies, real GUI/MCP-to-RPC/confirmation and historical gate migration remain open. See [validation](docs/SECURITY_VALIDATION.md) for reproducibility and exact diagnostic differences. No push, release, addon installation or live-session restart; remain on the feature branch.


### Fork PR #1 CI follow-up (2026-12-27)

- User opened [fork PR #1](https://github.com/ololobus/FreeCad_MCP_Server/pull/1) with the three reviewed commits, head `0d14e46`.
- At inspection, both the push and PR dependency-audit workflows report success on Ubuntu and Windows for Python 3.11–3.14 (eight jobs each), with four macOS jobs each queued. Do not treat the incomplete matrix as a full pass.
- Host test workflow [run 52180369055](https://github.com/ololobus/FreeCad_MCP_Server/actions/runs/52180369055) failed before any jobs ran: YAML syntax at line 36 (plain scalar contains `: ` after `--only-binary=:all:`). Converted the command to a YAML block scalar without changing install flags. Ruby/Psych syntax parsing of all five workflows passed. GitHub rerun, host tests, CodeQL, macOS audit and GUI gate still pending verification. No merge or push performed by the assistant.


### Ruff follow-up (2026-12-27)

- Push workflow [52180834866](https://github.com/ololobus/FreeCad_MCP_Server/actions/runs/52180834866) for head `111a4d0` reached the jobs; wheel build and unpinned MCP 2.x host tests passed, Ruff exited 1. GitHub requires sign-in for detailed logs; the exact diagnostics could not be retrieved. Ruff 0.17.8 is absent from the local offline cache.
- Removed the pre-import `ROOT` assignment from two locally identified potential E402 sites (`test_auth.py`, `test_security_hardening.py`) while retaining checkout-specific sys.path setup. Use GitHub output format for Ruff to surface future diagnostics as annotations; all configured rules and failure conditions are unchanged.
- Diagnostic host suite: Ran 202 tests, OK (skipped=12), 8.281 s. Workflow YAML syntax checks and git diff --check passed. Ruff was initially unavailable. After the user installed the exact CI version, Ruff 0.17.8 on eae41c3 returned `All checks passed!` (exit 0) for src, freecad_addon, tests and scripts. Remote CI rerun still needs verification. No push or merge performed by the assistant.


### Single Python CI policy (2026-12-29)

- User requested one supported Python and no hosted macOS runs after repeated runner acquisition failures. Chose 3.14.x (already tested locally); tracked .python-version, package range >=3.14,<3.15, setup-python version-file in host/lint/latest-SDK/wheel/audit/on-demand GUI workflows. Native FreeCAD embedded Python unchanged.
- Reduced host matrix from 6 to 2 jobs and dependency audit matrix from 12 to 2 (Linux/Windows). PR-triggered checks no longer duplicate feature-branch pushes; concurrency cancels stale runs for same event/ref. Main, weekly audit, manual gates, CodeQL, Ruff, wheel and latest-SDK checks retained. Host CI uses uv 0.13.13 with exact hash/binary-only sync, uv pip check and offline no-project execution. Added scripts/check_local.sh for local macOS/Linux audit, exact sync, host tests and lint; no automatic FreeCAD launch. Lock pins/hashes unchanged; updated regeneration command only.
- Validation: uv created temporary Python 3.14.4 venv from version file; diagnostic environment uv pip check passed (36 packages), 203 host tests reported OK (12 skips, 8.629 s), Ruff 0.17.8 clean, all five YAML workflows parsed, shell syntax and git diff --check passed. Exact lock sync resolved 36 packages but failed on missing cached typer 0.29.2; local full audit/script and new CI matrix not run. Old PR eae41c3 completed Linux/Windows results green, macOS queued/failure infrastructure (see SECURITY_VALIDATION.md). Next: push, verify new matrix, run local gate in normal network-enabled terminal, then dedicated GUI verification. No normal FreeCAD modifications or push by assistant.


## Release-Pruefung c06b9e7 (2026-12-27, Windows)

- `release_check.py` mit 1.1.4 und 26.3.0: 39 PASS, 0 FAIL, 1 SKIP (Ruff nicht in der venv, separat ohne Befund). Stage 12 je 66/66, native je 140, Smoke je 9/9.
- WSL-Wrapper noch nie ausgefuehrt.

## Nach 2.1.0, Schritt 1 "Sehen" (2026-12-27)

- Reihenfolge 1 Sehen, 2 Aufgabensammlung, 3 Assembly-Gelenke, 4 Absichts-Tools, 5 Normteile (Benutzer bestaetigt). Immer gegen
  `docs/Analyse_FreeCAD_MCP_2026-12-27.md` (nur lokal, nie committen) pruefen, was offen ist.
- `capture_view`: `direction`, `section`, `objects`, `page_name` (Zeichnen in `freecad_ai_bridge/render.py`). Erkenntnisse: Flaechenfarben als 3-Tupel
  (Alpha 0 ist in 1.1 durchsichtig); Zeichnungsrahmen nur bei geoeffneter Seitenansicht; Ursprungsebenen aus `App::Part` sind "sichtbar" und unendlich.
- Geprueft (Windows): Hosttests, Ruff, native Suite je 141 auf 1.1.4 und 26.3.0. Stage 12 und Linux/WSL mit diesem Stand nicht gelaufen.
- Naechstes: Schritt 2 Aufgabensammlung.

## Nach 2.1.0: Analyse, Release-Skript, Aufteilung (2026-12-27)

- Analyse (Staerken/Schwaechen/Nutzung) an den Benutzer geliefert (ausserhalb des Repos). Auftrag: Punkte 1 (Release-Skript), 2 (Objektarten-Test), 5 (Entschlacken).
- Umgesetzt, siehe CHANGELOG. Neue Tools kuenftig in `src/freecad_mcp/tools/<bereich>.py`; `server.py` reicht alle Namen durch.
- `.gitattributes` (LF fuer `*.sh`) auf Benutzerfreigabe angelegt.

## Nach 2.0.0: FEM-Ergebnisansicht (2026-12-27, Branch `v2`, nicht committet)

- `fem_show_results` (M41) umgesetzt; `stage15b/c/d` auf 1.1.4 und 26.3.0 (Windows) gruen. Offen: Linux, Stage 12, Release (vermutlich 2.1.0, nur auf Auftrag).
- Gefunden und behoben: `list_objects`/`list_objects_page` scheiterten bei Dokumenten mit FEM-Netz (auch 2.0.0). Kandidat fuer ein Patch-Release.
- **Veroeffentlicht:** 2.1.0 (2f8a007, Tag `v2.1.0`), GitHub-Release mit Wheel, sdist, SHA256SUMS; GitHub `test`, `codeql`, `freecad-smoke` gruen. Offen: PyPI (Benutzer).
- Release 2.1.0: Windows und Linux/WSL2, 1.1.4 und 26.3.0 gruen (Stage 12 66/66, native 139/139, 16 Gates, Smoke 9/9 Windows).
- Regressionslauf 2026-12-27: Windows, 1.1.4 und 26.3.0: native Suite 139/139, Stage 12 parallel 33/33 (1 Durchlauf), 16 Gates gruen (stage15b nach Korrektur der erwarteten Toolzahl im Gate), Smoke 9/9, Hosttests 193, Ruff. Linux nicht gelaufen.
- Lokale Installation am 2026-12-27 auf 2.0.0 (d9f8554, Addon 1.0.0 in v1-1 und v26-3; altes Addon in `%USERPROFILE%\FreecadAIBridge-0.12.0-Backup`).
- BIM B16-Zaun und B19 als `bim_create_specialist` umgesetzt, `stage14a` 1.1.4/26.3.0 gruen.
- Auftrag 2026-12-27: erst FEM, dann BIM (Zaun, B19), danach alles noch auf 1.x Stehende auf 2.0 umstellen.

## Version 2.0, V2e: Release 2.0.0 (2026-12-27)

- **Veroeffentlicht:** `main` auf 0200d4f, Tag `v2.0.0`, GitHub-Release mit Wheel, sdist, SHA256SUMS; GitHub `test`, `codeql`, `freecad-smoke` auf 0200d4f gruen.
  Offen: PyPI (Benutzer; vorher `twine check`, hier nicht installiert). Lokales `main` im Hauptordner steht noch auf 4d5d0f9: `git pull` erst zusammen mit dem Addon-Update.
- Version 2.0.0, Migrationsanleitung (README EN/DE, `docs/RELEASE_2.0.0.md`), `docs/CONTRACTS.md`/`USER_GUIDE.md` auf 2.0; README-Beispiel auf 1.1.4 und 26.3.0 durchgespielt.
- Pruefung: Windows und Linux/WSL2, je 1.1.4/26.3.0: Stage 12 (2 Durchgaenge) 66/66, native 139/139, 16 Gates; Windows `freecad-smoke` lokal 9/9. Nicht gelaufen: `stagec7d_mouse`.
- Korrektur zu V2d: die native Suite dort lief gegen das installierte 0.12.0-Addon. Ein eigenes Testmakro muss die beim FreeCAD-Start geladenen `freecad_ai_bridge`-Module
  entfernen (wie `tests/start_bridge.FCMacro`) und den Ladepfad pruefen.
- Testfehler nach dem Release behoben (2026-12-27): `tests/freecad_process.py` beendet unter Linux die ganze Prozessgruppe (vorher blieb FreeCAD 1.1.4 hinter `AppRun` auf dem Port).
  Neue Laeufer, die FreeCAD starten, `freecad_process.start`/`stop` verwenden. Naechstes laut Benutzer: BIM, FEM usw., danach Worktree/Branch `v2` entfernen.
- Benutzerentscheidung 2026-12-26: BIM, FEM und die uebrigen offenen Punkte sowie das Loeschen von Worktree/Branch `v2` erst nach Release 2.0.0.

## Version 2.0, V2d: Pflicht-Dokument, Bridge-API 1.0.0 (2026-12-26, Branch `v2`, umgesetzt und unter Windows geprueft, nicht freigegeben)

- Host: `doc_name` ueberall Pflicht (`server.py`, `schema.py`), `save_document`/`close_document` uebersetzen auf `name`. Addon: `gui_executor.py` lehnt fehlendes Dokument mit `document_required` ab; `contracts.py` 2.0/1.0.0.
- **Nachweis (eigene Instanzen, 1.1.4 und 26.3.0, Windows):** Ruff sauber, Hosttests gruen; native Suite 139/139; Stage 12 `--passes 1` 33/33 (24 im Hauptlauf, 9 nachgeholt, nachdem zwei Gates ihre
  absichtlichen Aufrufe ohne Dokument mit `document_omitted` kennzeichnen); 16 weitere Gates; `ci_freecad_smoke` 9/9; Mischpaare 1.x-Host/neues Addon und neuer Host/0.12.0-Addon (eigenes Probeskript, nicht im Repository).
- **Nicht gelaufen:** `stagec7d_mouse` (braucht Bedienung), Linux, zweiter Durchgang.
- **Naechster Einstieg (nur auf Auftrag):** V2d committen, dann V2e (Doku, READMEs, Release 2.0.0).

## Version 2.0, V2c: einheitliches Ergebnisformat (2026-12-26, Branch `v2`, umgesetzt und unter Windows geprueft, nicht freigegeben)

- Neu `src/freecad_mcp/contracts.py` (Umschlag 2.0, `success`, `contract_failure`, `tool_result`); `server.py` und `schema.py` umgestellt, Addon und Bridge-API 0.12.0 unveraendert.
  `tests/test_deprecation_v2a.py` heisst jetzt `tests/test_envelope.py`. Neue Umgebungsvariable `FREECAD_GATE_FIELD_LOG` (protokolliert die Antwortfelder).
- **Nachweis (eigene Instanzen, 1.1.4 und 26.3.0, Windows):** Ruff sauber, Hosttests gruen; Stage 12 `--workers 3 --passes 1` je 33/33, 16 weitere Gates je Version PASS.
  Feldabgleich: 115 von 117 Tools live gesehen; nicht gesehen `export_obj`, `part_surface`, `partdesign_shapebinder`.
- **Nicht gelaufen:** native Suite (Addon unveraendert), `stagec7d_mouse`, Linux, `freecad-smoke`, zweiter Durchgang.
- V2c und V2d werden nur zusammen freigegeben; `main` bleibt bis dahin auf 1.x. Gearbeitet wird in `.claude/worktrees/v2` (`PYTHONPATH` auf dessen `src` setzen, die venv zeigt auf `main`).
- **Naechster Einstieg:** V2d auf Branch `v2`.

## Version 2.0, V2b: Testgates vorbereitet (2026-12-26, umgesetzt und unter Windows geprueft, nur Tests)

- Neu `tests/gate_client.py` (Lesen beider Formate, `GateSession` verweigert Aufrufe ohne Dokument, `document_omitted`, `FREECAD_GATE_SIMULATE_V2=1`) und `tests/test_gate_client.py`;
  umgestellt: `mcp_smoke.py`, `stage12c_operations.py` (gemeinsamer Client `Mcp`), Opt-in-Gates, `stagea1`-`a3`, `stagec7d_approval`, `test_tool_contracts.py`, eine Zeile in `freecad_integration.py`.
- **Nachweis (eigene Instanzen, 1.1.4 und 26.3.0):** Host 182/182, Ruff sauber; Stage 12 `--workers 3 --passes 1` 33/33 (1573 s / 2269 s), danach wegen einer Testkorrektur
  `draft` und `stage12b_draft` je Version wiederholt; native Suite 139/139 (auf 1.1.4 vor der letzten Zeilenaenderung, der geaenderte Test einzeln wiederholt);
  elf Opt-in-Gates, `stagea1`-`a3`, `stagec7d_approval`, `stage12c_operations` gruen.
- Nachgebildetes 2.0-Format auf 1.1.4: Stage 12 33/33 (29 im Gesamtlauf, die uebrigen nach der Korrektur), 14 von 15 weiteren Gates; `stagea2_locks` erwartet den echten Code `document_locked`.
- **Nicht gelaufen:** `stagec7d_mouse` (braucht Bedienung), Linux, `freecad-smoke`, zweiter Durchgang.
- `stage12c_operations` braucht `FREECAD_12C_OLD_PYTHON` (venv mit `mcp<2`, geprueft mit 1.30.0). Kein `FREECAD_MCP_PORT` in der Umgebung setzen: Es ueberschreibt den Port jeder Testinstanz.
  Eigene MCP-Proben immer mit eigenem Port starten; ohne Angabe gilt 9875, also die Sitzung des Benutzers.
- **Naechster Einstieg (nur auf Auftrag):** V2c auf eigenem Branch (Restliste in docs/V2_CONTRACT.md, "Stand V2b") oder Release 1.11.0.

## Version 2.0, V2a: Warnung bei fehlendem Dokument (2026-12-26, umgesetzt und unter Windows geprueft, keine Versionsaenderung)

- Code nur im Host: `schema.py` (`DOCUMENT_FALLBACK_TOOLS`, `with_deprecation_warning`, `deprecations_report`, Aufruf in `_serialized`), `get_capabilities.deprecations` in `server.py`.
  120 Tools; `list_objects` und `screenshot` warnen in einem zweiten Textblock. Vertrag: docs/CONTRACTS.md. Addon und Bridge-API 0.12.0 unveraendert.
- **Nachweis (eigene Instanzen):** Host 174/174 (neu `tests/test_deprecation_v2a.py`), Ruff 0.17.8 sauber; Stage 12 `--workers 2 --passes 1`, beide Versionen gleichzeitig:
  1.1.4 33/33 (2115 s), 26.3.0 33/33 (2897 s); MCP-Probe der Warnung (Objekt, Liste, Bild, Speichern, Fehler) auf beiden.
- **Nicht gelaufen:** native Suite (Addon unveraendert), Opt-in-Gates, Linux, `freecad-smoke`, zweiter Durchgang.
- 1.11.0 ist nicht vorbereitet; die Texte nennen `since: 1.11.0`. Wird die Version anders vergeben, `deprecations_report` anpassen.
- `inspect_object` gibt fuer manche Eigenschaften Text mit Speicheradressen aus (`<Solid object at ...>`): beim Vergleich 1.x gegen 2.0 in V2c maskieren.
- **Naechster Einstieg (nur auf Auftrag):** V2b (Gates: gemeinsame Hilfsfunktion, `doc_name` ueberall) oder Release 1.11.0.

## Version 2.0: Vertrag bestaetigt (2026-12-26, nur Planung)

- Vertrag [docs/V2_CONTRACT.md](docs/V2_CONTRACT.md): einheitliches Ergebnisformat und Pflicht-`doc_name`, Brueche je Tool, Migration, Teilstufen V2a-V2e. **Entscheidungen V1-V10 am 2026-12-26 vom Benutzer wie empfohlen bestaetigt.**
- Neu gezaehlt auf `86a41e9` aus der Tool-Registrierung (Regel und Skript im Vertrag): 275 Tools, 127 nicht strukturiert, bei 119 davon darf `doc_name` fehlen
  (dazu `save_document` mit `name`, also 120). Alle liegen in core, sketch, part und partdesign. Die alte Zahl 126 war schon am 2026-12-24 um eins zu niedrig.
- Wichtigster Befund: Die 127 Tools melden Fehler mit `isError=true` ohne Code, die 148 strukturierten mit `isError=false`. Entscheidung V1: ueberall `isError=true` und Umschlag.
- Offene Pull Requests und Issues am 2026-12-26: keine. Nicht geprueft: die Feldlisten je Tool gegen echte Antworten (aus dem Quelltext abgeleitet, Abnahme in V2c); FreeCAD lief nicht.

## Aeltere Eintraege

Stand bis 2.0 (Releases bis 1.10.1, Stufenprotokolle 1-15, Modellauftraege): [docs/archive/memory_bis_2026-12-25.md](docs/archive/memory_bis_2026-12-25.md). Neue Eintraege kommen weiter hierher, oben.

## Umgebung und Installation

- Workspace: `D:/Proj/FreeCad/FreeCad_MCP_Server`.
- Verifiziert mit FreeCAD 1.1 unter Windows und MCP-Host Python 3.10.
- FreeCAD-Programm: `C:/Program Files/FreeCAD 1.1/bin/freecad.exe` (seit 2026-11-10
  Version 1.1.4; 1.1.1 deinstalliert). MCP-SDK venv 1.30.0, pyproject `>=1.30.0,<2`.
- Installiertes Addon beim letzten Abgleich:
  `%APPDATA%/FreeCAD/v1-1/Mod/FreecadAIBridge`.
- Vor Update wurde gesichert nach:
  `%APPDATA%/FreeCAD/v1-1/FreecadAIBridge_Backup_20260915_231952`.
- Alle elf installierten Python-Dateien stimmten beim letzten Hashvergleich
  mit dem Workspace ueberein. Kein Nachweis fuer den aktuellen geladenen Code.
- `tests/start_bridge.FCMacro` startet eine workspace-basierte Bridge auf
  Port 9876 in einer separaten FreeCAD-Instanz. Standardinstallation: Port 9875.
- Letzte Arbeitsinstanz enthielt das Schraubstockmodell. Prozess-IDs,
  Verbindungen und offene Dokumente sind nicht chatuebergreifend verlaesslich.
- Addon-Aenderungen erfordern Reload/Neustart; MCP-Schemaaenderungen erfordern
  MCP-Neustart. Benutzersitzung nicht ungefragt beenden oder ueberschreiben.
- Viele bestehende Codeaenderungen sind noch uncommitted. Aktuellen Git-Status
  pruefen und alle vorhandenen Aenderungen erhalten; keine automatischen Commits.

## Relevante Dateien und Modell

- `src/freecad_mcp/server.py`: MCP-Werkzeugregistrierung und Weiterleitung.
- `src/freecad_mcp/connection.py`: XML-RPC-Client.
- `freecad_addon/freecad_ai_bridge/`: Executor, Sicherheit und CAD-Operationen.
- `tests/test_*.py`: lokale Regressionen und Werkzeugvertraege.
- `tests/freecad_integration.py`: Live-Geometrietests.
- `tests/mcp_smoke.py`: echter MCP-stdio-End-to-End-Test.
- `tests/verify_model.py`: gespeichertes Beispiel und Exporte pruefen.
- `models/praezisions_schraubstock.py`: reproduzierbarer Demoaufbau in Etappen.
- `examples/Praezisions_Schraubstock_MCP.FCStd` sowie `.step`, `.stl`, `.png`:
  Schraubstock mit 17 Koerpern, 133 Baumobjekten, 18 bestimmten Skizzen.
- Modell hat vereinfachtes Gewinde, keine zertifizierte Belastbarkeit und keine
  vollstaendige globale Parameterverknuepfung. Bisher per Python aufgebaut;
  daher noch kein Beweis fuer den neuen Workflow ohne Python-Ausweichweg.

## Verifizierte technische Stolperstellen

- `Sketch.solve()` liefert Solverstatus, nicht Freiheitsgrade; `DoF` und
  `FullyConstrained` verwenden. Kein `Sketcher.Constraint("Lock", ...)`.
- FreeCAD 1.1 Pad: `SideType`; aelterer Fallback: `Midplane`.
- PartDesign-Loft/Pipe haben keine `Solid`-Eigenschaft. Shell-Anforderungen
  gehoeren zu Part und werden bisher fuer PartDesign abgelehnt.
- Musterreferenzen sind LinkSub-Verweise auf Body-OriginFeatures nach `Role`.
- Hole muss vor Zuweisung von `Depth` im Body sein. ISO-Groessen heissen
  beispielsweise `M6x1.0`, nicht einfach `M6`.
- GUI vor `fitAll()` aktualisieren; nach Mesh-Export vor Bildausgabe erneut
  aktualisieren/einpassen. Sonst kann die Vorschau abgeschnitten erscheinen.
- Roh-Python ist keine Sandbox. Loopback ohne Authentifizierung ist nur fuer
  vertrauenswuerdige lokale Clients geeignet; keine Portweiterleitung.
- Bereits laufende CAD-Berechnungen koennen nach Timeout noch fertig werden.
- Pylance-MCP benoetigt hier explizit `workspaceRoot`. `rg` war nicht verfuegbar.

## Pflege bei jeder Uebergabe

Folgenden Block pro bearbeiteter Stufe ergaenzen und oben Status/Naechsten
Schritt aktualisieren. Wiederkehrende Basisinformationen nicht duplizieren.
Zusaetzlich je abgeschlossenem Schritt einen datierten Kurzeintrag oben in
[CHANGELOG.md](CHANGELOG.md) ergaenzen (Neu/Geaendert/Behoben/Tests/Doku).

```text
Datum / Stufe / Status:
Umgesetzt (konkrete Funktionen und Varianten):
Betroffene Dateien und API-Aenderungen:
Tests (Befehl, Umgebung, Ergebnis; nicht ausgefuehrte Tests mit Grund):
Abnahmekriterien (erfuellt / offen):
Entscheidungen und begruendete Planabweichungen:
Blocker oder verbleibende Teilaufgaben:
Installation / geladener Code / offene Testdokumente:
Konkreter Startauftrag fuer den naechsten Chat:
```

# CampusFix

**University Maintenance and Incident Management System**  
Report. Assign. Resolve.

CampusFix gives campus maintenance teams and reporters a shared record from the first report to a confirmed repair. The application runs as a **C++20 server** with SQLite. Its browser interface uses HTML, CSS, and JavaScript and retains the original CampusFix visual design.

## Run on Windows

From the CampusFix folder in PowerShell, run the existing build:

```powershell
.\build\campusfix.exe --demo
```

Open [CampusFix](http://127.0.0.1:5000). Add `--port 5055` if port 5000 is in use.

| Demo role | Email | Password |
|---|---|---|
| Administrator | admin@campusfix.demo | Admin123! |
| Reporter | student@campusfix.demo | Student123! |
| Technician | technician@campusfix.demo | Tech123! |
| Alternative technician | lina@campusfix.demo | Tech123! |
| Secondary reporter | omar@campusfix.demo | Student123! |

### Build on another computer

```powershell
powershell -ExecutionPolicy Bypass -File .\build-cpp.ps1 -Fetch
.\build\campusfix.exe --demo
```

The script downloads a project-local Windows x64 Zig compiler and pinned cpp-httplib, nlohmann/json, SQLite, and stb headers. Run without `-Fetch` after the cache is populated, or pass `-Zig` with the path to an installed compiler. The executable uses the checked-in SQL and frontend files, so launch it from the project folder. Python and Node.js are unnecessary to run the application. Node.js is used for optional verification scripts.

### Demo and empty databases

The native demo database is `instance/campusfix-cpp-demo.sqlite3`. With the demo server stopped, run `.\build\campusfix.exe --reset-demo` to restore it. This clears demonstration changes. The normal database uses `instance/campusfix-cpp.sqlite3`. Run `.\build\campusfix.exe --create-admin` and follow the prompts to bootstrap an empty workspace, then start the server without `--demo`. Create campus locations and technician accounts through the administrator UI. Reporter accounts use public registration.

The original Flask prototype remains in the workspace for reference. Its local databases and password hashes are separate from the C++ application. The native server validates and re-encodes JPEG and PNG uploads.

## Design and workflow

- [Factory Method and Strategy](cpp/patterns.hpp) validate electrical, IT, HVAC, plumbing, and facilities forms and rank requests and technicians.
- [Observer](cpp/patterns.hpp) writes notifications and audit history in the same transaction as the maintenance action.
- [Command and maintenance receiver](cpp/service.hpp) enforce the lifecycle, support assignment and priority changes, and record guarded undo.
- [HTTP server](cpp/server.cpp), [SQLite schema](cpp/schema.sql), and [HTML shell](cpp/index.html) connect the native application to the [browser interface](cpp/web.js) and shared [CampusFix stylesheet](app/static/campus.css).

## Verify and present

Use a clean demo database with the server running. Both verification scripts change demonstration records.

```powershell
$env:CAMPUSFIX_URL = 'http://127.0.0.1:5000'
node scripts/check-cpp.mjs
```

For Chrome verification, reset the demo database first and run `node scripts/browser-check.cjs` with Playwright installed. Set `CAMPUSFIX_BROWSER` to the browser executable and `CAMPUSFIX_PLAYWRIGHT` to the Playwright package path when using a bundled copy.

- Project report in [Markdown](docs/report/CampusFix.md), [PDF](docs/report/CampusFix-Cpp.pdf), and [Word](docs/report/CampusFix-Cpp.docx)
- [UML and supporting diagrams](docs/diagrams/index.md)
- [Course alignment](docs/verification/course-alignment.md)
- [Requirements traceability](docs/verification/requirements-traceability.md)
- [Live demonstration](docs/presentation/live-demo.md)
- [Technical discussion guide](docs/presentation/discussion.md)

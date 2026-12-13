# CampusFix

**University Maintenance and Incident Management System**  
Report. Assign. Resolve.

CampusFix gives campus maintenance teams and reporters a shared record from the first report to a confirmed repair. The application runs as a **C++20 server** with SQLite. Its browser interface uses HTML, CSS, and JavaScript and retains the original CampusFix visual design.

## Install and run the current version on Windows x64

The C++20 application on `main` is the version to install and use. The repository includes the source and build script. The retired prototype is preserved in Git history; this branch contains only the native application backend.

After cloning, open PowerShell in the folder containing `build-cpp.ps1` and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\build-cpp.ps1 -Fetch
.\build\campusfix.exe --demo
```

The first build downloads a project-local Zig compiler if needed, along with pinned C++ dependencies. The script builds for baseline x86-64 so the executable does not depend on CPU features specific to the build machine. For later builds with cached dependencies, omit `-Fetch`. Python and Node.js are unnecessary to run the app.

Open [CampusFix](http://127.0.0.1:5000). If port 5000 is in use, launch with `--demo --port 5055` and open [port 5055](http://127.0.0.1:5055).

### Demo accounts

| Demo role | Email | Password |
|---|---|---|
| Administrator | admin@campusfix.demo | Admin123! |
| Reporter | student@campusfix.demo | Student123! |
| Technician | technician@campusfix.demo | Tech123! |
| Alternative technician | lina@campusfix.demo | Tech123! |
| Secondary reporter | omar@campusfix.demo | Student123! |

### Demo and empty databases

The native demo database is `instance/campusfix-cpp-demo.sqlite3`. With the demo server stopped, run `.\build\campusfix.exe --reset-demo` to restore it. This clears demonstration changes. The normal database uses `instance/campusfix-cpp.sqlite3`. Run `.\build\campusfix.exe --create-admin` and follow the prompts to bootstrap an empty workspace, then start the server without `--demo`. Create campus locations and technician accounts through the administrator UI. Reporter accounts use public registration.

The native server validates and re-encodes JPEG and PNG uploads.

## Design and workflow

- [Factory Method and Strategy](cpp/patterns.hpp) validate electrical, IT, HVAC, plumbing, and facilities forms and rank requests and technicians.
- [Observer](cpp/patterns.hpp) writes notifications and audit history in the same transaction as the maintenance action.
- [Command and maintenance receiver](cpp/service.hpp) enforce the lifecycle, support assignment and priority changes, and record guarded undo.
- [HTTP server](cpp/server.cpp), [SQLite schema](cpp/schema.sql), and [HTML shell](cpp/index.html) connect the native application to the [browser interface](cpp/web.js) and shared [CampusFix stylesheet](app/static/campus.css).

## Verify and present

The optional `scripts/export-report.py` is documentation tooling only; it is not part of the backend or required to build, run, or verify the application. Node.js is needed only for the optional verification scripts.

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

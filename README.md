# deli

**deli** runs HTTP load and stress tests against a single URL, a list of targets, a Postman collection or a JMeter plan. Shape the load in the browser, watch latency live and review the results in an offline HTML report. The CLI uses the same engine for local scripts and CI jobs.

[English](README.md) · [Türkçe](README.tr.md) · [AppImage](#portable-linux-appimage) · [Quick start](#quick-start) · [CLI](#cli-reference)

![Test center showing a custom load profile and live metrics for three local URLs](docs/screenshots/portal-en.png)

## Features

| Task | Options |
|---|---|
| Choose targets | One URL, a text file with one URL per line, Postman v2.1 or JMeter JMX |
| Build requests | HTTP method, headers, query, body, authentication and CSV or JSON data |
| Check responses | Status code, text and JSON assertions, P95, P99 and error rate thresholds |
| Control load | Nine load profiles, draggable stages and phased stress tests |
| Review results | Live charts, run comparisons, HTML, JSON, JUnit XML and CSV |
| Repeat tests | Local projects, schedules, CI examples and optional Slack, Teams or email notifications |

## Legal and responsible use

**Use only on targets you are authorized to test.** Run load or stress tests **only** against systems, APIs, or resources you own or have **explicit written permission** from the owner. Unauthorized testing may violate computer misuse laws, terms of service, and can constitute abuse or denial of service.

- **Responsibility:** You alone are responsible for where and how you use this tool. Developers and contributors accept no liability for misuse, damage, or legal consequences.
- **Legal compliance:** Comply with all applicable laws (criminal, civil, contractual) in your jurisdiction. Obtain written permission before testing third-party or production systems. Do not cause unavailability or harm to systems you are not authorized to test.
- **Warning:** The tool can generate high request volume. Unauthorized use may lead to legal action, account termination, or liability. Use only for legitimate capacity planning, performance validation, and authorized testing.
- **No warranty:** Software is provided "as is"; no warranty. See [License](LICENSE).

---

## Portable Linux AppImage

Copy the built `.AppImage` to a glibc-based Linux machine of the same architecture. It includes Python, runtime dependencies, the portal and offline report charts. The portal uses the system web browser. If FUSE is unavailable, the image extracts to a temporary directory automatically.

```bash
chmod +x deli-1.0.0-x86_64.AppImage
./deli-1.0.0-x86_64.AppImage           # Web portal
./deli-1.0.0-x86_64.AppImage --help    # CLI options
```

You can also double-click the executable file. Substitute the AppImage path for `deli` in the examples below. Relative CLI paths use the directory where you ran the command.

Portal projects, schedules and reports default to `~/.local/share/deli/webgui/`. The launcher honors `XDG_DATA_HOME` and `DELI_WORKSPACE`. To take your data along, close the app and copy the entire workspace separately. For example, use `DELI_WORKSPACE="$PWD/data" ./deli-1.0.0-x86_64.AppImage` to work from a USB drive. The build excludes existing projects and test history.

### Build the AppImage

Run `make appimage` or `./scripts/build-appimage.sh` from the project root on Linux x86_64 or aarch64. Build on each target architecture. The build host needs Bash, uv, curl, tar, GNU core utilities, a C compiler and internet access for the initial build. The script prepares portable CPython 3.13 and the application dependencies, verifies the SHA-256 digest of uruntime and tests the packaged CLI.

```bash
make appimage
(cd dist && sha256sum -c deli-*.AppImage.sha256)
```

Distribute the single `.AppImage` file in `dist/`. The accompanying `.sha256` file is optional for transfer verification.

## Requirements for running from source

- Python 3.11+
- Postman Collection v2.1 (JSON export) — only when using `-c`

---

## Installation

```bash
# From project root
pip install -e .

# Or with requirements
pip install -r requirements.txt && pip install -e .

# With virtual environment (recommended)
python3 -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows
pip install -e .
```

---

## Web portal and direct URL tests

```bash
deli --webgui
```

The portal opens in your browser. You can also open the `http://127.0.0.1:…` address printed in the terminal. The server listens only on this computer. Press Ctrl+C in the terminal to close it.

- Select **🇹🇷 TR** or **🇬🇧 EN** in the top bar to change languages without interrupting a test. Reports open in the selected language.
- Enter an HTTP or HTTPS address on the **URL** tab. To try the built-in local example, select **Load local example** and then **Start test**.
- Upload a Postman collection or JMeter plan and enter one `KEY=value` per line. Postman environment files are supported.
- Configure load and stress tests with the form or YAML. File targets also support five-user, single-iteration verification. The portal runs one test at a time. Live stress metrics show cumulative requests and the current phase's throughput, error rate and P95.
- Search portal history under **Reports**, open interactive HTML reports or download HTML, JSON and JUnit XML. Load and verification runs include raw samples. Open the HTML report for comparison, CSV and print options.

Unsaved uploads are temporary. Each run has its own folder under `reports/webgui/` in the working directory. Reports may include target information. Use trusted files and authorized targets only.

To load test a single URL with GET from the CLI, no Postman, JMeter or YAML file is required.

```bash
deli --url http://127.0.0.1:8080/health --users 2 --duration 10 -o health.html
```

### Load multiple URLs from a file

Under **URL → Upload URL list**, select a UTF-8 text file like [targets.txt](examples/targets.txt). Enter one HTTP or HTTPS URL per line. Blank lines and comments starting with `#` are skipped. Invalid lines block the run. **Clear** restores single URL mode.

Each virtual user visits every URL in order once per iteration, including intentional repeats. The duration limit can cut the last iteration short. All targets share the method, body, headers and credentials. Check every destination before enabling authentication. Saving the project stores the file contents.

```bash
deli --url-file examples/targets.txt --users 2 --iterations 1 --duration 30
```

## Request editor and data-driven tests

Use the HTTP editor for GET, POST, PUT, PATCH, DELETE, HEAD and OPTIONS. Put one header or query parameter on each line. Upload UTF-8 CSV with a header row or a JSON array of objects under **Data and assertions**. Each iteration consumes the next shared record and wraps to the beginning. Use `{{id}}` placeholders or JMeter's `${id}`. Substitution is literal, so quote JSON strings appropriately.

```bash
deli --url http://127.0.0.1:8080/items --method POST \
  --header 'Content-Type: application/json' --query 'lang=en' \
  --body '{"id":{{id}}}' --data-file items.csv \
  --expect-status 201 --expect-text created --expect-json 'result.active=true' \
  --users 2 --iterations 1 --fail-on-error
```

Use an `id` header and one number per line in `items.csv`. Repeat `--expect-json` for multiple checks, including paths such as `data.0.name="demo"`. An explicit status replaces the default 200–399 range. Assertions apply to every request in the plan.

For URL targets use `--auth bearer|basic|api-key|oauth2` with `--secret-env DELI_SECRET_API`. Basic and OAuth require `--auth-user`. OAuth client credentials also require `--token-url` and accept `--scope`. Use `--api-key-header` to override `X-API-Key`. Avoid literal `--auth-secret` in shell history. Use environment variable references for saved projects.

### Load profiles and analysis

- `step` adds `--step-users` every `--step-seconds` up to `--users`. For `wave`, the interval is one half-wave between one user and the configured maximum.
- `soak` maintains concurrency for a long `--duration`. `recovery` uses one user for the first 25%, full load until 65%, then one user. Recovery is the first error-free second with P95 at or below 110% of the highest baseline second's P95. Insufficient samples yield no estimate.
- `rps` uses `--rps` to pace request starts across workers. Actual throughput depends on concurrency and latency.
- `custom` accepts `--stages '5:1,10:3,5:1'` as duration in seconds and users per stage. Drag the bars in the portal to edit counts. The stages determine duration and peak concurrency.

YAML keys are `step_seconds`, `step_users`, `rps` and `stages`. Use `iterations: 0` for variable stages. **Reports** compares two load or two stress runs. **Analyze** summarizes success, latency and thresholds. After **Delete**, choose **Delete permanently** or **Cancel** in the same row. Projects and schedules are preserved.

In **Reports**, select a baseline and a candidate, then choose **Compare**. These two local runs used different durations and user counts. To measure the effect of a code change, keep the target list and load profile identical across runs.

![Local history comparing throughput, errors and latency for two runs](docs/screenshots/history-en.png)

### Local projects, scheduling and CI/CD

Enter a project name and choose **Save**. Under **Projects**, edit, run, download JSON or schedule it. Saved projects include the form and uploaded files in plain text in SQLite. Keep credentials out of URLs, headers, datasets and uploaded plans. Overwriting a project clears its pending jobs. Set `DELI_WORKSPACE` to override `reports/webgui/`.

```bash
deli workspace save health examples/ci/project.json
deli workspace run health
deli workspace history
deli workspace compare baseline.json candidate.json
deli workspace schedule health 2030-01-01T10:00 --period 86400
deli workspace scheduler
```

Keep the portal or CLI scheduler running. Times default to local time. Omit the period to run once or use 3600, 86400 or 604800 seconds. Missed intervals collapse into one run. Use `deli workspace list`, `deli workspace cancel ID` and `deli workspace delete RUN_ID`. CLI deletion has no confirmation.

Set `DELI_SLACK_URL`, `DELI_TEAMS_URL` or `DELI_SMTP_HOST`, `DELI_SMTP_FROM` and `DELI_SMTP_TO` before launching the portal. SMTP uses STARTTLS on port 587 by default with optional `DELI_SMTP_PORT`, `DELI_SMTP_USER` and `DELI_SMTP_PASSWORD`. Select channels explicitly in the UI or with `--notify slack,teams,email`. Only aggregate results are sent. Notification failures do not change the test exit code.

Start your own test service in the [GitHub Actions](examples/ci/github-actions.yml) or [GitLab CI](examples/ci/gitlab-ci.yml) templates before running the [example project](examples/ci/project.json). It expects a local `/health` endpoint and enables exit code 2 for failed load or stress checks. Archive report files separately from the database.

## Quick start

1. Open the AppImage or run `deli --webgui` after installation.
2. Choose **Load local example**. The portal fills in its own `127.0.0.1` address and the port for this session.
3. Choose **Start test** to run two virtual users for 10 seconds. Select **Open report** to review the results.

To reproduce the setup above, copy the local URL into three lines of `demo.txt`. Append `?item=1`, `?item=2` and `?item=3` to the respective `/demo` paths. Choose **Upload URL list**, select the file and set **Custom** stages to `2:1,2:3,2:5,2:2,2:4,2:6,2:2,3:1`. Each pair specifies the duration in seconds and the number of virtual users.

### 1. Load test with a Postman collection

Export your API as Postman Collection v2.1 JSON, then point `deli` at it with a YAML config that defines users, duration, and scenario:

```bash
deli -c path/to/collection.json -f config.yaml -o report.html
```

Each virtual user replays the requests in the collection (folders included). Use `-e` to override `{{variables}}` without editing the file:

```bash
deli -c collection.json -f config.yaml \
  -e base_url=https://staging.example.com \
  -e api_key=your-token \
  -o report.html
```

Load a Postman Environment file when your collection relies on many variables:

```bash
deli -c collection.json -E staging.postman_environment.json -f config.yaml -o report.html
```

CLI `-e` values override the environment file.

### 2. Load test without Postman (single URL)

When you only need to hammer one endpoint (health check, gateway, static route), use `-m`:

```bash
deli -m https://api.example.com/health -f config.yaml -o report.html
```

You can skip `-f` and pass everything on the command line (defaults: 10 users, 60 s, `constant`):

```bash
deli -m https://httpbin.org/get -o report.html --users 100 --duration 30 --scenario gradual --ramp-up 10
```

### 3. Example config (`config.yaml`)

```yaml
users: 100               # Concurrent virtual users at peak
ramp_up_seconds: 10      # Time to reach full user count (gradual scenario)
duration_seconds: 60     # How long the test runs after ramp-up
scenario: gradual        # constant | gradual | spike
think_time_ms: 50        # Pause between requests per user (ms); simulates user think time

# Optional SLA — violations appear in the HTML report verdict
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
```

| Scenario | Behavior |
|----------|----------|
| `constant` | All users start immediately and run for `duration_seconds`. |
| `gradual` | Users ramp linearly over `ramp_up_seconds`, then hold for the remainder of `duration_seconds`. |
| `spike` | Baseline load, then `spike_users` extra users for `spike_duration_seconds`, then back to baseline. |

### 4. Collection verification (`--smoke-test`)

Before a full load run, verify that the collection and environment resolve correctly:

```bash
deli -c collection.json -E staging.postman_environment.json --smoke-test -o smoke_report.html
```

This runs a lightweight check: 5 users, one iteration each. Use it after export changes or in a deploy pipeline before heavier tests.

### 5. Stress test mode

Stress mode ramps load in phases until an SLA threshold is breached, then stops and reports the breaking point:

```bash
deli -s -f stress_config.yaml -c collection.json -o stress_report.html
deli -s -f stress_config.yaml -m https://api.example.com/health -o stress_report.html
```

**Example `stress_config.yaml`:**

```yaml
scenario: linear_overload
initial_users: 10
step_users: 10              # Users added each phase
step_interval_seconds: 30   # Duration of each phase
max_users: 500              # Hard cap on concurrent users

sla_p95_ms: 1000            # Stop when P95 exceeds this (ms)
sla_p99_ms: 2000
sla_error_rate_pct: 5.0
sla_timeout_rate_pct: 10.0
```

The stress report adds **Breaking Point** and **Max Sustainable Load** KPIs plus a phase-by-phase table.

### 6. Recommended workflow

| Step | Goal | Example |
|------|------|---------|
| 1. Smoke | Confirm endpoints respond | `deli -c collection.json --smoke-test -o smoke.html` |
| 2. Baseline | Measure normal traffic | `deli -f examples/config_load_baseline.yaml -c collection.json -o baseline.html` |
| 3. Spike / soak | Test surge and endurance | `deli -f examples/config_spike.yaml -c collection.json -o spike.html` |
| 4. Stress | Find capacity limit | `deli -s -f stress_config.yaml -c collection.json -o stress.html` |

Ready-made configs live in [examples/](examples/). See [examples/README.md](examples/README.md) for a scenario table.

---

## CLI reference

| Option | Short | Description |
|--------|-------|-------------|
| **--collection** | **-c** | Postman Collection v2.1 JSON |
| **--jmeter** | **-j** | JMeter JMX |
| **--config** | **-f** | Path to YAML config (optional in load test: can omit and use --users, --duration etc.; required in stress test) |
| **--output** | **-o** | Report output path (file or directory). Default: `report.html` (load) or `stress_report.html` (stress) |
| **--env** | **-e** | Collection env var: `KEY=VALUE`. Repeatable. Overrides environment file. Only with `-c` |
| **--environment** | **-E** | Path to Postman Environment JSON. Used with `-c`; `-e` overrides file values |
| **--webgui** | | Open the local web portal. Use alone. |
| **--url**, **--manual-url** | **-m** | One HTTP or HTTPS URL |
| **--url-file** | | UTF-8 file with one URL per line |
| **--method**, **--header**, **--query**, **--body** | | Customize the HTTP request. The default method is GET. |
| **--auth**, **--secret-env** | | Authentication type and environment variable containing the secret |
| **--data-file** | | Use one CSV row or JSON object per iteration |
| **--expect-status**, **--expect-text**, **--expect-json** | | Validate the response |
| **--notify** | | Notification channels, for example `slack,email` |
| **--stress** | **-s** | Supply the stress test YAML file with `-f` |
| **--smoke-test** | | Verify Postman or JMeter plans with five users for one iteration |
| **--no-live** | | Disable live Rich panel (headless; suitable for CI/Docker) |
| **--junit** | | Also write JUnit XML report to PATH (CI: Jenkins, GitLab, etc.) |
| **--json** | | Also write JSON report to PATH (machine-readable metrics) |
| **--fail-on-error** | | Exit 2 after writing reports if load or stress checks fail |
| **--version** | **-v** | Show version and exit |

**Config overrides** (when given, override values from -f YAML):

| Option | Description |
|--------|-------------|
| **--users** | Virtual user count |
| **--duration** | Test duration (seconds) |
| **--ramp-up** | Ramp-up time (seconds) |
| **--scenario** | `constant`, `gradual`, `spike`, `step`, `wave`, `soak`, `recovery`, `rps`, `custom` |
| **--think-time** | Delay between requests (ms) |
| **--iterations** | Loops per user (0 = by duration) |
| **--spike-users**, **--spike-duration** | Extra users and duration for spike scenario |
| **--sla-p95**, **--sla-p99**, **--sla-error-rate** | SLA thresholds |

---

## Usage examples

The sections below walk through common tasks end to end: what each command does, when to use it, and what to expect in the report.

### 1. Postman collection load test

**When:** Your API flow is already defined in Postman and you want repeatable load against all requests in the collection.

**Basic run** — config defines users, duration, and scenario; default output is `report.html` in the current directory:

```bash
deli -c path/to/collection.json -f config.yaml
```

**Explicit report path:**

```bash
deli -c path/to/collection.json -f config.yaml -o report.html
```

**Report directory** — if `-o` points to a folder, `deli` creates `report.html` inside it (useful for dated runs):

```bash
deli -c path/to/collection.json -f config.yaml -o ./reports/2026-06-17/
```

**Paths with spaces** — quote the collection path:

```bash
deli -c "/home/user/Downloads/My API.postman_collection.json" -f config.yaml -o report.html
```

**Built-in sample** — try the repo examples without preparing your own collection:

```bash
deli -c examples/sample_collection.json -f examples/config_smoke.yaml -o report_smoke.html --no-live
```

**What to check in the report:** Test Verdict (pass/fail if SLA set), TPS over time, P95/P99 latency, endpoint table (click P95 to sort by latency), and SLA violation list.

---

### 2. Environment variables (`-e`) and environment file (`-E`)

**When:** The collection uses `{{base_url}}`, `{{api_key}}`, or other Postman variables and you need different targets per run without editing JSON.

**Single override:**

```bash
deli -c collection.json -f config.yaml -e base_url=https://api.example.com -o report.html
```

**Multiple overrides** — repeat `-e`; later values do not override earlier keys:

```bash
deli -c collection.json -f config.yaml \
  -e base_url=https://staging.example.com \
  -e api_key=secret123 \
  -e timeout=5000 \
  -o report.html
```

**Postman Environment file** — load all variables from an exported environment, then override specific keys with `-e`:

```bash
deli -c collection.json \
  -E staging.postman_environment.json \
  -e base_url=https://hotfix.example.com \
  -f config.yaml \
  -o report.html
```

**Note:** Secrets passed via `-e` may appear in process listings; prefer environment files with restricted permissions in production pipelines.

---

### 3. Collection smoke test (`--smoke-test`)

**When:** After exporting a collection, changing environment variables, or before a long soak test — confirm every request resolves and returns without running full load.

```bash
deli -c collection.json -E staging.postman_environment.json --smoke-test -o smoke_report.html
```

Runs 5 virtual users with one iteration each. Failures surface quickly in the terminal and in `smoke_report.html`. Pair with CI:

```bash
deli -c collection.json --smoke-test -o smoke_report.html --junit ci/smoke.xml --no-live
```

---

### 4. Config overrides from the CLI

**When:** You have a shared YAML config but need to tweak one run (more users, longer duration, different scenario) without duplicating files.

CLI flags override matching keys in `-f` YAML. Example — bump users to 80 for a single staging run:

```bash
deli -m https://api.example.com/health -f config.yaml -o report.html --users 80 --no-live
```

**Extend duration to 2 minutes:**

```bash
deli -c collection.json -f config.yaml -o report.html --duration 120 --no-live
```

**Switch to gradual ramp:**

```bash
deli -m https://httpbin.org/get -f config.yaml -o report.html --scenario gradual --ramp-up 30 --no-live
```

**No config file** — all parameters on the command line (defaults: 10 users, 60 s, `constant`):

```bash
deli -m https://httpbin.org/get -o report.html --users 5 --duration 10 --no-live
deli -c collection.json -o report.html --users 20 --duration 30 --scenario gradual --ramp-up 15 --no-live
```

**SLA from CLI** — enforce thresholds without editing YAML:

```bash
deli -c collection.json -f config.yaml -o report.html \
  --sla-p95 400 --sla-p99 800 --sla-error-rate 0.5
```

---

### 5. Headless mode (`--no-live`)

**When:** CI runners, Docker, cron jobs, or any environment without a TTY. Disables the live Rich dashboard; metrics print once per second to stdout.

```bash
deli -c collection.json -f config.yaml -o report.html --no-live
```

Typical CI step:

```bash
deli -c collection.json -f examples/config_smoke.yaml \
  -o report.html \
  --junit test-results/deli.xml \
  --json test-results/deli.json \
  --no-live
```

JUnit marks SLA violations as failed tests; JSON feeds dashboards or custom gates.

---

### 6. Load scenarios (YAML)

Each scenario answers a different performance question. Save separate YAML files per scenario for reproducible runs.

#### Constant load

**Question:** How does the system behave under steady, fixed concurrency?

```yaml
# config_constant.yaml
users: 20
ramp_up_seconds: 5
duration_seconds: 120
iterations: 0
think_time_ms: 100
scenario: constant
```

```bash
deli -c collection.json -f config_constant.yaml -o report_constant.html
```

#### Gradual ramp

**Question:** Can the system absorb a smooth traffic increase without latency spikes at startup?

```yaml
# config_gradual.yaml
users: 50
ramp_up_seconds: 60
duration_seconds: 180
iterations: 0
think_time_ms: 50
scenario: gradual
```

```bash
deli -c collection.json -f config_gradual.yaml -o report_gradual.html
```

#### Spike

**Question:** What happens during a sudden surge (flash sale, viral event) and does the system recover?

```yaml
# config_spike.yaml
users: 10
ramp_up_seconds: 20
duration_seconds: 120
think_time_ms: 100
scenario: spike
spike_users: 40
spike_duration_seconds: 15
```

```bash
deli -c collection.json -f config_spike.yaml -o report_spike.html
```

During the spike window, effective concurrency is `users + spike_users` (50 in this example).

#### SLA validation

**Question:** Did the run meet our SLOs? Violations are listed in the report verdict.

```yaml
# config_with_sla.yaml
users: 30
ramp_up_seconds: 10
duration_seconds: 60
think_time_ms: 100
scenario: constant
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
```

```bash
deli -c collection.json -f config_with_sla.yaml -o report_sla.html
```

#### Ready-made configs in `examples/`

| File | Purpose |
|------|---------|
| `config_smoke.yaml` | Minimal load; post-deploy sanity check |
| `config_load_baseline.yaml` | Normal expected traffic; regression baseline |
| `config_load_stress.yaml` | Heavy constant load toward capacity |
| `config_spike.yaml` | Sudden traffic surge |
| `config_soak.yaml` | Long endurance run; leaks and degradation |
| `config_ramp_gradual.yaml` | Smooth 0 → target user ramp |

```bash
deli -f examples/config_load_baseline.yaml -c examples/sample_collection.json -o report_baseline.html --no-live
```

---

### 7. Manual URL mode (`-m`)

**When:** Quick health-check or single-endpoint throughput test without maintaining a Postman collection.

```bash
deli -m https://api.example.com/health -f config.yaml -o report.html
```

**Different path on the same host:**

```bash
deli -m https://api.example.com/v1/users -f config.yaml -o report_manual.html
```

**Headless single-URL benchmark:**

```bash
deli -m https://httpbin.org/get -f config.yaml -o report.html --no-live
```

Choose one target source per run from `-m`, `--url-file`, `-c` or `-j`.

---

### 8. Stress test (`-s`)

**When:** You need the maximum sustainable load or the exact point where latency or errors exceed SLOs. Stress mode is separate from load test: different config schema, phased ramp, automatic stop on breach.

**Postman target:**

```bash
deli -s -f stress_config.yaml -c collection.json -o stress_report.html
```

**Manual URL target:**

```bash
deli -s -f stress_config.yaml -m https://api.example.com/health -o stress_report.html
```

**Output directory:**

```bash
deli -s -f stress_config.yaml -c collection.json -o ./stress_results/
```

**Headless stress run:**

```bash
deli -s -f stress_config.yaml -c collection.json -o stress_report.html --no-live
```

---

### 9. Stress scenarios

#### Linear overload

Users increase step by step until an SLA breaks or `max_users` is reached. Identifies the load level at which P95 or error rate degrades.

```yaml
# stress_linear.yaml
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
sla_timeout_rate_pct: 5.0
initial_users: 5
step_users: 5
step_interval_seconds: 30
max_users: 200
think_time_ms: 0
scenario: linear_overload
```

```bash
deli -s -f stress_linear.yaml -c collection.json -o stress_linear.html
```

#### Spike stress

Applies a high concurrent spike for `spike_hold_seconds` to test burst handling.

```yaml
# stress_spike.yaml
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
initial_users: 5
step_users: 5
step_interval_seconds: 30
max_users: 100
scenario: spike_stress
spike_users: 80
spike_hold_seconds: 45
```

```bash
deli -s -f stress_spike.yaml -c collection.json -o stress_spike.html
```

#### Soak then ramp

Runs sustained low load (`soak_users` for `soak_duration_seconds`), then ramps up — useful for catching memory leaks before overload.

```yaml
# stress_soak.yaml
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
initial_users: 10
step_users: 10
step_interval_seconds: 30
max_users: 150
scenario: soak_stress
soak_users: 20
soak_duration_seconds: 120
```

```bash
deli -s -f stress_soak.yaml -c collection.json -o stress_soak.html
```

---

### 10. Docker

**Build the image:**

```bash
docker build -t deli .
```

The container runs as a non-root user. Mount a host directory and pass an **absolute** output path inside the container. Use `--user $(id -u):$(id -g)` so the report is writable on the host.

**Quick manual-URL run — report in current directory:**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd):/data deli \
  -m https://httpbin.org/get \
  -f /app/examples/config.yaml \
  -o /data/report.html \
  --no-live
```

**Your own collection and config:**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd):/data -v $(pwd)/reports:/tmp deli \
  -c /data/collection.json \
  -f /data/config.yaml \
  -o /tmp/report.html \
  --no-live
# => reports/report.html on the host
```

**Stress test with bundled example config:**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd)/reports:/tmp deli \
  -s -m https://httpbin.org/get \
  -f /app/examples/stress_config.yaml \
  -o /tmp/stress_report.html \
  --no-live
```

**Override config from CLI inside Docker:**

```bash
docker run --rm --user $(id -u):$(id -g) -v $(pwd):/data deli \
  -m https://httpbin.org/get \
  -f /app/examples/config.yaml \
  -o /data/report.html \
  --users 50 --duration 20 --scenario gradual --ramp-up 10 \
  --no-live
```

---

### 11. Full load config reference example

```yaml
# config.yaml — load test
users: 25
ramp_up_seconds: 15
duration_seconds: 300
iterations: 0          # 0 = run for duration; >0 = N loops per user then stop
think_time_ms: 200
scenario: gradual

# Spike keys (only when scenario: spike)
spike_users: 50
spike_duration_seconds: 20

# SLA (optional — violations listed in report)
sla_p95_ms: 400
sla_p99_ms: 800
sla_error_rate_pct: 0.5
```

---

### 12. Full stress config reference example

```yaml
# stress_config.yaml — use with -s
sla_p95_ms: 500
sla_p99_ms: 1000
sla_error_rate_pct: 1.0
sla_timeout_rate_pct: 5.0
initial_users: 5
step_users: 5
step_interval_seconds: 30
max_users: 200
think_time_ms: 0
scenario: linear_overload

# For spike_stress
spike_users: 60
spike_hold_seconds: 30

# For soak_stress
soak_users: 15
soak_duration_seconds: 90
```

For the complete scenario catalog and copy-paste commands, see [examples/README.md](examples/README.md).

---

## Configuration reference

### Load test config (used without -s)

| Key | Description | Default |
|-----|-------------|---------|
| users | Virtual user count | 10 |
| ramp_up_seconds | Ramp-up time (gradual scenario) | 10 |
| duration_seconds | Test duration (seconds) | 60 |
| iterations | 0 = by duration; >0 = N loops per user | 0 |
| think_time_ms | Delay between requests (ms) | 0 |
| scenario | constant \| gradual \| spike | constant |
| spike_users | Extra users during spike | 0 |
| spike_duration_seconds | Spike phase duration | 0 |
| sla_p95_ms | SLA P95 (ms); report violations | - |
| sla_p99_ms | SLA P99 (ms) | - |
| sla_error_rate_pct | Max error % | - |

### Stress test config (used with -s)

| Key | Description | Example |
|-----|-------------|---------|
| sla_p95_ms | P95 threshold (ms); stop when exceeded | 500 |
| sla_p99_ms | P99 threshold (ms) | 1000 |
| sla_error_rate_pct | Max error %; stop when exceeded | 1.0 |
| sla_timeout_rate_pct | Max timeout % | 5.0 |
| initial_users | Initial concurrent users | 5 |
| step_users | Users added per phase | 5 |
| step_interval_seconds | Duration per phase (seconds) | 30 |
| max_users | Maximum user limit | 200 |
| scenario | linear_overload \| spike_stress \| soak_stress | linear_overload |
| spike_users, spike_hold_seconds | Spike phase (spike_stress) | 50, 30 |
| soak_users, soak_duration_seconds | Soak phase (soak_stress) | 10, 60 |

---

## Reports

The three local URLs used different query strings on the same `/demo` path, so the report groups them into one row. All 453 requests succeeded and P95 latency was 12.06 ms in this particular run.

![Dark mode HTML report with the local throughput chart and success rate](docs/screenshots/report-en.png)

After installing deli, run `python examples/preview.py` from the repository root for a synthetic demo that sends no HTTP requests. Open `reports/demo/load.html`, choose **Compare runs** and select `reports/demo/baseline.json`. Open `reports/demo/stress.html` to see a threshold breach.

Reports work offline in English and Turkish, with a dark theme and interactive throughput, latency and error charts. Click column headings to sort. Use **Export** to download all filtered rows as CSV, save a JSON summary or print to PDF.

- **Load tests** group requests by method and URL without query strings. A passing run needs at least one request, no failures and no SLA breaches. Ctrl+C marks partial load results as interrupted.
- **Stress tests** show the first load level that exceeded a limit and the highest tested user count within limits. Every phase must have results and meet its thresholds. Individual errors within tolerance can still pass.
- **Comparison** reads a previous summary JSON of the same test type locally. Changes are relative to the previous value, except for error rates in percentage points and absolute changes from zero.
- **Raw samples** are in the adjacent load report file ending in `_raw.json`. Keep both files together for the download link. The timeline and histogram use retained samples. Totals and endpoint statistics cover the full run. URL credentials, queries and fragments are removed. Review names, paths and error messages before sharing.

Use `--json summary.json` and `--junit results.xml` for CI. Add `--fail-on-error` to exit with code `2` after writing reports on failed load or stress checks. Default exit behavior is unchanged. Execution errors and failed smoke tests return `1`. Interrupted load tests return `130`.

**Logging:** Configurable via `DELI_LOG_LEVEL` (e.g. `DEBUG`, `INFO`) and optional `DELI_LOG_FORMAT=json`.

---

## Performance notes

`deli` includes aggressive performance optimizations. See [PERFORMANCE.md](PERFORMANCE.md) for details.

Key optimizations:
- **GC disabled:** Garbage collector is disabled during the test (reduces latency spikes).
- **Batch processing:** Results are consumed and processed in batches from the queue.
- **Lazy metrics:** Histogram data is computed only at report time.

---

## Development

```bash
# Run linter
ruff check .

# Run tests
pytest tests/
```

---

## Developer

- **Email:** [cumakurt@gmail.com](mailto:cumakurt@gmail.com)
- **LinkedIn:** [cuma-kurt-34414917](https://www.linkedin.com/in/cuma-kurt-34414917/)
- **GitHub:** [cumakurt](https://github.com/cumakurt)

---

## License

GNU General Public License v3.0 or later (GPL-3.0-or-later). See [LICENSE](LICENSE) for the full text.

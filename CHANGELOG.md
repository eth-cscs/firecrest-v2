# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.7.0]

### Security

- ***⚠️ API Breaking*** A rejected access token is no longer echoed back to the client. Authentication failures (invalid, expired or expiring signature, unknown key, inactive user, or an audience FirecREST does not accept, for a token that may still be valid elsewhere) returned the token in an `auth-token` response header. They now answer with `WWW-Authenticate: Bearer error="invalid_token"`, as required by [RFC 6750 section 3](https://www.rfc-editor.org/rfc/rfc6750#section-3); the `auth-token` header is no longer sent. A token missing the configured `username_claim` is now rejected the same way, with `401` instead of `400`.

### Added

- ***⚠️ API Breaking*** New `nodes` health check that periodically fetches the scheduler nodes. With `use_as_cache: true` in its probing settings, `/status/{system_name}/nodes` returns the nodes fetched by the last successful check instead of querying the scheduler on every request, with `cachedAt` set to when the nodes were fetched; when no cached data is available (check not yet run or failed) the scheduler is queried as before and `cachedAt` is `null`.
- The `offset` query parameter of `GET .../ops/view` now accepts negative
  values, resolved relative to the end of the file at read time (e.g.
  `offset=-100` returns the window starting 100 bytes before EOF).

### Changed

- Health checks now run their scheduler and SSH commands with the probing `timeout` of the service instead of `ssh.timeout.command_execution` and `scheduler.timeout`, so they can be given more time than regular requests. A probing timeout of `null` now falls back to the 10s default instead of disabling the timeout. For services checked over SSH the probing timeout must be lower than `ssh.timeout.idle_timeout` minus `ssh.timeout.process_setup`, otherwise the configuration is rejected.
- ***⚠️ API Breaking*** Added `PLANNED` node state. Slurm nodes reserved by the backfill scheduler for a pending job (`PLANNED`/`PLND`) are now reported as `PLANNED` instead of `UNKNOWN`.
- ***⚠️ API Breaking*** `GET .../ops/view` response now nests its content
  under `output` as an object: `output.content`.

  Response now also includes three new fields:
  - `output.fileSize`
  - `output.startOffset` (bytes skipped from BOF to the start of `content`)
  - `output.endOffset` — distance from EOF to the end of the content window,
    as a non-positive number of bytes (0 means the window reaches EOF,
    -100 means 100 bytes remain after the window).

  Previously `output` was the raw file content.
- ***⚠️ API Breaking*** Added tracing capability for multiple backend commands per request. Log entry backend is now of type list of objects.

### Fixed

- Fixed demo launcher


## [2.6.3]

### Fixed

- Fixed missing quoting of close multipart protocol call in job s3-uploader-multipart.

## [2.6.2]

### Security

- Filesystem operations now shell-quote every caller-supplied path, name and
  argument before it reaches the login node. The `ops/*` commands (`ls`, `rm`,
  `mkdir`, `chmod`, `chown`, `stat`, `file`, `checksum`, `head`, `tail`, `dd`,
  `symlink`, `base64` upload/download and `compress`/`extract`) and the
  `transfer/*` job scripts (`mv`, `cp`, `rm`, `compress`, `extract`, the S3 and
  streamer transfers) previously interpolated the path into a single-quoted
  shell word with no escaping, so a name containing a single quote broke out of
  the quoting and the rest ran as a shell command on the login node as the user
  the token maps to — including names that already exist in a shared directory,
  which run when another user operates on them. Arguments are now passed through
  `shlex.quote`; the job templates render them with a `shell_quote` filter and
  no longer HTML-escape (which silently corrupted `&` and `'` in valid names).

### Added

- Added logging of errors when health checks fail. Before, errors were omitted in the logs.
- Added configurable bucket name prefix for S3 data transfer operation
- Job submission accepts resource requests (`nodes`, `tasksPerNode`, `cpusPerTask`, `memoryPerNode`, `timeLimit`), since slurmrestd does not parse `#SBATCH` lines. On Slurm over SSH they are passed to `sbatch` as `--nodes`, `--ntasks-per-node`, `--cpus-per-task`, `--mem` and `--time`; on PBS to `qsub` as `-l select=<nodes>:ncpus=…:mpiprocs=…:ompthreads=…:mem=…`, `-l place=scatter` and `-l walltime`. Since a `select` replaces the one in the job script, PBS only gets it when `nodes` is set, and `tasksPerNode`, `cpusPerTask` or `memoryPerNode` without `nodes` are rejected with `400`.
- Jobs report `time.submission`, `time.totalCpu`, `allocationCpus`, `requestedMemory`, `maxRss`, `allocationGpus` and `consumedEnergy` where the scheduler provides them (Slurm REST and PBS).
- Nodes report the drain/down `reason` (the node `comment` on PBS); reservations report `nodeCount` and whether they are a `maintenance` reservation.

### Fixed

- Use a custom field delimiter for Slurm CLI commands to fix parsing when job names contain |.
- User accounts (`/status/{system_name}/userinfo`) are no longer reported truncated: `sacctmgr` printed account names longer than 10 characters as e.g. `project-a+`, which then failed job submission with an invalid account. Both `sacctmgr` lookups now use parsable output (`--parsable2`), so the default account is also matched correctly. An account associated with several partitions is listed once, with both the SSH and the slurmrestd backend.
- Scheduler health check no longer fails with `KeyError: 'pinged'` against Slurm 26.05 (slurmrestd data_parser v0.0.45), where the `pinged`/`mode` ping fields were removed in favour of the boolean `responding`/`primary` introduced in v0.0.44. Both response shapes are accepted; the `scontrol ping` (SSH) path is unchanged.
- Added `httpx2` as a runtime dependency so Authlib's OAuth2 client (used by the health checker) no longer falls back to the deprecated `httpx` package, which emitted an `AuthlibDeprecationWarning`.
- Replaced fastapi deprecated enum 'HTTP_413_REQUEST_ENTITY_TOO_LARGE' with 'HTTP_413_CONTENT_TOO_LARGE'.
- Replaced deprecated MinIO container with RustFS in Docker Compose for demo/development.
- Fixed multipart-upload bash scripts, making them work with current F7T version.
- Replaced deprecated environment variables `KEYCLOAK_ADMIN` and `KEYCLOAK_ADMIN_PASSWORD` in `keycloak.env` environment file for demo / development deployment.
- `GET /filesystem/{system_name}/ops/view` no longer fails with `400` when the `size` query parameter is omitted and the system's `max_ops_file_size` is below 5 MiB. When omitted, `size` now defaults to `max_ops_file_size`. Explicit `size` values are validated as before.
- Fixed Slurm CLI node state parsing when multiple states are provided (e.g. MIXED+PLANNED).
- PBS job and reservation times (`time.start`, `startTime`, `endTime`) were off by the difference between the cluster's and FirecREST's time zones. `qstat` and `pbs_rstat` print local times without a zone; they are now run with `TZ=UTC` and read as UTC.
- PBS node `freeMemory` and `allocMemory` are now reported in MiB, as for Slurm. They were in bytes, computed with decimal multipliers although PBS sizes are binary.
- Slurm REST node `cpuLoad` is now the load average, as over SSH. slurmrestd reports it multiplied by 100.
- Demo use cases: fixed packages for critical and high vulnerabilities ([CVE-2026-102268](https://www.cve.org/CVERecord?id=CVE-2026-102268), [CVE-2026-48526](https://www.cve.org/CVERecord?id=CVE-2026-48526), [CVE-2026-102271](https://www.cve.org/CVERecord?id=CVE-2026-102271), and [CVE-2026-102267](https://www.cve.org/CVERecord?id=CVE-2026-102267), among others moderates and lows).

## [2.6.1]

### Added

- Added SSH process_setup timeout. A timeout for opening the SSH channel and dispatching the exec request for a command.

### Changed

- Minimum JWT token ttl now defaults to 5 seconds (was 30). A token is only
  rejected as too close to expiry when its remaining lifetime is under this
  threshold, so lowering it makes the check more permissive: tokens with
  as little as 5 seconds left are now accepted, where 30 seconds was
  previously required.


## [2.6.0]

### Added

- Added `name` query parameter in `GET /compute/jobs` request
- Added `time_window` query parameter to `GET /compute/{system_name}/jobs` to control how far back historical (completed, failed, cancelled...) jobs are looked up. Accepted values: `1h`, `8h`, `24h`, `3d`, `7d`.

### Changed

- ***⚠️ API Breaking*** Refactored UserInfo response, group and groups objects have been merged.
- ***⚠️ API Breaking*** `GET /compute/{system_name}/jobs` now defaults to a `24h` historical lookback window. Previously the lookback was a fixed 7 days on SSH/CLI-based clusters, and unbounded on REST-based clusters (no time filter was sent to `slurmdb`). Pass `time_window=7d` for the widest supported window.
- ***⚠️ API Breaking*** Reworked the mapping from internal exceptions to HTTP response status codes. Changed status codes:
    - A command that exceeds its execution timeout (`TimeoutLimitExceeded`) now returns **504 Gateway Timeout** instead of **408 Request Timeout**.
    - Generic SSH client/service failures (`SSHClientError` / `SSHServiceError` that are not a more specific connection error) now return **502 Bad Gateway** instead of **500 Internal Server Error**.

### Fixed

- Job metadata no longer fails with `object of type 'NoneType' has no len()` when the batch script is unavailable, e.g. for jobs purged from the Slurm controller or not submitted with `sbatch`. The metadata is now returned with a null `script`.
- Demo Use Cases: updated Flask to 3.1.3 and pip to 26.1.2 to address vulnerabilities ([CVE-2026-3219](https://nvd.nist.gov/vuln/detail/CVE-2026-3219), [CVE-2026-6357](https://nvd.nist.gov/vuln/detail/CVE-2026-6357), [CVE-2026-8643](https://nvd.nist.gov/vuln/detail/CVE-2026-8643), and [CVE-2026-27205](https://nvd.nist.gov/vuln/detail/CVE-2026-27205))

## [2.5.6]

### Added

### Changed

- SSH connection pool locking is now per-user instead of global, reducing unnecessary SSH connection wait times. The max_clients connection pool setting is no longer a hard limit; under a high number of concurrent requests, the limit may be temporarily exceeded.

- Consolidated logging messages and HTTP tracing headers. Forwarded requests now include X-Request-ID and X-Correlation-ID (instead of X-Trace-Id). 

### Fixed

- Allow command execution when the health check is disabled
- Scheduler in connection mode `ssh` was skipped when RESTAPI `url` option was set.

## [2.5.5]

### Added

- Trace logs now include both request and response trace.

### Fixed

- Fixes truncation of `workingDirectory` in job responses for running/pending jobs caused by `squeue`'s default 20-character column width.
- Fixes error handling of downstream services.
- Fixes log tracing



## [2.5.4]

### Added

- Added partition and reservation override parameters to job submission endpoint.
- Added parameter to shows hidden partitions.
- Added reservation status in API response.

### Changed

### Fixed

- Fixes reservations date parsing.

## [2.5.3]

### Added

- Configuration setting `token_endpoint_auth_method` to authenticate the health-check client following [OIDC client authentication standards](https://openid.net/specs/openid-connect-core-1_0.html#ClientAuthentication). Defaults to `client_secret_basic` to match pre-2.5.3 behavior.

### Changed

### Fixed

- Aligned livenessProbe timeout with the check_liveness.py script inner timeout value.

## [2.5.2]

### Added


### Changed

- Unified names for subsystems probing and health status: probing key `filesystems` was renamed to `filesystem` (the old label is deprecated but still valid).


### Fixed

- Proper handling of non unicode chars in ssh commands output.


## [2.5.1]

### Added

- Configurable minimum remaining TTL check for incoming OIDC access tokens
- UserInfo endpoint now also includes user's account information (only on Slurm)
- Adds resources requests and limits to helm chart

### Changed

- Nodes status has been normalized across schedulers.

### Fixed

- Slurm job information is now fetched from both the Slurm DB and the Slurm queue allowing to include ineligible jobs' data.
- Fixed issue with health check liveness at deployment time.


## [2.5.0]

### Added

### Changed

- ***⚠️ Configuration Breaking*** `data_operation` and `data_transfer` settings are now configurable independently for each cluster.
- ***⚠️ Configuration Breaking*** `datatransfer_jobs_directives` setting is now under `data_operation`.

### Fixed

- ***⚠️ API Breaking*** Fix transfer directives serialization, now properties names are properly camelcased (see issue: #162).
- ***⚠️ API Breaking*** Handle job arrays in PBS. Job IDs will be strings, and not integers anymore in the API responses.
- Returns an error if the `transfer_method` chosen for large data transfer is not available.
- Documentation about `streamer` and `wormhole` data transfer methods.
- `buffer_limit` for `/filesystem/<system>/ops/*` operation is now adapted to the value of `settings.data_operation.max_ops_file_size` (it was set to the value by default of 5MB).
- Updated Demo launcher configuration.
- Fix error for PBS jobs when no nodes are assigned to it.
- Remove hardcoded jfrog link from the wormhole download endpoint.
- Customizable Response's headers tracing log.

## [2.4.2]

### Added

- File target check in S3 file transfer job for external file upload.
- `cluster.scheduler.connection_mode` setting to configure how the client connects to the scheduler backend (`ssh`, `rest` or `hybrid`)
- Get jobs now allows to specify the account parameter.
- Fine grained probing services per cluster.

### Changed

- Large file download via s3 no longer appends uuid to file name.

### Fixed
- File transfer examples with .NET

## [2.4.1]

### Added

- Auto-selection of expected signature algorithm when alg attribute is not set in IdP JWKs endpoint.
- Firecrest streamer now computes checksums to validate data transfer
- Firecrest streamer transfer end-point returns immediate errors if target paths have issues.

### Changed

- Firecrest Streamer no longer allows to overwrite existing files.
- Get jobs shows jobs up to one week.
- Firecrest streamer improved error handling, including remote errors.
- SLURM RESTAPI now validates the username claim on the access token from the `auth` configuration.

### Fixed

- Demo Launcher now is adapted correctly to the `data_operation` setup introduced in `2.4.0`
- Old link to the installation documentation
- Timeout value for commands executed via `filesystems/ops` and `status` is now configured with command execution timeout setting
- Stdout, stderr path are now fully expanded
- `probing` configuration is optional now for the `clusters` settings
- Updated documentation for large data upload

## [2.4.0]

### Added

- Compress and Extract end-points now support multiple compression types (none, bz2, gzip, and xz).
- Support for Magic Wormhole data transfer method

### Changed

- The System Name path parameter and the corresponding Cluster name configuration are case insensitive.

### Fixed

- Fixed Slurm sacct integration and data parsing.

- Docker Compose startup: Added dependency for Slurm to wait for Keycloak health check before starting, preventing JWT certificate download failures.
- Upload and Download transfer endpoints now require to specify transfer directives
- Installation docs:
    - Helm charts: FirecREST settings are all included in values.yaml file
    - Changed documentation name from Deployment to Install
- Improved direct upload endpoints size limit checks

## [2.3.1]

### Added

### Changed

- New data_operation setting to replace storage. The new setting decouples the max_ops_file_size parameter from the data_transfer settings that are now a child parameter of data_operation. Also, data_transfer can be of multiple types.
- Certificates debug information when SSH connection fails

### Fixed

## [2.3.0]

### Added

- Add support for the OpenPBS scheduler.
- Add support for the DeiC ssh certificate authority.
- Allows to set the JWT claim that contains the username.

### Changed

- `/filesystem/cluster-slurm-ssh/ops/view` endpoint now accepts `size` and `offset` parameters to read an arbitrary chunk of a file

### Fixed

## [2.2.8]

### Added

- Refactor FastAPI models for Slurm, in order to make it easier to add new schedulers.
- Make cp recursive so that directories can also be copied and add the option to keep symbolic links.
- Support for clusters configuration files on option in Helm Chart: if enabled the a `firecrest-cluster-configs` ConfigMap is expected to expose YAML files for clusters configuration.

### Changed

### Fixed

- Fixed Slurm timestamps parsing issues, timezone was not properly handled.

## [2.2.7]

### Added

- Query parameter `allusers` in `GET /compute/jobs` to show all visible jobs for the user in the scheduler
- Environment variable `UVICORN_LOG_CONFIG` to enable [Uvicorn log configuration](https://www.uvicorn.org/settings/#logging) file path (analog to `--log-config`)

### Changed

### Fixed

- Show nodes from hidden partitions using Slurm CLI
- Fixed reservation start and end datatime parsing.
- Handles instances where no Job exit status is provided.
- Fixed unnecessary user keys retrieval with SSH connection pool.
- Fixed proper SSH process termination on timeout.
- `UVICORN_LOG_CONFIG` value on helm chart

## [2.2.6]

### Added

- `account` optional parameter to job submission request
- `script_path` optional parameter for submitting jobs from a remote file
- JupyterHub example
- Documentation for logging architecture
- Workflow orchestrator example
- UI browser app example
- POST and PUT bodies request examples
- Documentation and examples in C# .NET

### Changed

- Documentation for logging architecture
- Images for documentation
- Description of API definition

### Fixed

## [2.2.5]

### Added
- Log for request and command execution tracing

### Changed

### Fixed

- Fix health check for older versions of Slurm REST API (< v0.0.42)

## [2.2.4]

### Added

### Changed

- Slurm health check now uses "scontrol ping"

### Fixed

- Disabled cluster health checks won't cause errors
- Github pages changed to allow mkdocs syntax for notes and code samples

## [2.2.3]

### Added

- New /status/liveness end-point (no auth is required)

### Changed


### Fixed

- Improved health checker reliability
- Fixed Demo launcher when no public certificate is provided

## [2.2.2]

### Added

### Changed

### Fixed

- Demo launcher ssh login node checks socket connection instead executing a ping
- Removed deprecated keycloak configuration from docker dev environment

## [2.2.1]

### Added
- FirecREST Web UI has been added to the demo image.

### Changed

### Fixed

- Templates for upload and download using `filesystems/transfer` endpoint.
- Return error code 408 when basic commands timeout on the cluster.

## [2.2.0]

### Added

- Added `/filesystem/{system_name}/transfer/compress` and `/filesystem/{system_name}/transfer/extract`
  - `compress` operations (on `transfer` and `ops` endpoints) accept `match_pattern` parameter to compress files using `regex` syntax.
- Added new FirecREST demo image.
- Added support for private key passphrase.
### Changed
- Images are now built for multiple platforms: linux/amd64, linux/arm64

### Fixed


## [2.1.4]

### Fixed

Helm Chart now allows to dynamically set volumes and annotations.


## [2.1.3]

### Added

Initial release.

# OpportunityOS database recovery investigation

**November 22, 2026 · Asia/Kolkata**

**Status · December 3, 2026.** The instance described here was reached again and is now at `e705_recruiter_intelligence` with 31 public tables and 6,027 data rows. This investigation remains the record of the outage and of the archive audit. [Live integrity report](OPPORTUNITYOS_LIVE_DATABASE_INTEGRITY_REPORT.md) · [Current results](PHASE_5_TEST_RESULTS.md)

At the time of the investigation, the original database was **unreachable and its current identity remained unverified**. Docker Desktop’s Linux engine was unavailable. Both Docker virtual disks are present at the registered location, but their presence alone cannot establish that the original PostgreSQL volume or its records still exist. The newest validated logical backup found is the **November 3 pre-Phase-3 archive**.

## Configuration and original identity

- The API gets its effective URL from `apps/api/.env`. There was no process-level `DATABASE_URL` override. The driver is SQLAlchemy with psycopg, and the configured destination is `172.18.16.103:5432/opportunityos`.
- Compose declares `opportunityos-postgres` using `postgres:17-alpine`, with a host port default of 5432 and the named volume key `opportunityos_postgres_data` mounted at `/var/lib/postgresql/data`. The actual volume name can include a Compose project prefix. The Compose definitions establish the intended topology. Live mount, network, port, and health state remain unknown.
- The November 3 archive identifies the historical database as `opportunityos` on PostgreSQL 17.11 at Alembic revision `e702_discovery`. Phase 3 records document a later upgrade to `e703_resume`. The current live revision and schema could not be queried. [Phase 3 completion record](PHASE_3_COMPLETION.md)

## Docker and endpoint findings

| Check | Observed result |
| --- | --- |
| Selected Docker context | `desktop-linux`. Its `dockerDesktopLinuxEngine` named pipe was absent. The default context's `docker_engine` pipe was also absent. |
| Container and volume inventory | `docker ps -a`, Compose `ps -a`, filtered volume listing and container inspection failed at the daemon connection. These results cannot establish presence, absence, recreation or renaming. |
| Windows and WSL | `com.docker.service` and the WSL2 `docker-desktop` distribution were stopped. `WSLService` was running. Windows had no PostgreSQL service or listener on port 5432 at the time of inspection. |
| WSL networking | The host-side WSL adapter had `172.18.16.1/20`. The historical configured address `172.18.16.103` lies in that subnet. The current Docker guest and container addresses could not be obtained with the distribution stopped. |
| Docker system disk | `ext4.vhdx` (Docker Desktop system disk), 109,051,904 bytes, modified November 22 at 10:10:11. |
| Docker data disk | `docker_data.vhdx` (Docker Desktop data disk), 29,350,690,816 bytes, modified November 21 at 20:42:10. The file was inspected by filesystem metadata only. |

The stopped Docker runtime and missing engine pipes explain the failed Docker inspection and are consistent with the missing database listener. Why Docker stopped and whether the saved guest address changed remain unknown.

| Candidate | Result using existing settings |
| --- | --- |
| `172.18.16.103:5432/opportunityos` | psycopg connection timed out before authentication. PostgreSQL returned no SQLSTATE. The application’s verification helper also failed through SQLAlchemy. |
| `127.0.0.1:5432/opportunityos` | psycopg connection timed out before authentication. PostgreSQL returned no SQLSTATE. |
| `[::1]:5432/opportunityos` | psycopg connection timed out before authentication. PostgreSQL returned no SQLSTATE. |
| Current Docker or native PostgreSQL endpoint | No verified candidate was available. |

## Backup inventory and validation

The search covered the project, documented private backup directory, relevant Windows user folders and Docker storage. Three OpportunityOS logical archives were identified. The Docker data disk is separate runtime storage. The archives are stored in a private backup directory outside the repository; the table shows filenames only.

| Archive | Bytes | Created and modified, local time | SHA-256 | Recorded checksum |
| --- | ---: | --- | --- | --- |
| `phase1-20261102-230511.dump` | 2,450,882 | Nov 2 23:05:12 for both | `dd1688d3953b79ec5250b21449a8d8b24040f11e3e0695b04be1f83e0b8758ba` | No archive hash found in the Phase 1 manifest |
| `phase2-before-20261103-010618.dump` | 2,494,470 | Nov 3 01:06:19 for both | `90ff3fdbafb79026874213d9ea486c7f4119bb720822de6e1c2b853a252f5945` | No archive hash found in the Phase 2 manifest |
| `phase3-before-20261103-135412.dump` | 4,802,561 | Nov 3 13:54:12, modified 13:54:13 | `d45f9a7fa22c86def7801da0c413ef7494242f622c226bc1194e3994880d6d1b` | Matches the Phase 3 manifest |

All three are PostgreSQL custom-format archives with database name `opportunityos`, server version 17.11 and the expected public schema. The first two have unset table data offsets. Their data blocks were read sequentially and decompressed offline, yielding all 19 table streams in each archive. Both matched their historical table counts, and the second matched 17 recorded primary-key hashes. The newest archive has offsets and was read directly with pgdumplib. All 21 recorded table counts and all available primary-key sets matched its manifest. This was an offline structural and data check. A restore was outside the investigation. [PostgreSQL custom archive implementation](https://raw.githubusercontent.com/postgres/postgres/REL_17_STABLE/src/bin/pg_dump/pg_backup_custom.c) · [pgdumplib](https://pypi.org/project/pgdumplib/) · [Phase 3 manifest](verification/PHASE_3_DATA_BASELINE.json)

| Snapshot | Alembic revision | Companies | Leads | Opportunities | Applications | Messages |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Phase 1 archive | `d6e7f8g9h0i1` | 315 | 1 | 630 | 0 | 2 |
| Phase 2 archive | `e701_internship` | 319 | 1 | 652 | 1 | 2 |
| Phase 3 archive | `e702_discovery` | 589 | 1 | 1,229 | 1 | 2 |
| Current live database | Unverified | — | — | — | — | — |

The historical `leads` table is the contact identity source. The live differences from November 3, including retained IDs, missing IDs, and records added after the backup, could not be measured.

## Recovery helper

`apps/api/scripts/check_local_database.py` ran in its default verification mode and returned exit code 1. That mode opens the configured URL with a four-second timeout, switches the transaction to read-only after connecting and checks the database name and an opportunity count. Its generic error hides the distinction between network timeout and authentication failure. The independent driver probes confirmed timeouts.

Repair mode assumes an exact container name, an accessible Docker daemon, a live Docker WSL address and a published port. It uses database name, username, PostgreSQL major version and an opportunity count as its identity checks. These can match a replacement instance. It does not verify the original mount, revision or primary-key set. It also writes the local URL before rechecking the effective settings. The helper cannot independently identify the original database in the current state. Repair mode was not invoked.

## Next recovery steps after owner confirmation

1. Preserve the registered Docker storage. Confirm a controlled start of the existing Docker Desktop instance, since a container with a restart policy can start automatically and PostgreSQL startup can write to its data directory.
2. Once the daemon is available, inventory all running and stopped containers and match their mount references to the existing PostgreSQL volume. Confirm the network, current IP, approved port mapping and health before authenticating. Resolve any ambiguity among candidate containers with the owner.
3. On the identified candidate, use the existing credentials and a read-only transaction to record database name, server version, Alembic revision, tables, counts and primary-key sets. Compare the original key sets with the November 3 manifest and account for later legitimate changes. Verify the application’s SQLAlchemy connection to the same instance.
4. If the verified endpoint has changed, request authorization for a host/port-only local configuration change. Capture and validate a new private backup before considering any migration. Keep the November 3 archive as historical evidence.

The scope of this run ended at investigation. No restore, migration, credential change, or Docker storage operation was performed.

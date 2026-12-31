# Engineering guide

## Data flow

Fixed read-only probes or an offline fixture → validated metrics → per-metric threshold decision → HTML/CSV/JSON. An optional previous report contributes numeric deltas. Periodic snapshots retain per-sample folders.

## Interfaces

psutil supplies CPU, memory, storage, network counts and process data. Linux sysfs supplies PCI and EDAC inventory when exposed. Sourced system inventory excludes addresses, serials and hostnames. Optional kernel journal and SMART subprocesses have timeouts. The kernel report stores a line count, with up to 100 visible lines from the current boot, and no log messages.

## Verification plan

Use the offline fixture for exact status counts, mock thresholds/commands and run a real unprivileged Linux snapshot. SMART status parser tests exercise success/failure output. A physical server is needed to validate sensor paths, storage-health behavior and ECC visibility.

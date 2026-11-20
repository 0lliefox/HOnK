#!/bin/bash
# Make and start a job's private, throwaway Postgres:   start_postgres.sh DATA_DIR PORT [SETTING ...]
#
# initdb makes the cluster in DATA_DIR (superuser fox), each SETTING ("name = value") is appended to its
# postgresql.conf, and the server listens on localhost:PORT and nowhere else. Every client of a job's database connects
# over TCP to localhost, so the server makes no Unix-domain socket. A socket's path is limited to 107 bytes on Linux
# (103 on macOS) and Postgres does not start without the sockets it is asked for: with the socket in DATA_DIR, a job
# whose folder had a longer name failed before doing anything (post_release 2876188, 18 Nov 2026: 109 bytes under
# final_v2.0.0_10da956/). If the server does not start, its log goes to stderr before this exits 1, so the job's log
# shows why even after the job's clean-up has removed DATA_DIR.
#
# DATA_DIR must be on the node's own disk. Postgres takes an interrupted open() of one of its files as fatal (it
# retries interrupted reads and writes, not opens), and a network file system interrupts opens when it is under strain:
# from 06:50 on 19 Nov 2026 Comet's /nobackup (Lustre) stopped six performance tasks in initdb with "could not open
# file ...: Interrupted system call". On Comet the node's own disk is /scratch (an SSD on every node, for a job's
# temporary files). A DATA_DIR on a network file system, or on a disk with less free space than HONK_PG_MIN_FREE_GB
# (default 100, more than a full build's database), is refused before anything is made.
set -euo pipefail
[ $# -ge 2 ] || { echo "usage: $0 DATA_DIR PORT [SETTING ...]" >&2; exit 2; }
DATA=$1 PORT=$2
shift 2
parent=$(dirname "$DATA")
fstype=unknown
if stat --version > /dev/null 2>&1; then fstype=$(stat -f -c %T "$parent"); fi   # GNU stat (Linux); macOS has none
case $fstype in
    lustre|nfs*|gpfs|ceph*|fuse*|smb*|cifs|panfs|beegfs)
        echo "FAIL: $DATA is on a network file system ($fstype); put a job's Postgres on the node's own disk" >&2
        exit 1 ;;
esac
need_gb=${HONK_PG_MIN_FREE_GB:-100}
free_kb=$(df -Pk "$parent" | awk 'NR == 2 {print $4}')
[ "$free_kb" -ge $(( need_gb * 1024 * 1024 )) ] || {
    echo "FAIL: $parent has $(( free_kb / 1024 / 1024 )) GB free, under the $need_gb GB a job's Postgres may need" >&2
    exit 1; }
initdb -D "$DATA" -U fox > /dev/null
{ for setting in "$@"; do echo "$setting"; done
  echo "listen_addresses = 'localhost'"
  echo "unix_socket_directories = ''"; } >> "$DATA/postgresql.conf"
if ! pg_ctl -D "$DATA" -l "$DATA/pg_log.txt" -o "-p $PORT" -w start > /dev/null; then
    echo "FAIL: Postgres did not start on $DATA (port $PORT). Its log:" >&2
    cat "$DATA/pg_log.txt" >&2 || true
    exit 1
fi

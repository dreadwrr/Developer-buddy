#!/usr/bin/env python3
# pstsrg.py - Process and store logs in a SQLite database, encrypting the database       12/05/2026
import base64
import getpass
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any
from hanlyparallel import hanly_parallel
from pyfunctions import ap_decode
from pyfunctions import GREEN, RESET  # CYAN,
from pyfunctions import collision_check
from pyfunctions import convert_mime_to_int
from pyfunctions import getcount
from pyfunctions import getnm
from pyfunctions import get_mime_map
from pyfunctions import intst
from pyfunctions import removefile
from pyfunctions import to_bool
from pyfunctions import unescf_py


# Globals
QUOTED_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')

COLUMNS = [
    'timestamp TEXT',
    'filename TEXT',
    'changetime TEXT',
    'inode INTEGER',
    'accesstime TEXT',
    'checksum TEXT',
    'entropy REAL',
    'mime_id INTEGER',
    'filesize INTEGER',
    'symlink TEXT',
    'owner TEXT',
    '`group` TEXT',
    'permissions TEXT',
    'casmod TEXT',
    'target TEXT',
    'lastmodified TEXT'
]


def encr(database, opt, email, no_compression, dcr=False):
    try:
        cmd = [
            "gpg",
            "--yes",
            "--encrypt",
            "-r", email,
            "-o", opt,
        ]
        if no_compression:
            cmd.extend(["--compress-level", "0"])
        cmd.append(database)
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        if not dcr:
            removefile(database)
        return True
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Failed to encrypt: {e} return_code: {e.returncode}")
        combined = "\n".join(filter(None, [e.stdout, e.stderr]))
        if combined:
            print("[OUTPUT]\n" + combined)
    except FileNotFoundError as e:
        print("[ERROR] File not found possibly:", database, " error:", e)
    except Exception as e:
        print(f"[ERROR] general exc encr: {e} {type(e).__name__} \n {traceback.format_exc()}")
    return False


def decr(src, opt):
    if os.path.isfile(src):
        try:
            cmd = [
                "gpg",
                "--yes",
                "--decrypt",
                "-o", opt,
                src
            ]
            subprocess.run(cmd, capture_output=True, text=True, check=True)
            return True
        except subprocess.CalledProcessError as e:
            print(f"[ERROR] Decryption failed:  {e} return_code: {e.returncode}")
            combined = "\n".join(filter(None, [e.stdout, e.stderr]))
            if combined:
                print("[OUTPUT]\n" + combined)

        except FileNotFoundError as e:
            print("GPG not found. Please ensure GPG is installed. or could not find file:", src, "error:", e)
        except Exception as e:
            print(f"[ERROR] decr Unexpected exception err: {e} {type(e).__name__} \n {traceback.format_exc()}")
    else:
        print(f"[ERROR] File {src} not found. Ensure the .gpg file exists.")

    return False


def table_has_data(conn, table_name):
    c = conn.cursor()
    c.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name=?
    """, (table_name,))
    if not c.fetchone():
        c.close()
        return False
    c.execute(f"SELECT 1 FROM {table_name} LIMIT 1")
    res = c.fetchone() is not None
    c.close()
    return res


def create_table(c, table, unique_columns, e_cols=None):
    columns = [
        'id INTEGER PRIMARY KEY AUTOINCREMENT',
        *COLUMNS
    ]
    if e_cols:
        if isinstance(e_cols, str):
            e_cols = [col.strip() for col in e_cols.split(',') if col.strip()]
        columns += e_cols

    col_str = ',\n      '.join(columns)
    unique_str = ', '.join(unique_columns)
    sql = f'''
    CREATE TABLE IF NOT EXISTS {table} (
    {col_str},
    UNIQUE({unique_str})
    )
    '''
    c.execute(sql)

    sql = 'CREATE INDEX IF NOT EXISTS'

    if table == 'logs':
        c.execute(f'{sql} idx_logs_checksum ON logs (checksum)')
        c.execute(f'{sql} idx_logs_filename ON logs (filename)')
        # c.execute(f'{sql} idx_logs_checksum_filename ON logs (checksum, filename)')  # Composite
        c.execute(f'{sql} idx_logs_collision ON logs (checksum, filesize, filename)')
    else:
        c.execute(f'{sql} idx_sys_checksum ON sys (checksum)')
        c.execute(f'{sql} idx_sys_filename ON sys (filename)')
        # c.execute(f'{sql} idx_sys_checksum_filename ON sys (checksum, filename)')
        c.execute(f'{sql} idx_logs_collision ON logs (checksum, filesize, filename)')


def create_db(database, action=False):
    print('Initializing database...')

    conn = sqlite3.connect(database)
    c = conn.cursor()

    create_table(c, 'logs', ('timestamp', 'filename', 'changetime', 'checksum'), ['hardlinks INTEGER', 'mtime_us INTEGER'])

    create_table(c, 'sys', ('timestamp', 'filename', 'changetime', 'checksum'), ['count INTEGER', 'mtime_us INTEGER'])

    tables = [
        '''
        CREATE TABLE mime_types (
            id INTEGER PRIMARY KEY,
            mime TEXT UNIQUE NOT NULL,
            mime_primary TEXT,
            mime_subtype TEXT
        )
        ''',
        '''
        CREATE TABLE IF NOT EXISTS stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT,
            timestamp TEXT,
            filename TEXT,
            changetime TEXT,
            UNIQUE(timestamp, filename, changetime)
            )
        '''
    ]

    for sql in tables:
        c.execute(sql)

    conn.commit()
    if action:
        return (conn)
    else:
        conn.close()


def insert(log, conn, c, table, add_column=None):  # Log, sys

    columns = [
        'timestamp', 'filename', 'changetime', 'inode', 'accesstime',
        'checksum', 'entropy', 'mime_id', 'filesize', 'symlink',
        'owner', '`group`', 'permissions', 'casmod', 'target',
        'lastmodified'
    ]
    if add_column:
        if isinstance(add_column, (tuple, list)):
            columns.extend(add_column)
        else:
            raise TypeError("add_column must be str, tuple, or list")
    placeholders = ', '.join(['?'] * len(columns))
    col_str = ', '.join(columns)
    c.executemany(
        f'INSERT OR IGNORE INTO {table} ({col_str}) VALUES ({placeholders})',
        log
    )

    if table == 'logs':
        blank_row = tuple([None] * len(columns))
        c.execute(
                f'INSERT INTO {table} ({col_str}) VALUES ({", ".join(["?"]*len(columns))})',
                blank_row
        )

    conn.commit()


def insert_if_not_exists(action, timestamp, filename, changetime, conn, c):  # Stats
    timestamp = timestamp or None
    c.execute('''
    INSERT OR IGNORE INTO stats (action, timestamp, filename, changetime)
    VALUES (?, ?, ?, ?)
    ''', (action, timestamp, filename, changetime))
    conn.commit()


def insert_mimes(cur, new_mime_rows):
    if not new_mime_rows:
        return
    cur.executemany(
        "INSERT INTO mime_types (id, mime, mime_primary, mime_subtype) VALUES (?, ?, ?, ?)",
        new_mime_rows
    )


def parse_line(line):
    quoted_match = QUOTED_RE.search(line)
    if not quoted_match:
        return None
    raw_filepath = quoted_match.group(1)

    filepath = raw_filepath  # escaped but decoded in parselog

    # Remove quoted path
    line_without_file = line.replace(quoted_match.group(0), '').strip()
    other_fields = line_without_file.split()

    if len(other_fields) < 7:
        return None

    timestamp1_subfld1 = None if other_fields[0] in ("", "None") else other_fields[0]
    timestamp1_subfld2 = None if other_fields[1] in ("", "None") else other_fields[1]
    timestamp1 = None if not timestamp1_subfld1 or not timestamp1_subfld2 else f"{timestamp1_subfld1} {timestamp1_subfld2}"
    if not timestamp1:
        return None

    timestamp2_subfld1 = None if other_fields[2] in ("", "None") else other_fields[2]
    timestamp2_subfld2 = None if other_fields[3] in ("", "None") else other_fields[3]
    timestamp2 = None if not timestamp2_subfld1 or not timestamp2_subfld2 else f"{timestamp2_subfld1} {timestamp2_subfld2}"

    inode = other_fields[4]

    timestamp3_subfld1 = None if other_fields[5] in ("", "None") else other_fields[5]
    timestamp3_subfld2 = None if other_fields[6] in ("", "None") else other_fields[6]
    timestamp3 = None if not timestamp3_subfld1 or not timestamp3_subfld2 else f"{timestamp3_subfld1} {timestamp3_subfld2}"

    rest = other_fields[7:]

    return [timestamp1, filepath, timestamp2, inode, timestamp3] + rest


def to_int_or_none(value, field, line):
    try:
        return int(value)
    except (TypeError, ValueError) as e:
        print(f"parselog invalid integer {field} {repr(value)} {line} err: {e}")
        return None


def to_float_or_none(value, field, line):
    try:
        return float(value)
    except (TypeError, ValueError):
        # print(f"parselog not a float entropy {field} {repr(value)} {line} err: {e}")
        return None


def decode_link(filename, sym, target):
    if sym == 'y' and target:
        try:
            target = base64.b64decode(target).decode("utf-8")
            return unescf_py(target)
        except ValueError:
            print("couldnt decode. invalid base64 symlink target:", target, "for symlink", filename)
        except OSError:
            print("skipped error resolving symlink target, file:", filename)
    return None


def parselog(file, table, checksum=None):

    results = []

    with open(file, 'r') as file:

        for line in file:
            try:
                inputln = parse_line(line)
                if not inputln or not inputln[1].strip():
                    continue

                n = len(inputln)
                if table == 'sortcomplete':
                    if checksum:
                        if n < 18:
                            print(f"parselog file: {line} record length less than required 18. skipping")
                            continue
                    else:
                        if n < 10:
                            print(f"parselog file: {line} record length less than required 10. skipping")
                            continue

                timestamp = inputln[0]

                filename = ap_decode(inputln[1])

                changetime = inputln[2]
                ino = None if inputln[3] in ("", "None") else inputln[3]
                accesstime = inputln[4]
                checks = None if n > 5 and inputln[5] in ("", "None") else (inputln[5] if n > 5 else None)
                entropy = None if n > 6 and inputln[6] in ("", "None") else (inputln[6] if n > 6 else None)
                mime = None if n > 7 and inputln[7] in ("", "None") else (inputln[7] if n > 7 else None)
                sze = None if n > 8 and inputln[8] in ("", "None") else (inputln[8] if n > 8 else None)
                sym = None if n <= 9 or inputln[9] in ("", "None") else inputln[9]
                onr = None if n <= 10 or inputln[10] in ("", "None") else inputln[10]
                gpp = None if n <= 11 or inputln[11] in ("", "None") else inputln[11]
                pmr = None if n <= 12 or inputln[12] in ("", "None") else inputln[12]
                cam = None if n <= 13 or inputln[13] in ("", "None") else inputln[13]
                timestamp1 = None if n <= 14 or inputln[14] in ("", "None") else inputln[14]
                timestamp2 = None if n <= 15 or inputln[15] in ("", "None") else inputln[15]
                lastmodified = None if not timestamp1 or not timestamp2 else f"{timestamp1} {timestamp2}"
                hardlink = None if n <= 16 or inputln[16] in ("", "None") else inputln[16]

                inode = to_int_or_none(ino, "inode", line)

                if table == 'sys':
                    filesize = to_int_or_none(sze, "filesize", line)
                    entropy = to_float_or_none(entropy, "entropy", line)
                    us = timestamp1
                    usec = to_int_or_none(us, "usec", line)
                    target = decode_link(filename, sym, timestamp2)
                    lastmodified = None
                    count = 0
                    results.append((timestamp, filename, changetime, inode, accesstime, checks, entropy, mime, filesize, sym, onr, gpp, pmr, cam, target, lastmodified, count, usec))

                elif table == 'sortcomplete':
                    if checksum:
                        filesize = to_int_or_none(sze, "filesize", line)
                        entropy = to_float_or_none(entropy, "entropy", line)
                        us = None if n <= 17 or inputln[17] in ("", "None") else inputln[17]
                        usec = to_int_or_none(us, "usec", line) if checksum else us
                        hashed = None if n <= 18 or inputln[18] in ("", "None") else inputln[18]
                    else:
                        filesize = None
                        cam = checks
                        timestamp1 = entropy
                        timestamp2 = mime
                        lastmodified = None if not timestamp1 or not timestamp2 else f"{timestamp1} {timestamp2}"
                        hardlink = sze
                        usec = to_int_or_none(sym, "sym", line)
                        hashed = onr
                        checks = entropy = mime = sze = sym = onr = gpp = None
                    hardlink_count = to_int_or_none(hardlink, "hardlink_count", line) if checksum else hardlink
                    target = hashed
                    target = decode_link(filename, sym, target)
                    results.append((timestamp, filename, changetime, inode, accesstime, checks, entropy, mime, filesize, sym, onr, gpp, pmr, cam, target, lastmodified, hardlink_count, usec))
                else:
                    raise ValueError("Supplied table not in accepted boundaries: sys or sortcomplete. value supplied", table)
            except Exception as e:
                print(f'Problem detected in parser parselog for line {line} err: {type(e).__name__}: {e}')

    return results


def statparse(line, outputlist):
    parts = line.strip('\n').split(maxsplit=5)
    if len(parts) < 6:
        return
    action = parts[0]
    date = None if parts[1] == "None" else parts[1]
    time = None if parts[2] == "None" else parts[2]
    cdate = None if parts[3] == "None" else parts[3]
    ctime = None if parts[4] == "None" else parts[4]
    filename = parts[5]

    timestamp = None if date is None or time is None else f"{date} {time}"
    changetime = None if cdate is None or ctime is None else f"{cdate} {ctime}"

    if filename:
        outputlist.append((action, timestamp, changetime, filename))


def hash_system_profile(script_path, checkMETHOD, turbo):

    sys_results = []

    # print(f'{CYAN}Generating system profile from base .xzms.{RESET}')
    # print("Turbo is:", turbo)
    # result = subprocess.run(["/usr/local/recent-changes/sysprofile", checkMETHOD, turbo], capture_output=True, text=True)
    # r = result.returncode

    # stdin=subprocess.PIPE,
    # cwd=script_dir,
    proc = subprocess.Popen(
        [script_path + "/sysprofile", checkMETHOD, turbo],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True
    )
    stdout = proc.stdout
    if stdout is None:
        raise RuntimeError("stdout is None")

    all_output = []
    last_line = ""

    try:
        for line in stdout:
            # print(repr(line))
            print(last_line)
            last_line = line.strip()
            # if "Filename or Selection" in line:
            #     print("Filename or Selection")
            #     uinpt = input().strip()
            #     if uinpt:
            #         if proc.stdin is not None:
            #             proc.stdin.write(uinpt + '\n')
            #             proc.stdin.flush()
            # else:
            #     all_output.append(line)
            all_output.append(line)

    except KeyboardInterrupt:
        proc.terminate()

    proc.wait()
    r = proc.returncode

    if r != 0:
        if r == 6:
            print("SORTCOMPLETE was empty.")
        else:
            print("return code:", r)
        print("Bash failed to hash profile.")
    else:
        try:

            sortcomplete_path = last_line  # result.stdout.strip()

            if os.path.isfile(sortcomplete_path):

                sys_results = parselog(sortcomplete_path, 'sys')   # sys

                sortcomplete_dir = os.path.dirname(sortcomplete_path)

                if os.path.isdir(sortcomplete_dir):
                    if "tmp" in sortcomplete_dir and "_" in sortcomplete_path:
                        shutil.rmtree(sortcomplete_dir)
            else:
                print("hash_system_profile Missing SORTCOMPLETE")

            return sys_results

        except Exception as e:
            print(f"exception hash_system_profile likely parsing error: {e} :{type(e).__name__} \n{traceback.format_exc()}")

    return None


def get_user():
    """ read from environ inaccurate """
    user = None
    try:
        user = getpass.getuser()
        #  user = pwd.getpwuid(os.geteuid()).pw_name
    except (KeyError, OSError):
        print("unable to get username attempting fallback")
    if not user:
        try:
            user = Path.home().parts[-1]
        except RuntimeError as e:
            raise RuntimeError("unable to find current user.") from e
    return user


# required for batch deleting keys
def get_key_fingerprint(email, no_key=False):
    cmd = ["gpg", "--list-keys", "--with-colons", email]
    # if no_key:
    #     cmd = ["sudo"] + cmd
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True
    )
    for line in result.stdout.split('\n'):
        if line.startswith('fpr:'):
            return line.split(':')[9]
    return None


def delete_gpg_keys(usr, email, dbtarget, logpst, statpst, ctimecache):

    def exec_delete_keys(usr, current_usr, email, fingerprint):
        silent: dict[str, Any] = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}

        if usr == 'root':
            subprocess.run(["gpg", "--batch", "--yes", "--delete-secret-keys", fingerprint], **silent)
            subprocess.run(["gpg", "--batch", "--yes", "--delete-keys", fingerprint], **silent)
        else:
            subprocess.run(["gpg", "--batch", "--yes", "--delete-secret-keys", fingerprint], **silent)
            subprocess.run(["gpg", "--batch", "--yes", "--delete-keys", fingerprint], **silent)
            if current_usr == 'root':
                subprocess.run(["sudo", "-u", usr, "gpg", "--batch", "--yes", "--delete-secret-keys", fingerprint], **silent)
                subprocess.run(["sudo", "-u", usr, "gpg", "--batch", "--yes", "--delete-keys", fingerprint], **silent)
            else:
                subprocess.run(["sudo", "gpg", "--batch", "--yes", "--delete-secret-keys", fingerprint], **silent)
                subprocess.run(["sudo", "gpg", "--batch", "--yes", "--delete-keys", fingerprint], **silent)
        print("Keys cleared for", email, " fingerprint: ", fingerprint)

    while True:

        uinp = input(f"Warning recent.gpg will be cleared. Reset\\delete gpg keys for {email} (Y/N): ").strip().lower()
        if uinp == 'y':
            confirm = input("Are you sure? (Y/N): ").strip().lower()
            if confirm == 'y':

                result = False

                current_usr = get_user()

                # # look in root for key
                # fingerprint = get_key_fingerprint(email, no_key=True)
                # if fingerprint:
                #     result = True
                #     # delete for user and root
                #     exec_delete_keys(usr, current_usr, email, fingerprint)

                # look for key in user
                fingerprint = get_key_fingerprint(email)
                if fingerprint:
                    result = True
                    exec_delete_keys(usr, current_usr, email, fingerprint)

                # removefile(ctimecache)
                # removefile(dbtarget)

                if result:
                    # print(f"\nDelete {dbtarget} if it exists as it uses the old key pair.")
                    return 0
                else:
                    print(f"No key found for {email}")
                    return 2

            else:
                uinp = 'n'

        if uinp == 'n':
            print("quit")
            return 1
        else:
            print("Invalid input, please enter 'Y' or 'N'.")


# trying to insert data if anything fails dont encrypt it at the end .
# if hybrid analysis fails it doesnt effect the data
# if only encryption fails leave the db file so it can be manually encrypted with pasted command.
# error codes 2 & 3 are gpg problems. error code 4 is database problem. error code 1 is permissive or general failure
def main():

    # read in the array. Created files for hanly format path|inode\0
    data = sys.stdin.buffer.read()
    created_files = []
    if data:
        created_files = data.rstrip(b"\0").split(b"\0")
        created_files = [f.decode("utf-8") for f in created_files if f]
    created = {}
    # for arg in sys.argv[14:]:
    for create in created_files:
        path, inode = create.rsplit("//|", 1)  # arg.rsplit
        created[path] = inode
    # end read in the array
    # SORTCOMPLETE $COMPLETE $pydbpst $rout $checkSUM $checkMETHOD $cdiag $USR $email $mMODE $ANALYTICSECT $proteusSHIELD $compLVL $total_files
    xdata = sys.argv[1]   # data source
    complete = sys.argv[2]   # nsf
    dbtarget = sys.argv[3]   # the target
    rout = sys.argv[4]    # tmp holds action
    checksum = to_bool(sys.argv[5])   # important
    checkMETHOD = sys.argv[6]
    cdiag = to_bool(sys.argv[7])    # setting
    user = sys.argv[8]
    email = sys.argv[9]
    turbo = sys.argv[10]   # mc
    analyticSECT = to_bool(sys.argv[11])
    ps = to_bool(sys.argv[12])   # proteusshield
    compLVL = int(sys.argv[13])
    # total_files = int(sys.argv[14])

    stats = []
    parsed = []
    parsed_sys = []

    outfile = getnm(dbtarget, '.db')
    sys_table = "sys"

    scr = '/tmp/scr'
    cerr = '/tmp/cerr'

    # new_database = False
    csum = False
    db_error = False
    goahead = True
    is_ps = False
    conn = None

    res = 0

    ha_total_time = logger_total_time = 0
    unique_files = 0

    # original with a temp dir cant leave db to reencrypt if everything succeeds but only reencryption fails. so leave in app directory with proper perms
    # TEMPDIR = tempfile.gettempdir()
    # TEMPDIR = tempfile.mkdtemp()
    # os.makedirs(TEMPDIR, exist_ok=True)
    # with tempfile.TemporaryDirectory(dir=TEMPDIR) as mainl:
    # dbopt = getnm(dbtarget, 'db')   # generic output database
    # with tempfile.TemporaryDirectory(dir='/tmp') as tempdir:
    #     dbopt = os.path.join(tempdir, dbopt)

    app_dir = os.path.dirname(dbtarget)
    dbopt = os.path.join(app_dir, outfile)

    if os.path.isfile(dbtarget):
        sts = decr(dbtarget, dbopt)
        if not sts:
            print('Find out why db not decrypting or delete it to make a new one.')
            return 2
    else:
        try:
            conn = create_db(dbopt, action=True)
            print(f'{GREEN}Persistent database created.{RESET}')
            goahead = False
        except Exception as e:
            print("Failed to create db:", e)
    if not conn:
        if not os.path.isfile(dbopt):
            print("pstsrg.py couldnt locate database: ", dbopt, " quiting.")
            return 1
        conn = sqlite3.connect(dbopt)
    with conn:
        c = conn.cursor()

        parsed = parselog(xdata, 'sortcomplete', checksum)   # SORTCOMPLETE/Log

        # 07/20/2026
        new_mime_rows = []

        mime_hashmap, id_to_mime = get_mime_map(c)
        # map mime str to an int for database
        parsed, new_mime_rows, next_mime_id = convert_mime_to_int(parsed, mime_hashmap, id_to_mime)

        if table_has_data(conn, sys_table):
            is_ps = True
        else:
            # initial Sys profile
            if ps and checksum:
                create_table(c, sys_table, ('timestamp', 'filename', 'changetime', 'checksum',), ['count INTEGER', 'mtime_us INTEGER'])
                script_path = str(Path(__file__).resolve().parent)
                parsed_sys = hash_system_profile(script_path, checkMETHOD, turbo)

                if parsed_sys:

                    parsed_sys, new_mime_rows, _ = convert_mime_to_int(parsed_sys, mime_hashmap, id_to_mime, next_mime_id, new_mime_rows)

                    try:

                        insert(parsed_sys, conn, c, sys_table, ['count', 'mtime_us'])

                    except Exception as e:
                        print(f'sys db failed insert {e}  {type(e).__name__} \n{traceback.format_exc()}')
                        db_error = True

            elif ps:
                print('Sys profile requires the setting checksum to index')

        # Log
        if parsed:

            count = getcount(c)
            if count < 1:
                # new_database = True
                goahead = False
            if goahead:   # Hybrid analysis. Skip first pass ect.

                try:

                    csum, ha_total_time, logger_total_time = hanly_parallel(rout, scr, cerr, parsed, created, id_to_mime, checksum, dbopt, is_ps, turbo, user)

                except Exception as e:
                    print(f"hanlydb failed to process on mode {turbo}: {e} {traceback.format_exc()}", file=sys.stderr)

                # Analytics - Dont store anything here it is done in bash.

                # How many unique files are in the logs table
                unique_files = c.execute(
                    "SELECT COUNT(DISTINCT filename) FROM logs WHERE filename IS NOT NULL"
                ).fetchone()[0]

            try:

                # xdata = []
                # for record in parsed:
                #     xdata.append(record[:-1])   # remove the epoch that was used in hanly. it was carried over from bash

                insert(parsed, conn, c, "logs", ['hardlinks', 'mtime_us'])

                insert_mimes(c, new_mime_rows)

                count = getcount(c)

                if count % 10 == 0:
                    print(f'{count} searches in gpg database')

                # if len(SORTCOMPLETE) > 0
                #     if total_time > 0:
                #         insert any analytics

            except Exception as e:
                print(f'log db failed insert err: {e} {type(e).__name__}  \n{traceback.format_exc()}')
                db_error = True

        # Stats
        if os.path.isfile(rout):

            modified = {}

            try:

                with open(rout, 'r', newline='') as record:
                    for line in record:
                        statparse(line, stats)

                if os.path.isfile(complete) and os.path.getsize(complete) > 0:
                    with open(complete, 'r', newline='') as records:
                        for line in records:
                            statparse(line, stats)

                if stats:

                    for record in stats:
                        action = record[0]
                        timestamp = record[1]
                        changetime = record[2]
                        fp = record[3]

                        insert_if_not_exists(action, timestamp, fp, changetime, conn, c)

                        modified[fp] = action

            except Exception as e:
                print(f'stats db failed to insert err: {e}  \n{traceback.format_exc()}')
                db_error = True

            if parsed:
                # Check for hash collisions
                # checkMETHOD != "b2sum" and checkMETHOD != "b2ent"
                if (
                    (checksum and cdiag)
                    and "b2" not in checkMETHOD
                ):

                    if collision_check(parsed, modified, cerr, ('sys',), c, ps):
                        csum = True

                if turbo == 'mc':
                    x = os.cpu_count()
                    if x:
                        if not csum:
                            print(f'Detected {x} CPU cores.')

    if not db_error:  # Encrypt if o.k.
        try:

            nc = intst(dbopt, compLVL)
            sts = encr(dbopt, dbtarget, email, no_compression=nc, dcr=True)
            if not sts:
                res = 3  # & 2 gpg problem
                print(f'Failed to encrypt database. Run   gpg --yes -e -r {email} -o {dbtarget} {dbopt}   before running again.')

        except Exception as e:
            res = 3
            print(f'Encryption failed: {e}')

    else:
        res = 4  # delete any changes made.
        print('There is a problem with the database.')

    if res != 3:
        removefile(dbopt)

    # for benchmarking the time for multiprocessing ect. This can help verify if any changes or new designs improve performance and also
    # where the bulk of the work is. This data isnt stored
    if res == 0 and analyticSECT:
        if ha_total_time and logger_total_time:
            with open(cerr, "a", encoding="utf-8") as f:
                f.write(f'RESULT {ha_total_time} {logger_total_time} {unique_files}\n')

            # see hanly python overhead
            # print("Hanly total time:", format(ha_total_time, ".3f"), "seconds", "logger:", format(logger_total_time, ".4f"), "seconds")
    return res


if __name__ == "__main__":
    arg_len = len(sys.argv)
    if arg_len < 13:
        print("Error insufficient number of arguments supplied to resest key")
        sys.exit(1)

    # gpg key reset so tk dependency isnt required
    if arg_len < 14:
        config_path = sys.argv[1]
        dbtarget = sys.argv[2]
        usr = sys.argv[3]
        email = sys.argv[4]
        turbo = sys.argv[5]
        compLVL = int(sys.argv[6])
        checkSUM = to_bool(sys.argv[7])
        checkMETHOD = sys.argv[8]
        reset = to_bool(sys.argv[9]) if len(sys.argv) > 9 else False
        logpst = sys.argv[10] if len(sys.argv) > 10 else None
        statpst = sys.argv[11] if len(sys.argv) > 11 else None
        ctimecache = sys.argv[12] if len(sys.argv) > 12 else None

        output = getnm(dbtarget, '.db')

        if reset and (logpst and statpst and ctimecache):

            sys.exit(delete_gpg_keys(usr, email, dbtarget, logpst, statpst, ctimecache))
        else:
            if not reset:
                print("reset was", reset)
            if not logpst:
                print("logpst wasnt specified for logs.gpg ANALYTICS")
            if not statpst:
                print("statpst wasnt specified for stats.gpg STATPSTS")
            sys.exit(1)

    sys.exit(main())

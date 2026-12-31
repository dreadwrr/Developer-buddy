# hybrid analysis original 11/19/2025 updated 11/23/2026
import logs
import os
import sqlite3
from datetime import datetime, timedelta
from logs import emit_log
from pathlib import Path
from pyfunctions import fmt
from pyfunctions import is_integer
from pyfunctions import is_valid_datetime
from pyfunctions import new_meta
from pyfunctions import matches_any_pattern
from pyfunctions import parse_datetime
from pyfunctions import sys_record_flds
from pysql import clear_conn
from pysql import get_recent_changes


def target_change(label, entry, recent_sym, previous_sym, link_target, previous_target):
    if recent_sym == "y" and previous_sym == "y":
        if link_target and previous_target and link_target != previous_target:
            entry["scr"].append(f'Symlink target change: {label} {previous_target} → {link_target}')
    elif recent_sym == "y" and not previous_sym:
        entry["cerr"].append(f'Warning file: {label} changed to symlink')
    elif previous_sym == "y" and not recent_sym:
        entry["cerr"].append(f'Warning symlink: {label} changed to file')


def stealth(filename, label, entry, recent_size, previous_size, recent_entropy, previous_entropy, recent_mime_id, previous_mime_id, id_to_mime, cdiag):

    if recent_size and previous_size:
        file_path = Path(filename)
        if file_path.is_file():
            delta = abs(recent_size - previous_size)

            if previous_size == recent_size:
                entry["cerr"].append(f'Warning file {label} same filesize different checksum. Contents changed.')

            elif delta < 12 and delta != 0:
                message = f'Checksum indicates a change in {label}. Size changed slightly — possible stealth edit.'

                if cdiag:
                    entry["scr"].append(f'{message} ({previous_size} → {recent_size}).')
                else:
                    entry["scr"].append(message)

            if recent_mime_id and previous_mime_id and recent_mime_id != previous_mime_id:

                recent_type = id_to_mime.get(recent_mime_id, {}).get("mime")
                previous_type = id_to_mime.get(previous_mime_id, {}).get("mime")

                if recent_type and previous_type:
                    entry["scr"].append(
                        f'File type for file: {label} changed {previous_type} → {recent_type}'
                    )

            if recent_entropy is not None and previous_entropy is not None:

                entropy_delta = abs(recent_entropy - previous_entropy)

                if entropy_delta >= 1.00:
                    entry["cerr"].append(
                        f'Warning high entropy change file: {label} delta {entropy_delta:.2f} ({previous_entropy:.2f} → {recent_entropy:.2f})'
                    )
                elif entropy_delta >= 0.50:
                    entry["scr"].append(
                        f'Entropy delta of .5 or more file: {label} delta {entropy_delta:.2f} ({previous_entropy:.2f} → {recent_entropy:.2f})'
                    )


def hanly(parsed_chunk, checksum, cdiag, dbopt, ps, usr, logging_values, id_to_mime, cachermPATTERNS, logger=None):

    results, sys_records, log_entries = [], [], []
    if logger:
        log_entries = None

    time_period = 5  # days for a file that isnt regularly updated. 5 default
    time_delta = datetime.now() - timedelta(days=time_period)
    delta_seconds = int(time_delta.timestamp())

    csum = False
    conn = sqlite3.connect(dbopt)
    cur = None
    try:
        with conn:
            cur = conn.cursor()

            for record in parsed_chunk:

                previous_timestamp = None
                recent_size = None
                previous_size = None
                is_sys = False
                mtime_seconds = None
                previous_mtime_seconds = None

                if len(record) < 18:
                    emit_log("DEBUG", f"sortcomplete entry malformed.  less than required 17 : {record}", logs.WORKER_LOG_Q, logger=logger)
                    continue

                entry = {"cerr": [], "flag": [], "scr": [], "sys": [], "dcp": []}

                recent_timestamp = parse_datetime(record[0], fmt)
                if not recent_timestamp:
                    emit_log("DEBUG", f"missing timestamp on parsed entry: {record}", logs.WORKER_LOG_Q, logger=logger)
                    continue

                filename = record[1]
                label = record[-1]  # human readable

                recent_entries = get_recent_changes(label, cur, 'logs', ['mtime_us'])
                recent_sys = get_recent_changes(label, cur, 'sys', ['mtime_us', 'count']) if ps else None

                if not recent_entries and not recent_sys and checksum:  # and record[5] # record[9] != 'y':  not symlink..
                    entry["dcp"].append(record)  # is copy?
                    results.append(entry)
                    continue

                previous = recent_entries

                if ps and recent_sys and len(recent_sys) > 16:

                    previous_timestamp = parse_datetime(recent_sys[0], fmt)

                    if previous_timestamp:

                        is_sys = True
                        previous = recent_sys

                        prev_count = recent_sys[-1]
                        sys_record_flds(record, sys_records, prev_count)
                    else:
                        emit_log("DEBUG", "sys table missing timestamp skipped", logs.WORKER_LOG_Q, logger=logger)
                        continue
                elif ps and recent_sys:
                    emit_log("DEBUG", f"recent sys entry less than required length 16 : {recent_sys}", logs.WORKER_LOG_Q, logger=logger)

                if previous is None or len(previous) < 16:
                    emit_log("DEBUG", f"previous record less than required length 16. previous: {previous}", logs.WORKER_LOG_Q, logger=logger)
                    continue

                if checksum:

                    if not os.path.isfile(filename):
                        entry["flag"].append(f'Deleted {record[0]} {record[0]} {label}')
                        results.append(entry)
                        continue

                    recent_entropy = record[6]
                    previous_entropy = previous[6]
                    recent_mime_id = record[7]
                    previous_mime_id = previous[7]
                    recent_size = record[8]
                    previous_size = previous[8]
                    recent_sym = record[9]
                    previous_sym = previous[9]
                    link_target = record[14]
                    previous_target = previous[14]

                    valid_checksums = (record[5] is not None and previous[5] is not None)

                    # if not record[5] or not previous[5]:
                    #     continue

                    # 10/31/2026 moved from if else block. Can always check the metadata but could add too much noise and over shadow a modified file
                    # metadata = (previous[10], previous[11], previous[12])
                    # if new_meta((record[10], record[11], record[12]), metadata):
                    #     meta_data = True
                    #     entry["scr"].append(f'Permissions of file: {label} changed {metadata[0]} {metadata[1]} {metadata[2]} → {record[10]} {record[11]} {record[12]}')

                if not is_sys:
                    previous_timestamp = parse_datetime(previous[0], fmt)

                if (
                    (is_integer(record[3]) and is_integer(previous[3]))
                    and previous_timestamp
                ):  # inode format check

                    # recent_cam = record[13]
                    # previous_cam = previous[13]
                    mtime_usec_us = record[17]
                    previous_mtime_us = previous[15]

                    # cam_file = recent_cam == 'y'

                    if is_integer(mtime_usec_us):
                        if previous_mtime_us != mtime_usec_us and mtime_usec_us % 1_000_000 == 0:
                            entry["scr"].append(f'Unusual modified time file has microsecond all zero: {label} at mtime {mtime_usec_us}')
                        if is_integer(previous_mtime_us):
                            mtime_seconds = mtime_usec_us // 1_000_000
                            previous_mtime_seconds = previous_mtime_us // 1_000_000

                    if recent_timestamp == previous_timestamp:
                        if checksum:

                            if is_valid_datetime(record[4], fmt):  # access time format check

                                if mtime_seconds and mtime_seconds == previous_mtime_seconds:
                                    if valid_checksums and record[5] != previous[5]:
                                        csum = True
                                        entry["flag"].append(f'Suspect {record[0]} {record[2]} {label}')
                                        entry["cerr"].append(f'Suspect file: {label} previous checksum {previous[5]} currently {record[5]}. changed without a new modified time.')

                                if record[3] == previous[3]:  # inode

                                    metadata = (previous[10], previous[11], previous[12])
                                    if new_meta((record[10], record[11], record[12]), metadata):
                                        entry["flag"].append(f'Metadata {record[0]} {record[2]} {label}')
                                        entry["scr"].append(f'Permissions of file: {label} changed {metadata[0]} {metadata[1]} {metadata[2]} → {record[10]} {record[11]} {record[12]}')

                    else:

                        if checksum:

                            target_change(label, entry, recent_sym, previous_sym, link_target, previous_target)

                            if valid_checksums:
                                if record[3] != previous[3]:

                                    if record[5] == previous[5]:

                                        entry["flag"].append(f'Overwrite {record[0]} {record[2]} {label}')
                                    else:
                                        entry["flag"].append(f'Replaced {record[0]} {record[2]} {label}')
                                        stealth(filename, label, entry, recent_size, previous_size, recent_entropy, previous_entropy, recent_mime_id, previous_mime_id, id_to_mime, cdiag)

                                else:

                                    if record[5] != previous[5]:

                                        entry["flag"].append(f'Modified {record[0]} {record[2]} {label}')
                                        stealth(filename, label, entry, recent_size, previous_size, recent_entropy, previous_entropy, recent_mime_id, previous_mime_id, id_to_mime, cdiag)

                                    else:
                                        metadata = (previous[10], previous[11], previous[12])
                                        if new_meta((record[10], record[11], record[12]), metadata):
                                            entry["flag"].append(f'Metadata {record[0]} {record[2]} {label}')
                                            entry["scr"].append(f'Permissions of file: {label} changed {metadata[0]} {metadata[1]} {metadata[2]} → {record[10]} {record[11]} {record[12]}')
                                        elif mtime_seconds and mtime_seconds > previous_mtime_seconds:
                                            entry["flag"].append(f'Touched {record[0]} {record[2]} {label}')

                        else:
                            if record[3] != previous[3]:
                                entry["flag"].append(f'Replaced {record[0]} {record[2]} {label}')
                            else:
                                if mtime_seconds and mtime_seconds > previous_mtime_seconds:
                                    entry["flag"].append(f'Modified {record[0]} {record[2]} {label}')

                        if mtime_seconds > previous_mtime_seconds and previous_mtime_seconds < delta_seconds:
                            message = f'File that isnt regularly updated {label}.'
                            if is_sys:
                                entry["scr"].append(f'{message} and is a system file.')
                            else:
                                screen = cachermPATTERNS
                                if not matches_any_pattern(label, screen):
                                    entry["scr"].append(message)
                else:
                    print("Hanly formatting problem skipped.")
                    emit_log("DEBUG", f"current inode {record[3]} previous {previous[3]}, current timestamp {recent_timestamp} previous {previous_timestamp} \n original {previous} \n current {record}", logs.WORKER_LOG_Q, logger=logger)

                if entry["cerr"] or entry["flag"] or entry["scr"] or entry["sys"]:
                    results.append(entry)

    finally:
        clear_conn(conn, cur)

    return results, sys_records, log_entries, csum

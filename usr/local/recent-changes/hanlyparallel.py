import os
import sqlite3
import time
import traceback
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from hanlymc import hanly
from pyfunctions import detect_copy
from pyfunctions import GREEN, RESET
from pyfunctions import escf_py
from pyfunctions import increment_f

# 12/07/2026


def logger_process(results, sys_records, rout, scr, cerr, created, dbopt=None, ps=False):
    if not dbopt:
        script_path = str(Path(__file__).resolve().parent)
        dbopt = script_path + "/recent.db"

    key_to_files = {
        "flag": [rout],
        "cerr": [cerr],
        "scr": [scr],
    }

    # fmt = "%Y-%m-%d %H:%M:%S"

    with sqlite3.connect(dbopt) as conn:
        c = conn.cursor()

        file_messages = {}
        for entry in results:
            for key, files in key_to_files.items():
                if key in entry:
                    messages = entry[key]
                    if not isinstance(messages, list):
                        messages = [messages]
                    for fpath in files:
                        file_messages.setdefault(fpath, []).extend(messages)

            if "dcp" in entry:
                dcp_messages = entry["dcp"]
                if not isinstance(dcp_messages, list):
                    dcp_messages = [dcp_messages]

                if dcp_messages:
                    try:
                        with open(rout, 'a') as file:

                            # build map to check if file is a copy of one of the new files first
                            new_files = {}
                            for msg in dcp_messages:
                                if msg is None or len(msg) <= 6:
                                    continue
                                filesize = msg[6]
                                checks = msg[5]
                                filepath = msg[1]
                                if filesize and checks:
                                    fingerprint = (filesize, checks)
                                    new_files.setdefault(fingerprint, []).append(filepath)

                            for msg in dcp_messages:
                                if msg is not None and len(msg) > 6:
                                    filesize = msg[6]
                                    if filesize:

                                        timestamp = msg[0]
                                        filepath = msg[1]
                                        changetime = msg[2]

                                        # y = ap_encode(filepath)
                                        label = escf_py(filepath)

                                        # windows if creation time is greater than modified time it could be a copy, a download or a created file
                                        # this differs from linux that has no creation time but casmod or change as mod can be put instead
                                        # change as modified means it is significant in that it could be a downloaded file with preserved metadata
                                        if label in created:
                                            # if inode == created[y]:
                                            print(f'Created {timestamp} {changetime} {label}', file=file)

                                        else:

                                            result = None
                                            inode = msg[3]
                                            checks = msg[5]

                                            if checks:
                                                fingerprint = (filesize, checks)

                                                matches = new_files.get(fingerprint, [])
                                                matches = [p for p in matches if p != filepath]

                                                if matches:
                                                    result = matches[0]
                                                # check db
                                                if not result:
                                                    result = detect_copy(filepath, inode, checks, c, ps)

                                            if result:
                                                print(f'Copy {timestamp} {changetime} {label}', file=file)

                                            else:
                                                # mod_time = timestamp.strftime(fmt)  # if datetime
                                                mod_time = timestamp
                                                # lexographic compare
                                                if changetime and changetime > mod_time:
                                                    print(f'Casmod {timestamp} {changetime} {label}', file=file)

                    except Exception as e:
                        print(f"Error updating DB for sys entry '{msg}': {e} {type(e).__name__}")

        # Update the counts once in sys table
        if sys_records:
            try:
                increment_f(conn, c, sys_records)
            except Exception as e:
                print(f"Failed to update sys table in hanlyparallel increment_f : {e}  \n {traceback.format_exc()}")

    for fpath, messages in file_messages.items():
        if messages:
            try:

                with open(fpath, "a", encoding="utf-8") as f:
                    f.write('\n'.join(str(msg) for msg in messages) + '\n')

            except IOError as e:
                print(f"logger_process Error logger to {fpath}: as {e}")
            except Exception as e:
                print(f"Unexpected error to {fpath} logger_process: {e} : {type(e).__name__}")


def hanly_parallel(rout, scr, cerr, parsed, created, id_to_mime, checksum, dbopt, ps, turbo, user):

    all_results, batch_incr = [], []
    if not parsed:
        return
    len_parsed = len(parsed)
    if len_parsed == 0:
        return

    is_error = False
    csum = False

    ha_total_time = 0

    start = time.perf_counter()
    if len(parsed) < 80 or turbo != 'mc':
        all_results, batch_incr, csum = hanly(parsed, checksum, dbopt, ps, user, id_to_mime)
    else:
        max_workers = min(8, os.cpu_count() or 1, len_parsed)
        chunk_size = max(1, (len_parsed + max_workers - 1) // max_workers)
        chunks = [parsed[i:i + chunk_size] for i in range(0, len_parsed, chunk_size)]

        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = [
                executor.submit(
                    hanly, chunk, checksum, dbopt, ps, user, id_to_mime
                )
                for chunk in chunks
            ]
            for future in as_completed(futures):
                try:
                    results, sys_records, is_csum = future.result()
                    if results:
                        all_results.extend(results)
                    if sys_records:
                        batch_incr.extend(sys_records)
                    if is_csum:
                        csum = True
                except Exception as e:
                    is_error = True
                    print(f"Worker error from hanly multiprocessing: {type(e).__name__} {e} \n {traceback.format_exc()}")
                    break
            # for future in futures:       original
            # 	try:
            # 		all_results.extend(future.result())
            # 	except Exception as e:
            # 		print(f"Worker error from hanly multiprocessing: {type(e).__name__} {e} \n {traceback.format_exc()}")
    end = time.perf_counter()

    if not is_error and len(all_results) > 0:
        ha_total_time = end - start
        print(f'{GREEN}Hybrid analysis on{RESET}')

    print("processing results")
    logger_process(all_results, batch_incr, rout, scr, cerr, created, dbopt, ps)

    lend = time.perf_counter()
    logger_total_time = lend - end

    return csum, ha_total_time, logger_total_time

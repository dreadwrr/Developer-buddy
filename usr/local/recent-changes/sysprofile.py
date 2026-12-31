import logging
import subprocess
import os
import sys
import traceback
from pathlib import Path
from configfunctions import check_config
from dirwalkerfunctions import check_specified_paths
from dirwalkerfunctions import get_extension_tup
from fsearchparallel import process_lines
from fsearchsys import process_sys_line
from pyfunctions import cprint
from rntchangesfunctions import porteus_linux_check


# 11/22/2026 proteus shield sys profile


def collect_layer_files(layer, subdirs, is_sym, match_args=None):

    all_file_entries = []
    file_entries = []
    cc1 = ["-type", "f"]
    cc2 = ["-not", "-type", "d"]

    adtcmd = cc1 if not is_sym else cc2

    TAIL = ["-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m /%P\\0"]
    for subdir in subdirs:
        dir_path = os.path.join(layer, subdir)
        if not os.path.isdir(dir_path):
            continue

        cmd = ["find", layer, "-path", f"{dir_path}/*"] + adtcmd

        if match_args:
            cmd += match_args
        cmd += TAIL

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        output, err = proc.communicate()

        if proc.returncode != 0:
            print(f"collect_layer_files Find command return_code: {proc.returncode} \n error: {err.decode('utf-8', errors='replace')}")
            raise subprocess.CalledProcessError(proc.returncode, cmd)

        if output:
            file_entries = [entry.decode('utf-8', errors='replace') for entry in output.split(b'\0') if entry]
            all_file_entries.extend(file_entries)

    return all_file_entries


def process_category(layers, category, subdirs, is_sym, is_exec, logger):

    all_entries = {}

    for layer in layers:
        dirname = os.path.basename(str(layer))
        if dirname.startswith("000"):
            continue  # skip kernel/firmware

        match_args = []
        if category == "binary":
            match_args = ["-executable"]
        elif category == "sects":
            if is_exec:
                match_args = ["-executable"]
        elif category == "library":
            match_args = ["-name", "*.so*"]

        entries = collect_layer_files(str(layer), subdirs, is_sym, match_args)
        if entries:
            for entry in entries:
                fields = entry.split(maxsplit=10)
                if len(fields) < 11:
                    logger.debug("process_category record length < 11. skipping: %s", entry)
                    continue
                filename = fields[10]
                if filename in all_entries:
                    continue
                all_entries[filename] = tuple(fields)

    return all_entries


def run_find(cmd):
    records = []
    err = None
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    if proc.stdout is None:
        return None

    buffer = b""
    while True:
        chunk = proc.stdout.read(8192)
        if not chunk:
            break
        buffer += chunk
        while b'\0' in buffer:
            part, buffer = buffer.split(b'\0', 1)
            if part.strip():
                records.append(part.decode("utf-8", errors="replace"))

    if buffer.strip():
        try:
            records.append(buffer.decode("utf-8", errors="replace"))
        except Exception:
            pass

    proc.stdout.close()
    proc.wait()

    if proc.returncode != 0:
        err = proc.stderr.read()
        proc.stderr.close()
        err = err.decode('utf-8', errors='replace')

    return records, proc.returncode, err


def collect_all_files_to_array(all_layers, is_sym, logger):

    set_seen = set()
    all_files = []

    cc1 = ["-type", "f"]
    cc2 = ["-not", "-type", "d"]
    TAIL = ["-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m /%P\\0"]
    if not is_sym:
        TAIL = cc1 + TAIL
    else:
        TAIL = cc2 + TAIL

    for folder in all_layers:
        records = []
        folder = str(folder)
        if not os.path.isdir(folder):
            continue

        cmd = ["find", folder] + TAIL  # # Using %M  instead of %y shows f for file , l for sym

        records, ret, err = run_find(cmd)
        if records is None:
            logger.debug("Failed to capture stdout for %s", folder)
            continue
        if ret != 0:
            print(f"collect_all_files_to_array Find command return_code: {ret} \n error: {err}")
            raise subprocess.CalledProcessError(ret, cmd)
        if records:
            for record in records:
                fields = record.split(maxsplit=10)
                if len(fields) < 11:
                    logger.debug("record length < 11. skipping: %s", record)
                    continue
                filename = fields[10]
                if filename in set_seen:
                    continue
                all_files.append(tuple(fields))
                set_seen.add(filename)

    return all_files


def main(mounts, is_xzm_profile, extension, configured_paths, is_exec, is_sym, checkMETHOD, turbo, logging_values):

    systemf = []  # all files
    xdata = []   # files to hash
    # complete = []  # nsf
    sortcomplete = []

    complete_1, complete_2 = [], []  # nsf perms?

    xdata_raw = []
    diff = []

    all_layers = []
    ch = "/mnt/live/memory/images"
    cache_f = "/dev/null"

    logger = logging.getLogger("SYSPROFILE")
    log_path = logging_values[0]

    if is_xzm_profile:
        res = porteus_linux_check(any_version=True)
        if not res:
            is_xzm_profile = False

    cprint.cyan(f'Generating{' proteusEXTN' if not is_xzm_profile else ''} system profile{' from base .xzms.' if is_xzm_profile else ''}')
    print("Turbo is:", turbo)

    # proteusEXTN
    if not is_xzm_profile:
        print("extension", extension)  # configured_paths)
        matches = extn_path_profile(mounts, extension, configured_paths, is_exec, is_sym, logger)
        if not matches:
            print("no matches from sys profile")
            return []
        xdata_raw = list(matches.values())

    # xzm
    else:
        all_layers += list(Path(ch).glob("000-*"))  # kernel # layers = [f"{ch_base}{str(i).zfill(3)}" for i in range(4)]  # /mnt/live/memory/images000 , images001 ect test

        xzms = ['003', '002', '001']
        layers = []
        for layer in xzms:
            p = f"{layer}-*"
            files = list(Path(ch).glob(p))
            layers.extend(files)

        all_layers += layers

        try:
            systemf = collect_all_files_to_array(all_layers, is_sym, logger)
        except Exception as e:
            emsg = f"Exception {e} {type(e).__name__} Log file: {log_path}"
            print(emsg)
            logger.error(emsg, exc_info=True)
            return None

        categories = {
            "binary": ["bin", "sbin", "usr/bin", "usr/sbin", "usr/libexec", "usr/local/bin", "usr/local/sbin", "opt/porteus-scripts"],
            "sects": ["etc", "home", "root"],
            "library": ["lib", "lib64", "usr/lib", "usr/lib64", "var/lib"]
        }

        if systemf:
            logger = logging.getLogger("process_category")
            matches = {}
            try:
                for category, subdirs in categories.items():
                    found_files = process_category(layers, category, subdirs, is_sym, is_exec, logger)
                    if found_files:
                        for key, value in found_files.items():
                            if key not in matches:
                                matches[key] = value
                if not matches:
                    print("no matches from sys profile")
                    return []
            except Exception as e:
                emsg = f"Exception {e} {type(e).__name__}. Log file: {log_path}"
                print(emsg)
                logger.error(emsg, exc_info=True)
                return None

        xdata_raw = list(matches.values())

        xdata_set = set(xdata_raw)
        systemf_set = set(systemf)

        diff = list(systemf_set - xdata_set)

    if xdata_raw:
        user_setting = {
            'mMODE': turbo,
            'checksum': True,
            'checkMETHOD': checkMETHOD
        }
        search_start_dt = None

        xdata, complete_2 = process_lines(process_sys_line, xdata_raw, search_start_dt, "PROCESS_SYS", user_setting, logging_values, cache_f)

        sortcomplete = xdata

    if diff:
        user_setting['checksum'] = False
        systemf, complete_1 = process_lines(process_sys_line, diff,  search_start_dt, "PROCESS_SYS", user_setting, logging_values, cache_f)

        sortcomplete = xdata + systemf

    if sortcomplete:
        return sortcomplete
    else:
        logger.debug("sortcomplete was empty.")
        return []


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except Exception as e:
        print(f'Error: {e} {type(e).__name__} \n {traceback.format_exc()}', file=sys.stderr)
        sys.exit(1)
    sys.exit(0)


def extn_path_profile(mounts, extension, configured_paths, is_exec, is_sym, logger):

    if configured_paths:
        if not check_config(configured_paths, [], []):
            print("proteusPATH must be relative. quitting.")
            return None
        basedir = "/"
        paths_tup, _ = check_specified_paths(basedir, configured_paths, "proteusPATHS", suppress=False)  # add basedir to paths and any paths that dont exist pull out and tell user

    all_entries = {}

    F = ["find"]
    adtcmd = []
    args = []

    if is_exec:
        adtcmd += ["-executable"]

    cc1 = ["-type", "f"]
    cc2 = ["-not", "-type", "d"]
    adtcmd += cc1 if not is_sym else cc2

    psEXTN, is_no_extension, _ = get_extension_tup(extension)  # is_shared

    if is_no_extension or psEXTN:

        args += ["("]

        if is_no_extension:
            args += ["!", "-name", "*.*"]

        if is_no_extension and psEXTN:
            args += ["-o"]

        for i, extn in enumerate(psEXTN):
            args += ["-name", extn]
            if i < len(psEXTN) - 1:
                args.append("-o")

        args += [")"]

    # Search root
    if args:
        comm = F + ["/"] + ["-xdev"] + adtcmd + args + ["-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m %p\\0"]

        records, ret, err = run_find(comm)

        if ret != 0:
            print(f"proteuxEXTN system profile Find command return_code: {ret} \n error: {err}")
            raise subprocess.CalledProcessError(ret, comm)
        if records is None:
            logger.debug("Failed to capture stdout for proteusEXTN")
            # continue
        elif records:
            for entry in records:
                fields = entry.split(maxsplit=10)
                if len(fields) < 11:
                    logger.debug("proteusEXTN record length < 11. skipping: %s", entry)
                    continue
                filename = fields[10]
                if filename in all_entries:
                    continue
                all_entries[filename] = tuple(fields)

        if mounts:
            comm = F + [*mounts] + adtcmd + args + ["-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m %p\\0"]

            records, ret, err = run_find(comm)

            if ret != 0:
                print(f"proteuxEXTN system profile mounts Find command return_code: {ret} \n error: {err}")
                raise subprocess.CalledProcessError(ret, comm)
            if records is None:
                logger.debug("Failed to capture stdout for proteusEXTN mounts")
                # continue
            elif records:
                for entry in records:
                    fields = entry.split(maxsplit=10)
                    if len(fields) < 11:
                        logger.debug("proteusEXTN mounts record length < 11. skipping: %s", entry)
                        continue
                    filename = fields[10]
                    if filename in all_entries:
                        continue
                    all_entries[filename] = tuple(fields)

    # Search additional directories
    if paths_tup:

        comm = F + list(paths_tup) + adtcmd + ["-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m %p\\0"]

        records, ret, err = run_find(comm)

        if ret != 0:
            print(f"proteusPATH system profile Find command return_code: {ret} \n error: {err}")
            raise subprocess.CalledProcessError(ret, comm)
        if records is None:
            logger.debug("Failed to capture stdout for proteusPATH")
            # continue
        elif records:
            for entry in records:
                fields = entry.split(maxsplit=10)
                if len(fields) < 11:
                    logger.debug("proteusPATH record length < 11. skipping: %s", entry)
                    continue
                filename = fields[10]
                if filename in all_entries:
                    continue
                all_entries[filename] = tuple(fields)

    return all_entries

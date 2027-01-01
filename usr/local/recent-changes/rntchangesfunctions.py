# developer buddy v6.8 core                     01/01/2027
import base64
import glob
import magic
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from filter import _filter
from config import update_toml_setting
from dirwalkerfunctions import ErrorHandler
from pyfunctions import cprint
from pyfunctions import escf_py
from pyfunctions import unescf_py
from pyfunctions import suppress_list
from pyfunctions import user_path

# Note: For database cacheclear / terminal supression see config.toml


# Globals
QUOTED_RE = re.compile(r'"((?:[^"\\]|\\.)*)"')


# file operations

def name_of(locale, ext=''):
    f_name = os.path.basename(locale)
    root, _ = os.path.splitext(f_name)
    return root + ext


def change_perm(path, uid, gid=None, mode=0o644):
    try:
        os.chown(path, uid, gid if gid is not None else -1)
        if mode is not None:
            os.chmod(path, mode)
    except FileNotFoundError:
        # print(f"File not found: {path}")
        pass
    except PermissionError:
        print(f"Permission error {path}")
    except Exception as e:
        print(f"chown/chmod error {path}: {e}")


def removefile(fpath):
    try:
        if os.path.isfile(fpath):
            os.remove(fpath)
        return True
    except (TypeError, FileNotFoundError):
        pass
    except Exception:
        # print(f'Problem removing {fpath}: {e}')
        pass
    return False


# inclusions from this script
def get_runtime_exclude_list(usrDIR, moduleNAME, user, file_out, flth, dbtarget, cache_f, log_path, dbopt=None, temp_dir=None):

    # dir_pth = os.path.join("/tmp", f"{moduleNAME}_MDY_*")
    # folders = glob.glob(dir_pth)
    # old_searches = [os.path.join(fld, moduleNAME) for fld in folders]

    # ad_results = os.path.join("/tmp", f'{moduleNAME}x')
    download_results = os.path.join(usrDIR, f'{moduleNAME}x')

    # if not gnupg_home:
    #    gnupg_home = os.environ.get("GNUPGHOME")
    gnupg_one = f"/home/{user}/.gnupg/random_seed"
    gnupg_two = "/root/.gnupg/random_seed"

    # ad_results,
    excluded_list = [
        download_results,
        gnupg_one,
        gnupg_two,
        file_out,
        flth,
        dbtarget,
        cache_f,
        log_path
    ]
    # if gnupg_home:
    #    excluded_list += [str(gnupg_home)]
    # for entry in old_searches:
    #     excluded_list.append(entry)

    if dbopt:
        excluded_list += [dbopt]
    if temp_dir:
        excluded_list += [temp_dir]

    return [e.lower() for e in excluded_list if e]


# Initialize
def cnc(target_file, compLVL):
    CSZE = 1024*1024
    if os.path.isfile(target_file):
        _, ext = os.path.splitext(target_file)
        try:
            file_size = os.stat(target_file).st_size
            size = file_size
            if ext == ".gpg":
                size = file_size // 2

            return size // CSZE >= compLVL  # no compression
        except Exception as e:
            print(f"Error setting compression of {target_file}: {e}")
    return False


def check_stop(stopf):
    if stopf:
        print("Exit on ctrl-c", flush=True)
        sys.exit(0)


# term output
def logic(syschg, nodiff, diffrlt, validrlt, thetime, argone, argf, result_output, filename, flsrh, method):

    if syschg:
        # if validrlt == "prev":
        #     print("Refer to /rntfiles_MDY folder for the previous search")

        if method == "rnt":

            if validrlt == "nofiles":
                cprint.cyan('There were no files to grab.')
                print()

            if thetime != "noarguser":
                cprint.cyan(f'All system files in the last {argone} seconds are included')

            else:
                cprint.cyan("All system files in the last 5 minutes are included")

        else:

            if flsrh:
                cprint.cyan(f'All files newer than {filename} in /Downloads')
            elif argf:
                cprint.cyan('All new filtered files are listed in /Downloads')
            else:
                cprint.cyan('All new system files are listed in /Downloads')
        cprint.cyan(result_output)
        if not diffrlt and nodiff:
            cprint.green('Nothing in the sys diff file. That is the results themselves are true.')
        return True

    else:
        cprint.cyan('No sys files to report')

    return False


# dspEDITOR can be disabled and results opened in bash wrapper /opt/developerbuddy/recentchanges to not run query or editor as root **
# open text editor   # Resource leaks   wait() commun
def display(dspEDITOR, filepath, dspPATH, syschg, user=None):

    if not (dspEDITOR and dspPATH):
        return
    if not syschg:
        # print(f"No file to open with {dspEDITOR}: {filepath}")
        return

    if os.path.isfile(filepath):  # and os.path.getsize(filepath) != 0:
        try:
            cmd = set_cmd(user)
            cmd += [dspPATH, filepath]
            subprocess.Popen(cmd, start_new_session=True)  # , shell=True windows **
        except Exception as e:
            print(f"{dspEDITOR} failed. Try setting abs editor path (dspPATH). Error: {e}")


# original version
# def resolve_editor(dspEDITOR, dspPATH, toml_file):

#     EDITOR_MAP = {
#         "xed": r"/usr/bin/xed",
#         "featherpad": r"/usr/bin/featherpad"
#     }

#     display_editor = dspEDITOR

#     def get_editor_path(editor_key, dspPATH):
#         if dspPATH:
#             return dspPATH
#         return EDITOR_MAP.get(editor_key.lower(), "")

#     def validate_editor(editor_path, editor_key, dspPATH):
#         if not editor_path:
#             print(f"{dspEDITOR} not found please specify a dspPATH or path to an editor in settings")
#         elif os.path.isfile(editor_path):
#             return True
#         elif dspPATH:
#             print(f"{editor_key} dspPATH incorrect: {dspPATH}")
#         elif editor_path:
#             print(f"{editor_key} not installed (expected: {editor_path})")
#         else:
#             print(f"Invalid value for dspEDITOR {dspEDITOR}")
#         return False

#     editor_key = dspEDITOR.lower()
#     editor_path = None

#     if editor_key == "featherpad" and not dspPATH:
#         editor_path = shutil.which("featherpad")
#     elif editor_key == "xed" and not dspPATH:
#         editor_path = shutil.which("xed")

#     if not editor_path:

#         editor_path = get_editor_path(editor_key, dspPATH)

#         if not validate_editor(editor_path, editor_key, dspPATH):
#             display_editor = False
#             from config import update_toml_setting
#             update_toml_setting('display', "dspEDITOR", "False", toml_file)
#             # update_toml_values({'display': {'dspEDITOR': False}}, toml_file) # qt
#             editor_path = ""

#     return display_editor, editor_path


def resolve_editor(dspEDITOR, dspPATH, toml_file):
    dspEDITOR = multi_value(dspEDITOR)

    if dspEDITOR:  # user wants results output in text editor
        # verify we have a working one
        if dspPATH:
            if os.path.isfile(dspPATH):
                return dspEDITOR, dspPATH
            else:
                print(f"{dspEDITOR} dspPATH incorrect: {dspPATH}")

        else:
            editor_path = shutil.which(dspEDITOR)
            if editor_path:
                return dspEDITOR, editor_path

            editors = ["mousepad", "xed", "featherpad", "gedit", "geany", "zed", "subl", "kate", "gnome-text-editor", "xdg-open"]
            if dspEDITOR in editors:
                editors.remove(dspEDITOR)

            for e in editors:
                editor_path = shutil.which(e)
                if editor_path:
                    return e, editor_path

            if os.path.isfile("/usr/bin/" + dspEDITOR):
                return dspEDITOR, "/usr/bin/" + dspEDITOR

        dspEDITOR = None

        print(f"Couldnt find {dspEDITOR} in path or in default /usr/bin please specify dspEDITOR or dspPATH: {toml_file}")
        # update_toml_values({'display': {'dspEDITOR': False}}, toml_file)  # qt
        update_toml_setting('display', "dspEDITOR", False, toml_file)

    return dspEDITOR, None


def is_excluded(web_list, file_line):
    return any(re.search(pat, file_line) for pat in web_list)


def is_supressed(web_list, file_line, flg, suppress_browser, suppress):
    if flg or suppress:
        return True
    if suppress_browser and web_list:
        return is_excluded(web_list, file_line)
    return False


def set_cmd(user):
    cmd = []
    if user:
        if user != 'root':
            cmd += ["sudo", "-u", user]
    return cmd


# scr / cerr logic
def filter_output(filepath, escaped_user, filtername, critical, pricolor, seccolor, typ, supbrwLIST, suppress_browser=True, suppress=False):
    web_list = suppress_list(escaped_user, supbrwLIST)
    flg = False
    with open(filepath, 'r') as f:
        for file_line in f:

            file_line = file_line.strip()
            if file_line.startswith(filtername):

                if not is_supressed(web_list, file_line, flg, suppress_browser, suppress):
                    getattr(cprint, pricolor, lambda msg: print(msg))(f"{file_line} {typ}")
            else:
                if critical != "no":
                    if file_line.startswith(critical) or file_line.startswith("COLLISION"):
                        getattr(cprint, seccolor, lambda msg: print(msg))(f'{file_line} {typ} Critical')
                        flg = True
                else:
                    if not is_supressed(web_list, file_line, flg, suppress_browser, suppress):
                        getattr(cprint, seccolor, lambda msg: print(msg))(f"{file_line} {typ}")


# def check_basedir(basedir, ch, TAIL):
#     '''
#         leave basedir the same if not /mnt/live/memory/changes and set TAIL
#         if basedir is /mnt/live/memory/changes check if porteus and change TAIL for .wh. files. and change from %p to %P
#         otherwise set basedir to / '''
#     is_porteus = False
#     if basedir != '/':
#         if os.path.exists(ch):
#             b = basedir.rstrip('/')
#             if b == ch:
#                 res = porteus_linux_check(any_version=True)
#                 if res:
#                     basedir = b
#                     is_porteus = True
#                     TAIL += ["!", "-name", ".wh.*", "-not", "-type", "d", "-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m /%P\\0"]  # use relative path for changes folder
#                     return basedir, is_porteus
#                 # if not porteus or if None inconclusion
#                 else:
#                     print("not porteus defaulting to /")
#                     basedir = "/"
#     TAIL += ["-not", "-type", "d", "-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m %p\\0"]  # otherwise use absolute as normal
#     return basedir, is_porteus


def check_basedir(basedir, ch, TAIL, has_changes=False):
    '''
        leave basedir the same if not /mnt/live/memory/changes and set TAIL
        if basedir is /mnt/live/memory/changes check if porteus and change TAIL for .wh. files. and change from %p to %P
        otherwise set basedir to / '''
    is_porteus = False

    # if has_changes:
    if basedir.rstrip('/') == ch:
        if os.path.exists(ch):
            res = porteus_linux_check(any_version=True)
            if res:

                is_porteus = True
                TAIL += ["!", "-name", ".wh.*", "-not", "-type", "d", "-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m /%P\\0"]  # use relative path for changes folder
                return basedir, is_porteus
            # if not porteus or if None inconclusion
            else:
                print("not porteus defaulting to /")
        else:
            print("basedir", basedir, "does not exist defaulting to /")
        basedir = "/"
    TAIL += ["-not", "-type", "d", "-printf", "%T@ %A@ %C@ %i %M %n %s %u %g %m %p\\0"]  # otherwise use absolute as normal
    return basedir, is_porteus


def porteus_linux_check(any_version=False):
    if any_version:
        if os.path.isfile("/etc/porteus-release"):
            return True
    os_release_path = "/etc/os-release"
    distro_info = {}
    try:
        if os.path.isfile("/etc/porteus-release"):
            with open(os_release_path, "r") as file:
                for line in file:
                    if "=" in line:
                        key, value = line.strip().split("=", 1)
                        value = value.strip('"')
                        distro_info[key] = value
            distro_id = distro_info.get("ID", "").lower()
            distro_name = distro_info.get("NAME", "").lower()
            for target in ("artix", "nemesis"):
                if target in distro_id or target in distro_name:
                    return "nemesis"
            return "porteus"
        return False
    except FileNotFoundError:
        print("The file /etc/os-release was not found.")
    except Exception as e:
        print(f'An error occurred: {e}')
    return None


def find_files(find_command, search_paths, records, recentnul, feedback):

    if search_paths:
        print(search_paths)
    else:
        print('Running command:', shlex.join(find_command))  # ' '.join(find_command))

    # import shlex
    # cmd = shlex.join(find_command)

    # if secondary:
    #     cmd += " ; " + shlex.join(secondary)

    # proc = subprocess.Popen(
    #     cmd,
    #     shell=True,
    #     stdout=subprocess.PIPE,
    #     stderr=subprocess.PIPE
    # )

    try:

        buffer = b''
        proc = subprocess.Popen(find_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # stderr=subprocess.DEVNULL  # original

        # output, err = proc.communicate()  # original if buffering

        # if proc.returncode not in (0, 1):  # original if buffering
        #     stderr_str = err.decode("utf-8")
        #     print(stderr_str)
        #     print("Find command failed, unable to continue. Quitting.")
        #     sys.exit(1)
        while True:
            if proc.stdout is None:
                break
            chunk = proc.stdout.read(8192)
            if not chunk:
                break
            buffer += chunk
            while b'\0' in buffer:
                part, buffer = buffer.split(b'\0', 1)
                if part.strip():

                    line = part.decode("utf-8", errors="replace")
                    fields = line.split(maxsplit=10)
                    if len(fields) >= 11:

                        file_path = fields[10]
                        recentnul += (file_path.encode() + b'\0')  # copy file list `recentchanges` null byte
                        if feedback:  # scrolling terminal look       alternative output
                            print(fields[10], flush=True)
                        # escaped_entry = " ".join(fields)
                        records.append(fields)
        if buffer.strip():
            try:
                line = buffer.decode('utf-8', errors='replace')
                fields = line.split(maxsplit=10)
                if len(fields) >= 11:
                    records.append(fields)

            except Exception as e:
                print(f"fault in trailing buffer ignored. {type(e).__name__} {e}")
                pass

        if proc.stdout is not None:
            proc.stdout.close()
        proc.wait()

        if proc.returncode not in (0, 1):
            if proc.stderr is not None:

                for raw in iter(proc.stderr.readline, b''):
                    text = raw.decode("utf-8", errors="replace").strip()
                    if text:
                        print(text)
            print("Find command failed, unable to continue. Quitting.")
            sys.exit(1)

    except (FileNotFoundError, PermissionError) as e:
        print(f"Error running find in find_files {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error running find ommand: {find_command} \nfind_files func: {type(e).__name__} {e}")
        sys.exit(1)

    # file_entries = [entry.decode('utf-8', errors='backslashreplace') for entry in output.split(b'\0') if entry]  # original if buffering

    # using escf_py and unesc_py for bash support otherwise can use: filename.encode('unicode_escape').decode('ascii') , codecs.decode(escaped, 'unicode_escape')
    # using escf_py and unesc_py for bash
    # filename.encode('unicode_escape').decode('ascii') \n -> \\n \t -> \\t \r -> \\r  \ -> \\  é -> \xe9 not  $ " '
    # codecs.decode(escaped.encode('ascii'), 'unicode_escape')
    # json.dumps(filename)    " -> \"   \n -> \\n   \ -> \\   \t -> \\t  \r \\r
    # json.loads(line)

    # original if buffering
    # records = []
    # for entry in file_entries:
    #     fields = entry.split(maxsplit=10)
    #     if len(fields) >= 11:

    #         file_path = fields[10]
    #         recentnul += (file_path.encode() + b'\0')  # copy file list `recentchanges` null byte
    #         if user_setting['feedback']:  # scrolling terminal look       alternative output
    #             print(fields[10], flush=True)

    #         # escaped_entry = " ".join(fields)
    #         records.append(fields)
    # end original

    return records, recentnul


def clear_logs(dirSRC, method, appdata_local, moduleNAME, archivesrh):
    '''
        for recentchanges search. it is required to remove all old searches to keep the workspace clean and avoid write problems later.
        This will erase all types and achieve this result. This used to first copy the old search to the MDY folder in /tmp for later diff
        retention. Check if previous searches is over the limit. '''

    # Delete oldest dir
    pattern = os.path.join(appdata_local, f"{moduleNAME}_MDY_*")

    dirs = glob.glob(pattern)
    dirs = [d for d in dirs if os.path.isdir(d)]

    dirs.sort()
    while len(dirs) > archivesrh:
        oldest = dirs.pop(0)
        try:
            shutil.rmtree(oldest)
        except Exception as e:
            print(f"Error deleting {oldest}: {e}")
    # End Delete

    suffixes = [
        "xSystemchanges",
        "xSystemDiffFromLastSearch",
        "xFltchanges",
        "xFltDiffFromLastSearch",
        "xFltTmp",
        "xSystemTmp"
    ]

    if method != 'rnt':
        suffixes += [
            "xNewerThan",
            "xDiffFromLast"
        ]

    for suffix in suffixes:

        pattern = os.path.join(dirSRC, f"{moduleNAME}{suffix}*")

        for filepath in glob.glob(pattern):
            try:
                os.remove(filepath)

            except FileNotFoundError:
                pass


def filter_lines_from_list(lines, escaped_user, idx=1):
    user_filter = _filter
    user_filter = user_path(user_filter, escaped_user)

    regexes = [re.compile(p) for p in _filter]
    # regexes = [re.compile(p.replace("{{user}}", escaped_user)) for p in _filter]

    # filtered = [
    #     line for line in lines
    #     if line and len(line) > idx and line[idx] and not any(r.search(line[idx]) for r in regexes)
    # ]
    filtered = []
    for line in lines:
        if not line or len(line) <= idx:
            continue
        value = line[idx]
        if not value:
            logging.debug("filter_lines_from_list line had no filepath line:%s", line)
            continue

        if not any(r.search(value) for r in regexes):
            filtered.append(line)
    return filtered


# def str_to_bool(x):
#     return str(x).strip().lower() in ("true", "1")
def to_bool(val):
    return val.lower() == "true" if isinstance(val, str) else bool(val)


def multi_value(arg_string):
    return False if isinstance(arg_string, str) and arg_string.strip().lower() == "false" else arg_string


def time_convert(quot, divis, decm):
    tmn = round(quot / divis, decm)
    if quot % divis == 0:
        tmn = quot // divis
    return tmn


# UTC join
def timestamp_from_line(line):
    parts = line.split()
    return " ".join(parts[:2])


def line_included(line, patterns):
    return not any(p in line for p in patterns)
#
# end parsing #


def hsearch(oldsort, moduleNAME, flnm):
    ''' if no old search file was found check for stored prev search '''
    folders = sorted(glob.glob(f'/tmp/{moduleNAME}_MDY_*'), reverse=True)

    for folder in folders:
        pattern = os.path.join(folder, f"{moduleNAME}{flnm}*")  # pattern = os.path.join(folder, f"{moduleNAME}xSystemchanges{argone}*")
        matching_files = sorted(glob.glob(pattern), reverse=True)

        for file in matching_files:
            if os.path.isfile(file):
                with open(file, 'r') as f:
                    oldsort.clear()
                    oldsort.extend(f.readlines())
                break

        if oldsort:
            break


def count_nondirs(path):
    count = 0

    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        count += count_nondirs(entry.path)
                    else:
                        count += 1
                except OSError:
                    continue
    except Exception:
        pass
    return count


def insetdirectory(BASEDIR, usr):
    ''' if BASEDIR starts with any set system paths return the count of seperators '''
    template = {
        f"/home/{usr}/Downloads/",
        f"/home/{usr}/Pictures/",
        f"/home/{usr}/Desktop/",
        f"/home/{usr}/Documents/",
        f"/home/{usr}/Music/",
        f"/home/{usr}/Public/",
        f"/home/{usr}/Videos/",
        f"/home/{usr}/",
        "/bin/",
        "/etc/",
        "/lib/",
        "/lib64/",
        "/opt/",
        "/root/",
        "/sbin/",
        "/usr/bin/",
        "/usr/include/",
        "/usr/lib/",
        "/usr/lib32/",
        "/usr/lib64/",
        "/usr/local/",
        "/usr/share/",
        "/usr/src/",
        "/usr/",
        "/var/lib/",
        "/var/local/",
        "/var/opt/",
        "/var/run/",
        "/var/tmp/",
        "/var/",
    }

    matches = [d for d in template if BASEDIR.startswith(d)]
    DEPTH = None
    if matches:
        DEPTH = max(matches, key=len).count("/")
    return DEPTH


def valid_program(usr, SVFOLDERS):

    # BASEDIR=$( cat $LOGFILE | uniq -c | sort -sr | head -n 1 | awk '{print $2}')  # BASEDIR = Counter(SVFOLDERS).most_common(1)[0][0]
    # FCOUNT=$( grep -c "$BASEDIR" $LOGFILE)
    BASEDIR, FCOUNT = Counter(SVFOLDERS).most_common(1)[0]
    DEPTH = BASEDIR.count("/")

    z = insetdirectory(BASEDIR, usr)
    if z:
        if z == DEPTH:
            strt = z
        else:
            strt = z + 1
    else:
        strt = 2

    p = 0
    CDSTRING = None

    parts = BASEDIR.split("/")

    for i in range(strt, DEPTH + 1):
        IDIR = "/".join(parts[:i + 1])

        y = sum(1 for folder in SVFOLDERS if folder.startswith(IDIR))
        if y >= p:
            p = y
            CDSTRING = IDIR
        else:
            break
    BASEDIR = CDSTRING
    return BASEDIR


def get_time(sortcomplete, RECENTAPP, start_dt, argone, thetime, f):

    FINTIME = sortcomplete[-1][0]
    DIFFTIME = FINTIME - start_dt
    h, rem = divmod(int(DIFFTIME.total_seconds()), 3600)
    m, s = divmod(rem, 60)

    ENDTM = f"{h:02}:{m:02}:{s:02}"
    if DIFFTIME.total_seconds() == 0:
        ENDTM = f"{ENDTM} file(s) created at: {start_dt}"

    FN = RECENTAPP[-1][0]
    ST = RECENTAPP[0][0]
    eSRC = FN - ST
    h, rem = divmod(int(eSRC.total_seconds()), 3600)
    m, s = divmod(rem, 60)
    srcE = f"{h:02}:{m:02}:{s:02}"

    f.write('\n\n')
    print("Specified:", argone, "minutes", file=f) if thetime == 'noarguser' else print("Specified:", argone, "seconds", file=f)
    print(file=f)
    print("Batch analysis and stats:", file=f)
    print(ST.strftime("%H:%M:%S"), "Start", file=f)
    print(FN.strftime("%H:%M:%S"), "Finish", file=f)
    print(srcE, "Compile time", file=f)

    return ENDTM


# recentchanges
def copy_files(basedir, sortcomplete, tmpopt, argone, thetime, argtwo, usr, uid, gid, tempdir, autooutput, xzmname, cmode, start_dt, end_dt, range_sec, fmt, lclhome=None, return_early=False, logger=logging):
    '''
        argone sys.argv[1]
        thetime sys.argv[2]
        argtwo sys.argv[3] '''

    if not xzmname:
        xzmname = f"Application{os.getpid()}"
    appname = xzmname

    tmp = f"/tmp/tmp{os.getpid()}"
    # work = f"work{os.getpid()}"
    workdir = "/myfiles"
    # atmp = f"/tmp/atmp{os.getpid()}"

    # xdata = "/logs_stats.log"

    # tfile = atmp + xdata

    BRAND = datetime.now().strftime("MDY_%m-%d-%y-TIME_%H_%M")  # %y-%m-%d better sorting?

    SVFILES, SVFOLDERS = [], []

    rlt = None

    validrlt = False

    removefile("/tmp/" + appname + ".xzm")
    pattern = os.path.join("/tmp", "*_xdata")
    for r in glob.glob(pattern):
        removefile(r)  # os.remove(r)

    dest_root = tmp + workdir
    os.makedirs(dest_root, mode=0o755)  # exist_ok=True
    # os.makedirs(atmp, mode=0o755)

    errs = []

    for entry in tmpopt:

        escf_path = entry[1]
        unescf_filepath = entry[2]

        rel_path = os.path.relpath(escf_path, basedir)

        dest = os.path.join(dest_root, rel_path)

        try:

            fld = os.path.dirname(dest)

            os.makedirs(fld, exist_ok=True)

            unescf_dest = unescf_py(dest)
            shutil.copy2(unescf_filepath, unescf_dest)

            rel_fld = os.path.dirname(rel_path)
            SVFILES.append((entry[0], os.path.join("/", rel_path)))
            SVFOLDERS.append(os.path.join("/", rel_fld))
        except OSError as e:
            msg = f"Failed to copy {escf_path}"
            print(msg)
            errs.append(str(e))
            errs.append(msg)

    if errs:
        removefile("/tmp/" + appname + "Transferlog")
        with open("/tmp/" + appname + "Transferlog", "w") as f:
            for e in errs:
                f.write(e + '\n')
            print(BRAND, file=f)
        change_perm("/tmp/" + appname + "Transferlog", uid, gid)

    BASEDIR = valid_program(usr, SVFOLDERS)
    if BASEDIR == "/":
        print("Fatal error. exitting")
        shutil.rmtree(tmp)
        return None, None
        # raise RuntimeError("Fatal error. exitting")
    elif BASEDIR:

        RECENTAPP = []  # files after finding root
        RSYNCEXCL = []  # every other file but our files

        # SYSBASE = os.path.join(basedir, BASEDIR.lstrip('/'))  # currently uses / for any basedir or drive this would need to be used for different format
        # print(len(SVFILES))
        for entry in SVFILES:
            # print(entry[1])
            # print(BASEDIR)
            if entry[1].startswith(BASEDIR):
                RECENTAPP.append(entry)
            else:
                RSYNCEXCL.append(entry)

        # Are there files
        if RECENTAPP:

            rlt = BASEDIR
            if return_early:
                shutil.rmtree(tmp)
                # shutil.rmtree(atmp)
                return rlt, True

            logger = logging.getLogger("SRC")
            error_handler = ErrorHandler(logger)
            # delete empty directories
            for root, dirs, files in os.walk(dest_root, topdown=False, onerror=error_handler):
                if root != dest_root and not dirs and not files:
                    try:
                        os.rmdir(root)
                    except Exception as e:
                        logger.error("Failed to remove empty dir err: %s", e)

            # can create an exclude file for mksquashfs
            # leave any file that has new line or carriage return in the name by not unescaping them
            # with open(tfile, "w") as f:
            #     for p in RSYNCEXCL:
            #         p = p.lstrip('/')
            #         p  = p.replace('\\ap22', '"')
            #         p = p.replace('\\ap5c', '\\')
            #         f.write(p + '\n')

            pst = os.getcwd()
            try:
                os.chdir(dest_root)
            except OSError:
                logger.error("Couldnt find dest_root")
                shutil.rmtree(tmp)
                return None, None

            srcpath = BASEDIR.lstrip('/')

            args = [
                "mksquashfs",
                srcpath,
                "/tmp/" + appname + ".xzm",
                "-comp", cmode,
                "-no-strip"
            ]
            # "-ef tfile"

            # try:
            result = subprocess.run(
                args,
                capture_output=True,
                text=True
            )
            # check=True

            print(result.stdout.strip())

            if result.returncode == 0:
                validrlt = True
            else:
                print(f"mksquashfs return_code {result.returncode}")
                print(result.stderr.strip())

            # except subprocess.CalledProcessError:
            #    pass

            os.chdir(pst)

            arrfiles = []
            with open(f"/tmp/{appname}_xdata", "w") as f:
                for item in RECENTAPP:
                    arrfiles.append(os.path.basename(item[1]))  # or strip extns arrfiles.append(name_of(f))
                    f.write(item[1] + '\n')
                print(BRAND, file=f)

                # possible sort RECENTAPP ?

                endtm = get_time(sortcomplete, RECENTAPP, start_dt, argone, thetime, f)

                f.write('\n\n')

                r = count_nondirs(os.path.join(basedir, BASEDIR.lstrip('/')))  # system
                y = len(RECENTAPP)  # copied

                print("Root:", BASEDIR, file=f)
                print("File count:", y, file=f)
                print("System count", r, file=f)
                f.write('\n\n')

                if r > y:
                    print("Status: Possibly missed base directory. Confirm files or package from root folder", file=f)

                if RSYNCEXCL:
                    print(file=f)
                    print("Items filterout from filtered files.", file=f)
                    print(file=f)
                    for item in RSYNCEXCL:
                        tss = item[0].strftime(fmt)
                        fp = item[1]
                        f.write(f'{tss} {fp}\n')
                else:
                    print("No items filtered out from filter.", file=f)

            # output to terminal selection and Display filenames from RECENTAPP

            if not autooutput:
                x = len(arrfiles)
                y = 0
                for i in arrfiles:
                    p = y + 1
                    print(f"{p:2d} {i:<40}\t\t", end="")
                    y += 1
                    if y % 2 == 0:
                        print()
                    elif y == x:
                        print()
                    elif y > 70:
                        break

                print("Root folder", os.path.basename(BASEDIR.rstrip('/')))
                print("Filename or Selection")
                usrslc = input().strip()
                filename = appname
                if usrslc:
                    try:
                        usrslc = int(usrslc)
                        print("selected", usrslc)
                        if x >= usrslc and usrslc > 0:
                            filename = arrfiles[usrslc - 1]
                        else:
                            print()
                            print("Using default filename.")
                            filename = appname
                    except ValueError:
                        filename = usrslc  # User
                else:
                    filename = appname  # Default
            else:
                filename = appname

            fn = re.sub(r'(.*)\.[^./]{3,4}$', r'\1', filename).replace(' ', '_')  # fn=$(sed -E 's/(.*)\.[^./]{3,4}$/\1/' <<< "$fn")
            if fn != appname:
                try:
                    shutil.move("/tmp/" + appname + ".xzm", "/tmp/" + fn + ".xzm")
                    shutil.move("/tmp/" + appname + "_xdata", "/tmp/" + fn + "_xdata")
                    if os.path.isfile("/tmp/" + appname + "Transferlog"):
                        shutil.move("/tmp/" + appname + "Transferlog", "/tmp/" + fn + "Transferlog")
                except Exception as e:
                    print(f'copy_out func Failed to move {"/tmp/" + appname + "_xdata"} to {"/tmp/" + fn + "_xdata"}: {e}')
            change_perm("/tmp/" + fn + ".xzm", uid, gid)
            change_perm("/tmp/" + fn + "_xdata", uid, gid)
        else:
            print(f"Root folder: {BASEDIR} was found but file list was empty failed to find root folder")
    else:
        print("Could not find a root folder")

    # Cleanup
    shutil.rmtree(tmp)
    # shutil.rmtree(atmp)

    return rlt, endtm, validrlt


# size and owner. smallest size first and alphabetically by owner
def tsv_sort_by(row, is_link=False):
    parts = row.split("\t")
    if not is_link:
        owner = parts[8].lower() if len(parts) > 8 else ""
    else:
        owner = parts[9].lower() if len(parts) > 9 else ""
    try:
        size = float(parts[2])
    except (ValueError, TypeError):
        size = float("inf")
    return (owner, size)


# An overview of the files for a specified search. stat the file to give feedback if its accessable and
# not deleted. Magic gives accurate file description by reading file content (alternative to mimetypes which
# is by extension) cam field indicates changed time as modified time (dt). last modified time is the modified
# time from the download or copy which could be from 2021 for example. Also by checking the database a copy
# can also be detected by having the same checksum and a diffrent filename or inode. Sorted by above.
#
def build_tsv(sortcomplete, tmpopt, logf, rout, created, escaped_user, outpath, method, fmt):

    if logf is tmpopt:
        sortcomplete = filter_lines_from_list(sortcomplete, escaped_user)

    tsv_files = []

    try:
        copy_paths = set()
        created_paths = set()

        if rout:
            for line in rout:
                parts = line.split(maxsplit=5)
                if len(parts) < 6:
                    continue
                action = parts[0]
                if action in ("Deleted", "Nosuchfile"):
                    continue
                # full_path = ' '.join(parts[5:])
                # full_path = unescf_py(parts[5])
                if action == "Copy":
                    full_path = parts[5]
                    copy_paths.add(full_path)
                elif action == "Created":
                    full_path = parts[5]
                    created_paths.add(full_path)

        is_link = any(len(row) > 9 and row[9] == 'y' for row in sortcomplete)
        header = "Datetime\tFile\tSize(kb)\tType\tSymlink" + ("\tTarget" if is_link else "") + "\tChanged\tcam\tAccessed\tOwner\tStatable\tCopy\tCreated"

        for entry in sortcomplete:
            if len(entry) < 19:
                continue

            is_statable = st = None
            mtyp = is_copy = is_created = ""

            dt = entry[0]
            fpath = entry[1]
            label = entry[18]

            if not fpath:
                continue
            is_statable = False
            try:
                st = Path(fpath).stat()
                mtyp = magic.from_file(fpath, mime=True)  # mimetypes.guess_type(fpath)[0] or "" less detailed
                is_statable = True
            except Exception:
                pass

            sym_frm = entry[9]
            sym = sym_frm if sym_frm is not None else ""
            stat_bool = "y" if is_statable else ""  # originally was "" as statable but could be confusing

            onr = entry[10]
            if is_statable:
                sz = round(st.st_size / 1024, 2)
                # md = epoch_to_date(st.st_mtime)  # epoch_to_str(st.st_mtime)
            else:
                sz = entry[8]
                # md = dt

            ae = entry[4]
            creation_time = entry[2]
            cam = entry[13]
            target = entry[14] if entry[14] else ""

            if label in copy_paths:
                is_copy = "y"

            if label in created:
                is_created = "y"

            row = (
                f"{dt.strftime(fmt) if dt else ''}\t"
                f"{fpath}\t"
                f"{sz}\t"
                f"{mtyp}\t"
                f"{sym}\t"
            )
            if is_link:
                row += f"{target}\t"
            row += (
                f"{creation_time or ''}\t"
                f"{cam or ''}\t"
                f"{ae or ''}\t"
                f"{onr}\t"
                f"{stat_bool}\t"
                f"{is_copy}\t"
                f"{is_created}\t"
            )

            tsv_files.append(row)

        tsv_files.sort(key=lambda row: tsv_sort_by(row, is_link=is_link))
        # tsv_files.sort(key=tsv_sort_by)

        with open(outpath, "w", encoding="utf-8", newline='') as f:
            f.write(header + "\n")
            for row in tsv_files:
                f.write(row + "\n")
    except Exception as e:
        print(f"Error building TSV data in build_tsv func rntchangesfunctions: {type(e).__name__} {e}")
        return False
    return True


def encode_link(filename, sym, target):
    if sym == 'y' and target:

        target = escf_py(target)
        try:
            target = base64.b64encode(target.encode()).decode()
            return target
        except ValueError:
            print("postop couldnt encode. invalid symlink target:", target, "for symlink", filename)
        except OSError:
            print("postop skipped error encoding symlink target, file:", filename)
    return None

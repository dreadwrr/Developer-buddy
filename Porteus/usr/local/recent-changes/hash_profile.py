#!/usr/bin/env python3
import logging
import os
import sqlite3
import sys
import sysprofile
from pathlib import Path
from config import load_toml
from config import update_toml_setting
from configfunctions import get_config
from dirwalkerfunctions import get_relavant_mounts
from logs import setup_logger
from pyfunctions import convert_mime_to_int
from pyfunctions import user_path
from pysql import get_mime_map
from query import activateps


def main(appdata_local, tempdir, database, target, config_file, log_file, email, user, ll_level, turbo, compLVL, checkMETHOD):

    parsed_sys = []
    compLVL = int(compLVL)
    appdata_local = Path(appdata_local)
    tempdir = Path(tempdir)
    log_file = Path(log_file)

    logging_values = (log_file, ll_level, appdata_local, tempdir)
    setup_logger(log_file, ll_level, "HASHPROFILE")

    # 11/22/2026 update
    config, toml_file, home_dir, xdg_config, xdg_runtime, _, _, uid, gid = get_config(appdata_local, user)
    # 12/12/2026 added config from get_config
    if not config:
        return 1
    exclDIRS = user_path(config['search']['exclDIRS'], user)
    is_xzm_profile = config['shield']['xzm']
    extension = config['shield']['proteusEXTN']
    configured_paths = config['shield']['proteusPATH']
    is_exec = config['shield']['exec']
    is_sym = config['shield']['sym']
    # end 11/22/2026 update

    if os.path.isfile(database):
        try:

            with sqlite3.connect(database) as conn:
                cur = conn.cursor()

                # 11/22/2026 update
                basedir = "/"
                exclDIRS_fullpath = [os.path.join(basedir, d) for d in exclDIRS]
                mounts = get_relavant_mounts(exclDIRS_fullpath)
                # end 11/22/2026 update

                parsed_sys = sysprofile.main(mounts, is_xzm_profile, extension, configured_paths, is_exec, is_sym, checkMETHOD, turbo, logging_values)

                # process results
                if parsed_sys:

                    # 07/20/2026
                    mime_hashmap, id_to_mime = get_mime_map(cur)
                    # map mime str to an int for database
                    parsed_sys, new_mime_rows, _ = convert_mime_to_int(parsed_sys, mime_hashmap, id_to_mime)

                    if activateps(parsed_sys, new_mime_rows, database, target, conn, cur, email, user, compLVL):
                        update_toml_setting('shield', 'proteusSHIELD', True, config_file)  # update_config(config_file, "proteusSHIELD", "false") # sed # avoid spawning process
                        return 0
                    else:
                        print("hash_profile.py Failed to insert profile into db")
                else:
                    print("hash_profile.py System profile failed")   # {logging_values[3]}/sysprofile

        except sqlite3.Error as e:
            print(f"hash_profile.py SQLite error: {e}")
            logging.error("SQLite error in hash_profile.py", exc_info=True)
        except Exception as e:
            print(f"hash_profile.py Unexpected error: {e} {type(e).__name__}")
            logging.error(f"hash_profile.py Unexpected error: {e} {type(e).__name__}", exc_info=True)  # \n {traceback.format_exc()}

    else:
        print("hash_profile.py could not find dbopt: ", database)

    return 1


if __name__ == "__main__":
    if len(sys.argv) < 13:
        print("Usage: hash_profile.py <ppdata_local> <tempdir> <database> <target> <config_file> <logfile> <email> <user> <ll_level> <turbo> <compLVL> <checkMETHOD>")
        sys.exit(0)

    sys.exit(main(*sys.argv[1:13]))


import getpass
import os
import pwd
import shutil
from pathlib import Path
from config import load_toml


# app location
def find_install():
    # wdir = Path(sys.argv[0]).resolve().parent  # calling script
    # wdir = Path(__file__).resolve().parent.parent  # if files are moved to a src or seperate directory its the one below it
    wdir = Path(__file__).resolve().parent
    return wdir


def not_absolute(user_path: str, quiet=False) -> bool:
    p = Path(user_path)
    if p.is_absolute():
        if not quiet:
            print("proteus_EXTN path cant be absolute: ", p)
        # raise ValueError("Absolute paths not allowed")
        return False
    return True


def check_config(paths: list, nogo: list, filterout: list):
    for entry in paths + nogo + filterout:
        if not not_absolute(entry):
            return False
    return True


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


def user_info(user=None):
    try:
        if user:
            usr_info = pwd.getpwnam(user)
        else:
            usr_info = pwd.getpwuid(os.geteuid())
        usr = usr_info.pw_name
        uid = usr_info.pw_uid
        gid = usr_info.pw_gid  # gid = grp.getgrnam(user).gr_gid
        home_dir = Path(usr_info.pw_dir)

        return usr, uid, gid, home_dir
    except (KeyError, OSError):
        raise ValueError(f"unable to get user info for {user if user else 'current user'}")


def ensure_default_utils():
    required = ["md5sum", "find"]
    missing = [cmd for cmd in required if shutil.which(cmd) is None]
    if missing:
        missing_str = ", ".join(missing)
        raise RuntimeError(f"Missing required utility(s): {missing_str}")

    try:
        out = subprocess.run(
            ["find", "--version"],
            capture_output=True,
            text=True,
            check=True
        ).stdout
    except FileNotFoundError:
        raise RuntimeError("Find not found version 4.8.0 or above required")
    except subprocess.CalledProcessError as e:
        output = e.stdout + e.stderr
        print(output)
        raise RuntimeError(f"Unable to validate GNU find: {type(e).__name__} {e}")

    if "GNU findutils" not in out:
        raise RuntimeError("Unsupported `find` detected. GNU findutils is required.")


def get_xdg_runtime(uid):
    # uid_str = os.environ.get("PKEXEC_UID")
    # if uid_str:
    #     runtime_dir = f"/run/user/{uid_str}"
    # else:
    # raise RuntimeError("Not launched via pkexec (PKEXEC_UID missing)")
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime_dir:
        if uid is None:
            raise RuntimeError("environment xdg_runtime_dir not set and there is uid is None")
        runtime_dir = f"/run/user/{uid}"
    xdg_runtime = Path(runtime_dir)
    if not xdg_runtime.is_dir() or (int(uid) == 0 and xdg_runtime.stat().st_uid != 0):
        xdg_runtime = Path(f"/tmp/recentchanges-{uid}")
        os.makedirs(xdg_runtime, mode=0o700, exist_ok=True)
    # print("runtime_dir", runtime_dir)
    return xdg_runtime


# toml


def get_config(appdata_local=None, user=None):
    """ user configuration location """
    config_copy = "config (copy).toml"

    config_local = appdata_local / "config"
    toml_file = config_local / "config.toml"


    if appdata_local:
        default_conf = appdata_local / "config" / config_copy
    else:
        default_conf = Path(os.path.join("/usr/local/recent-changes/config", config_copy))

    user, uid, gid, home_dir = user_info(user)

    xdg_state = os.environ.get("XDG_STATE_HOME")

    xdg_config = os.environ.get("XDG_CONFIG_HOME")

    # if xdg_config:
    #     config_home = Path(xdg_config)

    # elif home_dir:
    #     config_home = home_dir / ".config"
    # fallback
    # else:
    #     if user == "root":
    #         default_conf_home = "/root/.config"
    #     else:
    #         default_conf_home = f"/home/{user}/.config"
    #     config_home = Path(default_conf_home)

    # config_local = config_home / "recent-changes"
    # os.makedirs(config_local, mode=0o755, exist_ok=True)
    # toml_file = config_local / "config.toml"

    #if toml_missing and default_conf.is_file():
    #    shutil.copy(default_conf, toml_file)
    #elif toml_missing:
    #    raise ValueError(f"No default configuration found at {default_conf}.")

    # if first_time_setup:
    #     ensure_default_utils()

    config = get_toml(toml_file, appdata_local, config_copy, "config.toml", "configuration", user, uid, gid, first_time_setup=True)

    xdg_runtime = get_xdg_runtime(uid)
    return config, toml_file, home_dir, xdg_config, xdg_runtime, xdg_state, user, uid, gid
    # raise FileNotFoundError(f"Unable to find config.toml config file in {config_local}")


def get_toml(toml_file: Path, appdata_local: Path, default_file: str, config_name: str, name: str, user: str, uid: int, gid: int, first_time_setup=False) -> tomlkit.TOMLDocument | bool | None:
    '''
        if the toml is not found copy default and try again '''
    config = load_toml(toml_file)
    # toml not found copy and load the default
    if config is False:
        if first_time_setup:
            ensure_default_utils()  # if config file is missing its a good time to check for first time setup or requirements
        default_toml = appdata_local / "config" / default_file
        if default_toml.is_file():
            shutil.copy(default_toml, toml_file)
            config = load_toml(toml_file)
            if user != "root":
                if os.path.isfile(toml_file):
                    os.chown(toml_file, uid, gid)
        else:
            # config_local = toml_file.parent
            # raise FileNotFoundError(f"Unable to find {config_name} config file in {config_local}")
            print("No default", name, "found at", default_toml)
    return config


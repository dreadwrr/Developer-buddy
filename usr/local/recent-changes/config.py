import tomllib


def load_toml(conf_path):  # tomllib standard library. does not preserve commenting**
    # if not conf_path.is_file():
    #    print("Unable to find config file:", conf_path)
    #    sys.exit(1)
    try:
        with open(conf_path, 'rb') as f:
            config = tomllib.load(f)
        return config
    except FileNotFoundError:
        # print("Unable to find config file:", conf_path)
        return False
    except Exception as e:
        print(f"Failed to parse TOML: {e}")
        # sys.exit(1)
        return None


def update_toml_setting(keyName, settingName, newValue, filePath):
    # update the toml to disable\enable

    def format_toml_value(value):
        if isinstance(value, bool):
            return str(value).lower()
        elif isinstance(value, str):
            return f'"{value}"'
        elif value is None:
            return '""'
        elif isinstance(value, list):
            # Format as TOML array
            items = []
            for item in value:
                if isinstance(item, str):
                    items.append(f'"{item}"')
                elif isinstance(item, bool):
                    items.append(str(item).lower())
                else:
                    items.append(str(item))
            return "[" + ", ".join(items) + "]"
        else:
            return str(value)

    try:

        fnd = False

        with open(filePath, "r") as f:
            lines = f.readlines()

        with open(filePath, "w") as f:
            for line in lines:
                stripped = line.strip()
                if not fnd and stripped.startswith(f"{settingName}"):
                    fnd = True

                    value_str = format_toml_value(newValue)

                    if "#" in line:
                        _, comment = line.split("#", 1)
                        comment = " #" + comment.rstrip("\n")
                    else:
                        comment = ""

                    f.write(f"{settingName} = {value_str}{comment}\n")
                else:
                    f.write(line)

    except Exception as e:
        print(f"Failed to update toml {filePath} setting. check key value pair {type(e).__name__} {e}")
        raise


# end Toml

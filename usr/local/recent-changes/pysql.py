import sqlite3
import traceback


COLUMNS = [
    'timestamp TEXT',
    'filename TEXT',
    'changetime TEXT',
    'inode INTEGER',
    'accesstime TEXT',
    "checksum TEXT",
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
        # c.execute(f'{sql} idx_logs_checksum_filename ON logs (checksum, filename)')  # original
        c.execute(f'{sql} idx_logs_collision ON logs (checksum, filesize, filename)')
    else:
        c.execute(f'{sql} idx_sys_checksum ON sys (checksum)')
        c.execute(f'{sql} idx_sys_filename ON sys (filename)')
        # c.execute(f'{sql} idx_sys_checksum_filename ON sys (checksum, filename)')
        c.execute(f'{sql} idx_sys_collision ON sys (checksum, filesize, filename)')


def create_db(database, action=None):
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
        ''',
        '''
        CREATE TABLE IF NOT EXISTS analytics (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            total_files INTEGER NOT NULL DEFAULT 0,
            total_time INTEGER NOT NULL DEFAULT 0,
            last_start INTEGER
        )
        '''
    ]
    for sql in tables:
        c.execute(sql)
    conn.commit()
    if action:
        return conn
    else:
        conn.close()


def insert(log, conn, c, table, add_column=None):  # Log, sys

    columns = [
        'timestamp', 'filename', 'changetime', 'inode', 'accesstime',
        'checksum', 'entropy', 'mime_id', 'filesize', 'symlink', 'owner',
        '`group`', 'permissions', 'casmod', 'target', 'lastmodified'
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


def insert_if_not_exists(action, timestamp, filename, changetime, conn, c):  # Stats
    timestamp = timestamp or None
    c.execute('''
    INSERT OR IGNORE INTO stats (action, timestamp, filename, changetime)
    VALUES (?, ?, ?, ?)
    ''', (action, timestamp, filename, changetime))


def get_recent_changes(filename, cursor, table, e_cols=None):
    columns = [
        "timestamp", "filename", "changetime", "inode",
        "accesstime", "checksum", "entropy", "mime_id",
        "filesize", "symlink", "owner", "`group`",
        "permissions", "casmod", "target"
    ]
    if e_cols:
        if isinstance(e_cols, str):
            e_cols = [col.strip() for col in e_cols.split(',') if col.strip()]
        columns += e_cols

    col_str = ", ".join(columns)

    query = f'''
        SELECT {col_str}
        FROM {table}
        WHERE filename = ?
        ORDER BY timestamp DESC
        LIMIT 1
    '''
    cursor.execute(query, (filename,))
    return cursor.fetchone()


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


def blank_count(curs):
    curs.execute('''
        SELECT COUNT(*)
        FROM logs
        WHERE (timestamp IS NULL OR timestamp = '')
        AND (filename IS NULL OR filename = '')
        AND (inode IS NULL OR inode = '')
        AND (accesstime IS NULL OR accesstime = '')
        AND (checksum IS NULL OR checksum = '')
        AND (filesize IS NULL OR filesize = '')
    ''')
    count = curs.fetchone()
    return count[0]


def collision_check(xdata, modified, cerr, c, ps):
    reported = set()
    csum = False
    if not xdata:
        return False

    current_rows = set()
    for record in xdata:
        if not record or len(record) < 9:
            continue
        filename = record[1]
        file_hash = record[5]
        file_size = record[8]

        if not (filename and file_hash and file_size):
            continue

        action = modified.get(filename)

        if action in ("Replaced", "Modified"):
            current_rows.add((filename, file_hash, file_size))

    if not current_rows:
        return False

    try:
        c.execute(
            """
            CREATE TEMP TABLE IF NOT EXISTS current_search_collisions (
                filename TEXT NOT NULL,
                checksum TEXT NOT NULL,
                filesize INTEGER NOT NULL
            )
            """
        )
        c.execute("DELETE FROM current_search_collisions")
        c.executemany(
            "INSERT INTO current_search_collisions (filename, checksum, filesize) VALUES (?, ?, ?)",
            list(current_rows),
        )

        if ps:
            db_rows_sql = (
                "SELECT filename, checksum, filesize FROM logs WHERE checksum IS NOT NULL "
                "UNION ALL "
                "SELECT filename, checksum, filesize FROM sys WHERE checksum IS NOT NULL"
            )
        else:
            db_rows_sql = "SELECT filename, checksum, filesize FROM logs WHERE checksum IS NOT NULL"

        c.execute(
            f"""
            WITH db_rows AS (
                {db_rows_sql}
            )
            SELECT DISTINCT
                cur.filename,
                db.filename,
                cur.checksum,
                cur.filesize,
                db.filesize
            FROM current_search_collisions cur
            JOIN db_rows db
                ON db.checksum = cur.checksum
            WHERE db.filename != cur.filename
              AND db.filesize != cur.filesize
            """
        )
        colcheck = c.fetchall()
    except sqlite3.DatabaseError as e:
        print(f"Database error in collision detection: {type(e).__name__} : {e}")
        return False

    if colcheck:
        try:
            with open(cerr, "a", encoding="utf-8") as f:
                for filename, other_file, file_hash, size1, size2 in colcheck:
                    pair = tuple(sorted([filename, other_file]))
                    if pair not in reported:
                        csum = True
                        print(f"COLLISION: {filename} {size1} vs {other_file} {size2} | Hash: {file_hash}", file=f)
                        reported.add(pair)
        except IOError as e:
            print(f"Failed to write collisions: {e} {type(e).__name__}  \n{traceback.format_exc()}")
    return csum


def collision(cursor, is_sys):
    """ used for collision function in pyfunctions """
    try:
        if is_sys:
            tables = ['logs', 'sys']
            union_sql = " UNION ALL ".join([
                f"SELECT filename, checksum, filesize FROM {t} WHERE checksum IS NOT NULL" for t in tables
            ])
            query = f"""
                WITH combined AS (
                    {union_sql}
                )
                SELECT a.filename, b.filename, a.checksum, a.filesize, b.filesize
                FROM combined a
                JOIN combined b
                ON a.checksum = b.checksum
                AND a.filename < b.filename
                AND a.filesize != b.filesize
                ORDER BY a.checksum, a.filename
            """
        else:
            query = """
                SELECT a.filename, b.filename, a.checksum, a.filesize, b.filesize
                FROM logs a
                JOIN logs b
                ON a.checksum = b.checksum
                AND a.filename < b.filename
                AND a.filesize != b.filesize
                WHERE a.checksum IS NOT NULL
                ORDER BY a.checksum, a.filename
            """

        cursor.execute(query)
        return cursor.fetchall()
    except Exception as e:
        print(f"Database error in collision detection: {type(e).__name__} : {e}")
        return []


# def collisions(xdata, cerr, c, ps):
#     """ return collisions from the database. not used currently """
#     reported = set()
#     csum = False
#     colcheck = collision(c, ps)

#     if colcheck:

#         collision_map = defaultdict(set)
#         for a_filename, b_filename, file_hash, size_a, size_b in colcheck:
#             collision_map[a_filename, file_hash].add((b_filename, file_hash, size_a, size_b))
#             collision_map[b_filename, file_hash].add((a_filename, file_hash, size_b, size_a))
#         try:
#             with open(cerr, "a", encoding="utf-8") as f:
#                 for record in xdata:
#                     filename = record[1]
#                     checks = record[5]
#                     size_non_zero = record[6]
#                     if size_non_zero:
#                         key = (filename, checks)
#                         if key in collision_map:
#                             for other_file, file_hash, size1, size2 in collision_map[key]:
#                                 pair = tuple(sorted([filename, other_file]))
#                                 if pair not in reported:
#                                     csum = True
#                                     print(f"COLLISION: {filename} {size1} vs {other_file} {size2} | Hash: {file_hash}", file=f)
#                                     reported.add(pair)
#         except IOError as e:
#             print(f"Failed to write collisions: {e} {type(e).__name__}  \n{traceback.format_exc()}")
#     return collision_map, csum


# 12/15/2025
def detect_copy(filename, inode, checksum, cursor, ps):
    if ps:
        query = '''
            SELECT filename, inode
            FROM logs
            WHERE checksum = ?
            UNION ALL
            SELECT filename, inode
            FROM sys
            WHERE checksum = ?
        '''
        cursor.execute(query, (checksum, checksum))
    else:
        query = '''
            SELECT filename, inode
            FROM logs
            WHERE checksum = ?
        '''
        cursor.execute(query, (checksum,))

    candidates = cursor.fetchall()

    for row in candidates:

        _, o_inode = row
        #     if o_filename != filename or o_inode != inode:
        #         return True
        if o_inode != inode:
            return True
    return False


def increment_f(conn, c, records, logger=None):

    inserted_entry = []

    try:
        for record in records:

            c.execute("""
                INSERT OR IGNORE INTO sys (
                    timestamp, filename, changetime, inode, accesstime, checksum,
                    entropy, mime_id, filesize, symlink, owner, `group`, permissions,
                    casmod, target, lastmodified, count, mtime_us
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, record)

            if c.rowcount > 0:
                inserted_entry.append(record[1])

        for filename in inserted_entry:
            c.execute("UPDATE sys SET count = count + 1 WHERE filename = ?", (filename,))
        return True

    except sqlite3.OperationalError as e:
        print(f"Error while insert sys records skipping was unable to complete and then update count. increment_f {type(e).__name__} : {e}  \n{traceback.format_exc()}")
    except Exception as e:
        err = f"Error increment_f table sys {type(e).__name__} {e}"  # \n{traceback.format_exc()}
        print(err)
        if logger:
            logger.error(err, exc_info=True)
    return False


def get_mime_map(cur):

    mime_to_info = {}
    id_to_info = {}
    cur.execute("SELECT id, mime, mime_primary, mime_subtype FROM mime_types")

    for row in cur:
        info = {
            "id": row[0],
            "mime": row[1],
            "primary": row[2],
            "subtype": row[3],
        }

        mime_to_info[row[1]] = info
        id_to_info[row[0]] = info

    return mime_to_info, id_to_info


def insert_mimes(cur, new_mime_rows):
    if not new_mime_rows:
        return
    cur.executemany(
        "INSERT INTO mime_types (id, mime, mime_primary, mime_subtype) VALUES (?, ?, ?, ?)",
        new_mime_rows
    )


def get_unique_files(c):
    # How many unique files are in the logs table
    unique_files = c.execute(
        "SELECT COUNT(DISTINCT filename) FROM logs WHERE filename IS NOT NULL"
    ).fetchone()[0]
    return unique_files


def insert_files_time(c, total_files, total_time):
    total_time_int = int(total_time * 1000)
    c.execute("""
        INSERT INTO analytics (id, total_files, total_time)
        VALUES (1, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            total_files = total_files + excluded.total_files,
            total_time = total_time + excluded.total_time;
    """, (total_files, total_time_int))


def get_lifetime_throughput(c):
    throughput = 0
    total_files, total_time = c.execute("""
        SELECT total_files, total_time
        FROM analytics
    """).fetchone()

    if total_files and total_time:

        total_time_float = total_time / 1_000

        throughput = total_files / total_time_float

    return throughput


def clear_conn(conn, cur):
    if cur and conn is None:
        print("Warning: cursor exists with no connection")
    for obj, name in ((cur, "cursor"), (conn, "connection")):
        try:
            if obj:
                obj.close()
        except Exception as e:
            print(f"Warning: failed to close {name}: {e}")

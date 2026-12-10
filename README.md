currently updating to v6.8 <br><br>

This is kept up to date but is currently not a main release and is in developement.

see [trials](https://github.com/dreadwrr/Developer-buddy/tree/b17e58401d68fda72f42b8cb7ea270f44961c90c/trials) to build b2ent md5ent <br>
requires: <br>
python-magic <br>
user gpg agent pinentry setup for user <br><br>
see [gpg setup](https://docs.google.com/document/d/1EJAKd1v41LTLN74eXHf5N_BdvGYlfU5Ai8oWBDSGeho/edit?tab=t.0#bookmark=id.4bm97rrvnov6) for troubleshooting <br><br>
recentchanges query uses tk and can be found using package manager
#                               08/16/2026
## Python edition v6.5.0 <br>

Full logging system, xRC inotify, isdiff, logic, display, filterhits, process hybrid analysis, filter output pretty much all the logic rewritten in python
slight change in data handling with use of arrays vs files in bash ( rout the file that handles ha output and file actions)
the filter is filter.py and there is a config.toml <br>

with the bash version needing no depedencies the python edition has just one depedency. So both have the advantages of not needing any or few dependencies. <br><br>
v6.5.0-py<br>
added entropy mime and target change detection <br>
Improved xRC inotify wait script from python watchdog script <br>
fixed bug in hardlink button in query.py <br>
added postop in python since magic package is available so doesnt have to subprocess <br>
v6.0.0-py<br>
Find uses one process for both ctime and mtime results <br>
inotify makes a file_creation_log.txt as well as caches created files for the main search <br>
if something goes wrong with automation the results arent effected because it would be just the cache <br>
v5.0.0-py<br>
recentchanges reset prompts to reset config<br>
changed the way the find command is run with -xdev<br>
parallelized inotify wait<br>
v1.3.2-py <br>
py ver is now the special edition of recentchanges with the focus of main release being bash
Added only user pinentry needed instead of shared keys between root and user
Moved .gpg or persistent data directory to /home/guest/.local/save-changesnew
recentchanges now outputs tmp files in /tmp and uses filter with rnt command
v1.3.1-py <br>
support for encrypted .dat backups <br>
new merge logic in case a file changed to directory and vice versa to avoid file cannot overwrite directory error while merging.<br>
ensured mounts are handled properly with proper error handling <br>
general cleanup and organization of function names <br>
v1.3.0-py <br>
added .dat support for backup on changes= and changes=EXIT <br>
changed the way .wh. are handled with rsync<br>
v1.2.9-py release changes<br>
Move recentchanges to /opt/recentchanges/ <br>
New logic for save-changesnew <br>
Added multiprocessing modulization and error handling from qt gui <br>
Added find command streaming for better response <br>
Better config setup with cache clear patterns and browser suppression added <br>
v1.2.8-py2 Released!<br>
Change to logging system in multiprocessing <br>
changed launch script to offload to python script. updated gpg creation bash script <br>
New hash collision detection method <br>
v1.2.8-py1 <br>
New module creation logic for save-changesnew <br>
Enhanced gpg key creation logic and other fixes to bring py ver up to date <br>
v1.2.7-py1 <br>
New symlink target changed detection <br>
Build system profile in python. updated to ensure profile is built accurately from base xzms <br><br>
New updates to save-changesnew: <br>
Released v1.2.6-py1 with finalized, inotify wait and other features!<br><br>

![Logo](https://i.imgur.com/sbZa1r3.png)

![Alt text](https://i.imgur.com/tKW7UEe.png)


## Porteus:
To save the backup in changes= type save-changesnew <br>
To save the backup in changes=EXIT:/   turn isolateBACK to true. then 'save-changesnew backup' and a backup will be made in /changes.bak beside /changes

With isolateBACK false changes are saved to /changes with rsync. You can also autosave to true which will add your $BASEDIR to changes commit and set it executable. this will save changes and
the backup on shutdown. backup to false and changes will be saved by changes commit but wont do anything to the backup. autosave to false and changes commit is set to non-executable.

## Nemesis:
'save-changesnew y' or yes to auto sync backup on shutdown.
adds $BASEDIR to /ect/rc.d/rc.local_shutdown and the script sets itself to non-executable so it wont call again unless you recall y or yes
<p>&nbsp;</p>
<br><br><br>

Manual
https://docs.google.com/document/d/1EJAKd1v41LTLN74eXHf5N_BdvGYlfU5Ai8oWBDSGeho/edit?tab=t.0  
Porteus forums
https://forum.porteus.org/  <br><br>


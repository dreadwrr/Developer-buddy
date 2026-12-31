#!/usr/bin/env bash
#   Developer buddy 6.7                                               11/22/2026
# POSTOP
. /usr/share/porteus/porteus-functions
get_colors
SCRIPT_PATH="$( dirname "$0")"
. "$SCRIPT_PATH"/rntchangesfunctions
atmp=$(mktemp -d /tmp/tmpda.XXXXXX)
xdata=$atmp/xdata
k1="$1"
USRDIR="$2"
# toml=$3
# if [ -f $USRDIR/doctrine.tsv ]; then
#     sed -i 's/^POSTOP = true/POSTOP = false/' $toml
# else
# rnul=$( basename $k1)
[[ -f "$k1" ]] && mv $k1 $xdata || exit 1
printf 'Datetime\tFile\tSize(kb)\tType\tSymlink\tTarget\tChange_time\tcam\tAccessed\tOwner\tStatable\tCopy\tCreated\n' > $atmp/doctrine
while IFS= read -r x || [ -n "$x" ]; do
    sym=""
    tgt=""
    cam=""
    stbool=""
    copy=""
    created=""
    size_kb=0
    IFS=$'\t' read -r left f17 <<< "$x"
    IFS=' ' read -r f1 f2 f3 f4 f5 f6 f7 f8 f9 f10 _ f12 f13 _ _ f16 f17 f18 <<< "$left"
    [[ -z "$f16" ]] && continue
    dt="$f1 $f2"
    chgtime="$f3 $f4"
    at="$f5 $f6"
    mtyp="$f7"
    if [ "$f8" -ge 0 ] 2>/dev/null; then size_kb=$(( f8 / 1024 )); fi
    is_sym=$f9
    onr=$f10
    #ggp=$f11
    is_cam=$f12
    lt=$f13
    # lmod="$f14 $f15"
    is_copy="$f16"
    is_created="$f17"
    y="$f18"
    filepath="$( unescf "$y")"
    if [ -f "$filepath" ]  || [ -L "$filepath" ]; then
        [[ "$is_sym" == "y" ]] && sym="y"
        if [ "$mtyp" == "application/octet-stream" ]; then mtyp="Unknown"; fi
        sz=$(stat --format="%s" "$filepath" 2>/dev/null)
        if [ -n "$sz" ]; then
            # if [ -L "$filepath" ]; then sym="y"; fi
            if [ "$sym" == "y" ]; then
                if [ "$lt" == "None" ]; then
                    tgt=$( readlink "$filepath")
                    tgt="$( escf "$tgt")"
                else
                    tgt=$(printf '%s' "$lt" | base64 -d)
                fi
                tgt="${tgt:-N/A}"
            fi
            stbool="y"
            size_kb=$(( sz / 1024 ))
            # mtyp=$( file --brief --mime-type "$filepath")
        fi
        if [ "$is_copy" == "y" ]; then copy="y" ; fi
        if [ "$is_created" == "y" ]; then created="y" ; fi
        if [ "$is_cam" == "y" ]; then cam="y" ; fi
        printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$dt" "$y" "$size_kb" "$mtyp" "$sym" "$tgt" "$chgtime" "$cam" "$at" "$onr" "$stbool" "$copy" "$created" >> $atmp/doctrine
    fi
done < $xdata
unset IFS
head -1 $atmp/doctrine > $USRDIR/doctrine.tsv
tail -n +2 "$atmp/doctrine" | sort -t$'\t' -k10,10 -k3,3n >> "$USRDIR/doctrine.tsv"
green "File doctrine.tsv created in $USRDIR"
# #column -t -s $'\t' $USRDIR/doctrine.tsv      this command prints a nice tab seperated log
test -d "$atmp" && rm -rf "${atmp:?}"

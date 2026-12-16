#!/bin/zsh
# Resumable download of EAGLE-I 2019-2021 county 15-min files (Figshare 10.6084/m9.figshare.24237376 v4, CC BY 4.0).
# Retries with byte-range resume until the size matches the Figshare API size, then verifies md5.
set -u
OUT=${0:A:h}/../raw/eaglei
mkdir -p $OUT
typeset -A ID SIZE MD5
ID=(2019 42547885 2020 42547894 2021 42547891)
SIZE=(2019 1102778792 2020 1170699724 2021 1141058232)
MD5=(2019 0ff77af0106486eb7bdc6c5051bd916a 2020 3b1e76e7ff0445da2b9a2fe4819c0e88 2021 b5a5912be793ca22dddcc73ca2c3379d)
dl_one() {
  local y=$1 f=$OUT/eaglei_outages_$1.csv
  local tries=0
  while true; do
    local have=0
    [[ -f $f ]] && have=$(stat -f %z $f)
    if (( have >= SIZE[$y] )); then break; fi
    (( tries++ ))
    if (( tries > 200 )); then echo "$y GAVE UP at $have bytes"; return 1; fi
    echo "$(date -u +%FT%TZ) $y try $tries resume at $have"
    curl -sS -L -C - --speed-limit 20000 --speed-time 60 --max-time 3600 \
      -o $f "https://ndownloader.figshare.com/files/${ID[$y]}"
    sleep 5
  done
  local m=$(md5 -q $f)
  echo "$(date -u +%FT%TZ) $y done size=$(stat -f %z $f) md5=$m expected=${MD5[$y]} $([[ $m == ${MD5[$y]} ]] && echo OK || echo MISMATCH)"
}
for y in "$@"; do dl_one $y & done
wait

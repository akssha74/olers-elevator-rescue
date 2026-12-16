#!/bin/zsh
# POST-UNSEAL feasibility (Job B, exposure only): resumable download of EAGLE-I 2014-2018 county 15-min files
# (Figshare 10.6084/m9.figshare.24237376 v4, CC BY 4.0; public, no account). Same method as dl_eaglei.sh: byte-range
# resume until the size matches the Figshare API size, then md5 check.
set -u
OUT=${0:A:h}/../raw/eaglei
mkdir -p $OUT
typeset -A ID SIZE MD5
ID=(2014 42547717 2015 42547822 2016 42547825 2017 42547828 2018 42547879)
SIZE=(2014 78056250 2015 598963737 2016 619779314 2017 698796929 2018 999210542)
MD5=(2014 c7bfcf4b7fd26292f8d8801a26e8c52f 2015 774d837e6a0d4f20aab5c82448538d37 2016 8e4e85e81db474a708278aabef1198ec
     2017 4faaeeb3b3e8e2d13d0e9238617ce3ce 2018 726543e4a392e220108b035ba4c52e43)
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
rc=0
for y in "$@"; do [[ $(md5 -q $OUT/eaglei_outages_$y.csv) == ${MD5[$y]} ]] || rc=1; done
exit $rc

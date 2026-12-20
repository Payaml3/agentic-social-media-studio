#!/usr/bin/env bash
# Make Remotion's headless browser start on a machine without its system libraries, with no root:
# download the missing libraries' .deb packages (apt-get download needs no root), unpack them into
# a private folder, and print the LD_LIBRARY_PATH to use. Repeats until ldd finds nothing missing.
#
#   eval "$(tools/browser_libs.sh renderers/mascot-ar "$RUNNER_TEMP/browser-libs")"
set -uo pipefail
renderer=${1:?renderer folder}
dest=${2:?folder for the libraries}
mkdir -p "$dest/debs"
(cd "$renderer" && npx remotion browser ensure >/dev/null 2>&1)
bin=$(find "$renderer/node_modules/.remotion" -type f -name 'chrome-headless-shell' 2>/dev/null | head -1)
[ -n "$bin" ] || { echo "echo 'no headless browser found' >&2"; exit 1; }
libpath="$dest/root/usr/lib/x86_64-linux-gnu:$dest/root/lib/x86_64-linux-gnu:$dest/root/usr/lib"

# soname -> package names to try (Ubuntu 24.04 renamed many to *t64)
candidates() {
  local so=$1 base
  case "$so" in
    libnss3.so|libnssutil3.so|libsmime3.so|libssl3.so) echo libnss3; return;;
    libnspr4.so|libplc4.so|libplds4.so) echo libnspr4; return;;
    libX11.so.6|libX11-xcb.so.1) echo libx11-6 libx11-xcb1; return;;
    libXext.so.6) echo libxext6; return;;
    libgssapi_krb5.so.2|libkrb5.so.3|libk5crypto.so.3|libkrb5support.so.0) echo libgssapi-krb5-2 libkrb5-3 libk5crypto3 libkrb5support0; return;;
    libgnutls.so.30) echo libgnutls30t64 libgnutls30; return;;
  esac
  base=${so%%.so*}                       # libatk-1.0
  local ver=${so##*.so.}; ver=${ver%%.*}  # 0
  local name=$(echo "$base" | tr 'A-Z_' 'a-z-')
  local stem=${name%-[0-9]*}             # libatk (drops -1.0)
  local apiver=${name#"$stem"}           # -1.0
  apiver=${apiver#-}
  for n in "$stem$apiver-$ver" "$stem$apiver$ver" "$name$ver" "$name-$ver" "$stem$ver" "$stem-$ver"; do
    echo "${n}t64" "$n"
  done
}

for round in 1 2 3 4 5 6; do
  missing=$(LD_LIBRARY_PATH="$libpath" ldd "$bin" 2>/dev/null | awk '/not found/{print $1}' | sort -u)
  [ -z "$missing" ] && break
  for so in $missing; do
    for pkg in $(candidates "$so"); do
      if (cd "$dest/debs" && apt-get download -qq "$pkg" >/dev/null 2>&1); then break; fi
    done
  done
  for d in "$dest"/debs/*.deb; do [ -e "$d" ] && dpkg -x "$d" "$dest/root"; done
done
left=$(LD_LIBRARY_PATH="$libpath" ldd "$bin" 2>/dev/null | awk '/not found/{print $1}' | sort -u | tr '\n' ' ')
[ -n "$left" ] && echo "echo 'still missing: $left' >&2"
echo "export LD_LIBRARY_PATH=\"$libpath\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}\""
echo "export FONTCONFIG_PATH=\"${FONTCONFIG_PATH:-/etc/fonts}\""

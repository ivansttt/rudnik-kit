#!/bin/sh
# Install the checkout that holds this script with uv (or pipx), then run its installed rudnik's init and
# doctor, and say how to put its bin directory on PATH when it is not there.
# usage: install.sh [--dry-run | --yes [--join <git url>...]]; --yes goes on to init, so it asks nothing.
# --join joins the box to the fleet: uv installs every plug-in of the checkout beside the kit, then the
# installed rudnik add <url> --yes for each url and rudnik service install follow doctor; any failure stops it.
# Under --join, before doctor: loginctl enable-linger "$USER" when loginctl says the user does not linger (spec 331).
# No `set -e`: each step reads the exit code of the command it ran. Only builtins besides uv, pipx, the
# installed rudnik (init, doctor, add, service), loginctl and the probes of python3, git, podman and docker, so
# a PATH holding nothing else runs it.

newline='
'
# The --join urls, one per line: a git url holds no newline.
urls=''
case "$#:${1:-}:${2:-}" in
0:: | 1:--dry-run: | 1:--yes:) mode=${1:-} ;;
*:--yes:--join)
  mode=--yes
  shift 2
  [ "$#" -gt 0 ] || mode=usage
  for url in "$@"; do
    case "$url" in
    '' | -* | *"$newline"*) mode=usage ;;
    esac
    urls=$urls$url$newline
  done
  ;;
*) mode=usage ;;
esac
if [ "$mode" = usage ]; then
  printf '%s\n' 'usage: install.sh [--dry-run | --yes [--join <git url>...]]'
  exit 2
fi
# No globbing anywhere but the plug-in listing: the os-release words below are split, never expanded as
# patterns.
set -f

case "$0" in
*/*) dir=${0%/*} ;;
*) dir=. ;;
esac
# An empty CDPATH, so a CDPATH in the environment neither redirects the cd nor makes it print.
checkout=$(CDPATH='' cd -P -- "${dir:-/}" && pwd -P) || exit 2
if [ ! -f "$checkout/pyproject.toml" ]; then
  printf '%s\n' "not a checkout: $checkout"
  exit 2
fi

if [ "$mode" = --dry-run ]; then
  printf '%s\n' '1. check python3 3.11, git 2.38, podman or docker' \
    "2. install $checkout with uv tool install --force, else pipx install --force" \
    "3. run <installer's bin dir>/rudnik init, then rudnik doctor" \
    "4. only with --yes --join <git url>...: step 2 needs uv and adds --with $checkout/plugins/<name> for each plug-in," \
    '   step 3 runs loginctl enable-linger before doctor when lingering is off,' \
    '   then rudnik add <git url> --yes for each url in order, then rudnik service install; a failure stops the run'
  exit 0
fi

# probe NAME PREFIX MAJOR MINOR: NAME is found, `NAME --version` exits 0, and its first line is PREFIX then a
# version whose major.minor, compared as whole numbers, is at least MAJOR.MINOR; any patch part is ignored.
probe() {
  command -v "$1" >/dev/null 2>&1 || return 1
  probe_out=$("$1" --version 2>/dev/null) || return 1
  probe_out=${probe_out%%"$newline"*}
  case "$probe_out" in
  "$2"*) ;;
  *) return 1 ;;
  esac
  probe_version=${probe_out#"$2"}
  probe_version=${probe_version%% *}
  probe_major=${probe_version%%.*}
  probe_minor=${probe_version#*.}
  [ "$probe_minor" != "$probe_version" ] || return 1
  probe_minor=${probe_minor%%.*}
  case "$probe_major$probe_minor" in
  *[!0-9]*) return 1 ;;
  esac
  [ -n "$probe_major" ] && [ -n "$probe_minor" ] || return 1
  compare "$probe_major" "$3"
  [ "$compared" != gt ] || return 0
  [ "$compared" = eq ] || return 1
  compare "$probe_minor" "$4"
  [ "$compared" != lt ]
}

# compare DIGITS BAR: sets compared to lt, eq or gt. Leading zeros dropped, a longer number is the greater, and
# the integer test runs only on numbers no longer than BAR, so no version of any length overflows the shell.
compare() {
  compare_number=$1
  while :; do
    case "$compare_number" in
    0?*) compare_number=${compare_number#0} ;;
    *) break ;;
    esac
  done
  if [ "${#compare_number}" -ne "${#2}" ]; then
    compared=lt
    [ "${#compare_number}" -lt "${#2}" ] || compared=gt
  elif [ "$compare_number" -eq "$2" ]; then
    compared=eq
  elif [ "$compare_number" -lt "$2" ]; then
    compared=lt
  else
    compared=gt
  fi
}

# os_words: ID then ID_LIKE of the os-release file, values bare or quoted; empty when it cannot be read.
os_words() {
  release=${RUDNIK_OS_RELEASE:-/etc/os-release}
  os_id=''
  os_like=''
  if [ -f "$release" ] && [ -r "$release" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
      value=${line#*=}
      [ "$value" != "$line" ] || continue
      case "$value" in
      \"*\") value=${value#\"}; value=${value%\"} ;;
      \'*\') value=${value#\'}; value=${value%\'} ;;
      esac
      case "${line%%=*}" in
      ID) os_id=$value ;;
      ID_LIKE) os_like=$value ;;
      esac
    done <"$release"
  fi
  words="$os_id $os_like"
}

# --join needs uv: say so before any probe or install runs.
if [ -n "$urls" ] && ! command -v uv >/dev/null 2>&1; then
  printf '%s\n' 'missing: uv, --join installs the plug-ins with uv tool install --with; get it with: curl -LsSf https://astral.sh/uv/install.sh | sh'
  exit 2
fi

missing=''
probe python3 'Python ' 3 11 || missing="$missing python"
probe git 'git version ' 2 38 || missing="$missing git"
command -v podman >/dev/null 2>&1 || command -v docker >/dev/null 2>&1 || missing="$missing runtime"
if [ -n "$missing" ]; then
  os_words
  manager=''
  for word in $words; do
    case "$word" in
    debian | ubuntu) manager='sudo apt install' python_package=python3 ;;
    fedora | rhel | centos) manager='sudo dnf install' python_package=python3 ;;
    arch) manager='sudo pacman -S' python_package=python ;;
    opensuse | suse) manager='sudo zypper install' python_package=python311 ;;
    *) continue ;;
    esac
    break
  done
  for need in $missing; do
    case "$need" in
    python) what='python3 3.11' package=${python_package:-} ;;
    git) what='git 2.38' package=git ;;
    *) what='podman or docker' package=podman ;;
    esac
    how="your distribution's package manager"
    [ -z "$manager" ] || how="$manager $package"
    printf '%s\n' "missing: $what, install it with: $how"
  done
  exit 2
fi

if command -v uv >/dev/null 2>&1; then
  installer=uv
  set -- uv tool install --force "$checkout"
  if [ -n "$urls" ]; then
    # Globbing on for this one listing only, dot-named folders included (never . or ..); a pattern that matches
    # nothing stays as is and fails the -f test.
    set +f
    for plugin in "$checkout"/plugins/*/pyproject.toml "$checkout"/plugins/.[!.]*/pyproject.toml \
      "$checkout"/plugins/..?*/pyproject.toml; do
      [ -f "$plugin" ] && set -- "$@" --with "${plugin%/pyproject.toml}"
    done
    set -f
  fi
elif command -v pipx >/dev/null 2>&1; then
  installer=pipx
  set -- pipx install --force "$checkout"
else
  printf '%s\n' 'missing: uv, get it with: curl -LsSf https://astral.sh/uv/install.sh | sh'
  exit 2
fi
"$@"
code=$?
if [ "$code" -ne 0 ]; then
  printf '%s\n' "failed: $*"
  exit "$code"
fi

# Ask only the installer that installed it where its bin directory is; never resolve rudnik through PATH.
if [ "$installer" = uv ]; then
  set -- uv tool dir --bin
else
  set -- pipx environment --value PIPX_BIN_DIR
fi
answer=$("$@")
code=$?
bin_dir=${answer%%"$newline"*}
if [ "$code" -ne 0 ] || [ -z "$bin_dir" ]; then
  printf '%s\n' "failed: $*"
  exit 1
fi
rudnik=$bin_dir/rudnik
if [ ! -f "$rudnik" ] || [ ! -x "$rudnik" ]; then
  printf '%s\n' "not found: $rudnik"
  exit 1
fi

if [ "$mode" = --yes ]; then
  "$rudnik" init --yes
else
  "$rudnik" init
fi
code=$?
# Without --join a failing init exits here; under --join it stops the run after the PATH hint below.
if [ "$code" -ne 0 ] && [ -z "$urls" ]; then
  exit "$code"
fi
if [ "$code" -eq 0 ]; then
  # Doctor misses linger and service install refuses until the user lingers. Without sudo (spec 069): where
  # polkit refuses, doctor's miss names the sudo fix and stops the run.
  if [ -n "$urls" ] && command -v loginctl >/dev/null 2>&1 &&
    [ "$(loginctl show-user "$USER" --property=Linger --value 2>/dev/null)" != yes ]; then
    loginctl enable-linger "$USER"
  fi
  "$rudnik" doctor
  code=$?
fi
if [ -n "$urls" ] && [ "$code" -eq 0 ]; then
  # Each url ends in a newline; take them off the front one by one.
  rest=$urls
  while [ -n "$rest" ] && [ "$code" -eq 0 ]; do
    url=${rest%%"$newline"*}
    rest=${rest#*"$newline"}
    "$rudnik" add "$url" --yes
    code=$?
  done
  if [ "$code" -eq 0 ]; then
    "$rudnik" service install
    code=$?
  fi
fi

# Compare with one trailing / dropped from each side; an empty PATH entry matches nothing.
want=${bin_dir%/}
on_path=no
rest=$PATH:
while [ -n "$rest" ]; do
  entry=${rest%%:*}
  rest=${rest#*:}
  if [ -n "$entry" ] && [ "${entry%/}" = "$want" ]; then
    on_path=yes
    break
  fi
done
if [ "$on_path" = no ]; then
  # shellcheck disable=SC2088 # the ~ is printed for the stranger to paste, not expanded here
  case "${SHELL:-}" in
  *zsh) profile='~/.zshrc' ;;
  *bash) profile='~/.bashrc' ;;
  *) profile='~/.profile' ;;
  esac
  printf '%s\n' "not on PATH: $bin_dir; add it with: echo 'export PATH=\"$bin_dir:\$PATH\"' >> $profile"
fi
exit "$code"

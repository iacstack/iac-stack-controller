#!/bin/sh
# Only used inside a new temporary directory by test_kit.py.
set -eu
umask 077
case "$1" in
  inspect) test -f ./setting && cat ./setting || exit 3 ;;
  configure)
    if test -f ./setting && test "$(cat ./setting)" = enabled; then
      printf 'unchanged\n'
    else
      printf 'enabled\n' > ./setting
      printf 'changed\n'
    fi ;;
  *) exit 2 ;;
esac

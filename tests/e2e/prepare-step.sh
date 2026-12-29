# Run the original reference script and arguments in this step's verified toolchain.
set -eu
dir=/tmp/attempt-tools
digest=$(iacstack execution prepare --dir "$dir")
exec iacstack execution launch --dir "$dir" --digest "$digest" -- /bin/bash "$@"

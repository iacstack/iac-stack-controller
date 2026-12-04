# Injected around the engine apply command by the EKS test fixture.
if [[ "$module" == tests/eks/suite/interruption ]]; then
  # A non-interactive shell starts jobs with SIGINT ignored. Reset it in
  # the child explicitly before exec (Python's normal SIGINT handler is
  # reset to default by exec).
  python3 -c 'import os,signal,sys; signal.signal(signal.SIGINT,signal.SIG_DFL); os.execvp(sys.argv[1], sys.argv[1:])' "$IAC_ENGINE" apply -input=false "$plan" &
  engine_pid=$!
  interrupt() {
    kill -INT "$engine_pid" 2>/dev/null || true
    wait "$engine_pid" || true
    exit 143
  }
  trap interrupt TERM INT
  wait "$engine_pid"
  trap - TERM INT
else
  "$IAC_ENGINE" apply -input=false "$plan"
fi

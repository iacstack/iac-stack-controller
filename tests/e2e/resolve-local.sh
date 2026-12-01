# Usado apenas pelo overlay Kind. Mantém o mesmo envelope do resolver do Hub.
resolve() {
  local repository slot revision ref cidr suffix engine
  engine="${IACSTACK_E2E_ENGINE:?}"
  case "$engine" in tofu|terraform) ;; *) exit 2 ;; esac
  : > /tmp/execution-result
  slot="$(value .intent.stack)"
  repository="$(value .intent.sourceRef.repository)"
  [[ "$repository" == git://fixture-git.argo-workflows.svc.cluster.local/fixture ]]
  ref="$(value '.pinnedReference // .intent.sourceRef.version')"
  [[ "$ref" == latest ]] && ref=HEAD
  git init -q /tmp/source
  git -C /tmp/source fetch -q --depth=1 -- "$repository" "$ref"
  revision="$(git -C /tmp/source rev-parse 'FETCH_HEAD^{commit}')"
  cidr="$(value .intent.inputs.cidr)"
  suffix="$(value '.intent.inputs.name_suffix // ""')"
  jq -cn --arg engine "$engine" --arg suffix "$suffix" --arg repository "$repository" --arg slot "$slot" --arg revision "$revision" --arg cidr "$cidr" '
    {repository:$repository, path:"simulator", configurationPath:"simulator",
     backend:{namespace:"e2e-state",secret_suffix:$slot}, variables:{namespace:"e2e-target",slot:$slot,cidr:$cidr,name_suffix:$suffix},
     target:{type:"kind"}, policyProfile:"simulator", iac:$engine,
     revision:$revision, binding:("kind:e2e-target/" + $slot)}' > /tmp/execution-context
  printf '%s\n' true > /tmp/allowed
}

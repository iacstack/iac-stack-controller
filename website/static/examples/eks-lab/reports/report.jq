# Project safe fields from plan JSON, escape text, and fill the HTML templates.
def esc: tostring|@html;
def render($template; $fields):
  $template | gsub("@(?<key>[A-Z_]+)@"; .key as $key | $fields[$key] // error("Unknown report placeholder: " + $key));
def layout($title; $content):
  [
    ["Stack",$stack], ["Environment",$environment], ["Engine",$engine],
    ["Engine version",$version], ["Operation",$operation], ["Execution",$execution],
    ["Source revision",$revision], ["Workflow",$workflow], ["Generated at (UTC)",$generated],
    ["Plan fingerprint SHA-256",$fingerprint]
  ] | map(render($metadata; {LABEL:(.[0]|esc), VALUE:(.[1]|esc)})) | join("") as $meta |
  render($layout; {TITLE:($title|esc), STYLES:$styles, METADATA:$meta, CONTENT:$content});
def action:
  if (index("create")!=null and index("delete")!=null) then "replace"
  elif .==["create"] then "create" elif .==["update"] then "update"
  elif .==["delete"] then "destroy" else null end;
def child($mask;$key): if ($mask|type)=="object" or ($mask|type)=="array" then $mask[$key] else null end;
def confidential: test("password|secret|token|private.?key|credential|(^|_)api.?key|access.?key";"i");
def safe($value;$sensitive;$unknown;$key):
  if $sensitive==true or ($key|confidential) then "[REDACTED]"
  elif $unknown==true then "Known after apply"
  elif ($value|type)=="object" or ($unknown|type)=="object" then
    reduce (([(if ($value|type)=="object" then $value|keys[] else empty end), (if ($unknown|type)=="object" then $unknown|keys[] else empty end)]|unique)[]) as $k
      ({}; if ($k|confidential) then .["[CONFIDENTIAL FIELD]"]="[REDACTED]"
       elif ($k|test("^(name|description|namespace|id|region|tags|tags_all|metadata|data|message|enabled|size|cidr_block|enable_dns_hostnames|spec|labels|values|items|value)$"))
       then .[$k]=safe(child($value;$k);child($sensitive;$k);child($unknown;$k);$k)
       else . end)
  elif ($value|type)=="array" or ($unknown|type)=="array" then
    [(if ($value|type)=="array" then $value|length else 0 end),
     (if ($unknown|type)=="array" then $unknown|length else 0 end)] | max as $length |
    [range(0;$length) as $i | safe(child($value;$i);child($sensitive;$i);child($unknown;$i);$key)]
  elif ($value|type)=="string" and ($value|test("BEGIN [A-Z ]*PRIVATE KEY|(?i:bearer [A-Z0-9._-]+)|AKIA[A-Z0-9]{16}")) then "[REDACTED]"
  else $value end;
def pretty($indent):
  if type == "object" then
    if length == 0 then "{}"
    else "{\n" + (to_entries | map((" " * ($indent + 2)) + (.key | tojson) + ": " + (.value | pretty($indent + 2))) | join(",\n")) + "\n" + (" " * $indent) + "}" end
  elif type == "array" then
    if length == 0 then "[]"
    else "[\n" + (map((" " * ($indent + 2)) + pretty($indent + 2)) | join(",\n")) + "\n" + (" " * $indent) + "]" end
  else tojson end;
def side($x): $x | pretty(0) | esc;
if $mode=="plan" then
  if type!="object" or (.format_version|type)!="string" or (.terraform_version|type)!="string" or
     (.planned_values|type)!="object" or (.configuration|type)!="object" or .errored==true or
     (.resource_changes != null and (.resource_changes|type)!="array")
  then error("invalid or incomplete plan") else . end |
  [(.resource_changes // [])[] | . as $r | ($r.change.actions|action) as $a | select($a!=null) | {address:$r.address,a:$a,change:$r.change}] as $changes |
  ($changes | map(. as $r |
    render($resource; {
      ACTION:($r.a|esc), ADDRESS:($r.address|esc),
      BEFORE:(safe($r.change.before;$r.change.before_sensitive;null;"")|side(.)),
      AFTER:(safe($r.change.after;$r.change.after_sensitive;$r.change.after_unknown;"")|side(.))
    })) | join("")) as $resources |
  (reduce ["create","update","destroy","replace"][] as $action (
    {RESOURCE_CHANGES:(if $resources=="" then $no_changes else $resources end)};
    .[($action|ascii_upcase)] = ([$changes[]|select(.a==$action)]|length|tostring)
  )) as $fields |
  layout("Infrastructure Change Review"; render($page; $fields))
elif $mode=="policy" then
  if IN("NoChanges","Deny","AutoApply","RequireApproval") then
    . as $decision |
    (if .=="Deny" then "deny" elif .=="RequireApproval" then "update" else "create" end) as $class |
    (if .=="Deny" then "Denied" elif .=="RequireApproval" then "Manual approval required" elif .=="AutoApply" then "Automatically approved" else "No changes" end) as $label |
    layout("Infrastructure Governance Review"; render($page; {
      CLASS:$class, LABEL:($label|esc), DECISION:($decision|esc),
      POLICY_REVISION:(($ARGS.named.policy_revision // "Unavailable")|esc)
    }))
  else error("invalid policy result") end
else error("invalid report mode") end

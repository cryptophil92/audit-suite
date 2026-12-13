# Comparison policy only; never reads evidence paths or contacts targets.
def compare_nonempty: type == "string" and test("\\S");

def compare_timestamp:
  (try (
    capture("\\A(?<base>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})(?<fraction>\\.[0-9]{1,9})?(?<zone>Z|[+-][0-9]{2}:[0-9]{2})\\z") as $m
    | ($m.base + "Z" | fromdateiso8601) as $utc
    | if ($utc | strftime("%Y-%m-%dT%H:%M:%SZ")) != ($m.base + "Z") then null
      elif $m.zone == "Z" then $utc + (("0" + ($m.fraction // "")) | tonumber)
      else
        ($m.zone[1:3] | tonumber) as $hours
        | ($m.zone[4:6] | tonumber) as $minutes
        | if $hours > 23 or $minutes > 59 then null
          else $utc + (("0" + ($m.fraction // "")) | tonumber)
            - ((if $m.zone[0:1] == "+" then 1 else -1 end) * ($hours * 3600 + $minutes * 60))
          end
      end
  ) catch null) // null;

def compare_ipv4:
  try (
    select(type == "string" and test("\\A(0|[1-9][0-9]{0,2})(\\.(0|[1-9][0-9]{0,2})){3}\\z"))
    | split(".") | map(tonumber)
    | select(all(.[]; . <= 255))
    | .[0] * 16777216 + .[1] * 65536 + .[2] * 256 + .[3]
  ) catch null;

def compare_in_scope($address; $targets):
  ([$address | compare_ipv4][0] // null) as $ip
  | [
      $targets[]?
      | (try (
          capture("\\A(?<address>[0-9.]+)(/(?<prefix>0|[1-9]|[12][0-9]|3[0-2]))?\\z") as $t
          | ([$t.address | compare_ipv4][0] // null) as $base
          | if $base == null then null
            else {base: $base, size: pow(2; 32 - (($t.prefix // "32") | tonumber))}
            end
        ) catch null) // null
    ] as $ranges
  | $ip != null and ($ranges | length) > 0
    and all($ranges[]; . != null)
    and any($ranges[]; . != null and ((.base / .size | floor) == ($ip / .size | floor)));

def compare_source_module($f): $f.source.module // $f.evidence[0].source // "";

def finding_key($f):
  [$f.id, $f.asset.id, $f.asset.address, compare_source_module($f),
   $f.service.transport, $f.service.port] | tojson;

def normalize_finding($f):
  if $f == null then null else {
    id: $f.id, title: ($f.title // ""), type: ($f.type // "unknown"),
    category: ($f.category // "unknown"), severity: ($f.severity // "unknown"),
    confidence: ($f.confidence // "unknown"), validation_status: ($f.validation_status // "unknown"),
    scoring: ($f.scoring // {status: "unscored"}), asset: ($f.asset // null),
    service: ($f.service // null), source_module: compare_source_module($f),
    observation: ($f.observation // ""), impact: ($f.impact // ""),
    remediation: ($f.remediation // null), references: ($f.references // []),
    limitations: ($f.limitations // [])
  } end;

def findings_by_key($items):
  reduce (($items // [])[]) as $f ({}; .[finding_key($f)] = $f);

def compare_identity_valid($f):
  ($f.asset.id | compare_nonempty) and ($f.asset.address | compare_nonempty)
  and ($f.type | compare_nonempty) and ($f.category | compare_nonempty)
  and ($f.source.module | compare_nonempty) and ($f | has("service"))
  and ($f.service == null or (
    ($f.service | type == "object") and ($f.service.transport | IN("tcp", "udp", "sctp"))
    and ($f.service.port | type == "number" and . == floor and . >= 1 and . <= 65535)
  ));

def compare_fresh_evidence($before; $after; $module; $cutoff; $collected):
  [
    ($after.evidence // [])[]
    | select(
        (.id | compare_nonempty)
        and (.kind | IN("file_reference", "data_reference", "manual_reference"))
        and .source == $after.source.module
        and (.path | type == "string" and test("\\A[A-Za-z0-9][A-Za-z0-9._/-]*\\z")
          and (test("(^|/)\\.\\.(/|$)") | not))
        and (.sha256 | type == "string" and test("\\A[A-Fa-f0-9]{64}\\z"))
      )
    | . as $e
    | (.captured_at | compare_timestamp) as $captured
    | select(
        $captured != null and $captured > $cutoff
        and $captured >= ($module.started_at | compare_timestamp)
        and $captured <= ($module.finished_at | compare_timestamp)
        and $captured <= $collected
        and all(($before.evidence // [])[]; (.sha256 // "" | ascii_downcase) != ($e.sha256 | ascii_downcase))
      )
    | {id, path, sha256, captured_at, source}
  ];

def finding_retest($b; $a; $before; $after):
  compare_source_module($before) as $source
  | ([($a.modules // [])[] | select(.id == $source)][0] // null) as $module
  | ([($a.coverage // [])[] | select(.module_id == $source)][0] // null) as $coverage
  | ($b.created_at | compare_timestamp) as $before_time
  | ($a.created_at | compare_timestamp) as $after_time
  | ($before.source.collected_at | compare_timestamp) as $original
  | ($after.source.collected_at | compare_timestamp) as $collected
  | ($module.started_at | compare_timestamp) as $start
  | ($module.finished_at | compare_timestamp) as $finish
  | (
      if $after == null then "finding_absent_without_retest"
      elif $after.validation_status != "resolved" then "no_explicit_negative_result"
      elif (compare_identity_valid($before) and compare_identity_valid($after) and finding_key($before) == finding_key($after) | not) then "identity_unverified"
      elif $before.type != $after.type or $before.category != $after.category then "check_definition_changed"
      elif (compare_in_scope($before.asset.address; $b.targets) and compare_in_scope($after.asset.address; $a.targets) | not) then "asset_outside_declared_scope"
      elif $module.status != "success" or $module.rc != 0 then "module_not_successful"
      elif ($a | has("coverage")) and ($coverage.state != "complete" or $coverage.execution_status != "success") then "coverage_incomplete"
      elif ($after.source.provenance | compare_nonempty | not) then "missing_retest_provenance"
      elif (
        $b.run_id == $a.run_id or $before_time == null or $after_time == null
        or $original == null or $collected == null or $start == null or $finish == null
        or $original > $before_time or $after_time <= $before_time
        or $start <= $before_time or $finish < $start or $finish > $after_time
        or $collected < $start or $collected > $after_time
      ) then "retest_chronology_unverified"
      elif (compare_fresh_evidence($before; $after; $module; $before_time; $collected) | length) == 0 then "missing_fresh_evidence"
      else "explicit_negative_retest"
      end
    ) as $reason
  | {
      source_module: $source, after_status: ($module.status // "missing"),
      state: ($coverage.state // "not_recorded"),
      complete: ($reason == "explicit_negative_retest"), reason: $reason,
      evidence: (if $reason == "explicit_negative_retest"
        then compare_fresh_evidence($before; $after; $module; $before_time; $collected)
        else [] end)
    };

def compare_manifest_valid:
  def nonempty: type == "string" and test("\\S");
  def unique_ids($key):
    all(.[]; type == "object" and (.[$key] | nonempty))
    and (map(.[$key]) | length == (unique | length));
  type == "object" and (.run_id | nonempty)
  and ((.modules // []) | type == "array" and unique_ids("id"))
  and ((has("modules") | not) or (.modules | type == "array"))
  and ((has("findings") | not) or (.findings | type == "array" and unique_ids("id")))
  and ((has("coverage") | not) or (.coverage | type == "array" and unique_ids("module_id")))
  and ((has("targets") | not) or (.targets | type == "array" and all(.[]; nonempty)))
  and all((.findings // [])[];
    ((has("asset") | not) or .asset == null or (.asset | type == "object"))
    and ((has("service") | not) or .service == null or (.service | type == "object"))
    and ((has("source") | not) or .source == null or (.source | type == "object"))
    and ((has("evidence") | not) or (.evidence | type == "array" and unique_ids("id")))
  );

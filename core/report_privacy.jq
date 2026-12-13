# Presentation-only redaction. The input manifest and private report stay intact.
def strings_at($keys):
  . as $object | all($keys[]; $object[.] == null or ($object[.] | type == "string"));

def numbers_at($keys):
  . as $object | all($keys[]; $object[.] == null or ($object[.] | type == "number"));

# Reject composite values that the HTML renderer would otherwise stringify,
# including object keys containing addresses (walk only transforms values).
def shareable_shape_valid:
  strings_at(["created_at", "profile", "version", "commit"])
  and ((.targets // []) | type == "array" and all(.[]; type == "string" and length > 0))
  and ((.paths // {}) | type == "object" and strings_at(["output", "logs", "manifest"]))
  and ((.summary // {}) | type == "object"
    and strings_at(["status"])
    and numbers_at(["module_count", "success_count", "partial_count", "failed_count", "skipped_count", "total_duration_seconds"]))
  and ((.modules // []) | type == "array" and all(.[];
    type == "object"
    and strings_at(["id", "name", "path", "status", "output_path", "reason"])
    and numbers_at(["rc", "duration_seconds"])));

def alias_map($values; $prefix):
  $values | map(select(type == "string" and length > 0)) | unique
  | to_entries | map({key: .value, value: ($prefix + " " + ((.key + 1) | tostring))})
  | from_entries;

def regex_literal:
  split("") | map(
    if IN("\\", ".", "^", "$", "|", "?", "*", "+", "(", ")", "[", "]", "{", "}")
    then "\\" + . else . end
  ) | join("");

# Une même adresse, référence ou phrase peut figurer dans de nombreux
# constats. Calculer le remplacement une seule fois par chaîne distincte.
# Le séparateur n'appartient ni aux entrées ni aux littéraux du motif.
def scrubbed_values($pattern):
  [.. | strings | select(length > 0)] | unique as $values
  | "\u001f" as $separator
  | (if any($values[]; contains($separator)) then
       $values | map(gsub($pattern; "[masqué]"; "i"))
     else
       [range(0; $values | length; 128) as $start
        | $values[$start:$start+128] | join($separator)
        | gsub($pattern; "[masqué]"; "i") | split($separator)[]]
     end) as $clean
  | if ($values | length) != ($clean | length) then error("Invalid masking result")
    else $values | to_entries | map({key: .value, value: $clean[.key]}) | from_entries end;

def anonymize_manifest:
  if shareable_shape_valid then . else error("Invalid shareable report display fields") end
  | . as $original
  | alias_map((.targets // []) + [.findings[]?.scope.target]; "Périmètre") as $targets
  | alias_map([.findings[]?.id]; "Constat") as $findings
  | alias_map([.findings[]?.asset.id]; "Actif") as $assets
  | alias_map([.findings[]?.evidence[]?.id]; "Preuve") as $evidence
  | ([
      $original.run_id, ($original.targets // [])[],
      $original.paths.output?, $original.paths.logs?, $original.paths.manifest?,
      $original.modules[]?.path?, $original.modules[]?.output_path?,
      ($original.findings[]? | .id, .scope.target, .asset.id, .asset.address?, .asset.hostname?,
        (.evidence[]? | .id, .path, .sha256?))
    ] | map(select(type == "string" and length > 0))
    # Include the address component of CIDR targets and percent-encoded copies.
    | map(., sub("/[0-9]+$"; "")) | map(., @uri)
    | map(ascii_downcase) | unique | sort_by(-length)
    | map(regex_literal) | join("|")) as $pattern
  # One pass over ORIGINAL strings, before assigning aliases. No replacement
  # can be consumed by another replacement, even when an input is "Actif 1".
  | scrubbed_values($pattern) as $replacements
  | (walk(if type == "string" and length > 0 then
            $replacements[.] // error("Missing masking result")
          else . end)) as $clean
  | ([.findings[]?.references[]?] | unique
     | map({key: ., value: (if test($pattern; "i") then "Référence masquée dans la version partageable" else . end)})
     | from_entries) as $references
  | $clean
  | .run_id = "RAPPORT_PARTAGEABLE"
  | .targets = (($original.targets // []) | map($targets[.]))
  | .paths = {output: "masqué dans la version partageable",
      logs: "masqué dans la version partageable", manifest: "masqué dans la version partageable"}
  | .summary.status = $original.summary.status
  | .modules = (($clean.modules // []) | to_entries | map(
      .key as $index | .value
      | .status = $original.modules[$index].status
      | .path = "masqué dans la version partageable"
      | .output_path = "masqué dans la version partageable"))
  | .findings = (($clean.findings // []) | to_entries | map(
      .key as $index | $original.findings[$index] as $finding | .value
      | .id = $findings[$finding.id]
      | .asset.id = $assets[$finding.asset.id]
      | if (.asset | has("address")) then .asset.address = "masquée" else . end
      | if (.asset | has("hostname")) then .asset.hostname = "masqué" else . end
      | .scope.target = $targets[$finding.scope.target]
      # These enum values and CVSS vectors are validated by the findings contract.
      # Preserve their meaning even if a hostname happens to equal an enum word.
      | .type = $finding.type | .severity = $finding.severity
      | .confidence = $finding.confidence | .validation_status = $finding.validation_status
      | .scope.relation = $finding.scope.relation
      | if .service != null then .service.transport = $finding.service.transport else . end
      | .remediation.priority = $finding.remediation.priority
      | .remediation.effort = $finding.remediation.effort
      | .scoring.status = $finding.scoring.status
      | if $finding.scoring.status == "scored" then
          .scoring.method = $finding.scoring.method
          | if ($finding.scoring.method | IN("cvss-v3.1", "cvss-v4.0")) then
              .scoring.vector = $finding.scoring.vector
            else . end
        else . end
      | .evidence = (.evidence | to_entries | map(
          .key as $evidence_index | .value
          | .id = $evidence[$finding.evidence[$evidence_index].id]
          | .kind = $finding.evidence[$evidence_index].kind
          | .path = "masqué dans la version partageable"
          | del(.sha256)))
      | .source.provenance = "Provenance détaillée disponible dans le rapport privé."
      # A changed URL must not remain a clickable, malformed or identifying URL.
      | .references = ($finding.references | map($references[.]))
    ));

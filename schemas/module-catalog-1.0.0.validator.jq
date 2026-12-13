# Only data is accepted. Text fields also remain safe for the legacy pipe adapter.
def text: type == "string" and length <= 4096 and (explode | all(.[]; . >= 32 and . != 127 and . != 124));
def optional_text: . == null or text;
def tokens: type == "array" and length <= 64 and all(.[]; type == "string" and test("^[A-Za-z0-9_+-]+$"));
length == 1 and (.[0] | type == "object"
and .kind == "audit-suite.module-catalog"
and .schema_version == "1.0.0"
and (.modules | type == "array" and length > 0 and length <= 128)
and ([.modules[].name] | length == (unique | length))
and all(.modules[];
  (.name | type == "string" and test("^[0-9]{2}_[A-Za-z0-9_]+\\.sh$"))
  and .id == (.name | rtrimstr(".sh"))
  and .path == ("modules/" + .name)
  and (.order | type == "number" and . >= 0 and . <= 999 and floor == .)
  and (.display_name | text and length > 0)
  and (.maturity | IN("experimental", "partial", "placeholder", "deprecated"))
  and (.selectable | type == "boolean")
  and (if (.maturity | IN("placeholder", "deprecated")) then .selectable == false else true end)
  and (.capabilities | tokens)
  and (.intrusiveness | IN("none", "low", "moderate", "high"))
  and (.privileges | tokens)
  and (.limitations | optional_text)
  and (.skip_option == null or (.skip_option | type == "string" and test("^OPTS_[A-Z0-9_]+$")))
  and (.requirements | type == "object"
    and (.commands | tokens)
    and (.raw_socket_profiles | tokens and all(.[]; IN("fast", "full", "stealth")))
    and (.raw_socket_for_udp | type == "boolean")
    and (.degraded_fallback | optional_text))
))

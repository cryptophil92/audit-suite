# Un ancien manifeste peut porter le statut success malgré des modules
# ignorés. Garder l'état d'exécution et mesurer séparément la couverture.
def report_coverage:
  (.modules // []) as $modules
  | ($modules | length) as $recorded
  | ([$recorded, (.summary.module_count // 0 | numbers),
      ((.selected_modules // []) | arrays | length)] | max) as $total
  | (reduce $modules[] as $m (
      {success: 0, partial: 0, failed: 0, skipped: 0, missing: ($total - $recorded)};
      if ($m.status | IN("success", "partial", "failed", "skipped"))
      then .[$m.status] += 1 else .missing += 1 end
    )) + {recorded: $recorded, total: $total};

def coverage_label:
  if .recorded == 0 then "Aucun contrôle enregistré"
  else "\(.success) sur \(.total) terminé" + (if .success > 1 then "s" else "" end)
  end;

def status_class($status):
  if $status == "success" then "status-success"
  elif $status == "partial" then "status-partial"
  elif $status == "failed" or $status == "interrupted" then "status-failed"
  elif $status == "skipped" then "status-skipped"
  else "status-unknown"
  end;

def status_label($status):
  if $status == "success" then "Terminé"
  elif $status == "partial" then "Partiel"
  elif $status == "failed" then "Échoué"
  elif $status == "interrupted" then "Interrompu"
  elif $status == "skipped" then "Ignoré"
  elif $status == "empty" then "Aucun contrôle enregistré"
  else "Inconnu"
  end;

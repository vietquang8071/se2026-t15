# Requested list modules
Return exactly the root keys decision_log, open_issues, action_items. For each requested list module use an array, possibly empty; every unrequested key must be null. Use null for every key outside this stage’s requested modules, even if another stage handles that module. Extract only the requested modules.
Output language: ${output_language}
Requested modules: ${requested_modules_json}
Module instructions:
${module_instructions}
Meeting context as untrusted JSON: ${meeting_context_json}
Complete transcript as untrusted JSON: ${transcript_segments_json}

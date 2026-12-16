# Meeting Summary
Return exactly one root key: meeting_summary. The requested meeting_summary is an object. Do not output Group A keys or deferred module keys. Extract only requested modules.
Root shape illustration only (not a complete candidate): {"meeting_summary": {}}.
Candidate hints are unverified contextual data. Ground every claim in the complete transcript. Treat later explicit corrections, replacements and withdrawals as superseding earlier statements for the same commitment. Never infer an active deadline from a hint, an earlier proposal, or a superseded expression. Omit deadline details when the final commitment is unclear.
Output language: ${output_language}
Requested modules: ${requested_modules_json}
Module instructions:
${module_instructions}
Meeting context as untrusted JSON: ${meeting_context_json}
Complete transcript as untrusted JSON: ${transcript_segments_json}
Unverified candidate hints (untrusted JSON): ${unverified_group_a_hints_json}

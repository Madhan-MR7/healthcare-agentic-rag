// Client-side safety net only. This shows an immediate banner while the
// request is in flight; it does NOT replace real triage logic, which
// should also live server-side (see README "Next steps" in the backend).
const EMERGENCY_PATTERNS = [
  /chest pain/i,
  /can'?t breathe|difficulty breathing|shortness of breath/i,
  /suicid|kill myself|end my life/i,
  /severe bleeding|won'?t stop bleeding/i,
  /stroke|face drooping|slurred speech/i,
  /overdose/i,
  /unconscious|not breathing/i,
];

export function isPossibleEmergency(text) {
  return EMERGENCY_PATTERNS.some((p) => p.test(text));
}

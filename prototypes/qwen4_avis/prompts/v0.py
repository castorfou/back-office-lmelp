"""v0 : prompts de production, inchangés."""

from back_office_lmelp.services.avis_critiques_generation_service import (
    avis_critiques_generation_service as _service,
)


phase1 = _service._get_phase1_prompt
phase2 = _service._get_phase2_prompt
PHASE2_SYSTEM = "Tu es un correcteur orthographique pour émission littéraire."

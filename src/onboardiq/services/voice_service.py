import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from onboardiq.db.database import get_voice_events, save_voice_event
from onboardiq.state.models import OnboardingState


@dataclass
class VoiceEvent:
    session_id: str
    customer_id: str
    transcript: str
    keywords: List[str]
    intent: str
    confidence: float
    timestamp_utc: str


class VoiceContextService:
    """
    Privacy-first voice listener service:
    - detects onboarding-relevant issue signals
    - stores only relevant structured keywords/events
    - returns proactive suggestion via existing graph
    """

    _DOC_KEYWORDS = {
        "aadhaar": "aadhaar",
        "aadhar": "aadhaar",
        "pan": "pan_card",
        "passport": "passport",
        "bank statement": "bank_statement",
        "address proof": "address_proof",
        "income proof": "income_proof",
        "selfie": "selfie",
    }
    _ISSUE_PATTERNS = [
        r"\bdon'?t have\b",
        r"\bmissing\b",
        r"\bwhat can i do\b",
        r"\bhow to\b",
        r"\bcan'?t\b",
        r"\bnot right now\b",
        r"\bproblem\b",
        r"\bissue\b",
    ]
    _KYC_KEYWORDS = [
        "kyc",
        "video kyc",
        "verification",
        "verify",
        "identity check",
        "selfie mismatch",
        "face mismatch",
    ]
    _TERMS_KEYWORDS = [
        "terms",
        "agreement",
        "consent",
        "conditions",
        "policy acceptance",
    ]
    _PROCESS_KEYWORDS = [
        "stuck",
        "resume",
        "continue",
        "not moving",
        "pending step",
        "where to proceed",
    ]
    _GREETING_PATTERNS = [
        r"^\s*(hi|hello|hey|hii|helo)\b",
        r"\bgood (morning|afternoon|evening)\b",
    ]
    _THANKS_PATTERNS = [r"\b(thanks|thank you|thx)\b"]
    _HELP_PATTERNS = [r"\b(help|how can you help|what can you do)\b"]
    _DOC_REQUIREMENT_PATTERNS = [
        r"\bwhat (are|all) (the )?documents\b",
        r"\bwhat are (the )?required documents?\b",
        r"\bwhat documents?.*required\b",
        r"\brequired documents?\b",
        r"\bwhich documents\b",
        r"\bdocument requirements?\b",
        r"\bdocuments? required\b",
        r"\bkya kya documents? chahiye\b",
        r"\bloan .*documents? chahiye\b",
        r"\bloan .*documents?\b",
    ]
    _LOAN_QUERY_PATTERNS = [
        r"\bhome loan\b",
        r"\bloan\b",
    ]
    _SUPPORTED_LANGUAGES = {"en", "hi"}

    def _extract_keywords(self, transcript: str) -> List[str]:
        text = transcript.lower()
        found: List[str] = []
        for alias, normalized in self._DOC_KEYWORDS.items():
            if alias in text and normalized not in found:
                found.append(normalized)
        return found

    def _extract_domain_hits(self, transcript: str) -> Dict[str, List[str]]:
        text = transcript.lower()
        kyc_hits = [kw for kw in self._KYC_KEYWORDS if kw in text]
        terms_hits = [kw for kw in self._TERMS_KEYWORDS if kw in text]
        process_hits = [kw for kw in self._PROCESS_KEYWORDS if kw in text]
        return {
            "kyc": kyc_hits,
            "terms": terms_hits,
            "process": process_hits,
        }

    def _is_issue_signal(
        self, transcript: str, doc_keywords: List[str], domain_hits: Dict[str, List[str]]
    ) -> bool:
        if doc_keywords:
            return True
        if any(domain_hits.values()):
            return True
        text = transcript.lower()
        return any(re.search(pattern, text) for pattern in self._ISSUE_PATTERNS)

    def _infer_intent(
        self, doc_keywords: List[str], domain_hits: Dict[str, List[str]]
    ) -> Tuple[str, Optional[str], Optional[str], Optional[str], List[str]]:
        if doc_keywords:
            # Document issue should map to document branch directly.
            return (
                "missing_document",
                "document_upload",
                None,
                "medium",
                doc_keywords,
            )
        if domain_hits["kyc"]:
            return (
                "kyc_issue",
                "kyc_verification",
                "kyc_risk_verification",
                "high",
                domain_hits["kyc"],
            )
        if domain_hits["terms"]:
            return (
                "terms_issue",
                "agreement_signing",
                "agreement_not_signed",
                "medium",
                domain_hits["terms"],
            )
        if domain_hits["process"]:
            return (
                "process_issue",
                "basic_details",
                "process_drop_off",
                "low",
                domain_hits["process"],
            )
        return ("clarification_request", None, None, None, [])

    def _infer_confidence(
        self,
        *,
        doc_keywords: List[str],
        matched_keywords: List[str],
        issue_detected: bool,
    ) -> float:
        if doc_keywords:
            return 0.85
        if matched_keywords:
            return 0.8
        if issue_detected:
            return 0.65
        return 0.0

    def _normalize_language(self, preferred_language: Optional[str]) -> str:
        language = (preferred_language or "en").strip().lower()
        return language if language in self._SUPPORTED_LANGUAGES else "en"

    def _build_conversational_fallback(
        self, transcript: str, preferred_language: str
    ) -> Dict[str, Any]:
        text = transcript.lower().strip()
        language = self._normalize_language(preferred_language)

        if any(re.search(pattern, text) for pattern in self._GREETING_PATTERNS):
            message = (
                "Hello! How can I help you with your onboarding today? "
                "You can ask about missing documents, KYC issues, or stuck steps."
            )
            if language == "hi":
                message = (
                    "Namaste! Main aapki onboarding mein madad kar sakta hoon. "
                    "Aap missing document, KYC issue, ya stuck step ke baare mein puch sakte hain."
                )
            return {
                "intent": "greeting",
                "suggestion_text": message,
            }

        if any(re.search(pattern, text) for pattern in self._THANKS_PATTERNS):
            message = "You're welcome. I am here whenever you need onboarding help."
            if language == "hi":
                message = "Aapka swagat hai. Jab bhi onboarding mein madad chahiye ho, main yahin hoon."
            return {
                "intent": "gratitude",
                "suggestion_text": message,
            }

        if any(re.search(pattern, text) for pattern in self._HELP_PATTERNS):
            message = (
                "I can help with onboarding problems like missing documents, KYC verification, "
                "agreement issues, and next-step guidance. Tell me what is blocking you."
            )
            if language == "hi":
                message = (
                    "Main onboarding problems mein madad kar sakta hoon, jaise missing documents, "
                    "KYC verification, agreement issues aur next steps. Batayein aap kaha atke hain."
                )
            return {
                "intent": "general_help",
                "suggestion_text": message,
            }

        if any(re.search(pattern, text) for pattern in self._DOC_REQUIREMENT_PATTERNS):
            message = (
                "For a loan onboarding, the usual documents are: Aadhaar, PAN card, address proof, "
                "income proof (salary slip or bank statement), and a live selfie/photo verification. "
                "If you tell me your loan type, I can give you an exact checklist."
            )
            if language == "hi":
                message = (
                    "Loan onboarding ke liye aam taur par ye documents chahiye hote hain: Aadhaar, PAN card, "
                    "address proof, income proof (salary slip ya bank statement), aur live selfie/photo verification. "
                    "Agar aap loan type batayenge to main exact checklist de dunga."
                )
            return {
                "intent": "document_requirements_query",
                "suggestion_text": message,
            }

        if any(re.search(pattern, text) for pattern in self._LOAN_QUERY_PATTERNS):
            message = (
                "For a home loan, I can help with eligibility, required documents, and next steps. "
                "If you want, I can first share the exact document checklist."
            )
            if language == "hi":
                message = (
                    "Home loan ke liye main eligibility, required documents aur next steps mein madad kar sakta hoon. "
                    "Agar aap chahen to main pehle exact document checklist share kar doon."
                )
            return {
                "intent": "loan_query",
                "suggestion_text": message,
            }

        message = (
            "I understand. Please share your exact onboarding issue "
            "(for example: missing Aadhaar, KYC not verified, or app stuck on a step), "
            "and I will guide you."
        )
        if language == "hi":
            message = (
                "Main samajh gaya. Kripya apni exact onboarding problem batayein "
                "(jaise Aadhaar missing, KYC verify na hona, ya app kisi step par atakna), "
                "main aapko guide karunga."
            )
        return {
            "intent": "general_query",
            "suggestion_text": message,
        }

    def _build_repeat_issue_response(
        self, *, transcript: str, keywords: List[str], preferred_language: str
    ) -> Dict[str, Any]:
        language = self._normalize_language(preferred_language)
        doc_label = ", ".join(keywords) if keywords else "that document"
        message = (
            f"I understand you still do not have {doc_label}. "
            "I can help with alternative document options or connect you to support for manual verification. "
            "Would you like alternatives or human assistance?"
        )
        if language == "hi":
            message = (
                f"Main samajh gaya ki aapke paas abhi bhi {doc_label} nahi hai. "
                "Main aapko alternative document options de sakta hoon ya manual verification ke liye support se connect kar sakta hoon. "
                "Kya aap alternatives chahte hain ya human assistance?"
            )
        return {
            "should_store": False,
            "issue_detected": True,
            "intent": "repeat_issue",
            "keywords": keywords,
            "suggestion_text": message,
            "next_action": "offer_alternative_or_human_assist",
            "confidence_score": 0.9,
            "policy_confidence": None,
            "retrieved_policy_ids": [],
            "retrieved_policy": None,
            "message_quality_score": None,
            "event_log": ["repeat_issue_fast_path"],
            "review_required": False,
            "review_reason": None,
            "event_count_for_session": None,
        }

    def process_voice_event(
        self,
        *,
        session_id: str,
        customer_id: str,
        transcript: str,
        graph_app,
        case_id: str,
        preferred_language: Optional[str] = "en",
    ) -> Dict[str, Any]:
        normalized_transcript = transcript.strip()
        if not normalized_transcript:
            return {
                "should_store": False,
                "issue_detected": False,
                "intent": "none",
                "keywords": [],
                "suggestion_text": None,
                "next_action": None,
            }

        language = self._normalize_language(preferred_language)
        existing_events = get_voice_events(session_id)
        last_transcript = (
            str(existing_events[-1].get("transcript", "")).strip().lower()
            if existing_events
            else ""
        )
        normalized_lower = normalized_transcript.lower()

        document_keywords = self._extract_keywords(normalized_transcript)
        domain_hits = self._extract_domain_hits(normalized_transcript)
        issue_detected = self._is_issue_signal(
            normalized_transcript,
            document_keywords,
            domain_hits,
        )

        if not issue_detected:
            fallback = self._build_conversational_fallback(normalized_transcript, language)
            return {
                "should_store": False,
                "issue_detected": False,
                "intent": fallback["intent"],
                "keywords": [],
                "suggestion_text": fallback["suggestion_text"],
                "next_action": None,
                "review_required": False,
            }

        if normalized_lower and normalized_lower == last_transcript:
            repeat_payload = self._build_repeat_issue_response(
                transcript=normalized_transcript,
                keywords=document_keywords,
                preferred_language=language,
            )
            repeat_payload["event_count_for_session"] = len(existing_events)
            return repeat_payload

        intent, inferred_stage, inferred_drop_reason, inferred_risk, matched_keywords = (
            self._infer_intent(document_keywords, domain_hits)
        )
        extracted_keywords = document_keywords or matched_keywords
        confidence = self._infer_confidence(
            doc_keywords=document_keywords,
            matched_keywords=matched_keywords,
            issue_detected=issue_detected,
        )
        event = VoiceEvent(
            session_id=session_id,
            customer_id=customer_id,
            transcript=normalized_transcript,
            keywords=extracted_keywords,
            intent=intent,
            confidence=confidence,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
        )

        # Persist only relevant structured event (privacy-first storage policy).
        save_voice_event(event.__dict__)

        initial_state = OnboardingState(
            case_id=case_id,
            customer_id=customer_id,
            customer_name="",
            product_type="",
            onboarding_stage=inferred_stage or "",
            missing_documents=document_keywords,
            drop_reason=inferred_drop_reason,
            risk_level=inferred_risk or "low",
        )
        result = graph_app.invoke(initial_state)
        result_dict = result.model_dump() if hasattr(result, "model_dump") else result

        return {
            "should_store": True,
            "issue_detected": True,
            "intent": intent,
            "keywords": extracted_keywords,
            "suggestion_text": result_dict.get("generated_message"),
            "next_action": result_dict.get("next_action"),
            "confidence_score": result_dict.get("confidence_score"),
            "policy_confidence": result_dict.get("policy_confidence"),
            "retrieved_policy_ids": result_dict.get("retrieved_policy_ids", []),
            "retrieved_policy": result_dict.get("retrieved_policy"),
            "message_quality_score": result_dict.get("message_quality_score"),
            "event_log": result_dict.get("event_log", []),
            "review_required": result_dict.get("review_required", False),
            "review_reason": result_dict.get("review_reason"),
            "event_count_for_session": len(get_voice_events(session_id)),
        }

    def get_session_events(self, session_id: str) -> List[Dict[str, Any]]:
        return get_voice_events(session_id)

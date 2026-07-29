# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
import json
from dataclasses import dataclass

@allow_storage
@dataclass
class SLAContract:
    client: Address
    provider: Address
    sla_criteria: str
    deliverable_url: str
    escrow_amount: bigint
    status: str
    score: bigint
    rationale: str

class AgentSLAEnforcer(gl.Contract):
    agreements: TreeMap[str, SLAContract]
    next_agreement_id: bigint

    def __init__(self):
        self.next_agreement_id = bigint(1)

    @gl.public.write
    def create_agreement(self, provider: Address, sla_criteria: str) -> None:
        if not sla_criteria:
            raise gl.vm.UserError("SLA criteria cannot be empty")
        
        # Safely capture attached tokens (escrow) if supported by the runtime
        escrow = gl.message.value if hasattr(gl.message, "value") else bigint(0)
        
        agreement_id = str(self.next_agreement_id)
        self.agreements[agreement_id] = SLAContract(
            client=gl.message.sender,
            provider=provider,
            sla_criteria=sla_criteria,
            deliverable_url="",
            escrow_amount=escrow,
            status="ACTIVE",
            score=bigint(0),
            rationale=""
        )
        self.next_agreement_id += bigint(1)

    @gl.public.write
    def submit_deliverable(self, agreement_id: str, deliverable_url: str) -> None:
        if agreement_id not in self.agreements:
            raise gl.vm.UserError("Agreement not found")
            
        agr = self.agreements[agreement_id]
        
        if gl.message.sender != agr.provider:
            raise gl.vm.UserError("Only the provider can submit the deliverable")
            
        if agr.status != "ACTIVE":
            raise gl.vm.UserError("Agreement is not ACTIVE")
            
        if not deliverable_url:
            raise gl.vm.UserError("Deliverable URL cannot be empty")
            
        agr.deliverable_url = deliverable_url

    @gl.public.write
    def enforce_sla(self, agreement_id: str) -> None:
        if agreement_id not in self.agreements:
            raise gl.vm.UserError("Agreement not found")
            
        agr = self.agreements[agreement_id]
        
        if agr.status != "ACTIVE":
            raise gl.vm.UserError("Agreement is already resolved")
            
        if not agr.deliverable_url:
            raise gl.vm.UserError("No deliverable submitted yet")

        req_criteria = agr.sla_criteria
        url = agr.deliverable_url

        # Safely capture variables before entering non-deterministic block
        def leader_fn() -> str:
            try:
                raw_content = gl.nondet.web.render(url, mode="text")
                if len(raw_content) > 6000:
                    raw_content = raw_content[:6000]
                if not raw_content.strip():
                    raw_content = "EMPTY_DELIVERABLE"
            except Exception:
                raw_content = "FETCH_FAILED"

            prompt = (
                "You are a neutral court arbiter. "
                "Grade the quality and completeness of the deliverable against the locked SLA criteria text. "
                "Provide an integer score from 0 to 100.\n"
                "SLA CRITERIA: " + req_criteria + "\n"
                "DELIVERABLE DATA: " + raw_content + "\n"
                "Return strictly a raw JSON object containing exactly two keys:\n"
                "1. 'score': Integer from 0 to 100\n"
                "2. 'rationale': String, brief explanation, max 400 chars.\n"
                "Output no markdown, no backticks, only valid JSON."
            )
            
            ai_response = gl.nondet.exec_prompt(prompt)
            
            try:
                parsed = json.loads(ai_response)
                
                try:
                    score = int(parsed.get("score", 0))
                    if score < 0: score = 0
                    if score > 100: score = 100
                except Exception:
                    score = 0
                    
                rationale = str(parsed.get("rationale", "AI Evaluation failed"))
                if len(rationale) > 400:
                    rationale = rationale[:397] + "..."
                    
                standardized = {
                    "score": score,
                    "rationale": rationale
                }
                return json.dumps(standardized, sort_keys=True)
            except Exception:
                fallback = {
                    "score": 0,
                    "rationale": "Failed to parse AI response or network error"
                }
                return json.dumps(fallback, sort_keys=True)

        def validator_fn(leader_res) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
                
            try:
                leader_data = json.loads(leader_res.value)
                leader_score = int(leader_data.get("score", 0))
            except Exception:
                return False

            try:
                val_data = json.loads(leader_fn())
                val_score = int(val_data.get("score", 0))
            except Exception:
                return False
                
            def get_band(s: int) -> int:
                if s < 50: return 0
                if s < 80: return 1
                return 2
                
            # Consensus is achieved if both nodes map the score to the exact same SLA enforcement band.
            if get_band(leader_score) != get_band(val_score):
                return False
                
            return True

        final_result_str = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)
        final_data = json.loads(final_result_str)
        
        final_score = int(final_data["score"])
        agr.score = bigint(final_score)
        agr.rationale = final_data["rationale"]
        
        amt = agr.escrow_amount
        
        # Calculate status and execute safe payouts
        if final_score < 50:
            agr.status = "BREACHED"
            try:
                if hasattr(gl, "transfer") and amt > bigint(0):
                    gl.transfer(agr.client, amt)
            except Exception:
                pass
                
        elif final_score < 80:
            agr.status = "PARTIAL_COMPLIANCE"
            try:
                if hasattr(gl, "transfer") and amt > bigint(0):
                    half = amt // bigint(2)
                    if half > bigint(0):
                        gl.transfer(agr.client, half)
                        gl.transfer(agr.provider, amt - half)
            except Exception:
                pass
                
        else:
            agr.status = "FULLY_COMPLIANT"
            try:
                if hasattr(gl, "transfer") and amt > bigint(0):
                    gl.transfer(agr.provider, amt)
            except Exception:
                pass

    @gl.public.view
    def get_agreement(self, agreement_id: str) -> str:
        if agreement_id not in self.agreements:
            return "{}"
            
        a = self.agreements[agreement_id]
        
        client_str = str(a.client) if hasattr(a.client, "__str__") else ""
        provider_str = str(a.provider) if hasattr(a.provider, "__str__") else ""
        
        return json.dumps({
            "client": client_str,
            "provider": provider_str,
            "sla_criteria": a.sla_criteria,
            "deliverable_url": a.deliverable_url,
            "escrow_amount": int(a.escrow_amount),
            "status": a.status,
            "score": int(a.score),
            "rationale": a.rationale
        })

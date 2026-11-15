from typing import List

from pydantic import BaseModel

class ContextRequest(BaseModel):
    user_id: int
    session_id: str    
    prompt: str

class SkillResponse(BaseModel):
    route: str    
    skills: List[str]
    reason: str
    required_inputs: List[str]
    missing_information: List[str]    
    confidence: float

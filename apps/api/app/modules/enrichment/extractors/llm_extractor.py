"""Legacy synchronous extraction has no durable actor/operation budget context."""
from app.modules.enrichment.extractors.base_extractor import BaseExtractor


class LLMExtractor(BaseExtractor):
    def __init__(self,api_key=None):
        # Credentials alone never authorize external extraction.
        pass

    def extract(self,text_content,metadata):
        return {'token_cost':None,'llm_confidence':None,'extraction_status':'CONFIGURATION_REQUIRED',
            'attempt_status':'NOT_SUBMITTED','extraction_error':'External extraction requires the scoped budgeted AI gateway.'}
